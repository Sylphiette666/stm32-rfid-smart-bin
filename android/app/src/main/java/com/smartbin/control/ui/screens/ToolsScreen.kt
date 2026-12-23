package com.smartbin.control.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.Contactless
import androidx.compose.material.icons.filled.DeleteSweep
import androidx.compose.material.icons.filled.Memory
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Terminal
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.smartbin.control.protocol.TerminalDirection
import com.smartbin.control.ui.components.SectionCard
import com.smartbin.control.ui.components.StatusPill
import com.smartbin.control.ui.theme.BorderSubtle
import com.smartbin.control.ui.theme.DangerRed
import com.smartbin.control.ui.theme.DangerRedContainer
import com.smartbin.control.ui.theme.InfoBlue
import com.smartbin.control.ui.theme.InfoBlueContainer
import com.smartbin.control.ui.theme.SuccessGreen
import com.smartbin.control.ui.theme.SuccessGreenContainer
import com.smartbin.control.ui.theme.TealPrimary
import com.smartbin.control.ui.theme.TextPrimary
import com.smartbin.control.ui.theme.TextSecondary
import com.smartbin.control.ui.theme.WarningAmber
import com.smartbin.control.viewmodel.SmartBinUiState

@Composable
fun ToolsScreen(
    uiState: SmartBinUiState,
    onSendSetConfig: (String, Int) -> Unit,
    onSendServoPulse: (Int) -> Unit,
    onDisarm: () -> Unit,
    onCardBlockTest: (Boolean) -> Unit,
    onSendCustomCommand: (String) -> Unit,
    onSetAutoPolling: (Boolean) -> Unit,
    onSetShowPoll: (Boolean) -> Unit,
    onClearTerminal: () -> Unit,
    onDemoSwipeCard: (String) -> Unit,
    onDemoDepositDrop: () -> Unit,
    onDemoToggleFault: (String) -> Unit
) {
    val cfg = uiState.config
    val raw = uiState.raw
    val enabled = uiState.isConnected

    var closeIn by remember { mutableStateOf(cfg.closeUs.toString()) }
    var openIn by remember { mutableStateOf(cfg.openUs.toString()) }
    var fullIn by remember { mutableStateOf(cfg.fullMm.toString()) }
    var clearIn by remember { mutableStateOf(cfg.clearMm.toString()) }
    var pwmIn by remember { mutableStateOf(cfg.pwmMax.toString()) }
    var adcIn by remember { mutableStateOf(cfg.adcScale.toString()) }
    var lightOnIn by remember { mutableStateOf(cfg.lightOn.toString()) }
    var lightOffIn by remember { mutableStateOf(cfg.lightOff.toString()) }
    var rollZeroIn by remember { mutableStateOf(cfg.rollZero.toString()) }
    var pitchZeroIn by remember { mutableStateOf(cfg.pitchZero.toString()) }
    var customCmd by remember { mutableStateOf("") }

    LaunchedEffect(cfg.updatedAtMs) {
        if (cfg.updatedAtMs > 0L) {
            closeIn = cfg.closeUs.toString()
            openIn = cfg.openUs.toString()
            fullIn = cfg.fullMm.toString()
            clearIn = cfg.clearMm.toString()
            pwmIn = cfg.pwmMax.toString()
            adcIn = cfg.adcScale.toString()
            lightOnIn = cfg.lightOn.toString()
            lightOffIn = cfg.lightOff.toString()
            rollZeroIn = cfg.rollZero.toString()
            pitchZeroIn = cfg.pitchZero.toString()
        }
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        // 0. Demo Simulation Virtual Triggers (visible only in Demo Mode)
        if (uiState.isDemoMode) {
            item {
                SectionCard(
                    title = "本地仿真硬件触发器（演示专用）",
                    icon = Icons.Default.Memory,
                    trailing = { StatusPill("仿真模式", InfoBlueContainer, InfoBlue) }
                ) {
                    Text(
                        text = "无需物理硬件，直接触发刷卡、垃圾入桶和故障告警，验证整套蓝牙交互流程：",
                        fontSize = 12.sp,
                        color = TextSecondary
                    )
                    Spacer(Modifier.height(8.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        OutlinedButton(onClick = { onDemoSwipeCard("ADMIN") }, modifier = Modifier.weight(1f), contentPadding = PaddingValues(4.dp)) {
                            Text("刷管理员卡", fontSize = 11.5.sp)
                        }
                        OutlinedButton(onClick = { onDemoSwipeCard("USER") }, modifier = Modifier.weight(1f), contentPadding = PaddingValues(4.dp)) {
                            Text("刷用户卡", fontSize = 11.5.sp)
                        }
                        OutlinedButton(onClick = { onDemoSwipeCard("NEW_CARD") }, modifier = Modifier.weight(1f), contentPadding = PaddingValues(4.dp)) {
                            Text("刷未注册新卡", fontSize = 11.5.sp)
                        }
                    }
                    Spacer(Modifier.height(6.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Button(
                            onClick = onDemoDepositDrop,
                            colors = ButtonDefaults.buttonColors(containerColor = SuccessGreen),
                            modifier = Modifier.weight(1f),
                            contentPadding = PaddingValues(4.dp)
                        ) {
                            Text("模拟投放+1", fontSize = 11.5.sp)
                        }
                        OutlinedButton(onClick = { onDemoToggleFault("FULL") }, modifier = Modifier.weight(1f), contentPadding = PaddingValues(4.dp)) {
                            Text("切换满桶", fontSize = 11.5.sp)
                        }
                        OutlinedButton(onClick = { onDemoToggleFault("ESTOP") }, modifier = Modifier.weight(1f), contentPadding = PaddingValues(4.dp)) {
                            Text("切换急停", fontSize = 11.5.sp)
                        }
                    }
                }
            }
        }

        // 1. Safe SG90 Servo Stepping Calibration
        item {
            val curPulse = cfg.servoPulseUs
            SectionCard(
                title = "SG90 舵机安全步进标定（SERVO）",
                icon = Icons.Default.Build,
                trailing = {
                    StatusPill(
                        text = if (curPulse > 0) "$curPulse µs" else "未输出",
                        containerColor = if (curPulse > 0) InfoBlueContainer else Color(0xFFE2E8F0),
                        contentColor = if (curPulse > 0) InfoBlue else TextSecondary
                    )
                }
            ) {
                Text(
                    text = "固件强制安全规则：必须先解锁且静止，首次仅接受 1500 µs 回中，后续每步变化 ≤ ±20 µs。完成后请按「锁定」撤脉冲。",
                    fontSize = 11.5.sp,
                    color = TextSecondary
                )
                Spacer(Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Button(
                        onClick = { onSendServoPulse(1500) },
                        enabled = enabled && curPulse == 0,
                        colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                        shape = RoundedCornerShape(10.dp),
                        modifier = Modifier.weight(1.2f)
                    ) {
                        Text("回中 1500", fontSize = 12.5.sp)
                    }
                    OutlinedButton(
                        onClick = { onSendServoPulse(curPulse - 20) },
                        enabled = enabled && curPulse in 920..2100,
                        contentPadding = PaddingValues(2.dp),
                        modifier = Modifier.weight(0.8f)
                    ) { Text("-20", fontSize = 12.sp) }
                    OutlinedButton(
                        onClick = { onSendServoPulse(curPulse - 10) },
                        enabled = enabled && curPulse in 910..2100,
                        contentPadding = PaddingValues(2.dp),
                        modifier = Modifier.weight(0.8f)
                    ) { Text("-10", fontSize = 12.sp) }
                    OutlinedButton(
                        onClick = { onSendServoPulse(curPulse + 10) },
                        enabled = enabled && curPulse in 900..2090,
                        contentPadding = PaddingValues(2.dp),
                        modifier = Modifier.weight(0.8f)
                    ) { Text("+10", fontSize = 12.sp) }
                    OutlinedButton(
                        onClick = { onSendServoPulse(curPulse + 20) },
                        enabled = enabled && curPulse in 900..2080,
                        contentPadding = PaddingValues(2.dp),
                        modifier = Modifier.weight(0.8f)
                    ) { Text("+20", fontSize = 12.sp) }
                }
                Spacer(Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    OutlinedButton(
                        onClick = { onSendSetConfig("CLOSE", curPulse) },
                        enabled = enabled && curPulse in 900..2100,
                        modifier = Modifier.weight(1f),
                        contentPadding = PaddingValues(4.dp)
                    ) { Text("设为闭盖脉宽", fontSize = 11.5.sp) }
                    OutlinedButton(
                        onClick = { onSendSetConfig("OPEN", curPulse) },
                        enabled = enabled && curPulse in 900..2100,
                        modifier = Modifier.weight(1f),
                        contentPadding = PaddingValues(4.dp)
                    ) { Text("设为开盖脉宽", fontSize = 11.5.sp) }
                    OutlinedButton(
                        onClick = onDisarm,
                        enabled = enabled,
                        border = BorderStroke(1.dp, DangerRed),
                        modifier = Modifier.weight(0.85f),
                        contentPadding = PaddingValues(4.dp)
                    ) { Text("撤脉冲", color = DangerRed, fontSize = 11.5.sp) }
                }
            }
        }

        // 2. System Parameter Calibration (SET)
        item {
            SectionCard(
                title = "系统参数持久化配置（SET）",
                icon = Icons.Default.Settings,
                trailing = {
                    StatusPill(
                        text = if (cfg.calibrated) "已标定 CAL=1" else "未标定 CAL=0",
                        containerColor = if (cfg.calibrated) SuccessGreenContainer else DangerRedContainer,
                        contentColor = if (cfg.calibrated) SuccessGreen else DangerRed
                    )
                }
            ) {
                Text(
                    text = "所有 SET 修改需先刷管理员卡授权，提交后在顶部确认栏点击「确认提交 CONFIRM」写入 NOR Flash。",
                    fontSize = 11.5.sp,
                    color = TextSecondary
                )
                Spacer(Modifier.height(8.dp))

                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    ConfigNumberRow("闭盖脉宽 CLOSE (900~2100µs)", closeIn, { closeIn = it }, enabled) {
                        closeIn.toIntOrNull()?.let { onSendSetConfig("CLOSE", it) }
                    }
                    ConfigNumberRow("开盖脉宽 OPEN (900~2100µs)", openIn, { openIn = it }, enabled) {
                        openIn.toIntOrNull()?.let { onSendSetConfig("OPEN", it) }
                    }
                    ConfigNumberRow("满桶判满 FULL (mm)", fullIn, { fullIn = it }, enabled) {
                        fullIn.toIntOrNull()?.let { onSendSetConfig("FULL", it) }
                    }
                    ConfigNumberRow("满桶解除 CLEAR (mm)", clearIn, { clearIn = it }, enabled) {
                        clearIn.toIntOrNull()?.let { onSendSetConfig("CLEAR", it) }
                    }
                    ConfigNumberRow("最大占空比 PWM (1~40%)", pwmIn, { pwmIn = it }, enabled) {
                        pwmIn.toIntOrNull()?.let { onSendSetConfig("PWM", it) }
                    }
                    ConfigNumberRow("电压比例 ADC_SCALE (800~1200)", adcIn, { adcIn = it }, enabled) {
                        adcIn.toIntOrNull()?.let { onSendSetConfig("ADC_SCALE", it) }
                    }
                    ConfigNumberRow("开灯阈值 LIGHT_ON (0~4095)", lightOnIn, { lightOnIn = it }, enabled) {
                        lightOnIn.toIntOrNull()?.let { onSendSetConfig("LIGHT_ON", it) }
                    }
                    ConfigNumberRow("关灯阈值 LIGHT_OFF (0~4095)", lightOffIn, { lightOffIn = it }, enabled) {
                        lightOffIn.toIntOrNull()?.let { onSendSetConfig("LIGHT_OFF", it) }
                    }
                    ConfigNumberRow("横滚零点 ROLL_ZERO (0.1°)", rollZeroIn, { rollZeroIn = it }, enabled, allowNeg = true) {
                        rollZeroIn.toIntOrNull()?.let { onSendSetConfig("ROLL_ZERO", it) }
                    }
                    ConfigNumberRow("俯仰零点 PITCH_ZERO (0.1°)", pitchZeroIn, { pitchZeroIn = it }, enabled, allowNeg = true) {
                        pitchZeroIn.toIntOrNull()?.let { onSendSetConfig("PITCH_ZERO", it) }
                    }
                }

                Spacer(Modifier.height(10.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedButton(
                        onClick = { onSendSetConfig("ROLL_ZERO", cfg.rollZero + raw.roll10) },
                        enabled = enabled,
                        modifier = Modifier.weight(1f),
                        contentPadding = PaddingValues(4.dp)
                    ) {
                        Text("当前 Roll 调零", fontSize = 12.sp)
                    }
                    OutlinedButton(
                        onClick = { onSendSetConfig("PITCH_ZERO", cfg.pitchZero + raw.pitch10) },
                        enabled = enabled,
                        modifier = Modifier.weight(1f),
                        contentPadding = PaddingValues(4.dp)
                    ) {
                        Text("当前 Pitch 调零", fontSize = 12.sp)
                    }
                }
                Spacer(Modifier.height(6.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Button(
                        onClick = { onSendSetConfig("CALIBRATED", if (cfg.calibrated) 0 else 1) },
                        enabled = enabled,
                        colors = ButtonDefaults.buttonColors(
                            containerColor = if (cfg.calibrated) WarningAmber else SuccessGreen
                        ),
                        shape = RoundedCornerShape(10.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text(
                            if (cfg.calibrated) "取消标定标记 (CAL=0)" else "标记已完成标定 (CAL=1)",
                            fontSize = 12.5.sp,
                            fontWeight = FontWeight.Bold
                        )
                    }
                }
            }
        }

        // 3. MIFARE Classic 1K Block 4 Card Experiment
        item {
            val cb = uiState.cardBlockTest
            SectionCard(title = "RFID 卡块 4 读写实验（A6）", icon = Icons.Default.Contactless) {
                Text(
                    text = "需管理员授权。仅访问专用 MIFARE Classic 1K 测试卡块 4（默认 Key A = FFFFFFFFFFFF），与积分账本独立。",
                    fontSize = 11.5.sp,
                    color = TextSecondary
                )
                Spacer(Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedButton(
                        onClick = { onCardBlockTest(false) },
                        enabled = enabled,
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("读取块 4 (CARD_READ)", fontSize = 12.sp)
                    }
                    Button(
                        onClick = { onCardBlockTest(true) },
                        enabled = enabled,
                        colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("写入校验 (CARD_WRITE)", fontSize = 12.sp)
                    }
                }
                Spacer(Modifier.height(8.dp))
                Text(
                    text = "状态：${cb.statusMessage}",
                    fontSize = 12.5.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = when (cb.verifiedOk) {
                        true -> SuccessGreen
                        false -> DangerRed
                        null -> TextPrimary
                    }
                )
                if (cb.originalHex.isNotEmpty()) {
                    Text(
                        text = "原始数据：${cb.originalHex}",
                        fontFamily = FontFamily.Monospace,
                        fontSize = 11.5.sp,
                        color = InfoBlue
                    )
                }
                if (cb.readbackHex.isNotEmpty()) {
                    Text(
                        text = "回读数据：${cb.readbackHex}",
                        fontFamily = FontFamily.Monospace,
                        fontSize = 11.5.sp,
                        color = SuccessGreen
                    )
                }
            }
        }

        // 4. Raw Bluetooth Serial Terminal
        item {
            SectionCard(
                title = "蓝牙原始串口调试终端",
                icon = Icons.Default.Terminal,
                trailing = {
                    IconButton(onClick = onClearTerminal, modifier = Modifier.size(30.dp)) {
                        Icon(Icons.Default.DeleteSweep, contentDescription = "清空日志", tint = TextSecondary)
                    }
                }
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(
                            checked = uiState.autoPollingEnabled,
                            onCheckedChange = onSetAutoPolling
                        )
                        Text("自动轮询", fontSize = 12.sp, color = TextPrimary)
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(
                            checked = uiState.showPollInTerminal,
                            onCheckedChange = onSetShowPoll
                        )
                        Text("显示轮询帧", fontSize = 12.sp, color = TextPrimary)
                    }
                }

                // Quick commands
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    listOf("STATUS", "CFG", "RAW", "HELP").forEach { q ->
                        OutlinedButton(
                            onClick = { onSendCustomCommand(q) },
                            enabled = enabled,
                            modifier = Modifier.weight(1f),
                            contentPadding = PaddingValues(horizontal = 2.dp, vertical = 0.dp),
                            shape = RoundedCornerShape(8.dp)
                        ) {
                            Text(q, fontSize = 11.sp)
                        }
                    }
                }

                Spacer(Modifier.height(8.dp))

                // Terminal console box
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 160.dp, max = 260.dp)
                        .background(Color(0xFF0F172A), RoundedCornerShape(10.dp))
                        .padding(8.dp)
                ) {
                    if (uiState.terminalEntries.isEmpty()) {
                        Text(
                            text = "等待蓝牙收发记录...",
                            color = Color(0xFF94A3B8),
                            fontFamily = FontFamily.Monospace,
                            fontSize = 11.5.sp
                        )
                    } else {
                        LazyColumn(
                            modifier = Modifier.fillMaxWidth(),
                            reverseLayout = true
                        ) {
                            items(uiState.terminalEntries.asReversed()) { entry ->
                                val prefixColor = when (entry.direction) {
                                    TerminalDirection.TX -> Color(0xFF38BDF8)
                                    TerminalDirection.RX -> Color(0xFF4ADE80)
                                    TerminalDirection.SYS -> Color(0xFFFBBF24)
                                }
                                Text(
                                    text = "${entry.timestamp} [${entry.direction}] ${entry.text}",
                                    color = prefixColor,
                                    fontFamily = FontFamily.Monospace,
                                    fontSize = 11.sp,
                                    lineHeight = 15.sp
                                )
                            }
                        }
                    }
                }

                Spacer(Modifier.height(8.dp))

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedTextField(
                        value = customCmd,
                        onValueChange = { customCmd = it },
                        placeholder = { Text("输入大写指令，如 QUERY 1", fontSize = 12.sp) },
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                    Button(
                        onClick = {
                            if (customCmd.isNotBlank()) {
                                onSendCustomCommand(customCmd)
                                customCmd = ""
                            }
                        },
                        enabled = enabled && customCmd.isNotBlank(),
                        colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                        shape = RoundedCornerShape(10.dp)
                    ) {
                        Icon(Icons.AutoMirrored.Filled.Send, contentDescription = "发送", modifier = Modifier.size(18.dp))
                    }
                }
            }
        }
    }
}

@Composable
private fun ConfigNumberRow(
    label: String,
    value: String,
    onValueChange: (String) -> Unit,
    enabled: Boolean,
    allowNeg: Boolean = false,
    onSubmit: () -> Unit
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        OutlinedTextField(
            value = value,
            onValueChange = { raw ->
                val filtered = raw.filterIndexed { idx, c ->
                    c.isDigit() || (allowNeg && idx == 0 && c == '-')
                }.take(6)
                onValueChange(filtered)
            },
            label = { Text(label, fontSize = 11.5.sp) },
            singleLine = true,
            keyboardOptions = KeyboardOptions(
                keyboardType = if (allowNeg) KeyboardType.Number else KeyboardType.NumberPassword
            ),
            modifier = Modifier.weight(1f)
        )
        OutlinedButton(
            onClick = onSubmit,
            enabled = enabled && value.toIntOrNull() != null,
            shape = RoundedCornerShape(10.dp),
            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp)
        ) {
            Text("写入", fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold)
        }
    }
}
