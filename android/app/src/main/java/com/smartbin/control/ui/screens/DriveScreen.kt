package com.smartbin.control.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.ArrowDownward
import androidx.compose.material.icons.filled.ArrowUpward
import androidx.compose.material.icons.filled.Gamepad
import androidx.compose.material.icons.filled.Route
import androidx.compose.material.icons.filled.Security
import androidx.compose.material.icons.filled.StopCircle
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.smartbin.control.protocol.LidState
import com.smartbin.control.protocol.MoveDirection
import com.smartbin.control.protocol.OperatingMode
import com.smartbin.control.ui.components.SectionCard
import com.smartbin.control.ui.components.StatusPill
import com.smartbin.control.ui.theme.BorderSubtle
import com.smartbin.control.ui.theme.DangerRed
import com.smartbin.control.ui.theme.DangerRedContainer
import com.smartbin.control.ui.theme.InfoBlue
import com.smartbin.control.ui.theme.InfoBlueContainer
import com.smartbin.control.ui.theme.SuccessGreen
import com.smartbin.control.ui.theme.SuccessGreenContainer
import com.smartbin.control.ui.theme.TealContainer
import com.smartbin.control.ui.theme.TealPrimary
import com.smartbin.control.ui.theme.TextPrimary
import com.smartbin.control.ui.theme.TextSecondary
import com.smartbin.control.ui.theme.WarningAmber
import com.smartbin.control.ui.theme.WarningAmberContainer
import com.smartbin.control.viewmodel.SmartBinUiState
import kotlin.math.abs
import kotlin.math.roundToInt

@Composable
fun DriveScreen(
    uiState: SmartBinUiState,
    onPrepareManualDrive: () -> Unit,
    onSwitchToManual: () -> Unit,
    onArm: () -> Unit,
    onClearFaults: () -> Unit,
    onSpeedChange: (Int) -> Unit,
    onStartDrive: (MoveDirection) -> Unit,
    onStopDrive: () -> Unit,
    onEmergencyStop: () -> Unit,
    onStartLineStation: (Int) -> Unit,
    onSetMaxPwm: (Int) -> Unit
) {
    val st = uiState.status
    val cfg = uiState.config
    val raw = uiState.raw
    val enabled = uiState.isConnected
    val maxPwm = cfg.pwmMax.coerceIn(1, 80)

    val readyForManual = enabled && st.armed && cfg.calibrated && st.faultMask == 0L &&
        st.lidState == LidState.IDLE && st.mode == OperatingMode.MANUAL

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        // 1. Pre-drive safety readiness
        item {
            SectionCard(
                title = "行驶前安全联锁状态",
                icon = Icons.Default.Security,
                trailing = {
                    StatusPill(
                        text = if (readyForManual) "遥控就绪" else "需满足条件",
                        containerColor = if (readyForManual) SuccessGreenContainer else WarningAmberContainer,
                        contentColor = if (readyForManual) SuccessGreen else WarningAmber
                    )
                }
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    CheckBadge("遥控模式", st.mode == OperatingMode.MANUAL, Modifier.weight(1f))
                    CheckBadge("已解锁", st.armed, Modifier.weight(1f))
                    CheckBadge("无故障", st.faultMask == 0L, Modifier.weight(1f))
                    CheckBadge("盖闭合", st.lidState == LidState.IDLE, Modifier.weight(1f))
                }
                if (!readyForManual) {
                    Spacer(Modifier.height(8.dp))
                    Button(
                        onClick = onPrepareManualDrive,
                        enabled = enabled,
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text("一键遥控就绪（自动清锁 + 解锁 + 切遥控模式）", fontWeight = FontWeight.Bold, fontSize = 12.5.sp)
                    }
                    Spacer(Modifier.height(6.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        if (st.mode != OperatingMode.MANUAL) {
                            OutlinedButton(
                                onClick = onSwitchToManual,
                                enabled = enabled,
                                shape = RoundedCornerShape(10.dp),
                                modifier = Modifier.weight(1f)
                            ) {
                                Text("切遥控模式", fontSize = 12.sp)
                            }
                        }
                        if (!st.armed) {
                            OutlinedButton(
                                onClick = onArm,
                                enabled = enabled,
                                shape = RoundedCornerShape(10.dp),
                                modifier = Modifier.weight(1f)
                            ) {
                                Text("解锁 ARM", fontSize = 12.sp)
                            }
                        }
                        if (st.faultMask != 0L) {
                            OutlinedButton(
                                onClick = onClearFaults,
                                enabled = enabled,
                                shape = RoundedCornerShape(10.dp),
                                modifier = Modifier.weight(1f)
                            ) {
                                Text("清锁 CLEAR", fontSize = 12.sp)
                            }
                        }
                    }
                }
                if (st.activeFaults.isNotEmpty()) {
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = "当前锁停原因：${st.activeFaults.joinToString("、") { it.label }}",
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = DangerRed
                    )
                }
            }
        }

        // 2. Press-and-Hold Bluetooth Joystick / D-Pad
        item {
            SectionCard(
                title = "蓝牙遥控驾驶（按住行驶 · 松手即停）",
                icon = Icons.Default.Gamepad,
                trailing = {
                    val activeDir = uiState.activeDriveDirection
                    StatusPill(
                        text = if (activeDir != null) {
                            "${activeDir.label} 心跳 #${uiState.driveHeartbeatsSent}"
                        } else {
                            "静止待命"
                        },
                        containerColor = if (activeDir != null) InfoBlueContainer else Color(0xFFE2E8F0),
                        contentColor = if (activeDir != null) InfoBlue else TextSecondary
                    )
                }
            ) {
                // Speed slider
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "占空比：${uiState.driveSpeedPercent}%",
                        fontWeight = FontWeight.Bold,
                        fontSize = 13.5.sp,
                        color = TealPrimary,
                        modifier = Modifier.width(96.dp)
                    )
                    Slider(
                        value = uiState.driveSpeedPercent.coerceIn(1, maxPwm).toFloat(),
                        onValueChange = { onSpeedChange(it.roundToInt()) },
                        valueRange = 1f..maxPwm.toFloat().coerceAtLeast(2f),
                        enabled = enabled,
                        colors = SliderDefaults.colors(
                            thumbColor = TealPrimary,
                            activeTrackColor = TealPrimary
                        ),
                        modifier = Modifier.weight(1f)
                    )
                    Text(
                        text = "上限 $maxPwm%",
                        fontSize = 11.5.sp,
                        color = TextSecondary
                    )
                }

                if (enabled && maxPwm < 45) {
                    Spacer(Modifier.height(6.dp))
                    Surface(
                        shape = RoundedCornerShape(10.dp),
                        color = WarningAmberContainer.copy(alpha = 0.7f),
                        border = BorderStroke(1.dp, WarningAmber.copy(alpha = 0.5f)),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 10.dp, vertical = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Text(
                                text = "当前上限 $maxPwm% 偏低，C1 5V 电机通常需 ≥50% 起步（刷管理员卡后可提速）",
                                fontSize = 11.sp,
                                color = Color(0xFF92400E),
                                modifier = Modifier.weight(1f)
                            )
                            Spacer(Modifier.width(6.dp))
                            OutlinedButton(
                                onClick = { onSetMaxPwm(60) },
                                contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp),
                                shape = RoundedCornerShape(8.dp)
                            ) {
                                Text("设为60%", fontSize = 11.sp, fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                }

                Spacer(Modifier.height(10.dp))

                // Ergonomic D-Pad
                Column(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    HoldDriveButton(
                        icon = Icons.Default.ArrowUpward,
                        label = "前进",
                        active = uiState.activeDriveDirection == MoveDirection.FORWARD,
                        enabled = enabled,
                        onPress = { onStartDrive(MoveDirection.FORWARD) },
                        onRelease = onStopDrive
                    )
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(16.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        HoldDriveButton(
                            icon = Icons.AutoMirrored.Filled.ArrowBack,
                            label = "左转",
                            active = uiState.activeDriveDirection == MoveDirection.LEFT,
                            enabled = enabled,
                            onPress = { onStartDrive(MoveDirection.LEFT) },
                            onRelease = onStopDrive
                        )
                        // Center Stop
                        Surface(
                            onClick = onEmergencyStop,
                            enabled = enabled,
                            shape = CircleShape,
                            color = DangerRed,
                            shadowElevation = 4.dp,
                            modifier = Modifier.size(84.dp)
                        ) {
                            Column(
                                horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.Center
                            ) {
                                Icon(Icons.Default.StopCircle, null, tint = Color.White, modifier = Modifier.size(28.dp))
                                Text("STOP", color = Color.White, fontWeight = FontWeight.ExtraBold, fontSize = 13.sp)
                            }
                        }
                        HoldDriveButton(
                            icon = Icons.AutoMirrored.Filled.ArrowForward,
                            label = "右转",
                            active = uiState.activeDriveDirection == MoveDirection.RIGHT,
                            enabled = enabled,
                            onPress = { onStartDrive(MoveDirection.RIGHT) },
                            onRelease = onStopDrive
                        )
                    }
                    HoldDriveButton(
                        icon = Icons.Default.ArrowDownward,
                        label = "后退",
                        active = uiState.activeDriveDirection == MoveDirection.BACKWARD,
                        enabled = enabled,
                        onPress = { onStartDrive(MoveDirection.BACKWARD) },
                        onRelease = onStopDrive
                    )
                }

                Spacer(Modifier.height(10.dp))
                Text(
                    text = "安全机制：按住方向键每 100 ms 发送 MOVE 保活（STM32 超时 300 ms 自动停机）；松手发送 MOVE F 0 平稳停机不锁停；点中间红色 STOP 为急停锁存。",
                    fontSize = 11.5.sp,
                    color = TextSecondary
                )
            }
        }

        // 3. Auto Line-Following & Fixed Station Docking
        item {
            SectionCard(
                title = "自动循迹与定点停靠（回收中心）",
                icon = Icons.Default.Route,
                trailing = {
                    StatusPill(
                        text = if (st.mode == OperatingMode.LINE) {
                            "进度 ${cfg.lineStationsPassed}/${cfg.lineTargetStation}"
                        } else {
                            "未在循迹"
                        },
                        containerColor = if (st.mode == OperatingMode.LINE) InfoBlueContainer else Color(0xFFE2E8F0),
                        contentColor = if (st.mode == OperatingMode.LINE) InfoBlue else TextSecondary
                    )
                }
            ) {
                // Live 3-channel line sensor dots
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceEvenly,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    LineProbeIndicator("左探头 L", raw.lineLeft)
                    LineProbeIndicator("中探头 C", raw.lineCenter)
                    LineProbeIndicator("右探头 R", raw.lineRight)
                }
                Spacer(Modifier.height(12.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Button(
                        onClick = { onStartLineStation(1) },
                        enabled = enabled,
                        colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("前往 1 号站", fontWeight = FontWeight.Bold)
                    }
                    Button(
                        onClick = { onStartLineStation(2) },
                        enabled = enabled,
                        colors = ButtonDefaults.buttonColors(containerColor = InfoBlue),
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("前往 2 号站", fontWeight = FontWeight.Bold)
                    }
                }
            }
        }

        // 4. Live Chassis Safety Strip
        item {
            SectionCard(title = "底盘实时安全传感", icon = Icons.Default.Security) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    AlertSensorTile("急停 PB13", raw.estopActive, Modifier.weight(1f))
                    AlertSensorTile("碰撞 PB12", raw.collisionActive, Modifier.weight(1f))
                    AlertSensorTile("避障 PB8", raw.obstacleDetected, Modifier.weight(1f))
                    AlertSensorTile(
                        "倾角",
                        abs(raw.rollDeg) >= 18f || abs(raw.pitchDeg) >= 18f,
                        Modifier.weight(1f),
                        valueText = "%.0f°/%.0f°".format(raw.rollDeg, raw.pitchDeg)
                    )
                }
            }
        }
    }
}

@Composable
private fun HoldDriveButton(
    icon: ImageVector,
    label: String,
    active: Boolean,
    enabled: Boolean,
    onPress: () -> Unit,
    onRelease: () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(22.dp),
        color = when {
            !enabled -> Color(0xFFE2E8F0)
            active -> TealPrimary
            else -> TealContainer
        },
        border = BorderStroke(2.dp, if (enabled) TealPrimary else BorderSubtle),
        shadowElevation = if (active) 6.dp else 2.dp,
        modifier = Modifier
            .size(width = 96.dp, height = 78.dp)
            .pointerInput(enabled) {
                if (!enabled) return@pointerInput
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false)
                    down.consume()
                    onPress()
                    try {
                        // Consume drag deltas on the held finger so parent LazyColumn never cancels the hold
                        while (true) {
                            val event = awaitPointerEvent()
                            val active = event.changes.firstOrNull { it.id == down.id }
                            if (active == null || !active.pressed) break
                            active.consume()
                        }
                    } finally {
                        onRelease()
                    }
                }
            }
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center
        ) {
            Icon(
                imageVector = icon,
                contentDescription = label,
                tint = when {
                    !enabled -> TextSecondary
                    active -> Color.White
                    else -> TealPrimary
                },
                modifier = Modifier.size(30.dp)
            )
            Text(
                text = label,
                fontWeight = FontWeight.Bold,
                fontSize = 13.sp,
                color = when {
                    !enabled -> TextSecondary
                    active -> Color.White
                    else -> TealPrimary
                }
            )
        }
    }
}

@Composable
private fun CheckBadge(label: String, ok: Boolean, modifier: Modifier = Modifier) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(10.dp),
        color = if (ok) SuccessGreenContainer else DangerRedContainer
    ) {
        Text(
            text = (if (ok) "✓ " else "✗ ") + label,
            color = if (ok) SuccessGreen else DangerRed,
            fontSize = 11.5.sp,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(horizontal = 6.dp, vertical = 6.dp)
        )
    }
}

@Composable
private fun LineProbeIndicator(label: String, onBlackLine: Boolean) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Box(
            modifier = Modifier
                .size(28.dp)
                .clip(CircleShape)
                .background(if (onBlackLine) Color(0xFF0F172A) else Color(0xFFE2E8F0)),
            contentAlignment = Alignment.Center
        ) {
            if (onBlackLine) {
                Box(
                    modifier = Modifier
                        .size(10.dp)
                        .clip(CircleShape)
                        .background(Color(0xFF34D399))
                )
            }
        }
        Spacer(Modifier.height(4.dp))
        Text(
            text = label,
            fontSize = 11.5.sp,
            fontWeight = if (onBlackLine) FontWeight.Bold else FontWeight.Normal,
            color = if (onBlackLine) TextPrimary else TextSecondary
        )
        Text(
            text = if (onBlackLine) "黑线(灭)" else "白底(亮)",
            fontSize = 10.5.sp,
            color = if (onBlackLine) TealPrimary else TextSecondary
        )
    }
}

@Composable
private fun AlertSensorTile(
    label: String,
    triggered: Boolean,
    modifier: Modifier = Modifier,
    valueText: String? = null
) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(10.dp),
        color = if (triggered) DangerRedContainer else SuccessGreenContainer
    ) {
        Column(
            modifier = Modifier.padding(vertical = 8.dp, horizontal = 4.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Text(label, fontSize = 10.5.sp, color = TextSecondary, maxLines = 1)
            Spacer(Modifier.height(2.dp))
            Text(
                text = valueText ?: if (triggered) "触发!" else "正常",
                fontWeight = FontWeight.Bold,
                fontSize = 12.sp,
                color = if (triggered) DangerRed else SuccessGreen,
                maxLines = 1
            )
        }
    }
}
