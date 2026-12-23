package com.smartbin.control.bluetooth

import com.smartbin.control.protocol.ConnectionState
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow

data class BluetoothDeviceItem(
    val name: String,
    val address: String,
    val bonded: Boolean
)

interface SmartBinTransport {
    val connectionState: StateFlow<ConnectionState>
    val connectedDeviceName: StateFlow<String?>
    val incomingLines: SharedFlow<String>
    val transportErrors: SharedFlow<String>

    suspend fun sendLine(line: String): Boolean
    fun disconnect()
}
