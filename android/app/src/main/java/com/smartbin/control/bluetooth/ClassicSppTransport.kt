package com.smartbin.control.bluetooth

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothSocket
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import com.smartbin.control.protocol.ConnectionState
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.channels.BufferOverflow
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
import kotlinx.coroutines.withContext
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.util.UUID

class ClassicSppTransport(
    private val context: Context
) : SmartBinTransport {

    companion object {
        val SPP_UUID: UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")
    }

    private val bluetoothManager =
        context.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager
    private val adapter: BluetoothAdapter? get() = bluetoothManager?.adapter

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val writeMutex = Mutex()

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

    private val _discoveredDevices = MutableStateFlow<List<BluetoothDeviceItem>>(emptyList())
    val discoveredDevices: StateFlow<List<BluetoothDeviceItem>> = _discoveredDevices.asStateFlow()

    private val _isScanning = MutableStateFlow(false)
    val isScanning: StateFlow<Boolean> = _isScanning.asStateFlow()

    @Volatile
    private var socket: BluetoothSocket? = null
    @Volatile
    private var outputStream: OutputStream? = null
    private var readJob: Job? = null
    private var discoveryRegistered = false

    private val discoveryReceiver = object : BroadcastReceiver() {
        @SuppressLint("MissingPermission")
        override fun onReceive(ctx: Context?, intent: Intent?) {
            when (intent?.action) {
                BluetoothDevice.ACTION_FOUND -> {
                    val device: BluetoothDevice? =
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                            intent.getParcelableExtra(
                                BluetoothDevice.EXTRA_DEVICE,
                                BluetoothDevice::class.java
                            )
                        } else {
                            @Suppress("DEPRECATION")
                            intent.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE)
                        }
                    if (device != null && !device.address.isNullOrBlank()) {
                        val item = BluetoothDeviceItem(
                            name = device.name?.takeIf { it.isNotBlank() } ?: "未命名设备",
                            address = device.address,
                            bonded = device.bondState == BluetoothDevice.BOND_BONDED
                        )
                        val current = _discoveredDevices.value.toMutableList()
                        val idx = current.indexOfFirst { it.address == item.address }
                        if (idx >= 0) current[idx] = item else current.add(item)
                        _discoveredDevices.value = sortDevices(current)
                    }
                }

                BluetoothAdapter.ACTION_DISCOVERY_FINISHED -> {
                    _isScanning.value = false
                }
            }
        }
    }

    fun isBluetoothAvailable(): Boolean = adapter != null
    fun isBluetoothEnabled(): Boolean = adapter?.isEnabled == true

    @SuppressLint("MissingPermission")
    fun loadBondedDevices(): List<BluetoothDeviceItem> {
        val bt = adapter ?: return emptyList()
        val list = try {
            bt.bondedDevices?.map { dev ->
                BluetoothDeviceItem(
                    name = dev.name?.takeIf { it.isNotBlank() } ?: "已配对设备",
                    address = dev.address,
                    bonded = true
                )
            } ?: emptyList()
        } catch (_: SecurityException) {
            _transportErrors.tryEmit("缺少蓝牙权限，请在系统弹窗中授予蓝牙连接权限")
            emptyList()
        }
        return sortDevices(list)
    }

    private fun sortDevices(devices: List<BluetoothDeviceItem>): List<BluetoothDeviceItem> {
        return devices.sortedWith(
            compareByDescending<BluetoothDeviceItem> {
                val n = it.name.uppercase()
                n.contains("HC-05") || n.contains("HC-06") || n.contains("SMARTBIN") || n.contains("BT")
            }.thenByDescending { it.bonded }.thenBy { it.name }
        )
    }

    @SuppressLint("MissingPermission")
    fun startDiscovery() {
        val bt = adapter
        if (bt == null || !bt.isEnabled) {
            _transportErrors.tryEmit("请先在手机系统设置中打开蓝牙")
            return
        }
        try {
            if (!discoveryRegistered) {
                val filter = IntentFilter().apply {
                    addAction(BluetoothDevice.ACTION_FOUND)
                    addAction(BluetoothAdapter.ACTION_DISCOVERY_FINISHED)
                }
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    context.registerReceiver(discoveryReceiver, filter, Context.RECEIVER_EXPORTED)
                } else {
                    context.registerReceiver(discoveryReceiver, filter)
                }
                discoveryRegistered = true
            }
            if (bt.isDiscovering) bt.cancelDiscovery()
            _discoveredDevices.value = loadBondedDevices()
            _isScanning.value = bt.startDiscovery()
        } catch (e: SecurityException) {
            _isScanning.value = false
            _transportErrors.tryEmit("蓝牙扫描权限被拒绝：${e.message ?: "请检查权限"}")
        }
    }

    @SuppressLint("MissingPermission")
    fun stopDiscovery() {
        try {
            adapter?.takeIf { it.isDiscovering }?.cancelDiscovery()
        } catch (_: SecurityException) {
        }
        _isScanning.value = false
    }

    @SuppressLint("MissingPermission")
    suspend fun connect(address: String, displayName: String? = null): Boolean =
        withContext(Dispatchers.IO) {
            val bt = adapter
            if (bt == null || !bt.isEnabled) {
                _transportErrors.tryEmit("蓝牙未开启，无法连接")
                return@withContext false
            }
            disconnect()
            stopDiscovery()
            _connectionState.value = ConnectionState.CONNECTING

            val device = try {
                bt.getRemoteDevice(address)
            } catch (e: IllegalArgumentException) {
                _connectionState.value = ConnectionState.DISCONNECTED
                _transportErrors.tryEmit("蓝牙 MAC 地址无效：$address")
                return@withContext false
            }

            val resolvedName = try {
                displayName?.takeIf { it.isNotBlank() } ?: device.name ?: address
            } catch (_: SecurityException) {
                displayName ?: address
            }

            // Try standard secure RFCOMM first, then insecure RFCOMM fallback (common for HC-05 modules)
            val connectedSocket = tryConnectSocket(device, secure = true)
                ?: tryConnectSocket(device, secure = false)

            if (connectedSocket == null) {
                _connectionState.value = ConnectionState.DISCONNECTED
                _connectedDeviceName.value = null
                _transportErrors.tryEmit(
                    "连接 $resolvedName 失败：请确认 HC-05 已上电、配对成功(默认PIN 1234)且未被其他手机占用"
                )
                return@withContext false
            }

            socket = connectedSocket
            outputStream = connectedSocket.outputStream
            _connectedDeviceName.value = resolvedName
            _connectionState.value = ConnectionState.CONNECTED
            startReadLoop(connectedSocket.inputStream)
            true
        }

    @SuppressLint("MissingPermission")
    private fun tryConnectSocket(device: BluetoothDevice, secure: Boolean): BluetoothSocket? {
        var sock: BluetoothSocket? = null
        return try {
            sock = if (secure) {
                device.createRfcommSocketToServiceRecord(SPP_UUID)
            } else {
                device.createInsecureRfcommSocketToServiceRecord(SPP_UUID)
            }
            sock.connect()
            sock
        } catch (_: Exception) {
            try {
                sock?.close()
            } catch (_: IOException) {
            }
            null
        }
    }

    private fun startReadLoop(input: InputStream) {
        readJob?.cancel()
        readJob = scope.launch {
            val buffer = ByteArray(512)
            val lineBuilder = StringBuilder(256)
            try {
                while (isActive && _connectionState.value == ConnectionState.CONNECTED) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    for (i in 0 until count) {
                        val b = buffer[i].toInt() and 0xFF
                        when (b) {
                            '\r'.code -> Unit
                            '\n'.code -> {
                                val line = lineBuilder.toString()
                                lineBuilder.setLength(0)
                                if (line.isNotEmpty()) {
                                    _incomingLines.tryEmit(line)
                                }
                            }

                            else -> {
                                if (lineBuilder.length < 512) {
                                    lineBuilder.append(b.toChar())
                                }
                            }
                        }
                    }
                }
            } catch (_: IOException) {
                if (_connectionState.value == ConnectionState.CONNECTED) {
                    _transportErrors.tryEmit("蓝牙连接已断开")
                }
            } finally {
                closeSocketOnly()
                if (_connectionState.value != ConnectionState.DISCONNECTED) {
                    _connectionState.value = ConnectionState.DISCONNECTED
                    _connectedDeviceName.value = null
                }
            }
        }
    }

    override suspend fun sendLine(line: String): Boolean = withContext(Dispatchers.IO) {
        val out = outputStream ?: return@withContext false
        writeMutex.withLock {
            try {
                val payload = (line + "\r\n").toByteArray(Charsets.US_ASCII)
                out.write(payload)
                out.flush()
                true
            } catch (_: IOException) {
                _transportErrors.tryEmit("发送失败，蓝牙连接已中断")
                disconnect()
                false
            }
        }
    }

    private fun closeSocketOnly() {
        try {
            outputStream?.close()
        } catch (_: IOException) {
        }
        try {
            socket?.close()
        } catch (_: IOException) {
        }
        outputStream = null
        socket = null
    }

    override fun disconnect() {
        readJob?.cancel()
        readJob = null
        closeSocketOnly()
        _connectionState.value = ConnectionState.DISCONNECTED
        _connectedDeviceName.value = null
    }

    fun release() {
        stopDiscovery()
        disconnect()
        if (discoveryRegistered) {
            try {
                context.unregisterReceiver(discoveryReceiver)
            } catch (_: IllegalArgumentException) {
            }
            discoveryRegistered = false
        }
    }
}
