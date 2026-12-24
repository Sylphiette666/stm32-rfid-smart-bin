package com.smartbin.control.viewmodel

import android.app.Application
import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.smartbin.control.bluetooth.BluetoothDeviceItem
import com.smartbin.control.bluetooth.ClassicSppTransport
import com.smartbin.control.bluetooth.SimulatedSmartBinTransport
import com.smartbin.control.bluetooth.SmartBinTransport
import com.smartbin.control.protocol.CardBlockTestState
import com.smartbin.control.protocol.CardSwipeEvent
import com.smartbin.control.protocol.ConfigTelemetry
import com.smartbin.control.protocol.ConnectionState
import com.smartbin.control.protocol.CsvRow
import com.smartbin.control.protocol.LightMode
import com.smartbin.control.protocol.MoveDirection
import com.smartbin.control.protocol.OperatingMode
import com.smartbin.control.protocol.ProtocolParser
import com.smartbin.control.protocol.RawTelemetry
import com.smartbin.control.protocol.SensorId
import com.smartbin.control.protocol.SmartBinUser
import com.smartbin.control.protocol.StatusTelemetry
import com.smartbin.control.protocol.TerminalDirection
import com.smartbin.control.protocol.TerminalEntry
import com.smartbin.control.protocol.TransactionLog
import com.smartbin.control.protocol.UserQueryResult
import com.smartbin.control.protocol.UserRole
import com.smartbin.control.protocol.UserStatus
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

enum class CsvSyncMode { NONE, USERS_ONLY, FULL_EXPORT }

data class SmartBinUiState(
    val connectionState: ConnectionState = ConnectionState.DISCONNECTED,
    val connectedDeviceName: String? = null,
    val pairedDevices: List<BluetoothDeviceItem> = emptyList(),
    val discoveredDevices: List<BluetoothDeviceItem> = emptyList(),
    val isScanning: Boolean = false,
    val bluetoothEnabled: Boolean = true,

    val status: StatusTelemetry = StatusTelemetry(),
    val config: ConfigTelemetry = ConfigTelemetry(),
    val raw: RawTelemetry = RawTelemetry(),

    val activeDriveDirection: MoveDirection? = null,
    val driveSpeedPercent: Int = 55,
    val driveHeartbeatsSent: Int = 0,

    val users: List<SmartBinUser> = emptyList(),
    val logs: List<TransactionLog> = emptyList(),
    val lastQueriedUser: UserQueryResult? = null,
    val lastCardEvent: CardSwipeEvent? = null,
    val cardBlockTest: CardBlockTestState = CardBlockTestState(),

    val csvSyncMode: CsvSyncMode = CsvSyncMode.NONE,
    val csvLinesReceived: Int = 0,
    val lastExportCsvText: String = "",

    val autoPollingEnabled: Boolean = true,
    val showPollInTerminal: Boolean = false,
    val terminalEntries: List<TerminalEntry> = emptyList(),
    val bannerMessage: String? = null,
    val bannerIsError: Boolean = false
) {
    val isConnected: Boolean
        get() = connectionState == ConnectionState.CONNECTED || connectionState == ConnectionState.DEMO

    val isDemoMode: Boolean get() = connectionState == ConnectionState.DEMO

    val leaderboard: List<SmartBinUser>
        get() = users
            .filter { it.role == UserRole.USER && it.status == UserStatus.ACTIVE }
            .sortedWith(compareByDescending<SmartBinUser> { it.points }.thenBy { it.id })
}

class SmartBinViewModel(application: Application) : AndroidViewModel(application) {

    private val sppTransport = ClassicSppTransport(application.applicationContext)
    private val simTransport = SimulatedSmartBinTransport()

    @Volatile
    private var activeTransport: SmartBinTransport = sppTransport

    private val _uiState = MutableStateFlow(SmartBinUiState())
    val uiState: StateFlow<SmartBinUiState> = _uiState.asStateFlow()

    private val timeFormat = SimpleDateFormat("HH:mm:ss.SSS", Locale.US)

    private var pollJob: Job? = null
    private var driveJob: Job? = null
    private var csvWatchdogJob: Job? = null
    private var bannerClearJob: Job? = null

    private val csvUsersBuffer = mutableListOf<SmartBinUser>()
    private val csvLogsBuffer = mutableListOf<TransactionLog>()
    private val csvRawTextBuffer = StringBuilder()

    init {
        observeTransport(sppTransport)
        observeTransport(simTransport)
        viewModelScope.launch {
            sppTransport.discoveredDevices.collect { devices ->
                _uiState.update { it.copy(discoveredDevices = devices) }
            }
        }
        viewModelScope.launch {
            sppTransport.isScanning.collect { scanning ->
                _uiState.update { it.copy(isScanning = scanning) }
            }
        }
        refreshPairedDevices()
    }

    private fun observeTransport(transport: SmartBinTransport) {
        viewModelScope.launch {
            transport.connectionState.collect { state ->
                if (transport !== activeTransport && state == ConnectionState.DISCONNECTED) {
                    return@collect
                }
                if (transport === activeTransport) {
                    _uiState.update {
                        it.copy(
                            connectionState = state,
                            connectedDeviceName = transport.connectedDeviceName.value
                        )
                    }
                    if (state == ConnectionState.CONNECTED || state == ConnectionState.DEMO) {
                        addTerminal(TerminalDirection.SYS, "已连接：${transport.connectedDeviceName.value ?: "SmartBin"}")
                        startPollingLoop()
                        viewModelScope.launch {
                            delay(150)
                            sendRawCommand("STATUS", silentPoll = true)
                            delay(250)
                            sendRawCommand("CFG", silentPoll = true)
                            delay(250)
                            sendRawCommand("RAW", silentPoll = true)
                            delay(350)
                            requestUsersList()
                        }
                    } else if (state == ConnectionState.DISCONNECTED) {
                        stopDriving(sendStopCommand = false)
                        stopPollingLoop()
                        cancelCsvLocal()
                    }
                }
            }
        }

        viewModelScope.launch {
            transport.incomingLines.collect { line ->
                if (transport === activeTransport) {
                    handleIncomingLine(line)
                }
            }
        }

        viewModelScope.launch {
            transport.transportErrors.collect { err ->
                if (transport === activeTransport || transport === sppTransport) {
                    addTerminal(TerminalDirection.SYS, "ERR: $err")
                    showBanner(err, isError = true)
                }
            }
        }
    }

    fun refreshPairedDevices() {
        val enabled = sppTransport.isBluetoothEnabled()
        val bonded = if (enabled) sppTransport.loadBondedDevices() else emptyList()
        _uiState.update {
            it.copy(
                bluetoothEnabled = enabled,
                pairedDevices = bonded
            )
        }
    }

    fun startBluetoothScan() {
        refreshPairedDevices()
        sppTransport.startDiscovery()
    }

    fun stopBluetoothScan() {
        sppTransport.stopDiscovery()
    }

    fun connectToBluetoothDevice(device: BluetoothDeviceItem) {
        viewModelScope.launch {
            simTransport.disconnect()
            activeTransport = sppTransport
            _uiState.update {
                it.copy(
                    connectionState = ConnectionState.CONNECTING,
                    connectedDeviceName = device.name
                )
            }
            addTerminal(TerminalDirection.SYS, "正在连接 ${device.name} (${device.address})...")
            sppTransport.connect(device.address, device.name)
        }
    }

    fun connectDemoMode() {
        sppTransport.disconnect()
        activeTransport = simTransport
        simTransport.startDemo()
        showBanner("已进入本地仿真模式：可完整体验全部蓝牙控制与安全联锁", isError = false)
    }

    fun disconnect() {
        stopDriving(sendStopCommand = true)
        stopPollingLoop()
        sppTransport.disconnect()
        simTransport.disconnect()
        _uiState.update {
            it.copy(
                connectionState = ConnectionState.DISCONNECTED,
                connectedDeviceName = null,
                activeDriveDirection = null
            )
        }
        addTerminal(TerminalDirection.SYS, "已断开连接")
    }

    fun onAppBackgrounded() {
        if (_uiState.value.activeDriveDirection != null) {
            stopDriving(sendStopCommand = true)
        }
    }

    fun setAutoPolling(enabled: Boolean) {
        _uiState.update { it.copy(autoPollingEnabled = enabled) }
        if (enabled && _uiState.value.isConnected) {
            startPollingLoop()
        } else {
            stopPollingLoop()
        }
    }

    fun setShowPollInTerminal(show: Boolean) {
        _uiState.update { it.copy(showPollInTerminal = show) }
    }

    fun clearTerminal() {
        _uiState.update { it.copy(terminalEntries = emptyList()) }
    }

    fun dismissBanner() {
        _uiState.update { it.copy(bannerMessage = null) }
    }

    private fun startPollingLoop() {
        pollJob?.cancel()
        pollJob = viewModelScope.launch {
            while (isActive && _uiState.value.isConnected && _uiState.value.autoPollingEnabled) {
                if (_uiState.value.activeDriveDirection == null &&
                    _uiState.value.csvSyncMode == CsvSyncMode.NONE
                ) {
                    sendRawCommand("STATUS", silentPoll = true)
                    delay(450)
                } else {
                    delay(150)
                    continue
                }
                if (_uiState.value.activeDriveDirection == null &&
                    _uiState.value.csvSyncMode == CsvSyncMode.NONE
                ) {
                    sendRawCommand("RAW", silentPoll = true)
                    delay(450)
                } else {
                    continue
                }
                if (_uiState.value.activeDriveDirection == null &&
                    _uiState.value.csvSyncMode == CsvSyncMode.NONE
                ) {
                    sendRawCommand("CFG", silentPoll = true)
                    delay(600)
                }
            }
        }
    }

    private fun stopPollingLoop() {
        pollJob?.cancel()
        pollJob = null
    }

    fun refreshNow() {
        viewModelScope.launch {
            sendRawCommand("STATUS", silentPoll = true)
            delay(180)
            sendRawCommand("RAW", silentPoll = true)
            delay(180)
            sendRawCommand("CFG", silentPoll = true)
        }
    }

    private fun scheduleQuickRefresh() {
        viewModelScope.launch {
            delay(220)
            if (_uiState.value.isConnected && _uiState.value.csvSyncMode == CsvSyncMode.NONE) {
                sendRawCommand("STATUS", silentPoll = true)
                delay(220)
                sendRawCommand("CFG", silentPoll = true)
            }
        }
    }

    fun sendCustomCommand(raw: String) {
        val clean = ProtocolParser.sanitizeCommand(raw)
        if (clean == null) {
            showBanner("指令仅支持可见 ASCII 字符且不超过 120 字节", isError = true)
            return
        }
        viewModelScope.launch {
            sendRawCommand(clean.uppercase(Locale.US), silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    private suspend fun sendRawCommand(command: String, silentPoll: Boolean): Boolean {
        if (!_uiState.value.isConnected) {
            if (!silentPoll) showBanner("请先连接 HC-05 蓝牙或开启仿真模式", isError = true)
            return false
        }
        val clean = ProtocolParser.sanitizeCommand(command) ?: return false
        val ok = activeTransport.sendLine(clean)
        if (!silentPoll || _uiState.value.showPollInTerminal) {
            addTerminal(TerminalDirection.TX, clean)
        }
        return ok
    }

    // ---- Safety, Mode, Lid, Light, Audio ----

    fun emergencyStop() {
        stopDriving(sendStopCommand = false)
        viewModelScope.launch {
            sendRawCommand("STOP", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun clearFaults() {
        viewModelScope.launch {
            sendRawCommand("CLEAR", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun armActuators() {
        viewModelScope.launch {
            sendRawCommand("ARM CONFIRM", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun disarmActuators() {
        stopDriving(sendStopCommand = false)
        viewModelScope.launch {
            sendRawCommand("DISARM", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun cancelPending() {
        cancelCsvLocal()
        viewModelScope.launch {
            sendRawCommand("CANCEL", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun confirmPending() {
        viewModelScope.launch {
            sendRawCommand("CONFIRM", silentPoll = false)
            delay(350)
            refreshNow()
        }
    }

    fun switchMode(mode: OperatingMode) {
        stopDriving(sendStopCommand = false)
        viewModelScope.launch {
            sendRawCommand("MODE ${mode.wireName}", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun openLid() {
        viewModelScope.launch {
            sendRawCommand("OPEN", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun closeLid() {
        viewModelScope.launch {
            sendRawCommand("CLOSE", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun setLightMode(mode: LightMode) {
        viewModelScope.launch {
            sendRawCommand("LIGHT ${mode.wireCmd}", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun setSensorEnabled(sensor: SensorId, enabled: Boolean) {
        viewModelScope.launch {
            if (sendRawCommand("SENSOR ${sensor.bit} ${if (enabled) 1 else 0}", silentPoll = false)) {
                // Optimistically mirror toggle immediately so the UI switch responds crisply,
                // then confirm with live CFG/STATUS/RAW from STM32.
                _uiState.update { state ->
                    val bitMask = 1 shl sensor.bit
                    val nextOff = if (enabled) {
                        state.config.sensorOffMask and bitMask.inv()
                    } else {
                        state.config.sensorOffMask or bitMask
                    }
                    state.copy(config = state.config.copy(sensorOffMask = nextOff))
                }
                delay(180)
                refreshNow()
            }
        }
    }

    fun toggleLight() {
        viewModelScope.launch {
            sendRawCommand("LIGHT", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun setVolume(volume: Int) {
        val clamped = volume.coerceIn(0, 100)
        viewModelScope.launch {
            sendRawCommand("VOLUME $clamped", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun setMute(mute: Boolean) {
        viewModelScope.launch {
            sendRawCommand("SET MUTE ${if (mute) 1 else 0}", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun testBeep(count: Int) {
        val c = if (count >= 2) 2 else 1
        viewModelScope.launch {
            sendRawCommand("BEEP $c", silentPoll = false)
        }
    }

    // ---- Manual Driving (strict 100 ms keepalive for STM32 300 ms watchdog) & Line Following ----

    fun setDriveSpeedPercent(speed: Int) {
        val maxAllowed = _uiState.value.config.pwmMax.coerceIn(1, 80)
        _uiState.update { it.copy(driveSpeedPercent = speed.coerceIn(1, maxAllowed)) }
    }

    fun prepareForManualDrive() {
        if (!_uiState.value.isConnected) {
            showBanner("请先连接 HC-05 蓝牙或开启仿真模式", isError = true)
            return
        }
        stopDriving(sendStopCommand = false)
        viewModelScope.launch {
            val st = _uiState.value.status
            if (st.faultMask != 0L) {
                sendRawCommand("CLEAR", silentPoll = false)
                delay(220)
            }
            if (!st.armed) {
                sendRawCommand("ARM CONFIRM", silentPoll = false)
                delay(220)
            }
            if (st.mode != OperatingMode.MANUAL) {
                sendRawCommand("MODE MANUAL", silentPoll = false)
                delay(220)
            }
            refreshNow()
        }
    }

    fun startDriving(direction: MoveDirection) {
        val state = _uiState.value
        if (!state.isConnected) {
            showBanner("未连接设备，无法遥控", isError = true)
            return
        }
        val st = state.status
        val cfg = state.config
        if (st.faultMask != 0L) {
            showBanner("存在故障锁存（${st.activeFaults.joinToString("、") { it.label }}），请先点「一键遥控就绪」或「清锁」", isError = true)
            return
        }
        if (!st.armed) {
            showBanner("执行器未解锁，请先点「一键遥控就绪」或「解锁」", isError = true)
            return
        }
        if (st.mode != OperatingMode.MANUAL) {
            showBanner("当前为「${st.mode.label}」，请先点「一键遥控就绪」切至遥控模式", isError = true)
            return
        }
        if (!cfg.calibrated) {
            showBanner("设备未标记标定 (CAL=0)，无法遥控行驶", isError = true)
            return
        }
        if (st.lidState != com.smartbin.control.protocol.LidState.IDLE) {
            showBanner("桶盖未完全闭合，请先关闭桶盖后再行驶", isError = true)
            return
        }

        val maxAllowed = cfg.pwmMax.coerceIn(1, 80)
        val speed = state.driveSpeedPercent.coerceIn(1, maxAllowed)
        driveJob?.cancel()
        _uiState.update { it.copy(activeDriveDirection = direction, driveHeartbeatsSent = 0) }
        driveJob = viewModelScope.launch {
            while (isActive && _uiState.value.activeDriveDirection == direction) {
                val ok = sendRawCommand("MOVE ${direction.wireChar} $speed", silentPoll = false)
                if (!ok) {
                    _uiState.update { it.copy(activeDriveDirection = null) }
                    break
                }
                _uiState.update { it.copy(driveHeartbeatsSent = it.driveHeartbeatsSent + 1) }
                delay(100)
            }
        }
    }

    /**
     * Release stop sends "MOVE F 0" (never "STOP") so STM32 immediately cuts PWM to 0
     * without latching F_STOP (0x0200). Hard emergency stop still uses emergencyStop() -> "STOP".
     */
    fun stopDriving(sendStopCommand: Boolean = true) {
        val wasDriving = _uiState.value.activeDriveDirection != null
        val sentAny = _uiState.value.driveHeartbeatsSent > 0
        driveJob?.cancel()
        driveJob = null
        _uiState.update { it.copy(activeDriveDirection = null) }
        if (sendStopCommand && wasDriving && sentAny &&
            _uiState.value.isConnected && _uiState.value.status.mode == OperatingMode.MANUAL
        ) {
            viewModelScope.launch {
                sendRawCommand("MOVE F 0", silentPoll = false)
                scheduleQuickRefresh()
            }
        }
    }

    fun startLineFollowing(station: Int) {
        val target = if (station == 2) 2 else 1
        stopDriving(sendStopCommand = false)
        viewModelScope.launch {
            sendRawCommand("LINE START $target", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    // ---- Accounts, RFID, Leaderboard, Export ----

    fun queryUserById(id: Int) {
        if (id !in 1..64) {
            showBanner("用户编号范围为 1~64", isError = true)
            return
        }
        viewModelScope.launch {
            sendRawCommand("QUERY $id", silentPoll = false)
        }
    }

    fun selectUser(id: Int) {
        if (id !in 1..64) return
        viewModelScope.launch {
            sendRawCommand("SELECT $id", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun startRegisterUser() {
        viewModelScope.launch {
            sendRawCommand("REGISTER", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun startAdminRecover() {
        viewModelScope.launch {
            sendRawCommand("ADMIN_RECOVER", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun changeUserStatus(id: Int, cmd: String) {
        if (cmd !in listOf("LOST", "DELETE", "RESTORE")) return
        viewModelScope.launch {
            sendRawCommand("$cmd $id", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun changeUserRole(id: Int, role: UserRole) {
        viewModelScope.launch {
            sendRawCommand("ROLE $id ${role.wireName}", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun redeemPoints(cost: Int) {
        if (cost != 5 && cost != 10) return
        viewModelScope.launch {
            sendRawCommand("REDEEM $cost", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun requestUsersList() {
        if (!_uiState.value.isConnected || _uiState.value.csvSyncMode != CsvSyncMode.NONE) return
        beginCsvCapture(CsvSyncMode.USERS_ONLY)
        viewModelScope.launch {
            if (!sendRawCommand("USERS", silentPoll = false)) {
                cancelCsvLocal()
            }
        }
    }

    fun requestFullExport() {
        if (!_uiState.value.isConnected || _uiState.value.csvSyncMode != CsvSyncMode.NONE) return
        beginCsvCapture(CsvSyncMode.FULL_EXPORT)
        viewModelScope.launch {
            if (!sendRawCommand("EXPORT", silentPoll = false)) {
                cancelCsvLocal()
            }
        }
    }

    private fun beginCsvCapture(mode: CsvSyncMode) {
        csvUsersBuffer.clear()
        csvLogsBuffer.clear()
        csvRawTextBuffer.setLength(0)
        _uiState.update { it.copy(csvSyncMode = mode, csvLinesReceived = 0) }
        resetCsvWatchdog()
    }

    private fun resetCsvWatchdog() {
        csvWatchdogJob?.cancel()
        csvWatchdogJob = viewModelScope.launch {
            delay(8000)
            if (_uiState.value.csvSyncMode != CsvSyncMode.NONE) {
                cancelCsvLocal()
                showBanner("数据同步超时（请确认设备处于空闲且固件支持蓝牙导出）", isError = true)
            }
        }
    }

    private fun cancelCsvLocal() {
        csvWatchdogJob?.cancel()
        csvWatchdogJob = null
        _uiState.update { it.copy(csvSyncMode = CsvSyncMode.NONE) }
    }

    fun shareExportedCsv(context: Context) {
        val text = _uiState.value.lastExportCsvText
        if (text.isBlank()) {
            showBanner("请先点击「全量导出」获取 CSV 数据", isError = true)
            return
        }
        try {
            val dir = File(context.cacheDir, "exports").apply { mkdirs() }
            val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
            val file = File(dir, "SmartBin_export_$stamp.csv")
            file.writeText(text, Charsets.UTF_8)
            val uri = FileProvider.getUriForFile(
                context,
                "${context.packageName}.fileprovider",
                file
            )
            val intent = Intent(Intent.ACTION_SEND).apply {
                type = "text/csv"
                putExtra(Intent.EXTRA_SUBJECT, "SmartBin 积分与交易日志导出 ($stamp)")
                putExtra(Intent.EXTRA_STREAM, uri)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
            context.startActivity(Intent.createChooser(intent, "保存或分享 SmartBin CSV 账本"))
        } catch (e: Exception) {
            showBanner("导出文件分享失败：${e.message}", isError = true)
        }
    }

    // ---- Calibration, Servo, Card Block Test ----

    fun sendSetConfig(key: String, value: Int) {
        viewModelScope.launch {
            sendRawCommand("SET $key $value", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun sendServoPulse(pulseUs: Int) {
        val clamped = pulseUs.coerceIn(900, 2100)
        viewModelScope.launch {
            sendRawCommand("SERVO $clamped", silentPoll = false)
            scheduleQuickRefresh()
        }
    }

    fun startCardBlockTest(write: Boolean) {
        _uiState.update {
            it.copy(
                cardBlockTest = CardBlockTestState(
                    statusMessage = if (write) "正在发起块 4 读写校验，请贴近专用测试卡..." else "正在发起块 4 只读测试，请贴近专用测试卡..."
                )
            )
        }
        viewModelScope.launch {
            sendRawCommand(if (write) "CARD_WRITE" else "CARD_READ", silentPoll = false)
        }
    }

    // ---- Demo Simulation Helpers ----

    fun demoSwipeCard(kind: String) {
        if (!_uiState.value.isDemoMode) return
        viewModelScope.launch {
            simTransport.simulateCardSwipe(kind)
            delay(150)
            refreshNow()
        }
    }

    fun demoDepositDrop() {
        if (!_uiState.value.isDemoMode) return
        viewModelScope.launch {
            simTransport.simulateDepositDrop()
            delay(150)
            requestUsersList()
        }
    }

    fun demoToggleFault(kind: String) {
        if (!_uiState.value.isDemoMode) return
        viewModelScope.launch {
            simTransport.simulateToggleFault(kind)
            delay(120)
            refreshNow()
        }
    }

    // ---- Incoming Protocol Line Dispatcher ----

    private fun handleIncomingLine(rawLine: String) {
        val line = rawLine.trim()
        if (line.isEmpty()) return

        // 1. Check telemetry lines first
        ProtocolParser.parseStatusLine(line)?.let { status ->
            if (_uiState.value.showPollInTerminal) addTerminal(TerminalDirection.RX, line)
            _uiState.update { it.copy(status = status) }
            return
        }

        ProtocolParser.parseCfgLine(line)?.let { cfg ->
            if (_uiState.value.showPollInTerminal) addTerminal(TerminalDirection.RX, line)
            _uiState.update { state ->
                val clampedSpeed = state.driveSpeedPercent.coerceIn(1, cfg.pwmMax.coerceIn(1, 80))
                state.copy(config = cfg, driveSpeedPercent = clampedSpeed)
            }
            return
        }

        ProtocolParser.parseRawLine(line)?.let { raw ->
            if (_uiState.value.showPollInTerminal) addTerminal(TerminalDirection.RX, line)
            _uiState.update { it.copy(raw = raw) }
            return
        }

        // 2. Check active CSV export/users stream
        val csvMode = _uiState.value.csvSyncMode
        if (csvMode != CsvSyncMode.NONE) {
            val row = ProtocolParser.parseCsvLine(line)
            if (row != null) {
                resetCsvWatchdog()
                when (row) {
                    CsvRow.Header -> {
                        csvRawTextBuffer.append(line).append('\n')
                    }

                    is CsvRow.UserRow -> {
                        csvUsersBuffer.add(row.user)
                        csvRawTextBuffer.append(line).append('\n')
                        _uiState.update { it.copy(csvLinesReceived = it.csvLinesReceived + 1) }
                    }

                    is CsvRow.LogRow -> {
                        csvLogsBuffer.add(row.log)
                        csvRawTextBuffer.append(line).append('\n')
                        _uiState.update { it.copy(csvLinesReceived = it.csvLinesReceived + 1) }
                    }

                    CsvRow.End -> {
                        val finishedUsers = csvUsersBuffer.sortedBy { it.id }
                        val finishedLogs = csvLogsBuffer.sortedByDescending { it.seq }
                        val csvText = csvRawTextBuffer.toString()
                        cancelCsvLocal()
                        _uiState.update { state ->
                            if (csvMode == CsvSyncMode.FULL_EXPORT) {
                                state.copy(
                                    users = finishedUsers,
                                    logs = finishedLogs,
                                    lastExportCsvText = csvText
                                )
                            } else {
                                state.copy(users = finishedUsers)
                            }
                        }
                        val msg = if (csvMode == CsvSyncMode.FULL_EXPORT) {
                            "导出完成：${finishedUsers.size} 名用户，${finishedLogs.size} 条日志"
                        } else {
                            "已同步 ${finishedUsers.size} 名注册用户"
                        }
                        addTerminal(TerminalDirection.SYS, msg)
                        showBanner(msg, isError = false)
                    }
                }
                return
            } else if (line.startsWith("ERR ")) {
                cancelCsvLocal()
            }
        }

        // Log non-telemetry lines to terminal
        addTerminal(TerminalDirection.RX, line)

        // 3. Real-time RFID card scan & user info
        ProtocolParser.parseCardLine(line)?.let { uid ->
            _uiState.update {
                it.copy(lastCardEvent = CardSwipeEvent(uid = uid))
            }
            showBanner("检测到刷卡 UID: $uid", isError = false)
            scheduleQuickRefresh()
            return
        }

        ProtocolParser.parseUserQueryLine(line)?.let { uq ->
            _uiState.update { state ->
                val updatedCard = state.lastCardEvent?.let { card ->
                    if (!uq.isDirectReply) {
                        card.copy(
                            userId = uq.id,
                            points = uq.points,
                            count = uq.count,
                            status = uq.status
                        )
                    } else card
                }
                state.copy(lastQueriedUser = uq, lastCardEvent = updatedCard)
            }
            if (uq.isDirectReply) {
                showBanner(
                    "用户 #${uq.id}｜积分 ${uq.points}｜投放 ${uq.count} 次｜状态：${uq.status.label}",
                    isError = false
                )
            }
            return
        }

        // 4. Card block 4 test lines
        ProtocolParser.parseCardBlockLine(line)?.let { (kind, hex) ->
            _uiState.update { state ->
                val cur = state.cardBlockTest
                val next = if (kind == "ORIGINAL") {
                    cur.copy(originalHex = hex, statusMessage = "已读取块 4 原始 16 字节")
                } else {
                    cur.copy(readbackHex = hex)
                }
                state.copy(cardBlockTest = next)
            }
            return
        }
        if (line.startsWith("CARD_TEST:")) {
            _uiState.update {
                it.copy(cardBlockTest = it.cardBlockTest.copy(statusMessage = "请贴近专用 MIFARE Classic 1K 测试卡（仅操作块 4）"))
            }
            return
        }
        if (line == "OK CARD_WRITE_VERIFY") {
            _uiState.update {
                it.copy(
                    cardBlockTest = it.cardBlockTest.copy(
                        statusMessage = "块 4 写入并回读校验通过！",
                        verifiedOk = true
                    )
                )
            }
            showBanner("测试卡块 4 写入并回读校验通过", isError = false)
            return
        }
        if (line.startsWith("ERR CARD_") || line == "ERR CLASSIC_1K_REQUIRED") {
            val zh = ProtocolParser.translateFirmwareMessage(line)
            _uiState.update {
                it.copy(cardBlockTest = it.cardBlockTest.copy(statusMessage = zh, verifiedOk = false))
            }
            showBanner(zh, isError = true)
            return
        }

        // 5. General notifications & command replies
        if (line == "OK") {
            return
        }
        val translated = ProtocolParser.translateFirmwareMessage(line)
        val isError = line.startsWith("ERR ") || line == "BIN FULL" || line == "LOW BATTERY" ||
            line.contains("BLOCKED") || line.contains("HELD")
        showBanner(translated, isError = isError)

        // Auto-refresh users list after ledger mutations
        if (line == "OK COMMITTED" || line == "DEPOSIT +1 COMMITTED") {
            viewModelScope.launch {
                delay(280)
                refreshNow()
                delay(350)
                requestUsersList()
            }
        } else if (line == "ADMIN AUTH 60 SECONDS" || line.startsWith("CONFIRM") || line == "ARRIVED") {
            scheduleQuickRefresh()
        }
    }

    private fun showBanner(message: String, isError: Boolean) {
        _uiState.update { it.copy(bannerMessage = message, bannerIsError = isError) }
        bannerClearJob?.cancel()
        bannerClearJob = viewModelScope.launch {
            delay(4500)
            _uiState.update { current ->
                if (current.bannerMessage == message) current.copy(bannerMessage = null) else current
            }
        }
    }

    private fun addTerminal(direction: TerminalDirection, text: String) {
        val entry = TerminalEntry(
            timestamp = timeFormat.format(Date()),
            direction = direction,
            text = text
        )
        _uiState.update { state ->
            val list = (state.terminalEntries + entry).takeLast(400)
            state.copy(terminalEntries = list)
        }
    }

    override fun onCleared() {
        super.onCleared()
        stopDriving(sendStopCommand = true)
        stopPollingLoop()
        sppTransport.release()
        simTransport.disconnect()
    }
}
