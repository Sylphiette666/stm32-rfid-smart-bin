package com.smartbin.control.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.BatteryChargingFull
import androidx.compose.material.icons.filled.CleaningServices
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.LockOpen
import androidx.compose.material.icons.filled.NotificationsActive
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.RestartAlt
import androidx.compose.material.icons.filled.Thermostat
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.automirrored.filled.VolumeOff
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.smartbin.control.protocol.FullState
import com.smartbin.control.protocol.HoldReason
import com.smartbin.control.protocol.LidState
import com.smartbin.control.protocol.LightMode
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
import kotlin.math.roundToInt

@Composable
fun DashboardScreen(
    uiState: SmartBinUiState,
    onRefresh: () -> Unit,
    onArm: () -> Unit,
    onDisarm: () -> Unit,
    onClearFaults: () -> Unit,
    onSwitchMode: (OperatingMode) -> Unit,
    onOpenLid: () -> Unit,
    onCloseLid: () -> Unit,
    onSetLightMode: (LightMode) -> Unit,
    onSetVolume: (Int) -> Unit,
    onSetMute: (Boolean) -> Unit,
    onTestBeep: (Int) -> Unit
) {
    val st = uiState.status
    val cfg = uiState.config
    val raw = uiState.raw
    val enabled = uiState.isConnected

    var volumeDraft by remember { mutableFloatStateOf(cfg.volume.toFloat()) }
    LaunchedEffect(cfg.volume) {
        volumeDraft = cfg.volume.toFloat()
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        // 1. Core Status & Safety Actuator Control
        item {
            SectionCard(
                title = "整机运行状态",
                icon = Icons.Default.BatteryChargingFull,
                trailing = {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        StatusPill(
                            text = if (st.armed) "执行器已解锁" else "安全锁定",
                            containerColor = if (st.armed) WarningAmberContainer else SuccessGreenContainer,
                            contentColor = if (st.armed) WarningAmber else SuccessGreen
                        )
                        IconButton(onClick = onRefresh, enabled = enabled, modifier = Modifier.size(32.dp)) {
                            Icon(Icons.Default.Refresh, contentDescription = "立即刷新", tint = TealPrimary)
                        }
                    }
                }
            ) {
                // Quick metrics row
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    MetricBox(
                        label = "电池电压",
                        value = if (st.vbatMv > 0) "%.2f V".format(st.batteryVolts) else "-- V",
                        sub = if (st.vbatMv > 0) "约 ${st.batteryPercent}%" else "未读取",
                        accent = when {
                            st.vbatMv in 1..7000 -> DangerRed
                            st.vbatMv > 7000 -> SuccessGreen
                            else -> TextSecondary
                        },
                        modifier = Modifier.weight(1f)
                    )
                    MetricBox(
                        label = "当前模式",
                        value = st.mode.label,
                        sub = if (cfg.calibrated) "已标定" else "未标定",
                        accent = TealPrimary,
                        modifier = Modifier.weight(1f)
                    )
                    MetricBox(
                        label = "账本序号",
                        value = "#${st.seq}",
                        sub = st.storeState.label,
                        accent = InfoBlue,
                        modifier = Modifier.weight(1f)
                    )
                }

                Spacer(Modifier.height(10.dp))

                // Arm / Disarm / Clear row
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Button(
                        onClick = if (st.armed) onDisarm else onArm,
                        enabled = enabled,
                        colors = ButtonDefaults.buttonColors(
                            containerColor = if (st.armed) Color(0xFF475569) else TealPrimary
                        ),
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Icon(
                            if (st.armed) Icons.Default.Lock else Icons.Default.LockOpen,
                            contentDescription = null,
                            modifier = Modifier.size(16.dp)
                        )
                        Spacer(Modifier.width(5.dp))
                        Text(if (st.armed) "锁定执行器" else "解锁执行器", fontWeight = FontWeight.SemiBold)
                    }
                    OutlinedButton(
                        onClick = onClearFaults,
                        enabled = enabled,
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Icon(Icons.Default.RestartAlt, null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("清除故障锁", fontWeight = FontWeight.SemiBold)
                    }
                }
            }
        }

        // 2. Active Faults Card (shown prominently whenever any fault bit is set)
        if (st.activeFaults.isNotEmpty()) {
            item {
                SectionCard(
                    title = "当前告警与故障（${st.activeFaults.size} 项）",
                    icon = Icons.Default.Warning,
                    trailing = {
                        StatusPill(
                            text = "0x%04X".format(st.faultMask),
                            containerColor = DangerRedContainer,
                            contentColor = DangerRed
                        )
                    }
                ) {
                    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        st.activeFaults.forEach { fault ->
                            Surface(
                                shape = RoundedCornerShape(10.dp),
                                color = if (fault.critical) DangerRedContainer else WarningAmberContainer,
                                modifier = Modifier.fillMaxWidth()
                            ) {
                                Column(modifier = Modifier.padding(horizontal = 10.dp, vertical = 7.dp)) {
                                    Text(
                                        text = fault.label,
                                        color = if (fault.critical) Color(0xFF991B1B) else Color(0xFF92400E),
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 13.sp
                                    )
                                    Text(
                                        text = fault.hint,
                                        color = if (fault.critical) Color(0xFF7F1D1D) else Color(0xFF78350F),
                                        fontSize = 11.5.sp
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }

        // 3. Operating Mode Selector (all 6 modes)
        item {
            SectionCard(title = "工作模式切换", icon = Icons.Default.Tune) {
                val rows = OperatingMode.entries.chunked(2)
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    rows.forEach { pair ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            pair.forEach { mode ->
                                val selected = st.mode == mode
                                Surface(
                                    onClick = { if (enabled) onSwitchMode(mode) },
                                    shape = RoundedCornerShape(12.dp),
                                    color = if (selected) TealContainer else Color(0xFFF8FAFC),
                                    border = BorderStroke(
                                        width = if (selected) 1.5.dp else 1.dp,
                                        color = if (selected) TealPrimary else BorderSubtle
                                    ),
                                    modifier = Modifier.weight(1f)
                                ) {
                                    Column(modifier = Modifier.padding(10.dp)) {
                                        Text(
                                            text = mode.label,
                                            fontWeight = FontWeight.Bold,
                                            color = if (selected) TealPrimary else TextPrimary,
                                            fontSize = 13.5.sp
                                        )
                                        Spacer(Modifier.height(2.dp))
                                        Text(
                                            text = mode.subtitle,
                                            color = TextSecondary,
                                            fontSize = 11.sp,
                                            lineHeight = 14.sp
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // 4. Lid Control Card
        item {
            SectionCard(
                title = "桶盖开关控制（SG90）",
                icon = Icons.Default.DeleteOutline,
                trailing = {
                    val (bg, fg) = when (st.lidState) {
                        LidState.IDLE -> SuccessGreenContainer to SuccessGreen
                        LidState.HELD -> DangerRedContainer to DangerRed
                        else -> InfoBlueContainer to InfoBlue
                    }
                    StatusPill(text = st.lidState.label, containerColor = bg, contentColor = fg)
                }
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = buildString {
                            append("当前脉宽：${if (cfg.servoPulseUs > 0) "${cfg.servoPulseUs} µs" else "已撤脉冲"}")
                            append("  |  标定：闭 ${cfg.closeUs} / 开 ${cfg.openUs} µs")
                        },
                        fontSize = 12.sp,
                        color = TextSecondary
                    )
                }
                if (cfg.holdReason != HoldReason.NONE) {
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = "暂停原因：${cfg.holdReason.label}",
                        color = DangerRed,
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 12.5.sp
                    )
                }
                if (cfg.depositArmedUserId > 0) {
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = "用户 #${cfg.depositArmedUserId} 刷卡已验证：等待在顶部靠近传感器挥手开盖",
                        color = InfoBlue,
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 12.5.sp
                    )
                }
                Spacer(Modifier.height(10.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Button(
                        onClick = onOpenLid,
                        enabled = enabled,
                        shape = RoundedCornerShape(12.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("手动开盖 OPEN", fontWeight = FontWeight.Bold)
                    }
                    OutlinedButton(
                        onClick = onCloseLid,
                        enabled = enabled,
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("关闭桶盖 CLOSE", fontWeight = FontWeight.Bold)
                    }
                }
            }
        }

        // 5. Bin Fullness, Environment & Lighting Card
        item {
            SectionCard(
                title = "满桶检测、环境与照明",
                icon = Icons.Default.Thermostat,
                trailing = {
                    val (bg, fg) = when (st.fullState) {
                        FullState.YES -> DangerRedContainer to DangerRed
                        FullState.NO -> SuccessGreenContainer to SuccessGreen
                        FullState.UNKNOWN -> WarningAmberContainer to WarningAmber
                    }
                    StatusPill("桶满：${st.fullState.label}", bg, fg)
                }
            ) {
                // Ultrasonic fill gauge
                val range = st.rangeMm
                val fullThresh = cfg.fullMm.coerceAtLeast(20)
                val maxDepth = (cfg.clearMm * 3).coerceIn(220, 450)
                val fillFraction = if (range <= 0) 0f else (1f - ((range - fullThresh).toFloat() / (maxDepth - fullThresh).toFloat())).coerceIn(0f, 1f)

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Text(
                        text = "桶内超声测距：${if (range > 0) "$range mm" else "--"}",
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 13.5.sp,
                        color = TextPrimary
                    )
                    Text(
                        text = "判满 ≤${cfg.fullMm}mm · 解除 ≥${cfg.clearMm}mm",
                        fontSize = 11.5.sp,
                        color = TextSecondary
                    )
                }
                Spacer(Modifier.height(6.dp))
                LinearProgressIndicator(
                    progress = { fillFraction },
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(9.dp)
                        .clip(RoundedCornerShape(999.dp)),
                    color = when {
                        st.fullState == FullState.YES -> DangerRed
                        fillFraction > 0.7f -> WarningAmber
                        else -> TealPrimary
                    },
                    trackColor = Color(0xFFE2E8F0)
                )

                Spacer(Modifier.height(12.dp))

                // Temp / RH / Light ADC
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    MetricBox(
                        label = "温度 (DHT11)",
                        value = if (raw.dhtValid) "%.1f °C".format(raw.tempC) else "--",
                        sub = if (raw.dhtValid) "数据有效" else "等待/无效",
                        accent = if (raw.dhtValid) TealPrimary else TextSecondary,
                        modifier = Modifier.weight(1f)
                    )
                    MetricBox(
                        label = "湿度 (DHT11)",
                        value = if (raw.dhtValid) "%.1f %%".format(raw.humidityPct) else "--",
                        sub = if (raw.dhtValid) "数据有效" else "等待/无效",
                        accent = if (raw.dhtValid) InfoBlue else TextSecondary,
                        modifier = Modifier.weight(1f)
                    )
                    MetricBox(
                        label = "光照 ADC",
                        value = "${raw.lightRaw}",
                        sub = if (cfg.lightOnNow || raw.lightOutputOn) "白灯：亮" else "白灯：灭",
                        accent = if (cfg.lightOnNow || raw.lightOutputOn) WarningAmber else TextSecondary,
                        modifier = Modifier.weight(1f)
                    )
                }

                Spacer(Modifier.height(12.dp))
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Icon(Icons.Default.LightMode, null, tint = WarningAmber, modifier = Modifier.size(18.dp))
                    Text("照明控制", fontWeight = FontWeight.SemiBold, fontSize = 13.sp, color = TextPrimary)
                    Spacer(Modifier.weight(1f))
                    LightMode.entries.forEach { lm ->
                        val active = cfg.lightMode == lm
                        Surface(
                            onClick = { if (enabled) onSetLightMode(lm) },
                            shape = RoundedCornerShape(9.dp),
                            color = if (active) WarningAmber else Color(0xFFF1F5F9),
                            border = BorderStroke(1.dp, if (active) WarningAmber else BorderSubtle)
                        ) {
                            Text(
                                text = lm.label.removePrefix("手动").removePrefix("光控"),
                                color = if (active) Color.White else TextPrimary,
                                fontSize = 12.sp,
                                fontWeight = FontWeight.SemiBold,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                            )
                        }
                    }
                }
            }
        }

        // 6. Audio Volume, Mute & Speaker Test Card
        item {
            SectionCard(
                title = "语音音量与喇叭测试（DFPlayer）",
                icon = if (cfg.mute) Icons.AutoMirrored.Filled.VolumeOff else Icons.AutoMirrored.Filled.VolumeUp,
                trailing = {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            text = if (cfg.mute) "已静音" else "有声",
                            fontSize = 12.sp,
                            color = if (cfg.mute) DangerRed else SuccessGreen
                        )
                        Spacer(Modifier.width(6.dp))
                        Switch(
                            checked = cfg.mute,
                            enabled = enabled,
                            onCheckedChange = { onSetMute(it) }
                        )
                    }
                }
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "音量：${volumeDraft.roundToInt()} / 100",
                        fontWeight = FontWeight.Bold,
                        fontSize = 13.5.sp,
                        color = TextPrimary,
                        modifier = Modifier.width(110.dp)
                    )
                    Slider(
                        value = volumeDraft,
                        onValueChange = { volumeDraft = it },
                        valueRange = 0f..100f,
                        enabled = enabled,
                        colors = SliderDefaults.colors(
                            thumbColor = TealPrimary,
                            activeTrackColor = TealPrimary
                        ),
                        modifier = Modifier.weight(1f)
                    )
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Button(
                        onClick = { onSetVolume(volumeDraft.roundToInt()) },
                        enabled = enabled,
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                        modifier = Modifier.weight(1.2f)
                    ) {
                        Text("保存音量", fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                    }
                    OutlinedButton(
                        onClick = { onTestBeep(1) },
                        enabled = enabled,
                        shape = RoundedCornerShape(10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Icon(Icons.Default.NotificationsActive, null, modifier = Modifier.size(15.dp))
                        Spacer(Modifier.width(3.dp))
                        Text("单声", fontSize = 13.sp)
                    }
                    OutlinedButton(
                        onClick = { onTestBeep(2) },
                        enabled = enabled,
                        shape = RoundedCornerShape(10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("双声", fontSize = 13.sp)
                    }
                }
                Spacer(Modifier.height(4.dp))
                Text(
                    text = "提示：音量调节免管理员授权并持久化至 NOR；单/双声试听需保持锁定且空闲；切换静音需管理员确认。",
                    fontSize = 11.sp,
                    color = TextSecondary
                )
            }
        }

        // Quick maintenance notice
        item {
            Surface(
                shape = RoundedCornerShape(12.dp),
                color = Color(0xFFF8FAFC),
                border = BorderStroke(1.dp, BorderSubtle),
                modifier = Modifier.fillMaxWidth()
            ) {
                Row(
                    modifier = Modifier.padding(10.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Icon(Icons.Default.CleaningServices, null, tint = TextSecondary, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(8.dp))
                    Text(
                        text = "提示：进入「维护清桶」或修改参数/账户，需先在垃圾桶读卡区刷管理员卡（60 秒有效）。",
                        fontSize = 11.5.sp,
                        color = TextSecondary
                    )
                }
            }
        }
    }
}

@Composable
private fun MetricBox(
    label: String,
    value: String,
    sub: String,
    accent: Color,
    modifier: Modifier = Modifier
) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(12.dp),
        color = Color(0xFFF8FAFC),
        border = BorderStroke(1.dp, BorderSubtle)
    ) {
        Column(modifier = Modifier.padding(horizontal = 9.dp, vertical = 8.dp)) {
            Text(label, fontSize = 11.sp, color = TextSecondary)
            Spacer(Modifier.height(3.dp))
            Text(value, fontSize = 15.sp, fontWeight = FontWeight.Bold, color = accent, maxLines = 1)
            Text(sub, fontSize = 10.5.sp, color = TextSecondary, maxLines = 1)
        }
    }
}
