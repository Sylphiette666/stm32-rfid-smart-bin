package com.smartbin.control.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bluetooth
import androidx.compose.material.icons.automirrored.filled.BluetoothSearching
import androidx.compose.material.icons.filled.LinkOff
import androidx.compose.material.icons.filled.Memory
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.smartbin.control.bluetooth.BluetoothDeviceItem
import com.smartbin.control.protocol.ConnectionState
import com.smartbin.control.ui.components.StatusPill
import com.smartbin.control.ui.theme.BorderSubtle
import com.smartbin.control.ui.theme.DangerRed
import com.smartbin.control.ui.theme.InfoBlue
import com.smartbin.control.ui.theme.InfoBlueContainer
import com.smartbin.control.ui.theme.SuccessGreen
import com.smartbin.control.ui.theme.SuccessGreenContainer
import com.smartbin.control.ui.theme.TealContainer
import com.smartbin.control.ui.theme.TealPrimary
import com.smartbin.control.ui.theme.TextPrimary
import com.smartbin.control.ui.theme.TextSecondary
import com.smartbin.control.viewmodel.SmartBinUiState

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun BluetoothConnectSheet(
    uiState: SmartBinUiState,
    hasBluetoothPermissions: Boolean,
    onRequestPermissions: () -> Unit,
    onRefreshPaired: () -> Unit,
    onStartScan: () -> Unit,
    onStopScan: () -> Unit,
    onConnectDevice: (BluetoothDeviceItem) -> Unit,
    onStartDemo: () -> Unit,
    onDisconnect: () -> Unit,
    onDismiss: () -> Unit
) {
    val combinedDevices = LinkedHashMap<String, BluetoothDeviceItem>().apply {
        uiState.pairedDevices.forEach { put(it.address, it) }
        uiState.discoveredDevices.forEach { putIfAbsent(it.address, it) }
    }.values.toList()

    ModalBottomSheet(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp)
                .padding(bottom = 28.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column {
                    Text(
                        text = "蓝牙连接（HC-05 SPP）",
                        style = MaterialTheme.typography.titleLarge,
                        color = TextPrimary
                    )
                    Text(
                        text = "经典蓝牙串口协议 · 9600 bps · 8N1",
                        style = MaterialTheme.typography.bodySmall,
                        color = TextSecondary
                    )
                }
                if (uiState.isConnected) {
                    OutlinedButton(
                        onClick = {
                            onDisconnect()
                            onDismiss()
                        },
                        border = BorderStroke(1.dp, DangerRed)
                    ) {
                        Icon(Icons.Default.LinkOff, null, tint = DangerRed, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("断开", color = DangerRed)
                    }
                }
            }

            Spacer(Modifier.height(12.dp))

            // Offline Simulation Mode Card
            Surface(
                onClick = {
                    onStartDemo()
                    onDismiss()
                },
                shape = RoundedCornerShape(14.dp),
                color = InfoBlueContainer,
                border = BorderStroke(1.dp, InfoBlue.copy(alpha = 0.4f)),
                modifier = Modifier.fillMaxWidth()
            ) {
                Row(
                    modifier = Modifier.padding(12.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Icon(Icons.Default.Memory, null, tint = InfoBlue, modifier = Modifier.size(24.dp))
                    Spacer(Modifier.width(10.dp))
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "本地仿真模式（无需连接实物）",
                            fontWeight = FontWeight.Bold,
                            color = InfoBlue,
                            fontSize = 14.sp
                        )
                        Text(
                            text = "内置完整 C1 STM32 协议仿真，可用于功能演示、答辩预演与 UI 测试",
                            color = InfoBlue.copy(alpha = 0.85f),
                            fontSize = 12.sp
                        )
                    }
                }
            }

            Spacer(Modifier.height(14.dp))

            if (!hasBluetoothPermissions) {
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = Color(0xFFFEF3C7),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(modifier = Modifier.padding(12.dp)) {
                        Text(
                            text = "尚未授予蓝牙连接/扫描权限",
                            fontWeight = FontWeight.Bold,
                            color = Color(0xFF92400E)
                        )
                        Spacer(Modifier.height(4.dp))
                        Text(
                            text = "连接 HC-05 模块需要蓝牙访问权限（不会读取定位信息）。",
                            fontSize = 12.sp,
                            color = Color(0xFF92400E)
                        )
                        Spacer(Modifier.height(8.dp))
                        Button(onClick = onRequestPermissions) {
                            Text("授予蓝牙权限")
                        }
                    }
                }
            } else {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedButton(
                        onClick = onRefreshPaired,
                        modifier = Modifier.weight(1f)
                    ) {
                        Icon(Icons.Default.Refresh, null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("刷新已配对")
                    }
                    Button(
                        onClick = { if (uiState.isScanning) onStopScan() else onStartScan() },
                        modifier = Modifier.weight(1f),
                        colors = ButtonDefaults.buttonColors(containerColor = TealPrimary)
                    ) {
                        if (uiState.isScanning) {
                            CircularProgressIndicator(
                                color = Color.White,
                                strokeWidth = 2.dp,
                                modifier = Modifier.size(15.dp)
                            )
                            Spacer(Modifier.width(6.dp))
                            Text("停止扫描")
                        } else {
                            Icon(Icons.AutoMirrored.Filled.BluetoothSearching, null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(4.dp))
                            Text("扫描附近设备")
                        }
                    }
                }

                if (!uiState.bluetoothEnabled) {
                    Spacer(Modifier.height(8.dp))
                    Text(
                        text = "提示：手机蓝牙当前未开启，请在系统设置中打开蓝牙后点击刷新。",
                        color = DangerRed,
                        fontSize = 12.5.sp
                    )
                }

                Spacer(Modifier.height(10.dp))
                Text(
                    text = "可用蓝牙设备（建议先在系统蓝牙配对 HC-05，默认配对码 1234）",
                    style = MaterialTheme.typography.bodySmall,
                    color = TextSecondary
                )
                Spacer(Modifier.height(6.dp))

                if (combinedDevices.isEmpty()) {
                    Surface(
                        shape = RoundedCornerShape(12.dp),
                        color = Color(0xFFF8FAFC),
                        border = BorderStroke(1.dp, BorderSubtle),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text(
                            text = "暂无已配对或扫描到的经典蓝牙设备",
                            color = TextSecondary,
                            fontSize = 13.sp,
                            modifier = Modifier.padding(16.dp)
                        )
                    }
                } else {
                    LazyColumn(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(max = 320.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        items(combinedDevices, key = { it.address }) { dev ->
                            val isHc = dev.name.uppercase().let {
                                it.contains("HC-05") || it.contains("HC-06") || it.contains("SMARTBIN")
                            }
                            Surface(
                                onClick = {
                                    onConnectDevice(dev)
                                    onDismiss()
                                },
                                shape = RoundedCornerShape(12.dp),
                                color = if (isHc) TealContainer.copy(alpha = 0.45f) else Color.White,
                                border = BorderStroke(1.dp, if (isHc) TealPrimary else BorderSubtle),
                                modifier = Modifier.fillMaxWidth()
                            ) {
                                Row(
                                    modifier = Modifier.padding(12.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Icon(
                                        Icons.Default.Bluetooth,
                                        contentDescription = null,
                                        tint = if (isHc) TealPrimary else TextSecondary
                                    )
                                    Spacer(Modifier.width(10.dp))
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(
                                            text = dev.name,
                                            fontWeight = FontWeight.SemiBold,
                                            color = TextPrimary,
                                            fontSize = 14.sp
                                        )
                                        Text(
                                            text = dev.address,
                                            color = TextSecondary,
                                            fontSize = 11.5.sp
                                        )
                                    }
                                    StatusPill(
                                        text = if (dev.bonded) "已配对" else "未配对",
                                        containerColor = if (dev.bonded) SuccessGreenContainer else Color(0xFFE2E8F0),
                                        contentColor = if (dev.bonded) SuccessGreen else TextSecondary
                                    )
                                }
                            }
                        }
                    }
                }
            }

            if (uiState.connectionState == ConnectionState.CONNECTING) {
                Spacer(Modifier.height(10.dp))
                HorizontalDivider()
                Spacer(Modifier.height(8.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                    Spacer(Modifier.width(8.dp))
                    Text("正在建立 SPP 串口连接...", fontSize = 13.sp, color = TextSecondary)
                }
            }
        }
    }
}
