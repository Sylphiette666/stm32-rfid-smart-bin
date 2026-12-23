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
import androidx.compose.material.icons.automirrored.filled.VolumeOff
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.LockOpen
import androidx.compose.material.icons.filled.NotificationsActive
import androidx.compose.material.icons.filled.RestartAlt
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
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
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.smartbin.control.protocol.LightMode
import com.smartbin.control.protocol.OperatingMode
import com.smartbin.control.ui.components.CarModelViewMode
import com.smartbin.control.ui.components.InteractiveCarModelCard
import com.smartbin.control.ui.components.ModuleQuickControlSheet
import com.smartbin.control.ui.components.SectionCard
import com.smartbin.control.ui.components.SmartBinModuleId
import com.smartbin.control.ui.components.StatusPill
import com.smartbin.control.ui.theme.BorderSubtle
import com.smartbin.control.ui.theme.DangerRed
import com.smartbin.control.ui.theme.DangerRedContainer
import com.smartbin.control.ui.theme.SuccessGreen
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
    onEmergencyStop: () -> Unit,
    onSwitchMode: (OperatingMode) -> Unit,
    onOpenLid: () -> Unit,
    onCloseLid: () -> Unit,
    onSetLightMode: (LightMode) -> Unit,
    onSetVolume: (Int) -> Unit,
    onSetMute: (Boolean) -> Unit,
    onTestBeep: (Int) -> Unit,
    onNavigateToTab: (Int) -> Unit
) {
    val st = uiState.status
    val cfg = uiState.config
    val enabled = uiState.isConnected

    var modelViewMode by remember { mutableStateOf(CarModelViewMode.FULL) }
    var activeModuleSheet by remember { mutableStateOf<SmartBinModuleId?>(null) }

    var volumeDraft by remember { mutableFloatStateOf(cfg.volume.toFloat()) }
    LaunchedEffect(cfg.volume) {
        volumeDraft = cfg.volume.toFloat()
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        // 1. HERO: Interactive 3D SmartBin C1 Car Model with Live Module Callouts!
        item {
            InteractiveCarModelCard(
                uiState = uiState,
                viewMode = modelViewMode,
                onViewModeChange = { modelViewMode = it },
                selectedModule = activeModuleSheet,
                onSelectModule = { activeModuleSheet = it },
                onRefresh = onRefresh
            )
        }

        // 2. Active Faults Card (shown prominently right under model whenever any fault bit is active)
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

        // 3. One-Tap Core Controls (ARM/DISARM, CLEAR, OPEN/CLOSE LID)
        item {
            SectionCard(title = "整机快捷控制", icon = Icons.Default.DeleteOutline) {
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
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Icon(
                            if (st.armed) Icons.Default.Lock else Icons.Default.LockOpen,
                            contentDescription = null,
                            modifier = Modifier.size(16.dp)
                        )
                        Spacer(Modifier.width(4.dp))
                        Text(if (st.armed) "锁定" else "解锁", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                    }
                    OutlinedButton(
                        onClick = onClearFaults,
                        enabled = enabled,
                        shape = RoundedCornerShape(12.dp),
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Icon(Icons.Default.RestartAlt, null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(3.dp))
                        Text("清锁", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                    }
                    Button(
                        onClick = onOpenLid,
                        enabled = enabled,
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFD97706)),
                        shape = RoundedCornerShape(12.dp),
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("开盖", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                    }
                    OutlinedButton(
                        onClick = onCloseLid,
                        enabled = enabled,
                        shape = RoundedCornerShape(12.dp),
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("关盖", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                    }
                }
            }
        }

        // 4. Operating Mode Selector (all 6 modes)
        item {
            SectionCard(title = "工作模式切换", icon = Icons.Default.Tune) {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OperatingMode.entries.chunked(2).forEach { pair ->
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

        // 5. Lighting & Audio Quick Strip
        item {
            SectionCard(
                title = "照明与语音控制",
                icon = if (cfg.mute) Icons.AutoMirrored.Filled.VolumeOff else Icons.AutoMirrored.Filled.VolumeUp,
                trailing = {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            text = if (cfg.mute) "静音" else "有声",
                            fontSize = 12.sp,
                            color = if (cfg.mute) DangerRed else SuccessGreen
                        )
                        Spacer(Modifier.width(4.dp))
                        Switch(
                            checked = cfg.mute,
                            enabled = enabled,
                            onCheckedChange = onSetMute
                        )
                    }
                }
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Icon(Icons.Default.LightMode, null, tint = WarningAmber, modifier = Modifier.size(17.dp))
                    Text("照明", fontWeight = FontWeight.SemiBold, fontSize = 13.sp, color = TextPrimary)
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
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp)
                            )
                        }
                    }
                }

                Spacer(Modifier.height(8.dp))

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "音量 ${volumeDraft.roundToInt()}%",
                        fontWeight = FontWeight.Bold,
                        fontSize = 13.sp,
                        color = TextPrimary,
                        modifier = Modifier.width(68.dp)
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
                    ) { Text("保存音量", fontSize = 12.5.sp) }
                    OutlinedButton(
                        onClick = { onTestBeep(1) },
                        enabled = enabled,
                        shape = RoundedCornerShape(10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Icon(Icons.Default.NotificationsActive, null, modifier = Modifier.size(14.dp))
                        Spacer(Modifier.width(3.dp))
                        Text("单声", fontSize = 12.5.sp)
                    }
                    OutlinedButton(
                        onClick = { onTestBeep(2) },
                        enabled = enabled,
                        shape = RoundedCornerShape(10.dp),
                        modifier = Modifier.weight(1f)
                    ) { Text("双声", fontSize = 12.5.sp) }
                }
            }
        }
    }

    // Contextual Module Quick-Control Bottom Sheet when tapping any module annotation on the 3D car
    activeModuleSheet?.let { mod ->
        ModuleQuickControlSheet(
            module = mod,
            uiState = uiState,
            onDismiss = { activeModuleSheet = null },
            onArm = onArm,
            onDisarm = onDisarm,
            onClearFaults = onClearFaults,
            onEmergencyStop = onEmergencyStop,
            onSwitchMode = onSwitchMode,
            onOpenLid = onOpenLid,
            onCloseLid = onCloseLid,
            onSetLightMode = onSetLightMode,
            onSetVolume = onSetVolume,
            onSetMute = onSetMute,
            onTestBeep = onTestBeep,
            onNavigateToTab = onNavigateToTab
        )
    }
}
