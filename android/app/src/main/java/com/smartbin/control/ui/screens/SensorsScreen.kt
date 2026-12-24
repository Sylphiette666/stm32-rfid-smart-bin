package com.smartbin.control.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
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
import androidx.compose.material.icons.filled.Explore
import androidx.compose.material.icons.filled.Memory
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Sensors
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.smartbin.control.protocol.SensorId
import com.smartbin.control.ui.components.SectionCard
import com.smartbin.control.ui.components.StatusPill
import com.smartbin.control.ui.theme.BorderSubtle
import com.smartbin.control.ui.theme.DangerRed
import com.smartbin.control.ui.theme.DangerRedContainer
import com.smartbin.control.ui.theme.InfoBlue
import com.smartbin.control.ui.theme.SuccessGreen
import com.smartbin.control.ui.theme.SuccessGreenContainer
import com.smartbin.control.ui.theme.TealPrimary
import com.smartbin.control.ui.theme.TextPrimary
import com.smartbin.control.ui.theme.TextSecondary
import com.smartbin.control.ui.theme.WarningAmber
import com.smartbin.control.ui.theme.WarningAmberContainer
import com.smartbin.control.viewmodel.SmartBinUiState
import kotlin.math.abs

@Composable
fun SensorsScreen(
    uiState: SmartBinUiState,
    onRefreshNow: () -> Unit
) {
    val st = uiState.status
    val raw = uiState.raw
    val cfg = uiState.config

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        // 1. 6-Module Hardware Self-Test Matrix
        item {
            SectionCard(
                title = "6 大硬件模块在线自检",
                icon = Icons.Default.Memory,
                trailing = {
                    IconButton(onClick = onRefreshNow, enabled = uiState.isConnected, modifier = Modifier.size(30.dp)) {
                        Icon(Icons.Default.Refresh, contentDescription = "刷新", tint = TealPrimary)
                    }
                }
            ) {
                val modules = listOf(
                    Triple("MCP23017 扩展", st.mcpOnline, if (st.mcpOnline) "I2C 0x20 正常" else "离线"),
                    Triple("MPU6050 姿态", st.mpuOnline, if (st.mpuOnline) "I2C 0x68 正常" else "离线"),
                    Triple("RC522 读卡器", st.rfidOnline, if (st.rfidOnline) "VER 0x${raw.rfidVersion}" else "离线"),
                    Triple("NOR Flash", st.norJedec != "000000", "JEDEC ${st.norJedec} · ${st.storeState.label}"),
                    Triple("OLED 显示屏", st.oledOnline, if (st.oledOnline) "SSD1306 在线" else "离线"),
                    Triple("DFPlayer 语音", !raw.audioFailed, if (raw.audioFailed) "超时/异常" else if (raw.audioBusy) "播放中" else "待机正常")
                )
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    modules.chunked(2).forEach { pair ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            pair.forEach { (name, ok, detail) ->
                                Surface(
                                    modifier = Modifier.weight(1f),
                                    shape = RoundedCornerShape(12.dp),
                                    color = if (ok) SuccessGreenContainer.copy(alpha = 0.5f) else DangerRedContainer.copy(alpha = 0.7f),
                                    border = BorderStroke(1.dp, if (ok) SuccessGreen.copy(alpha = 0.35f) else DangerRed.copy(alpha = 0.5f))
                                ) {
                                    Column(modifier = Modifier.padding(10.dp)) {
                                        Text(
                                            text = name,
                                            fontWeight = FontWeight.Bold,
                                            fontSize = 13.sp,
                                            color = TextPrimary
                                        )
                                        Text(
                                            text = detail,
                                            fontSize = 11.5.sp,
                                            color = if (ok) SuccessGreen else DangerRed
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // 2. Live Attitude Horizon Gauge (MPU6050 Roll / Pitch)
        item {
            val tiltAlert = abs(raw.rollDeg) >= 18f || abs(raw.pitchDeg) >= 18f
            SectionCard(
                title = "机身姿态倾角监测（MPU6050）",
                icon = Icons.Default.Explore,
                trailing = {
                    StatusPill(
                        text = if (tiltAlert) "倾倒告警 ≥18°" else "姿态平稳",
                        containerColor = if (tiltAlert) DangerRedContainer else SuccessGreenContainer,
                        contentColor = if (tiltAlert) DangerRed else SuccessGreen
                    )
                }
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(16.dp)
                ) {
                    AttitudeRadarGauge(
                        rollDeg = raw.rollDeg,
                        pitchDeg = raw.pitchDeg,
                        modifier = Modifier.size(128.dp)
                    )
                    Column(
                        modifier = Modifier.weight(1f),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Text(
                            text = "横滚角 Roll：%.1f°".format(raw.rollDeg),
                            fontWeight = FontWeight.Bold,
                            fontSize = 15.sp,
                            color = if (abs(raw.rollDeg) >= 18f) DangerRed else TextPrimary
                        )
                        Text(
                            text = "俯仰角 Pitch：%.1f°".format(raw.pitchDeg),
                            fontWeight = FontWeight.Bold,
                            fontSize = 15.sp,
                            color = if (abs(raw.pitchDeg) >= 18f) DangerRed else TextPrimary
                        )
                        Text(
                            text = "零点偏置：Roll ${cfg.rollZero / 10f}° / Pitch ${cfg.pitchZero / 10f}°",
                            fontSize = 11.5.sp,
                            color = TextSecondary
                        )
                        Text(
                            text = "绿圈 = 10° 恢复区 · 红圈 = 18° 保护锁停阈值",
                            fontSize = 11.sp,
                            color = TextSecondary
                        )
                    }
                }
            }
        }

        // 3. All Digital Inputs / Outputs Decoded from PA, PB, MCP_A, MCP_B
        item {
            SectionCard(title = "全路数字传感器与接口实时电平", icon = Icons.Default.Sensors) {
                val collOn = cfg.isSensorEnabled(SensorId.COLL)
                val obsOn = cfg.isSensorEnabled(SensorId.OBS)
                val beamOn = cfg.isSensorEnabled(SensorId.BEAM)
                val nearOn = cfg.isSensorEnabled(SensorId.NEAR)
                val lineOn = cfg.isSensorEnabled(SensorId.LINE)
                val items = listOf(
                    Triple("急停开关 PB13", raw.estopActive, if (raw.estopActive) "按下锁停" else "释放正常"),
                    Triple("碰撞横杠 PB12", collOn && raw.collisionActive, if (!collOn) "已关闭" else if (raw.collisionActive) "触发碰撞" else "未碰撞"),
                    Triple("前方避障 PB8", obsOn && raw.obstacleDetected, if (!obsOn) "已关闭" else if (raw.obstacleDetected) "前方有障" else "前方畅通"),
                    Triple("投递口 F3 PA12", beamOn && raw.beamBlocked, if (!beamOn) "已关闭" else if (raw.beamBlocked) "光束遮挡" else "通光正常"),
                    Triple("闭盖微动 PB14", raw.lidSwitchClosed, if (raw.lidSwitchClosed) "闭合触发" else "未触发"),
                    Triple("顶部靠近 GPB3", nearOn && raw.nearDetected, if (!nearOn) "已关闭" else if (raw.nearDetected) "检测到手" else "无遮挡"),
                    Triple("循迹左探头 GPB0", lineOn && raw.lineLeft, if (!lineOn) "已关闭" else if (raw.lineLeft) "黑胶带(灭)" else "白底(亮)"),
                    Triple("循迹中探头 GPB1", lineOn && raw.lineCenter, if (!lineOn) "已关闭" else if (raw.lineCenter) "黑胶带(灭)" else "白底(亮)"),
                    Triple("循迹右探头 GPB2", lineOn && raw.lineRight, if (!lineOn) "已关闭" else if (raw.lineRight) "黑胶带(灭)" else "白底(亮)"),
                    Triple("白灯输出 GPA5", raw.lightOutputOn, if (raw.lightOutputOn) "点亮 ON" else "熄灭 OFF"),
                    Triple("语音 BUSY GPA6", raw.audioBusy, if (raw.audioBusy) "播报中" else "空闲"),
                    Triple("面板按键状态", raw.modeKeyPressed || raw.backKeyPressed || raw.encoderSwPressed,
                        buildString {
                            if (raw.modeKeyPressed) append("蓝键 ")
                            if (raw.backKeyPressed) append("红键 ")
                            if (raw.encoderSwPressed) append("旋钮 ")
                            if (isEmpty()) append("全部松开")
                        }.trim()
                    )
                )
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    items.chunked(2).forEach { pair ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            pair.forEach { (name, active, stateText) ->
                                Surface(
                                    modifier = Modifier.weight(1f),
                                    shape = RoundedCornerShape(10.dp),
                                    color = if (active) WarningAmberContainer.copy(alpha = 0.65f) else Color(0xFFF8FAFC),
                                    border = BorderStroke(1.dp, if (active) WarningAmber else BorderSubtle)
                                ) {
                                    Column(modifier = Modifier.padding(horizontal = 9.dp, vertical = 7.dp)) {
                                        Text(name, fontSize = 11.sp, color = TextSecondary)
                                        Text(
                                            text = stateText,
                                            fontSize = 12.5.sp,
                                            fontWeight = FontWeight.Bold,
                                            color = if (active) Color(0xFF92400E) else TextPrimary
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // 4. Raw Hex Registers & Analog Diagnostics
        item {
            SectionCard(title = "底层寄存器与模拟量原始值", icon = Icons.Default.Memory) {
                val rows = listOf(
                    "GPIOA / GPIOB" to "PA=0x%04X   PB=0x%04X".format(raw.pa, raw.pb),
                    "MCP23017 A / B" to "MCP_A=0x%02X   MCP_B=0x%02X   DIR=0x%X".format(raw.mcpA, raw.mcpB, raw.motorDirBits),
                    "电池电压 VBAT" to "${st.vbatMv} mV (%.3f V)".format(st.batteryVolts),
                    "超声波距离" to "${st.rangeMm} mm (${st.fullState.label})",
                    "光敏 ADC / DHT11" to "ADC=${raw.lightRaw}  |  ${if (raw.dhtValid) "%.1f°C / %.1f%%".format(raw.tempC, raw.humidityPct) else "DHT 无效"}",
                    "主循环最大周期" to "${st.loopMaxMs} ms"
                )
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    rows.forEach { (k, v) ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Text(k, fontSize = 12.5.sp, color = TextSecondary)
                            Text(
                                text = v,
                                fontFamily = FontFamily.Monospace,
                                fontWeight = FontWeight.SemiBold,
                                fontSize = 12.sp,
                                color = InfoBlue
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun AttitudeRadarGauge(
    rollDeg: Float,
    pitchDeg: Float,
    modifier: Modifier = Modifier
) {
    Canvas(modifier = modifier) {
        val center = Offset(size.width / 2f, size.height / 2f)
        val maxRadius = size.minDimension / 2f - 4f
        val r18 = maxRadius * 0.85f
        val r10 = maxRadius * (10f / 18f) * 0.85f

        drawCircle(color = Color(0xFFF8FAFC), radius = maxRadius, center = center)
        drawCircle(color = DangerRed.copy(alpha = 0.55f), radius = r18, center = center, style = Stroke(width = 2.5f))
        drawCircle(color = SuccessGreen.copy(alpha = 0.55f), radius = r10, center = center, style = Stroke(width = 2f))

        // Crosshairs
        drawLine(Color(0xFFCBD5E1), Offset(center.x - maxRadius, center.y), Offset(center.x + maxRadius, center.y), 1.5f)
        drawLine(Color(0xFFCBD5E1), Offset(center.x, center.y - maxRadius), Offset(center.x, center.y + maxRadius), 1.5f)

        // Attitude dot clamped to gauge circle (21 deg full scale)
        val scale = r18 / 18f
        val dx = (rollDeg * scale).coerceIn(-maxRadius + 8f, maxRadius - 8f)
        val dy = (-pitchDeg * scale).coerceIn(-maxRadius + 8f, maxRadius - 8f)
        val dotPos = Offset(center.x + dx, center.y + dy)
        val danger = abs(rollDeg) >= 18f || abs(pitchDeg) >= 18f
        drawCircle(color = if (danger) DangerRed else TealPrimary, radius = 9f, center = dotPos)
        drawCircle(color = Color.White, radius = 3.5f, center = dotPos)
    }
}
