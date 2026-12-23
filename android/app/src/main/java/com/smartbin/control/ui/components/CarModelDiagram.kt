package com.smartbin.control.ui.components

import androidx.compose.animation.Crossfade
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.DirectionsCar
import androidx.compose.material.icons.filled.Layers
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.LockOpen
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.smartbin.control.R
import com.smartbin.control.protocol.FullState
import com.smartbin.control.protocol.HoldReason
import com.smartbin.control.protocol.LidState
import com.smartbin.control.protocol.LightMode
import com.smartbin.control.protocol.OperatingMode
import com.smartbin.control.ui.theme.BorderSubtle
import com.smartbin.control.ui.theme.CardBg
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

enum class CarModelViewMode(val label: String) {
    FULL("整车外观"),
    CHASSIS("底盘主控")
}

enum class SmartBinModuleId(val fullTitle: String, val pinSpec: String) {
    LID_SERVO("桶盖与 SG90 舵机", "J5 · PA0/TIM2 · 5V_BUS"),
    ULTRASONIC("HC-SR04 满桶超声波", "J14 · PB15 TRIG / PB1 ECHO"),
    F3_BEAM("投递口 F3 红外对射", "J17/J18 · PA12 (通光1/遮挡0)"),
    DHT11("DHT11 温湿度传感器", "J15 · PB11 单总线"),
    LIGHT_LED("光敏与白灯照明", "J16 PB0 ADC / J20 GPA5 LED"),
    DRIVE_BATTERY("双驱车轮与 2S 电池", "J1 VBAT / J3左轮 / J4右轮"),
    NEAR_IR("顶部靠近感应红外", "J21 · MCP23017 GPB3"),
    ESTOP("急停蘑菇头开关", "J6 双路NC · 硬件断STBY + PB13"),
    OLED_PANEL("OLED 屏与面板按键", "J8 I2C OLED / J10旋钮 / J11-12键"),
    RFID_RC522("RC522 射频读卡区", "J9 · SPI1 PA4-7 + GPA4"),
    SPEAKER_AUDIO("DFPlayer 语音喇叭", "USART3 PB10 / J13 喇叭 / GPA6 BUSY"),
    BUMPER_TRACK("碰撞横杠与三路循迹", "J24 PB12 双微动 / J22 GPB0-2"),
    STM32_MPU("C1 主板 · STM32/MPU6050", "STM32F103C8T6 + I2C MPU6050"),
    HC05_BT("HC-05 经典蓝牙模块", "USART2 PA2/PA3 · 9600 bps SPP"),
    TB6612_DRV("TB6612 电机驱动板", "M04 · PA8/PA11 PWM + PB5 STBY"),
    MCP_NOR("MCP23017 与 NOR 账本", "I2C 0x20 扩展 + SPI1 BY25Q64"),
    OBSTACLE_IR("前下方避障传感器", "J23 · PB8 遇障停车"),
    BUCK_TRACKER("5V 主降压与三路循迹", "J2 5V_BUS / J22 L·C·R 探头")
}

private enum class CalloutSide { LEFT, RIGHT }

private data class ModuleCalloutSpec(
    val id: SmartBinModuleId,
    val shortTitle: String,
    val liveText: String,
    val accent: Color,
    val isAlert: Boolean,
    val anchorU: Float,
    val anchorV: Float,
    val side: CalloutSide,
    val labelYFraction: Float
)

@Composable
fun InteractiveCarModelCard(
    uiState: SmartBinUiState,
    viewMode: CarModelViewMode,
    onViewModeChange: (CarModelViewMode) -> Unit,
    selectedModule: SmartBinModuleId?,
    onSelectModule: (SmartBinModuleId) -> Unit,
    onRefresh: () -> Unit
) {
    var showAnnotations by remember { mutableStateOf(true) }
    val lidIsOpen = uiState.status.lidState != LidState.IDLE

    val callouts = remember(uiState, viewMode) {
        buildCallouts(uiState, viewMode)
    }

    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(18.dp),
        color = CardBg,
        border = BorderStroke(1.dp, BorderSubtle),
        shadowElevation = 2.dp
    ) {
        Column(modifier = Modifier.fillMaxWidth()) {
            // Compact Card Header with View Switcher & Annotation Toggle
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(start = 12.dp, end = 6.dp, top = 10.dp, bottom = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        imageVector = if (viewMode == CarModelViewMode.FULL) Icons.Default.DirectionsCar else Icons.Default.Layers,
                        contentDescription = null,
                        tint = TealPrimary,
                        modifier = Modifier.size(18.dp)
                    )
                    Spacer(Modifier.width(6.dp))
                    Column {
                        Text(
                            text = "SmartBin C1 整车模型",
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.Bold,
                            color = TextPrimary
                        )
                        Text(
                            text = "点击任意模块标注查看详情与控制",
                            fontSize = 10.5.sp,
                            color = TextSecondary
                        )
                    }
                }

                Row(verticalAlignment = Alignment.CenterVertically) {
                    // View mode segmented toggle pill
                    Surface(
                        shape = RoundedCornerShape(10.dp),
                        color = Color(0xFFF1F5F9),
                        border = BorderStroke(1.dp, BorderSubtle)
                    ) {
                        Row(modifier = Modifier.padding(2.dp)) {
                            CarModelViewMode.entries.forEach { mode ->
                                val active = viewMode == mode
                                Surface(
                                    onClick = { onViewModeChange(mode) },
                                    shape = RoundedCornerShape(8.dp),
                                    color = if (active) TealPrimary else Color.Transparent
                                ) {
                                    Text(
                                        text = mode.label,
                                        color = if (active) Color.White else TextSecondary,
                                        fontSize = 11.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                                    )
                                }
                            }
                        }
                    }

                    IconButton(
                        onClick = { showAnnotations = !showAnnotations },
                        modifier = Modifier.size(30.dp)
                    ) {
                        Icon(
                            imageVector = if (showAnnotations) Icons.Default.Visibility else Icons.Default.VisibilityOff,
                            contentDescription = "显示/隐藏模块标注",
                            tint = if (showAnnotations) TealPrimary else TextSecondary,
                            modifier = Modifier.size(17.dp)
                        )
                    }

                    IconButton(
                        onClick = onRefresh,
                        enabled = uiState.isConnected,
                        modifier = Modifier.size(30.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Default.Refresh,
                            contentDescription = "刷新状态",
                            tint = if (uiState.isConnected) TealPrimary else TextSecondary.copy(alpha = 0.4f),
                            modifier = Modifier.size(17.dp)
                        )
                    }
                }
            }

            // Interactive 3D Model Stage with Exact Projected Leader Lines & Module Callout Badges
            BoxWithConstraints(
                modifier = Modifier
                    .fillMaxWidth()
                    .aspectRatio(0.86f)
                    .background(Color(0xFFF8FAFC))
            ) {
                val density = LocalDensity.current
                val stageW = constraints.maxWidth.toFloat()
                val stageH = constraints.maxHeight.toFloat()

                // Square 1:1 3D model fits cleanly in center so left/right strips hold callout badges
                val modelSizePx = minOf(stageW, stageH)
                val imgLeftPx = (stageW - modelSizePx) / 2f
                val imgTopPx = (stageH - modelSizePx) / 2f

                val modelResId = when (viewMode) {
                    CarModelViewMode.FULL -> if (lidIsOpen) R.drawable.smartbin_c1_full_open else R.drawable.smartbin_c1_full_closed
                    CarModelViewMode.CHASSIS -> R.drawable.smartbin_c1_chassis
                }

                Crossfade(
                    targetState = modelResId,
                    label = "smartbin_3d_model_crossfade",
                    modifier = Modifier.fillMaxSize()
                ) { resId ->
                    Image(
                        painter = painterResource(id = resId),
                        contentDescription = "SmartBin C1 3D 模型图",
                        contentScale = ContentScale.Fit,
                        modifier = Modifier.fillMaxSize()
                    )
                }

                // Live Lid / View subtle status chip in top-center
                Row(
                    modifier = Modifier
                        .align(Alignment.TopCenter)
                        .padding(top = 6.dp),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    if (viewMode == CarModelViewMode.FULL) {
                        StatusPill(
                            text = "桶盖：${uiState.status.lidState.label}",
                            containerColor = if (lidIsOpen) InfoBlueContainer else SuccessGreenContainer,
                            contentColor = if (lidIsOpen) InfoBlue else SuccessGreen
                        )
                    }
                    StatusPill(
                        text = if (uiState.status.armed) "已解锁" else "安全锁定",
                        containerColor = if (uiState.status.armed) WarningAmberContainer else Color(0xFFE2E8F0),
                        contentColor = if (uiState.status.armed) WarningAmber else TextSecondary
                    )
                    if (uiState.status.vbatMv > 0) {
                        StatusPill(
                            text = "%.2fV".format(uiState.status.batteryVolts),
                            containerColor = if (uiState.status.vbatMv < 7000) DangerRedContainer else TealContainer,
                            contentColor = if (uiState.status.vbatMv < 7000) DangerRed else TealPrimary
                        )
                    }
                }

                if (showAnnotations) {
                    val chipWidthDp = 88.dp
                    val chipHeightDp = 35.dp
                    val edgeMarginDp = 4.dp
                    val chipW = with(density) { chipWidthDp.toPx() }
                    val chipH = with(density) { chipHeightDp.toPx() }
                    val edgeMargin = with(density) { edgeMarginDp.toPx() }

                    // Draw crisp white-haloed leader lines and target anchor rings over the 3D model
                    Canvas(modifier = Modifier.fillMaxSize()) {
                        val elbowPad = 10f
                        callouts.forEach { item ->
                            val isSelected = selectedModule == item.id
                            val ax = imgLeftPx + item.anchorU * modelSizePx
                            val ay = imgTopPx + item.anchorV * modelSizePx
                            val cy = (item.labelYFraction * stageH).coerceIn(chipH / 2f + 34f, stageH - chipH / 2f - 6f)

                            val edgeX = if (item.side == CalloutSide.LEFT) {
                                edgeMargin + chipW
                            } else {
                                stageW - edgeMargin - chipW
                            }
                            val elbowX = if (item.side == CalloutSide.LEFT) {
                                edgeX + elbowPad
                            } else {
                                edgeX - elbowPad
                            }

                            val path = Path().apply {
                                moveTo(edgeX, cy)
                                lineTo(elbowX, cy)
                                lineTo(ax, ay)
                            }
                            val strokeW = if (isSelected || item.isAlert) 3.4f else 2.0f
                            // White halo for clarity across dark and light 3D surfaces
                            drawPath(
                                path = path,
                                color = Color.White.copy(alpha = 0.88f),
                                style = Stroke(width = strokeW + 3.0f, cap = StrokeCap.Round, join = StrokeJoin.Round)
                            )
                            drawPath(
                                path = path,
                                color = item.accent.copy(alpha = if (isSelected || item.isAlert) 1f else 0.86f),
                                style = Stroke(width = strokeW, cap = StrokeCap.Round, join = StrokeJoin.Round)
                            )
                            // Target pin dot on exact 3D module location
                            val pinR = if (isSelected || item.isAlert) 6.5f else 5.0f
                            drawCircle(color = Color.White, radius = pinR + 2.5f, center = Offset(ax, ay))
                            drawCircle(color = item.accent, radius = pinR, center = Offset(ax, ay))
                        }
                    }

                    // Interactive Module Callout Chips
                    callouts.forEach { item ->
                        val isSelected = selectedModule == item.id
                        val cy = (item.labelYFraction * stageH).coerceIn(chipH / 2f + 34f, stageH - chipH / 2f - 6f)
                        val xPx = if (item.side == CalloutSide.LEFT) edgeMargin else (stageW - edgeMargin - chipW)
                        val yPx = cy - chipH / 2f

                        Surface(
                            shape = RoundedCornerShape(10.dp),
                            color = when {
                                item.isAlert -> DangerRedContainer.copy(alpha = 0.96f)
                                isSelected -> TealContainer.copy(alpha = 0.97f)
                                else -> Color.White.copy(alpha = 0.94f)
                            },
                            border = BorderStroke(
                                width = if (isSelected || item.isAlert) 1.6.dp else 1.dp,
                                color = if (isSelected || item.isAlert) item.accent else item.accent.copy(alpha = 0.45f)
                            ),
                            shadowElevation = if (isSelected) 4.dp else 1.5.dp,
                            modifier = Modifier
                                .offset { IntOffset(xPx.roundToInt(), yPx.roundToInt()) }
                                .size(width = chipWidthDp, height = chipHeightDp)
                                .clip(RoundedCornerShape(10.dp))
                                .clickable { onSelectModule(item.id) }
                        ) {
                            Column(
                                modifier = Modifier
                                    .fillMaxSize()
                                    .padding(horizontal = 6.dp, vertical = 3.dp),
                                verticalArrangement = Arrangement.Center
                            ) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Box(
                                        modifier = Modifier
                                            .size(6.dp)
                                            .clip(CircleShape)
                                            .background(item.accent)
                                    )
                                    Spacer(Modifier.width(4.dp))
                                    Text(
                                        text = item.shortTitle,
                                        fontSize = 10.sp,
                                        fontWeight = FontWeight.Bold,
                                        color = TextPrimary,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                }
                                Text(
                                    text = item.liveText,
                                    fontSize = 9.sp,
                                    fontWeight = if (item.isAlert) FontWeight.Bold else FontWeight.Medium,
                                    color = if (item.isAlert) DangerRed else item.accent,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.padding(start = 10.dp)
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

private fun buildCallouts(uiState: SmartBinUiState, viewMode: CarModelViewMode): List<ModuleCalloutSpec> {
    val st = uiState.status
    val cfg = uiState.config
    val raw = uiState.raw
    val connected = uiState.isConnected

    val lidAlert = st.lidState == LidState.HELD || (st.faultMask and (1L shl 4)) != 0L
    val fullAlert = st.fullState == FullState.YES
    val beamAlert = raw.beamBlocked
    val estopAlert = raw.estopActive || (st.faultMask and (1L shl 0)) != 0L
    val collAlert = raw.collisionActive || (st.faultMask and (1L shl 1)) != 0L
    val obsAlert = raw.obstacleDetected || (st.faultMask and (1L shl 7)) != 0L
    val batAlert = (st.vbatMv in 1..6999) || (st.faultMask and (1L shl 3)) != 0L
    val tiltAlert = abs(raw.rollDeg) >= 18f || abs(raw.pitchDeg) >= 18f || (st.faultMask and (1L shl 2)) != 0L
    val lightOn = cfg.lightOnNow || raw.lightOutputOn
    val linePattern = "${if (raw.lineLeft) 1 else 0}${if (raw.lineCenter) 1 else 0}${if (raw.lineRight) 1 else 0}"

    if (viewMode == CarModelViewMode.FULL) {
        return listOf(
            // LEFT COLUMN (6 modules sorted top -> bottom by anchorV)
            ModuleCalloutSpec(
                id = SmartBinModuleId.LID_SERVO,
                shortTitle = "桶盖·SG90",
                liveText = if (!connected) "待连接" else st.lidState.label,
                accent = if (lidAlert) DangerRed else Color(0xFFD97706),
                isAlert = lidAlert,
                anchorU = 0.4524f, anchorV = 0.2561f,
                side = CalloutSide.LEFT, labelYFraction = 0.145f
            ),
            ModuleCalloutSpec(
                id = SmartBinModuleId.ULTRASONIC,
                shortTitle = "满桶超声波",
                liveText = if (!connected) "HC-SR04" else if (st.rangeMm > 0) "${st.rangeMm}mm ${st.fullState.label}" else st.fullState.label,
                accent = if (fullAlert) DangerRed else InfoBlue,
                isAlert = fullAlert,
                anchorU = 0.4514f, anchorV = 0.3466f,
                side = CalloutSide.LEFT, labelYFraction = 0.29f
            ),
            ModuleCalloutSpec(
                id = SmartBinModuleId.F3_BEAM,
                shortTitle = "F3 投递对射",
                liveText = if (!connected) "红外检测" else if (beamAlert) "光束遮挡!" else "通光正常",
                accent = if (beamAlert) DangerRed else TealPrimary,
                isAlert = beamAlert,
                anchorU = 0.4290f, anchorV = 0.4343f,
                side = CalloutSide.LEFT, labelYFraction = 0.435f
            ),
            ModuleCalloutSpec(
                id = SmartBinModuleId.DHT11,
                shortTitle = "DHT11 温湿",
                liveText = if (raw.dhtValid) "%.1f°C %.0f%%".format(raw.tempC, raw.humidityPct) else "待采样",
                accent = Color(0xFF0284C7),
                isAlert = false,
                anchorU = 0.3622f, anchorV = 0.4855f,
                side = CalloutSide.LEFT, labelYFraction = 0.58f
            ),
            ModuleCalloutSpec(
                id = SmartBinModuleId.LIGHT_LED,
                shortTitle = "光敏·照明",
                liveText = if (!connected) "自动光控" else "${if (lightOn) "灯亮" else "灯灭"} · ${raw.lightRaw}",
                accent = if (lightOn) WarningAmber else Color(0xFF4F46E5),
                isAlert = false,
                anchorU = 0.4195f, anchorV = 0.5110f,
                side = CalloutSide.LEFT, labelYFraction = 0.725f
            ),
            ModuleCalloutSpec(
                id = SmartBinModuleId.DRIVE_BATTERY,
                shortTitle = "双驱·2S电池",
                liveText = if (st.vbatMv > 0) "%.2fV · %s".format(st.batteryVolts, if (st.armed) "解锁" else "锁定") else "双轮驱动",
                accent = if (batAlert) DangerRed else SuccessGreen,
                isAlert = batAlert,
                anchorU = 0.3114f, anchorV = 0.7451f,
                side = CalloutSide.LEFT, labelYFraction = 0.875f
            ),

            // RIGHT COLUMN (6 modules sorted top -> bottom by anchorV)
            ModuleCalloutSpec(
                id = SmartBinModuleId.NEAR_IR,
                shortTitle = "靠近红外",
                liveText = if (!connected) "挥手感应" else if (raw.nearDetected) "检测到手!" else "无遮挡",
                accent = if (raw.nearDetected) InfoBlue else Color(0xFFD97706),
                isAlert = false,
                anchorU = 0.6132f, anchorV = 0.4169f,
                side = CalloutSide.RIGHT, labelYFraction = 0.145f
            ),
            ModuleCalloutSpec(
                id = SmartBinModuleId.ESTOP,
                shortTitle = "急停开关",
                liveText = if (!connected) "PB13/NC" else if (estopAlert) "急停触发!" else "已释放",
                accent = if (estopAlert) DangerRed else SuccessGreen,
                isAlert = estopAlert,
                anchorU = 0.5626f, anchorV = 0.4574f,
                side = CalloutSide.RIGHT, labelYFraction = 0.29f
            ),
            ModuleCalloutSpec(
                id = SmartBinModuleId.OLED_PANEL,
                shortTitle = "OLED·面板",
                liveText = if (!connected) "6模式切换" else st.mode.label,
                accent = if (connected && !st.oledOnline) DangerRed else TealPrimary,
                isAlert = connected && !st.oledOnline,
                anchorU = 0.6789f, anchorV = 0.4971f,
                side = CalloutSide.RIGHT, labelYFraction = 0.435f
            ),
            ModuleCalloutSpec(
                id = SmartBinModuleId.RFID_RC522,
                shortTitle = "RC522 刷卡",
                liveText = when {
                    !connected -> "RFID 计分"
                    !st.rfidOnline -> "读卡离线!"
                    uiState.lastCardEvent?.userId != null -> "卡#${uiState.lastCardEvent.userId} ${uiState.lastCardEvent.points}分"
                    else -> "在线 · ${uiState.users.size}人"
                },
                accent = if (connected && !st.rfidOnline) DangerRed else Color(0xFF0F766E),
                isAlert = connected && !st.rfidOnline,
                anchorU = 0.6053f, anchorV = 0.5952f,
                side = CalloutSide.RIGHT, labelYFraction = 0.58f
            ),
            ModuleCalloutSpec(
                id = SmartBinModuleId.SPEAKER_AUDIO,
                shortTitle = "语音喇叭",
                liveText = if (!connected) "DFPlayer" else if (cfg.mute) "已静音" else "音量 ${cfg.volume}%",
                accent = if (raw.audioFailed) DangerRed else Color(0xFF7C3AED),
                isAlert = raw.audioFailed,
                anchorU = 0.6291f, anchorV = 0.6885f,
                side = CalloutSide.RIGHT, labelYFraction = 0.725f
            ),
            ModuleCalloutSpec(
                id = SmartBinModuleId.BUMPER_TRACK,
                shortTitle = "碰撞·循迹",
                liveText = when {
                    !connected -> "保护+循迹"
                    collAlert -> "碰撞触发!"
                    obsAlert -> "前方有障!"
                    else -> "循迹 $linePattern"
                },
                accent = if (collAlert || obsAlert) DangerRed else Color(0xFFDC2626),
                isAlert = collAlert || obsAlert,
                anchorU = 0.6661f, anchorV = 0.7294f,
                side = CalloutSide.RIGHT, labelYFraction = 0.875f
            )
        )
    }

    // CHASSIS CUTAWAY VIEW (10 modules: 5 Left + 5 Right, sorted top -> bottom)
    return listOf(
        // LEFT COLUMN
        ModuleCalloutSpec(
            id = SmartBinModuleId.DRIVE_BATTERY,
            shortTitle = "2S 锂电池",
            liveText = if (st.vbatMv > 0) "%.2fV (%d%%)".format(st.batteryVolts, st.batteryPercent) else "J1 供电",
            accent = if (batAlert) DangerRed else InfoBlue,
            isAlert = batAlert,
            anchorU = 0.3826f, anchorV = 0.4291f,
            side = CalloutSide.LEFT, labelYFraction = 0.16f
        ),
        ModuleCalloutSpec(
            id = SmartBinModuleId.MCP_NOR,
            shortTitle = "MCP·NOR",
            liveText = if (!connected) "扩展+存储" else "SEQ #${st.seq}",
            accent = if (connected && !st.mcpOnline) DangerRed else TealPrimary,
            isAlert = connected && !st.mcpOnline,
            anchorU = 0.5120f, anchorV = 0.4280f,
            side = CalloutSide.LEFT, labelYFraction = 0.335f
        ),
        ModuleCalloutSpec(
            id = SmartBinModuleId.SPEAKER_AUDIO,
            shortTitle = "语音喇叭",
            liveText = if (!connected) "DFPlayer" else if (cfg.mute) "已静音" else "音量 ${cfg.volume}%",
            accent = if (raw.audioFailed) DangerRed else Color(0xFF7C3AED),
            isAlert = raw.audioFailed,
            anchorU = 0.3862f, anchorV = 0.5801f,
            side = CalloutSide.LEFT, labelYFraction = 0.51f
        ),
        ModuleCalloutSpec(
            id = SmartBinModuleId.BUMPER_TRACK,
            shortTitle = "碰撞横杠",
            liveText = if (!connected) "J24 双微动" else if (collAlert) "碰撞触发!" else "正常",
            accent = if (collAlert) DangerRed else Color(0xFFDC2626),
            isAlert = collAlert,
            anchorU = 0.3214f, anchorV = 0.6251f,
            side = CalloutSide.LEFT, labelYFraction = 0.685f
        ),
        ModuleCalloutSpec(
            id = SmartBinModuleId.OBSTACLE_IR,
            shortTitle = "前方避障",
            liveText = if (!connected) "J23 PB8" else if (obsAlert) "有障碍!" else "畅通",
            accent = if (obsAlert) DangerRed else Color(0xFFBD7955),
            isAlert = obsAlert,
            anchorU = 0.4496f, anchorV = 0.6771f,
            side = CalloutSide.LEFT, labelYFraction = 0.86f
        ),

        // RIGHT COLUMN
        ModuleCalloutSpec(
            id = SmartBinModuleId.STM32_MPU,
            shortTitle = "STM32·MPU",
            liveText = if (!connected) "F103+姿态" else "%.1f°/%.1f°".format(raw.rollDeg, raw.pitchDeg),
            accent = if (tiltAlert || (connected && !st.mpuOnline)) DangerRed else Color(0xFF1E40AF),
            isAlert = tiltAlert,
            anchorU = 0.5682f, anchorV = 0.3950f,
            side = CalloutSide.RIGHT, labelYFraction = 0.16f
        ),
        ModuleCalloutSpec(
            id = SmartBinModuleId.HC05_BT,
            shortTitle = "HC-05 蓝牙",
            liveText = uiState.connectionState.label,
            accent = if (connected) SuccessGreen else TextSecondary,
            isAlert = false,
            anchorU = 0.6387f, anchorV = 0.4255f,
            side = CalloutSide.RIGHT, labelYFraction = 0.335f
        ),
        ModuleCalloutSpec(
            id = SmartBinModuleId.TB6612_DRV,
            shortTitle = "TB6612驱",
            liveText = if (!connected) "M04 桥驱" else if (st.armed) "已解锁" else "STBY锁定",
            accent = if (st.armed) WarningAmber else Color(0xFFBE123C),
            isAlert = false,
            anchorU = 0.5713f, anchorV = 0.4653f,
            side = CalloutSide.RIGHT, labelYFraction = 0.51f
        ),
        ModuleCalloutSpec(
            id = SmartBinModuleId.DRIVE_BATTERY,
            shortTitle = "左右轮电机",
            liveText = if (!connected) "J3/J4 电机" else "限速 ${cfg.pwmMax}%",
            accent = Color(0xFF4F46E5),
            isAlert = false,
            anchorU = 0.7123f, anchorV = 0.5896f,
            side = CalloutSide.RIGHT, labelYFraction = 0.685f
        ),
        ModuleCalloutSpec(
            id = SmartBinModuleId.BUCK_TRACKER,
            shortTitle = "降压·循迹",
            liveText = if (!connected) "J2 + J22" else "探头 $linePattern",
            accent = Color(0xFF059669),
            isAlert = false,
            anchorU = 0.5295f, anchorV = 0.6035f,
            side = CalloutSide.RIGHT, labelYFraction = 0.86f
        )
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ModuleQuickControlSheet(
    module: SmartBinModuleId,
    uiState: SmartBinUiState,
    onDismiss: () -> Unit,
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
    val raw = uiState.raw
    val enabled = uiState.isConnected

    var volDraft by remember { mutableFloatStateOf(cfg.volume.toFloat()) }
    LaunchedEffect(cfg.volume) { volDraft = cfg.volume.toFloat() }

    ModalBottomSheet(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp)
                .padding(bottom = 28.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = module.fullTitle,
                        style = MaterialTheme.typography.titleLarge,
                        color = TextPrimary
                    )
                    Text(
                        text = "硬件接口：${module.pinSpec}",
                        style = MaterialTheme.typography.bodySmall,
                        color = TextSecondary
                    )
                }
            }

            when (module) {
                SmartBinModuleId.LID_SERVO -> {
                    InfoLine("桶盖状态", st.lidState.label)
                    InfoLine("当前舵机脉宽", if (cfg.servoPulseUs > 0) "${cfg.servoPulseUs} µs" else "已撤脉冲 (0 µs)")
                    InfoLine("标定闭/开脉宽", "闭 ${cfg.closeUs} µs / 开 ${cfg.openUs} µs")
                    if (cfg.holdReason != HoldReason.NONE) {
                        InfoLine("暂停原因", cfg.holdReason.label, isDanger = true)
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        Button(
                            onClick = onOpenLid,
                            enabled = enabled,
                            colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                            modifier = Modifier.weight(1f)
                        ) { Text("手动开盖 OPEN") }
                        OutlinedButton(
                            onClick = onCloseLid,
                            enabled = enabled,
                            modifier = Modifier.weight(1f)
                        ) { Text("关闭桶盖 CLOSE") }
                    }
                    OutlinedButton(
                        onClick = { onDismiss(); onNavigateToTab(4) },
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Icon(Icons.Default.Build, null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("前往「工具」进行 SG90 安全步进标定")
                    }
                }

                SmartBinModuleId.ULTRASONIC -> {
                    InfoLine("当前桶内测距", if (st.rangeMm > 0) "${st.rangeMm} mm" else "--")
                    InfoLine("满桶判定状态", st.fullState.label, isDanger = st.fullState == FullState.YES)
                    InfoLine("阈值设置", "判满 ≤ ${cfg.fullMm} mm · 解除 ≥ ${cfg.clearMm} mm（维护模式解除）")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        OutlinedButton(
                            onClick = { onSwitchMode(OperatingMode.MAINTENANCE) },
                            enabled = enabled,
                            modifier = Modifier.weight(1f)
                        ) { Text("切维护清桶模式") }
                        OutlinedButton(
                            onClick = { onDismiss(); onNavigateToTab(4) },
                            modifier = Modifier.weight(1f)
                        ) { Text("修改满桶阈值") }
                    }
                }

                SmartBinModuleId.F3_BEAM -> {
                    InfoLine("投递口对射状态 (PA12)", if (raw.beamBlocked) "光束被遮挡 (0)" else "通光畅通 (1)", isDanger = raw.beamBlocked)
                    InfoLine("功能说明", "投放模式下 30~2000 ms 有效遮挡计 +1 分；关盖中遮挡触发安全暂停。")
                    if (st.lidState == LidState.HELD) {
                        Button(
                            onClick = onCloseLid,
                            enabled = enabled,
                            colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                            modifier = Modifier.fillMaxWidth()
                        ) { Text("确认畅通后关闭桶盖 CLOSE") }
                    }
                }

                SmartBinModuleId.DHT11 -> {
                    InfoLine("采样有效性", if (raw.dhtValid) "有效 (DHT=1)" else "无效/等待中 (DHT=0)")
                    InfoLine("当前温度", if (raw.dhtValid) "%.1f °C".format(raw.tempC) else "--")
                    InfoLine("当前相对湿度", if (raw.dhtValid) "%.1f %%".format(raw.humidityPct) else "--")
                    OutlinedButton(
                        onClick = { onDismiss(); onNavigateToTab(3) },
                        modifier = Modifier.fillMaxWidth()
                    ) { Text("查看完整传感器监控页") }
                }

                SmartBinModuleId.LIGHT_LED -> {
                    val on = cfg.lightOnNow || raw.lightOutputOn
                    InfoLine("白灯状态 (GPA5)", if (on) "点亮 ON" else "熄灭 OFF")
                    InfoLine("照明模式", cfg.lightMode.label)
                    InfoLine("光敏 ADC 原始值", "${raw.lightRaw}（开灯阈值 ${cfg.lightOn} / 关灯 ${cfg.lightOff}）")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        LightMode.entries.forEach { lm ->
                            val active = cfg.lightMode == lm
                            Button(
                                onClick = { onSetLightMode(lm) },
                                enabled = enabled,
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = if (active) WarningAmber else Color(0xFFE2E8F0),
                                    contentColor = if (active) Color.White else TextPrimary
                                ),
                                contentPadding = PaddingValues(horizontal = 6.dp, vertical = 8.dp),
                                modifier = Modifier.weight(1f)
                            ) { Text(lm.label, fontSize = 12.sp) }
                        }
                    }
                }

                SmartBinModuleId.NEAR_IR -> {
                    InfoLine("顶部靠近传感器 (GPB3)", if (raw.nearDetected) "检测到手部靠近" else "无遮挡")
                    InfoLine("当前模式", st.mode.label)
                    Button(
                        onClick = { onSwitchMode(OperatingMode.CONVENIENCE) },
                        enabled = enabled,
                        colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                        modifier = Modifier.fillMaxWidth()
                    ) { Text("一键切至「便捷开盖模式」（挥手直接开盖）") }
                }

                SmartBinModuleId.ESTOP -> {
                    InfoLine("急停反馈 PB13", if (raw.estopActive) "按下锁停 (高电平)" else "释放正常 (低电平)", isDanger = raw.estopActive)
                    InfoLine("执行器使能", if (st.armed) "已解锁" else "已锁定")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        Button(
                            onClick = onEmergencyStop,
                            enabled = enabled,
                            colors = ButtonDefaults.buttonColors(containerColor = DangerRed),
                            modifier = Modifier.weight(1f)
                        ) { Text("软件急停 STOP") }
                        OutlinedButton(
                            onClick = onClearFaults,
                            enabled = enabled,
                            modifier = Modifier.weight(1f)
                        ) { Text("清除故障锁 CLEAR") }
                    }
                }

                SmartBinModuleId.OLED_PANEL -> {
                    InfoLine("OLED 状态", if (st.oledOnline) "在线 (SSD1306 0x3C)" else "离线", isDanger = !st.oledOnline)
                    InfoLine("当前工作模式", st.mode.label)
                    Text("快捷切换工作模式：", fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold, color = TextPrimary)
                    OperatingMode.entries.chunked(3).forEach { row ->
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxWidth()) {
                            row.forEach { m ->
                                val active = st.mode == m
                                Button(
                                    onClick = { onSwitchMode(m) },
                                    enabled = enabled,
                                    colors = ButtonDefaults.buttonColors(
                                        containerColor = if (active) TealPrimary else Color(0xFFE2E8F0),
                                        contentColor = if (active) Color.White else TextPrimary
                                    ),
                                    contentPadding = PaddingValues(horizontal = 4.dp, vertical = 6.dp),
                                    modifier = Modifier.weight(1f)
                                ) { Text(m.label, fontSize = 11.5.sp, maxLines = 1) }
                            }
                        }
                    }
                }

                SmartBinModuleId.RFID_RC522 -> {
                    InfoLine("RC522 状态", if (st.rfidOnline) "在线 (芯片版本 0x${raw.rfidVersion})" else "离线", isDanger = !st.rfidOnline)
                    InfoLine("已同步用户数", "${uiState.users.size} / 64")
                    uiState.lastCardEvent?.let { c ->
                        InfoLine("最近刷卡 UID", c.uid)
                    }
                    Button(
                        onClick = { onDismiss(); onNavigateToTab(2) },
                        colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                        modifier = Modifier.fillMaxWidth()
                    ) { Text("进入「账户·排行榜·导出」管理页面") }
                }

                SmartBinModuleId.SPEAKER_AUDIO -> {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text("全局静音 (需管理员确认)", fontSize = 13.5.sp, color = TextPrimary)
                        Switch(checked = cfg.mute, enabled = enabled, onCheckedChange = onSetMute)
                    }
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                        Text("音量 ${volDraft.roundToInt()}%", fontWeight = FontWeight.Bold, modifier = Modifier.width(78.dp))
                        Slider(
                            value = volDraft,
                            onValueChange = { volDraft = it },
                            valueRange = 0f..100f,
                            enabled = enabled,
                            colors = SliderDefaults.colors(thumbColor = TealPrimary, activeTrackColor = TealPrimary),
                            modifier = Modifier.weight(1f)
                        )
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        Button(
                            onClick = { onSetVolume(volDraft.roundToInt()) },
                            enabled = enabled,
                            colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                            modifier = Modifier.weight(1.2f)
                        ) { Text("保存音量") }
                        OutlinedButton(onClick = { onTestBeep(1) }, enabled = enabled, modifier = Modifier.weight(1f)) {
                            Text("单声试听")
                        }
                        OutlinedButton(onClick = { onTestBeep(2) }, enabled = enabled, modifier = Modifier.weight(1f)) {
                            Text("双声试听")
                        }
                    }
                }

                SmartBinModuleId.BUMPER_TRACK, SmartBinModuleId.OBSTACLE_IR, SmartBinModuleId.BUCK_TRACKER -> {
                    InfoLine("碰撞横杠 PB12", if (raw.collisionActive) "触发碰撞!" else "未碰撞", isDanger = raw.collisionActive)
                    InfoLine("前方避障 PB8", if (raw.obstacleDetected) "检测到障碍!" else "前方畅通", isDanger = raw.obstacleDetected)
                    InfoLine(
                        "三路循迹探头",
                        "左=${if (raw.lineLeft) "黑" else "白"}  中=${if (raw.lineCenter) "黑" else "白"}  右=${if (raw.lineRight) "黑" else "白"}"
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        Button(
                            onClick = { onDismiss(); onNavigateToTab(1) },
                            colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                            modifier = Modifier.weight(1f)
                        ) { Text("前往遥控与自动循迹页") }
                        OutlinedButton(onClick = onClearFaults, enabled = enabled, modifier = Modifier.weight(0.8f)) {
                            Text("清锁 CLEAR")
                        }
                    }
                }

                SmartBinModuleId.DRIVE_BATTERY, SmartBinModuleId.TB6612_DRV -> {
                    InfoLine("2S 电池电压", if (st.vbatMv > 0) "%.3f V (约 %d%%)".format(st.batteryVolts, st.batteryPercent) else "--")
                    InfoLine("执行器状态", if (st.armed) "已解锁 (限速 ${cfg.pwmMax}%)" else "安全锁定 (STBY=0)")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        Button(
                            onClick = if (st.armed) onDisarm else onArm,
                            enabled = enabled,
                            colors = ButtonDefaults.buttonColors(containerColor = if (st.armed) Color(0xFF475569) else TealPrimary),
                            modifier = Modifier.weight(1f)
                        ) {
                            Icon(if (st.armed) Icons.Default.Lock else Icons.Default.LockOpen, null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(4.dp))
                            Text(if (st.armed) "锁定执行器" else "解锁执行器")
                        }
                        OutlinedButton(
                            onClick = { onDismiss(); onNavigateToTab(1) },
                            modifier = Modifier.weight(1f)
                        ) { Text("进入遥控驾驶") }
                    }
                }

                SmartBinModuleId.STM32_MPU, SmartBinModuleId.MCP_NOR, SmartBinModuleId.HC05_BT -> {
                    InfoLine("固件版本", cfg.firmwareVersion)
                    InfoLine("MPU6050 姿态", "Roll %.1f° / Pitch %.1f°".format(raw.rollDeg, raw.pitchDeg))
                    InfoLine("MCP23017 / NOR Flash", "${if (st.mcpOnline) "MCP在线" else "MCP离线"} · NOR ${st.norJedec} (${st.storeState.label})")
                    InfoLine("蓝牙链路", "${uiState.connectionState.label} (${uiState.connectedDeviceName ?: "未连接"})")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        Button(
                            onClick = { onDismiss(); onNavigateToTab(3) },
                            colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                            modifier = Modifier.weight(1f)
                        ) { Text("查看全硬件自检") }
                        OutlinedButton(
                            onClick = { onDismiss(); onNavigateToTab(4) },
                            modifier = Modifier.weight(1f)
                        ) { Text("参数标定与终端") }
                    }
                }
            }
        }
    }
}

@Composable
private fun InfoLine(label: String, value: String, isDanger: Boolean = false) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(label, fontSize = 13.sp, color = TextSecondary)
        Text(
            text = value,
            fontSize = 13.sp,
            fontWeight = FontWeight.SemiBold,
            color = if (isDanger) DangerRed else TextPrimary
        )
    }
}
