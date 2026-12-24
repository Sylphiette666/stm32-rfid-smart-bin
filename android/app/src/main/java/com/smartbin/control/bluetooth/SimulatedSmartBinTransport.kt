package com.smartbin.control.bluetooth

import com.smartbin.control.protocol.ConnectionState
import com.smartbin.control.protocol.HoldReason
import com.smartbin.control.protocol.LidState
import com.smartbin.control.protocol.LightMode
import com.smartbin.control.protocol.OperatingMode
import com.smartbin.control.protocol.SmartBinUser
import com.smartbin.control.protocol.StoreState
import com.smartbin.control.protocol.TransactionLog
import com.smartbin.control.protocol.TxType
import com.smartbin.control.protocol.UserRole
import com.smartbin.control.protocol.UserStatus
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.channels.BufferOverflow
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlin.math.abs

/**
 * Full-fidelity local STM32 C1 SmartBin simulator implementing the exact ASCII protocol,
 * safety interlocks (300ms manual drive watchdog, admin 60s auth, 30s two-step confirm,
 * last-admin guard, servo 1500 first + ±20us step), and virtual hardware triggers.
 */
class SimulatedSmartBinTransport : SmartBinTransport {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val stateMutex = Mutex()

    private val _connectionState = MutableStateFlow(ConnectionState.DISCONNECTED)
    override val connectionState: StateFlow<ConnectionState> = _connectionState.asStateFlow()

    private val _connectedDeviceName = MutableStateFlow<String?>(null)
    override val connectedDeviceName: StateFlow<String?> = _connectedDeviceName.asStateFlow()

    private val _incomingLines = MutableSharedFlow<String>(
        replay = 0,
        extraBufferCapacity = 256,
        onBufferOverflow = BufferOverflow.DROP_OLDEST
    )
    override val incomingLines: SharedFlow<String> = _incomingLines.asSharedFlow()

    private val _transportErrors = MutableSharedFlow<String>(
        replay = 0,
        extraBufferCapacity = 32,
        onBufferOverflow = BufferOverflow.DROP_OLDEST
    )
    override val transportErrors: SharedFlow<String> = _transportErrors.asSharedFlow()

    // Virtual MCU state
    private var mode = OperatingMode.DEPOSIT
    private var faultMask = 0L
    private var armed = false
    private var lid = LidState.IDLE
    private var holdReason = HoldReason.NONE
    private var moving = false
    private var lastMoveAt = 0L
    private var lineStartAt = 0L
    private var stationsPassed = 0
    private var targetStation = 0

    private var vbatMv = 8120
    private var rangeMm = 185
    private var fullBin = false
    private var lightRaw = 1480
    private var lightMode = LightMode.AUTO
    private var lightOnNow = false
    private var roll10 = 12
    private var pitch10 = -6
    private var temp10 = 248
    private var humidity10 = 542

    // Digital virtual inputs
    private var estopActive = false
    private var collisionActive = false
    private var obstacleActive = false
    private var beamBlocked = false
    private var nearActive = false
    private var lineBits = 2 // center sensor on black tape (C1 LINE_ACTIVE_HIGH=1)
    private var sensorOffMask = 0

    // Settings
    private var closeUs = 1400
    private var openUs = 1720
    private var fullMm = 65
    private var clearMm = 85
    private var pwmMax = 55
    private var lightOnThresh = 2700
    private var lightOffThresh = 2000
    private var adcScale = 1000
    private var rollZero = 0
    private var pitchZero = 0
    private var calibrated = true
    private var mute = false
    private var volume = 85
    private var servoPulseUs = 0

    // Ledger & Auth
    private var seq = 18L
    private var bootId = 4L
    private var selectedUserId = 2
    private var adminExpiresAt = 0L
    private var depositArmedUserId = 0
    private var registerWaiting = false
    private var lastScannedUid = ""
    private var pendingType: TxType? = null
    private var pendingExpiresAt = 0L
    private var pendingAction: (() -> String)? = null

    private val users = mutableListOf(
        SmartBinUser(1, "A4B2C910", UserRole.ADMIN, UserStatus.ACTIVE, 12, 12),
        SmartBinUser(2, "7F318E04", UserRole.USER, UserStatus.ACTIVE, 28, 33),
        SmartBinUser(3, "55D01A9C", UserRole.USER, UserStatus.ACTIVE, 19, 19),
        SmartBinUser(4, "E1094B77", UserRole.USER, UserStatus.LOST, 6, 6)
    )

    private val logs = mutableListOf(
        TransactionLog(0, 14, TxType.BOOT, 6, 0, 0, 0, 4, 120),
        TransactionLog(2, 15, TxType.DEPOSIT, 3, 1, 27, 32, 4, 24500),
        TransactionLog(3, 16, TxType.DEPOSIT, 3, 1, 19, 19, 4, 48200),
        TransactionLog(2, 17, TxType.REDEEM, 4, -5, 22, 32, 4, 71000),
        TransactionLog(2, 18, TxType.DEPOSIT, 3, 1, 28, 33, 4, 93500)
    )

    private var simLoopJob: Job? = null
    private var bootTimeMs = System.currentTimeMillis()

    fun startDemo() {
        disconnect()
        bootTimeMs = System.currentTimeMillis()
        _connectedDeviceName.value = "SmartBin C1 仿真设备"
        _connectionState.value = ConnectionState.DEMO
        emit("BOOT C1-0.1.0-SPK / DISARMED")

        simLoopJob = scope.launch {
            while (isActive && _connectionState.value == ConnectionState.DEMO) {
                delay(50)
                val now = System.currentTimeMillis()
                stateMutex.withLock {
                    if (moving && mode == OperatingMode.MANUAL && now - lastMoveAt >= 300) {
                        moving = false
                        faultMask = faultMask or (1L shl 10) // F_COMMAND
                    }
                    if (moving && mode == OperatingMode.LINE && now - lineStartAt >= 1800) {
                        stationsPassed++
                        lineStartAt = now
                        if (stationsPassed >= targetStation) {
                            moving = false
                            mode = OperatingMode.DEPOSIT
                            emit("ARRIVED")
                        }
                    }
                    if (pendingType != null && now >= pendingExpiresAt) {
                        pendingType = null
                        pendingAction = null
                        emit("CONFIRM EXPIRED")
                    }
                }
            }
        }
    }

    override fun disconnect() {
        simLoopJob?.cancel()
        simLoopJob = null
        moving = false
        _connectionState.value = ConnectionState.DISCONNECTED
        _connectedDeviceName.value = null
    }

    private fun emit(line: String) {
        _incomingLines.tryEmit(line)
    }

    private fun isAdmin(): Boolean = System.currentTimeMillis() < adminExpiresAt
    private fun adminSecondsLeft(): Int =
        if (isAdmin()) ((adminExpiresAt - System.currentTimeMillis() + 999) / 1000).toInt() else 0

    private fun pendingSecondsLeft(): Int =
        if (pendingType != null && System.currentTimeMillis() < pendingExpiresAt) {
            ((pendingExpiresAt - System.currentTimeMillis() + 999) / 1000).toInt()
        } else 0

    private fun isSensorOn(bit: Int): Boolean = (sensorOffMask and (1 shl bit)) == 0

    private fun buildStatusLine(): String {
        val fullStr = if (!isSensorOn(0)) "NO" else if (fullBin) "YES" else "NO"
        val shownRange = if (isSensorOn(0)) rangeMm else 0
        return "OK STATUS MODE=${mode.wireName} FAULT=%08X ARM=${if (armed) 1 else 0} "
            .format(faultMask) +
            "LID=${lid.code} VBAT=$vbatMv SEQ=$seq STORE=${StoreState.READY.code} " +
            "MCP=1 MPU=1 RFID=1 NOR=684017 OLED=1 FULL=$fullStr RANGE=$shownRange LOOP_MAX_MS=4"
    }

    private fun buildCfgLine(): String {
        return "OK CFG CLOSE=$closeUs OPEN=$openUs FULL=$fullMm CLEAR=$clearMm PWM=$pwmMax " +
            "LON=$lightOnThresh LOFF=$lightOffThresh ADC=$adcScale ROLL0=$rollZero PITCH0=$pitchZero " +
            "CAL=${if (calibrated) 1 else 0} MUTE=${if (mute) 1 else 0} VOL=$volume " +
            "LMODE=${lightMode.code} LIGHT=${if (lightOnNow) 1 else 0} ADMIN=${adminSecondsLeft()} " +
            "PEND=${pendingSecondsLeft()} PTYPE=${pendingType?.code ?: 0} " +
            "REG=${if (registerWaiting) 1 else 0} HOLD=${holdReason.code} DEPARM=$depositArmedUserId " +
            "SERVO=$servoPulseUs ST=$stationsPassed/$targetStation SEL=$selectedUserId " +
            "SOFF=%03X VER=C1-0.1.0-SPK-SIM".format(sensorOffMask)
    }

    private fun buildRawLine(): String {
        var pa = 0
        if (!beamBlocked || !isSensorOn(1)) pa = pa or (1 shl 12)
        var pb = 0
        if (!obstacleActive || !isSensorOn(6)) pb = pb or (1 shl 8)
        if (collisionActive && isSensorOn(5)) pb = pb or (1 shl 12)
        if (estopActive) pb = pb or (1 shl 13)
        if (lid != LidState.IDLE) pb = pb or (1 shl 14)

        var mcpA = 1 shl 6 // BUSY high = idle
        if (lightOnNow) mcpA = mcpA or (1 shl 5)
        if (moving) mcpA = mcpA or 0x05

        var mcpB = 0x18 // idle active-low bits (GPB3 near, GPB4 enc) high; GPB0..2 C1 LINE_ACTIVE_HIGH=1
        mcpB = (mcpB and 0xF8) or (if (isSensorOn(9)) (lineBits and 7) else 0)
        if (nearActive && isSensorOn(4)) mcpB = mcpB and (1 shl 3).inv()

        val lRaw = if (isSensorOn(3)) lightRaw else 0
        val r10 = if (isSensorOn(7)) (roll10 - rollZero) else 0
        val p10 = if (isSensorOn(7)) (pitch10 - pitchZero) else 0
        val dhtFlag = if (isSensorOn(2)) 1 else 0

        return "RAW PA=%04X PB=%04X MCP_A=%02X MCP_B=%02X ".format(pa, pb, mcpA, mcpB) +
            "LIGHT=$lRaw ROLL10=$r10 PITCH10=$p10 " +
            "DHT=$dhtFlag TEMP10=$temp10 RH10=$humidity10 AUDIO_FAIL=0 RF_VER=92"
    }

    override suspend fun sendLine(line: String): Boolean {
        if (_connectionState.value != ConnectionState.DEMO) return false
        val tokens = line.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }
        if (tokens.isEmpty()) return true
        val cmd = tokens[0]

        stateMutex.withLock {
            when (cmd) {
                "STATUS" -> emit(buildStatusLine())
                "CFG" -> emit(buildCfgLine())
                "RAW" -> emit(buildRawLine())
                "HELP" -> emit(
                    "STATUS CFG RAW STOP CLEAR MODE MOVE LINE QUERY USERS EXPORT CANCEL ARM " +
                        "DISARM REGISTER LOST DELETE RESTORE REDEEM SELECT CONFIRM SET VOLUME " +
                        "SERVO OPEN CLOSE LIGHT SENSOR CARD_READ CARD_WRITE ADMIN_RECOVER ROLE BEEP"
                )

                "SENSOR" -> {
                    val bit = tokens.getOrNull(1)?.toIntOrNull()
                    val en = tokens.getOrNull(2)?.toIntOrNull()
                    if (bit != null && bit in 0..9 && (en == 0 || en == 1)) {
                        val mask = 1 shl bit
                        if (en == 1) {
                            sensorOffMask = sensorOffMask and mask.inv()
                        } else {
                            sensorOffMask = sensorOffMask or mask
                            when (bit) {
                                3 -> if (lightMode == LightMode.AUTO) lightOnNow = false
                                5 -> faultMask = faultMask and (1L shl 1).inv()
                                6 -> faultMask = faultMask and (1L shl 7).inv()
                                7 -> faultMask = faultMask and ((1L shl 2) or (1L shl 6)).inv()
                                9 -> if (mode == OperatingMode.LINE) {
                                    moving = false
                                    mode = OperatingMode.DEPOSIT
                                }
                            }
                        }
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "STOP" -> {
                    moving = false
                    faultMask = faultMask or (1L shl 9)
                    if (lid != LidState.IDLE && lid != LidState.HELD) {
                        lid = LidState.HELD
                        holdReason = HoldReason.FAULT
                    }
                    pendingType = null
                    pendingAction = null
                    registerWaiting = false
                    depositArmedUserId = 0
                    emit("STOP / PENDING CANCELLED")
                    emit("OK STOP")
                }

                "CANCEL" -> {
                    pendingType = null
                    pendingAction = null
                    registerWaiting = false
                    emit("OK CANCEL")
                }

                "CLEAR" -> {
                    if (estopActive || collisionActive || obstacleActive || vbatMv < 7000) {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    } else {
                        faultMask = if (lid == LidState.HELD) (1L shl 4) else 0L
                        emit("OK")
                    }
                }

                "DISARM" -> {
                    moving = false
                    armed = false
                    servoPulseUs = 0
                    faultMask = faultMask or (1L shl 9)
                    emit("OK")
                }

                "ARM" -> {
                    if (tokens.size == 2 && tokens[1] == "CONFIRM" &&
                        !collisionActive && vbatMv >= 7000 && (faultMask and 0x3FDEL) == 0L
                    ) {
                        armed = true
                        emit("ARMED: bench calibration required")
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "MODE" -> {
                    val m = tokens.getOrNull(1)?.let { w ->
                        OperatingMode.entries.firstOrNull { it.wireName == w }
                    }
                    if (m != null && !moving && lid == LidState.IDLE &&
                        (m != OperatingMode.MAINTENANCE || isAdmin())
                    ) {
                        mode = m
                        depositArmedUserId = 0
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "MOVE" -> {
                    val dir = tokens.getOrNull(1)
                    val spd = tokens.getOrNull(2)?.toIntOrNull()
                    val canMove = armed && calibrated && faultMask == 0L && lid == LidState.IDLE &&
                        !estopActive && !collisionActive && !obstacleActive
                    if (canMove && mode == OperatingMode.MANUAL &&
                        dir in listOf("F", "B", "L", "R") && spd != null && spd in 0..pwmMax
                    ) {
                        moving = spd > 0
                        lastMoveAt = System.currentTimeMillis()
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "LINE" -> {
                    val target = if (tokens.getOrNull(1) == "START") tokens.getOrNull(2)?.toIntOrNull() else null
                    val canMove = armed && calibrated && faultMask == 0L && lid == LidState.IDLE &&
                        !estopActive && (!collisionActive || !isSensorOn(5)) && (!obstacleActive || !isSensorOn(6))
                    if (isSensorOn(9) && canMove && target in 1..2) {
                        mode = OperatingMode.LINE
                        stationsPassed = 0
                        targetStation = target!!
                        moving = true
                        lineStartAt = System.currentTimeMillis()
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "OPEN" -> {
                    val lidFaults = faultMask and 0xFFFFFDFFL and 0xFFFFFFFEL
                    if (armed && calibrated && !moving && lid == LidState.IDLE && lidFaults == 0L) {
                        lid = LidState.WAIT
                        servoPulseUs = openUs
                        holdReason = HoldReason.NONE
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "CLOSE" -> {
                    if (armed && calibrated && !moving && !beamBlocked) {
                        lid = LidState.IDLE
                        servoPulseUs = 0
                        holdReason = HoldReason.NONE
                        faultMask = faultMask and (1L shl 4).inv()
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "SERVO" -> {
                    val pulse = tokens.getOrNull(1)?.toIntOrNull()
                    val stepOk = pulse != null && pulse in 900..2100 &&
                        ((servoPulseUs == 0 && pulse == 1500) ||
                            (servoPulseUs != 0 && abs(pulse - servoPulseUs) <= 20))
                    if (armed && !moving && stepOk) {
                        servoPulseUs = pulse!!
                        lid = LidState.HELD
                        holdReason = HoldReason.SERVO
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "LIGHT" -> {
                    val arg = tokens.getOrNull(1)
                    when (arg) {
                        null -> {
                            lightOnNow = !lightOnNow
                            lightMode = if (lightOnNow) LightMode.MANUAL_ON else LightMode.MANUAL_OFF
                            emit("OK")
                        }

                        "ON" -> {
                            lightMode = LightMode.MANUAL_ON
                            lightOnNow = true
                            emit("OK")
                        }

                        "OFF" -> {
                            lightMode = LightMode.MANUAL_OFF
                            lightOnNow = false
                            emit("OK")
                        }

                        "AUTO" -> {
                            lightMode = LightMode.AUTO
                            lightOnNow = lightRaw >= lightOnThresh
                            emit("OK")
                        }

                        else -> emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "VOLUME" -> {
                    val v = tokens.getOrNull(1)?.toIntOrNull()
                    if (v != null && v in 0..100 && !moving && lid == LidState.IDLE) {
                        if (v != volume) {
                            volume = v
                            seq++
                            logs.add(TransactionLog(0, seq, TxType.CONFIG, 5, 0, 0, 0, bootId, uptime(), true))
                        }
                        emit("VOLUME $volume/100 SAVED")
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "BEEP" -> {
                    val c = tokens.getOrNull(1)?.toIntOrNull()
                    when {
                        c !in 1..2 -> emit("ERR BEEP 1 OR 2")
                        armed || moving || lid != LidState.IDLE -> emit("ERR BEEP DISARM AND IDLE")
                        mute || volume == 0 -> emit("ERR BEEP MUTED")
                        else -> emit("OK BEEP QUEUED")
                    }
                }

                "QUERY" -> {
                    val id = tokens.getOrNull(1)?.toIntOrNull()
                    val u = users.firstOrNull { it.id == id }
                    if (u != null) {
                        emit("OK USER ${u.id} POINTS ${u.points} COUNT ${u.count} STATE ${u.status.code}")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "USERS", "EXPORT" -> {
                    val includeLogs = cmd == "EXPORT"
                    emit("kind,id,uid_or_seq,role_or_type,state_or_delta,points,count,boot,uptime")
                    for (u in users) {
                        emit("USER,${u.id},${u.uid},${u.role.code},${u.status.code},${u.points},${u.count},,")
                    }
                    if (includeLogs) {
                        for (l in logs) {
                            if (l.isConfig) {
                                emit("CONFIG,,${l.seq},${l.typeCode},,,,,")
                            } else {
                                emit("LOG,${l.userId},${l.seq},${l.typeCode},${l.delta},${l.pointsAfter},${l.countAfter},${l.bootId},${l.uptimeMs}")
                            }
                        }
                    }
                    emit("END")
                }

                "SELECT" -> {
                    val id = tokens.getOrNull(1)?.toIntOrNull()
                    if (id != null && users.any { it.id == id }) {
                        selectedUserId = id
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "REGISTER" -> {
                    if (isAdmin() && !moving && lid == LidState.IDLE) {
                        registerWaiting = true
                        adminExpiresAt = System.currentTimeMillis() + 60_000
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "LOST", "DELETE", "RESTORE" -> {
                    val id = tokens.getOrNull(1)?.toIntOrNull()
                    val idx = users.indexOfFirst { it.id == id }
                    val targetStatus = when (cmd) {
                        "LOST" -> UserStatus.LOST
                        "DELETE" -> UserStatus.DELETED
                        else -> UserStatus.ACTIVE
                    }
                    if (isAdmin() && idx >= 0 && canKeepAdmin(users[idx], users[idx].role, targetStatus)) {
                        adminExpiresAt = System.currentTimeMillis() + 60_000
                        stagePending(TxType.STATUS) {
                            val u = users[idx]
                            users[idx] = u.copy(status = targetStatus)
                            seq++
                            logs.add(TransactionLog(u.id, seq, TxType.STATUS, 2, 0, u.points, u.count, bootId, uptime()))
                            "OK COMMITTED"
                        }
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "ROLE" -> {
                    val id = tokens.getOrNull(1)?.toIntOrNull()
                    val role = when (tokens.getOrNull(2)) {
                        "ADMIN" -> UserRole.ADMIN
                        "USER" -> UserRole.USER
                        else -> null
                    }
                    val idx = users.indexOfFirst { it.id == id }
                    if (isAdmin() && idx >= 0 && role != null && canKeepAdmin(users[idx], role, users[idx].status)) {
                        adminExpiresAt = System.currentTimeMillis() + 60_000
                        stagePending(TxType.ROLE) {
                            val u = users[idx]
                            users[idx] = u.copy(role = role)
                            seq++
                            logs.add(TransactionLog(u.id, seq, TxType.ROLE, 8, 0, u.points, u.count, bootId, uptime()))
                            "OK COMMITTED"
                        }
                        emit("OK")
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "REDEEM" -> {
                    val cost = tokens.getOrNull(1)?.toIntOrNull()
                    val idx = users.indexOfFirst { it.id == selectedUserId }
                    val u = users.getOrNull(idx)
                    if (cost !in listOf(5, 10) || u == null || u.status != UserStatus.ACTIVE || u.uid != lastScannedUid) {
                        emit("SCAN USER CARD IN QUERY")
                    } else if (u.points < cost!!) {
                        emit("ERR BALANCE OR BUSY")
                    } else {
                        stagePending(TxType.REDEEM) {
                            val cur = users[idx]
                            val nextPts = cur.points - cost
                            users[idx] = cur.copy(points = nextPts)
                            seq++
                            logs.add(TransactionLog(cur.id, seq, TxType.REDEEM, 4, -cost.toLong(), nextPts, cur.count, bootId, uptime()))
                            "OK COMMITTED"
                        }
                    }
                }

                "SET" -> {
                    val key = tokens.getOrNull(1)
                    val value = tokens.getOrNull(2)?.toIntOrNull()
                    if (isAdmin() && key != null && value != null) {
                        val valid = validateSet(key, value)
                        if (valid) {
                            adminExpiresAt = System.currentTimeMillis() + 60_000
                            stagePending(TxType.CONFIG) {
                                applySet(key, value)
                                seq++
                                logs.add(TransactionLog(0, seq, TxType.CONFIG, 5, 0, 0, 0, bootId, uptime(), true))
                                "OK COMMITTED"
                            }
                            emit("OK")
                        } else {
                            emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                        }
                    } else {
                        emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                    }
                }

                "CONFIRM" -> {
                    val action = pendingAction
                    if (action != null && System.currentTimeMillis() < pendingExpiresAt) {
                        pendingType = null
                        pendingAction = null
                        emit("COMMITTING")
                        emit(action())
                    } else {
                        pendingType = null
                        pendingAction = null
                        emit("ERR CONFIRM EXPIRED/BUSY")
                    }
                }

                "CARD_READ" -> {
                    if (isAdmin() && !moving && lid == LidState.IDLE) {
                        emit("CARD_TEST: present dedicated Classic 1K card, block 4 only")
                        emit("CARD_ORIGINAL 5342494E12000000A1B2C3D49F8E7D6C")
                    } else {
                        emit("ERR ADMIN REQUIRED")
                    }
                }

                "CARD_WRITE" -> {
                    if (isAdmin() && !moving && lid == LidState.IDLE) {
                        emit("CARD_TEST: present dedicated Classic 1K card, block 4 only")
                        emit("CARD_ORIGINAL 5342494E12000000A1B2C3D49F8E7D6C")
                        val written = "5342494E%02X0000005A3C7E91B4D2F018".format(seq.toInt() and 0xFF)
                        emit("OK CARD_WRITE_VERIFY")
                        emit("CARD_READBACK $written")
                    } else {
                        emit("ERR ADMIN REQUIRED")
                    }
                }

                "ADMIN_RECOVER" -> {
                    emit("ERR ARG/AUTH/BUSY/INTERLOCK")
                }

                else -> emit("ERR ARG/AUTH/BUSY/INTERLOCK")
            }
        }
        return true
    }

    // Virtual hardware event triggers for offline demo & defense rehearsal
    suspend fun simulateCardSwipe(kind: String) = stateMutex.withLock {
        when (kind) {
            "ADMIN" -> {
                val admin = users.first { it.role == UserRole.ADMIN }
                lastScannedUid = admin.uid
                selectedUserId = admin.id
                adminExpiresAt = System.currentTimeMillis() + 60_000
                emit("CARD ${admin.uid}")
                emit("USER ${admin.id} POINTS ${admin.points} COUNT ${admin.count} STATE ${admin.status.code}")
                emit("ADMIN AUTH 60 SECONDS")
            }

            "USER" -> {
                val u = users.first { it.role == UserRole.USER && it.status == UserStatus.ACTIVE }
                lastScannedUid = u.uid
                selectedUserId = u.id
                emit("CARD ${u.uid}")
                emit("USER ${u.id} POINTS ${u.points} COUNT ${u.count} STATE ${u.status.code}")
                if (mode == OperatingMode.DEPOSIT) {
                    if (armed && !fullBin && vbatMv >= 7000 && (faultMask and 0x3FDEL) == 0L) {
                        depositArmedUserId = u.id
                        emit("DEPOSIT READY: WAVE NEAR")
                    } else {
                        emit("ERR DEPOSIT INTERLOCK")
                    }
                }
            }

            "NEW_CARD" -> {
                val nextId = (users.maxOfOrNull { it.id } ?: 0) + 1
                val newUid = "9C%02X4F%02X".format(nextId * 7 and 0xFF, (System.currentTimeMillis() and 0xFF).toInt())
                lastScannedUid = newUid
                emit("CARD $newUid")
                if (registerWaiting && isAdmin()) {
                    registerWaiting = false
                    stagePending(TxType.REGISTER) {
                        val user = SmartBinUser(nextId, newUid, UserRole.USER, UserStatus.ACTIVE, 0, 0)
                        users.add(user)
                        selectedUserId = nextId
                        seq++
                        logs.add(TransactionLog(nextId, seq, TxType.REGISTER, 1, 0, 0, 0, bootId, uptime()))
                        "OK COMMITTED"
                    }
                    emit("CONFIRM REGISTER / BACK")
                } else {
                    emit("UNKNOWN CARD")
                }
            }
        }
    }

    suspend fun simulateDepositDrop() = stateMutex.withLock {
        val targetId = if (depositArmedUserId > 0) depositArmedUserId else 2
        val idx = users.indexOfFirst { it.id == targetId && it.status == UserStatus.ACTIVE }
        if (idx >= 0) {
            val u = users[idx]
            val updated = u.copy(points = u.points + 1, count = u.count + 1)
            users[idx] = updated
            depositArmedUserId = 0
            seq++
            logs.add(TransactionLog(u.id, seq, TxType.DEPOSIT, 3, 1, updated.points, updated.count, bootId, uptime()))
            emit("DEPOSIT +1 COMMITTED")
        }
    }

    suspend fun simulateToggleFault(kind: String) = stateMutex.withLock {
        when (kind) {
            "ESTOP" -> {
                estopActive = !estopActive
                if (estopActive) {
                    moving = false
                    faultMask = faultMask or (1L shl 0)
                }
            }

            "FULL" -> {
                fullBin = !fullBin
                rangeMm = if (fullBin) 48 else 185
                if (fullBin) emit("BIN FULL")
            }

            "BEAM" -> {
                beamBlocked = !beamBlocked
                if (beamBlocked && lid != LidState.IDLE) {
                    lid = LidState.HELD
                    holdReason = HoldReason.BEAM
                    emit("BEAM BLOCKED / LID HELD")
                }
            }
        }
    }

    private fun stagePending(type: TxType, action: () -> String) {
        pendingType = type
        pendingExpiresAt = System.currentTimeMillis() + 30_000
        pendingAction = action
        emit("CONFIRM / BACK CANCEL")
    }

    private fun canKeepAdmin(target: SmartBinUser, nextRole: UserRole, nextStatus: UserStatus): Boolean {
        if (target.role != UserRole.ADMIN || target.status != UserStatus.ACTIVE) return true
        if (nextRole == UserRole.ADMIN && nextStatus == UserStatus.ACTIVE) return true
        return users.count { it.role == UserRole.ADMIN && it.status == UserStatus.ACTIVE } > 1
    }

    private fun validateSet(key: String, v: Int): Boolean = when (key) {
        "CLOSE", "OPEN" -> v in 900..2100
        "FULL" -> v in 20 until clearMm
        "CLEAR" -> v in (fullMm + 1)..1000
        "PWM" -> v in 1..80
        "ADC_SCALE" -> v in 800..1200
        "LIGHT_ON", "LIGHT_OFF" -> v in 0..4095
        "ROLL_ZERO" -> v in -1800..1800
        "PITCH_ZERO" -> v in -900..900
        "CALIBRATED", "MUTE" -> v in 0..1
        "VOLUME" -> v in 0..100
        else -> false
    }

    private fun applySet(key: String, v: Int) {
        when (key) {
            "CLOSE" -> closeUs = v
            "OPEN" -> openUs = v
            "FULL" -> fullMm = v
            "CLEAR" -> clearMm = v
            "PWM" -> pwmMax = v
            "ADC_SCALE" -> adcScale = v
            "LIGHT_ON" -> lightOnThresh = v
            "LIGHT_OFF" -> lightOffThresh = v
            "ROLL_ZERO" -> rollZero = v
            "PITCH_ZERO" -> pitchZero = v
            "CALIBRATED" -> calibrated = v == 1
            "MUTE" -> mute = v == 1
            "VOLUME" -> volume = v
        }
    }

    private fun uptime(): Long = System.currentTimeMillis() - bootTimeMs
}
