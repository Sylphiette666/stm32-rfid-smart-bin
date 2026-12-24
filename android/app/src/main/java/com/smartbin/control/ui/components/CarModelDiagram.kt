package com.smartbin.control.ui.components

import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.Layers
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.LockOpen
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.ViewInAr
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
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Fill
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.smartbin.control.protocol.FullState
import com.smartbin.control.protocol.HoldReason
import com.smartbin.control.protocol.LidState
import com.smartbin.control.protocol.LightMode
import com.smartbin.control.protocol.OperatingMode
import com.smartbin.control.protocol.SensorId
import com.smartbin.control.ui.model3d.CalloutLayoutInput
import com.smartbin.control.ui.model3d.Camera3D
import com.smartbin.control.ui.model3d.GutterSide
import com.smartbin.control.ui.model3d.SmartBin3DEngine
import com.smartbin.control.ui.model3d.Vec3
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

enum class CameraPreset(
    val label: String,
    val yawDeg: Float,
    val pitchDeg: Float,
    val zoom: Float,
    val hideUpperShell: Boolean,
    val xrayShell: Boolean,
    val centerZ: Float
) {
    OVERVIEW("整车3D", -42f, 24f, 0.90f, false, false, 120f),
    CONSOLE("操作台", -12f, 16f, 1.00f, false, false, 136f),
    SERVO_REAR("后部舵机", 132f, 26f, 0.96f, false, false, 152f),
    CHASSIS("底盘主控", 44f, 48f, 0.88f, true, false, 16f),
    UNDERSIDE("底面循迹", -32f, -20f, 0.94f, false, false, 60f)
}

enum class SmartBinModuleId(
    val fullTitle: String,
    val pinSpec: String,
    val worldPos: Vec3,
    val focusYawDeg: Float,
    val focusPitchDeg: Float,
    val prefersChassisView: Boolean = false
) {
    LID_SERVO("桶盖与 SG90 舵机", "J5 · PA0/TIM2 · 5V_BUS", Vec3(40f, 192f, 254f), 128f, 26f),
    ULTRASONIC("HC-SR04 满桶超声波", "J14 · PB15 TRIG / PB1 ECHO", Vec3(105f, 110f, 232f), -48f, 44f),
    F3_BEAM("投递口 F3 红外对射", "J17/J18 · PA12 (通光1/遮挡0)", Vec3(170f, 24f, 213f), -68f, 20f),
    DHT11("DHT11 温湿度传感器", "J15 · PB11 单总线", Vec3(110f, 22f, 160f), -82f, 18f),
    LIGHT_LED("光敏与白灯照明", "J16 PB0 ADC / J20 GPA5 LED", Vec3(167f, 20f, 159f), -65f, 20f),
    DRIVE_BATTERY("双驱车轮与 2S 电池", "J1 VBAT / J3左轮 / J4右轮", Vec3(172f, 32f, 26f), -52f, 22f),
    NEAR_IR("顶部靠近感应红外", "J21 · MCP23017 GPB3", Vec3(255f, 110f, 224f), -16f, 26f),
    ESTOP("急停蘑菇头开关", "J6 双路NC · 硬件断STBY + PB13", Vec3(250f, 67f, 205f), -26f, 26f),
    OLED_PANEL("OLED 屏与面板按键", "J8 I2C OLED / J10旋钮 / J11-12键", Vec3(275f, 150f, 158f), 14f, 16f),
    RFID_RC522("RC522 射频读卡区", "J9 · SPI1 PA4-7 + GPA4", Vec3(275f, 82f, 110f), -18f, 14f),
    SPEAKER_AUDIO("DFPlayer 语音喇叭", "USART3 PB10 / J13 喇叭 / GPA6 BUSY", Vec3(259f, 120f, 28f), -10f, 22f),
    BUMPER_TRACK("碰撞横杠与三路循迹", "J24 PB12 双微动 / J22 GPB0-2", Vec3(301f, 110f, 14f), -24f, 14f),
    STM32_MPU("C1 主板 · STM32/MPU6050", "STM32F103C8T6 + I2C MPU6050", Vec3(88f, 102f, 38f), 42f, 50f, true),
    HC05_BT("HC-05 经典蓝牙模块", "USART2 PA2/PA3 · 9600 bps SPP", Vec3(72f, 144f, 40f), 58f, 46f, true),
    TB6612_DRV("TB6612 电机驱动板", "M04 · PA8/PA11 PWM + PB5 STBY", Vec3(122f, 138f, 38f), 46f, 48f, true),
    MCP_NOR("MCP23017 与 NOR 账本", "I2C 0x20 扩展 + SPI1 BY25Q64", Vec3(124f, 96f, 37f), 32f, 52f, true),
    OBSTACLE_IR("前下方避障传感器", "J23 · PB8 遇障停车", Vec3(278f, 193f, 15f), 35f, 32f, true),
    BUCK_TRACKER("5V 主降压与三路循迹", "J2 5V_BUS / J22 L·C·R 探头", Vec3(198f, 160f, -6f), 40f, 42f, true)
}

private data class ModuleLiveBadge(
    val id: SmartBinModuleId,
    val shortTitle: String,
    val liveText: String,
    val accent: Color,
    val isAlert: Boolean,
    val preferredSide: GutterSide
)

@Composable
fun InteractiveCarModelCard(
    uiState: SmartBinUiState,
    selectedModule: SmartBinModuleId?,
    onSelectModule: (SmartBinModuleId) -> Unit,
    onRefresh: () -> Unit
) {
    // Camera interactive state (manual touch updates target directly; preset/focus animates smoothly)
    var activePreset by remember { mutableStateOf<CameraPreset?>(CameraPreset.OVERVIEW) }
    var targetYaw by remember { mutableFloatStateOf(CameraPreset.OVERVIEW.yawDeg) }
    var targetPitch by remember { mutableFloatStateOf(CameraPreset.OVERVIEW.pitchDeg) }
    var targetZoom by remember { mutableFloatStateOf(CameraPreset.OVERVIEW.zoom) }
    var targetCenterZ by remember { mutableFloatStateOf(CameraPreset.OVERVIEW.centerZ) }
    var hideUpperShell by remember { mutableStateOf(false) }
    var xrayShell by remember { mutableStateOf(false) }
    var showAnnotations by remember { mutableStateOf(true) }
    var isDragging by remember { mutableStateOf(false) }

    val animYaw by animateFloatAsState(
        targetValue = targetYaw,
        animationSpec = if (isDragging) tween(0) else spring(stiffness = Spring.StiffnessMediumLow),
        label = "yaw"
    )
    val animPitch by animateFloatAsState(
        targetValue = targetPitch,
        animationSpec = if (isDragging) tween(0) else spring(stiffness = Spring.StiffnessMediumLow),
        label = "pitch"
    )
    val animZoom by animateFloatAsState(
        targetValue = targetZoom,
        animationSpec = if (isDragging) tween(0) else spring(stiffness = Spring.StiffnessMediumLow),
        label = "zoom"
    )
    val animCenterZ by animateFloatAsState(
        targetValue = targetCenterZ,
        animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
        label = "centerZ"
    )

    // Smooth real-time 3D animated lid!
    val lidIsOpen = uiState.status.lidState != LidState.IDLE
    val lidAngleDeg by animateFloatAsState(
        targetValue = if (lidIsOpen) 56f else 0f,
        animationSpec = tween(durationMillis = 550),
        label = "lidOpenDeg"
    )
    val shellAlpha by animateFloatAsState(
        targetValue = if (xrayShell) 0.26f else 1.0f,
        animationSpec = tween(durationMillis = 280),
        label = "shellAlpha"
    )

    val lightLit = uiState.config.lightOnNow || uiState.raw.lightOutputOn
    val sceneFaces = remember(lidAngleDeg.roundToInt(), lightLit, hideUpperShell) {
        SmartBin3DEngine.buildSceneFaces(lidAngleDeg, lightLit, hideUpperShell)
    }

    val badges = remember(uiState, hideUpperShell) {
        buildLiveBadges(uiState, chassisOnly = hideUpperShell)
    }

    fun nearestTargetAngle(current: Float, desired: Float): Float {
        var diff = (desired - current) % 360f
        if (diff > 180f) diff -= 360f
        if (diff < -180f) diff += 360f
        return current + diff
    }

    fun applyPreset(preset: CameraPreset) {
        isDragging = false
        activePreset = preset
        targetYaw = nearestTargetAngle(targetYaw, preset.yawDeg)
        targetPitch = preset.pitchDeg
        targetZoom = preset.zoom
        targetCenterZ = preset.centerZ
        hideUpperShell = preset.hideUpperShell
        xrayShell = preset.xrayShell
    }

    fun focusOnModule(mod: SmartBinModuleId) {
        isDragging = false
        activePreset = null
        targetYaw = nearestTargetAngle(targetYaw, mod.focusYawDeg)
        targetPitch = mod.focusPitchDeg
        targetZoom = 0.98f
        if (mod.prefersChassisView) {
            hideUpperShell = true
            xrayShell = false
            targetCenterZ = 22f
        } else if (mod == SmartBinModuleId.ULTRASONIC) {
            hideUpperShell = false
            xrayShell = true
            targetCenterZ = 148f
        } else {
            hideUpperShell = false
            targetCenterZ = 120f
        }
        onSelectModule(mod)
    }

    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(18.dp),
        color = CardBg,
        border = BorderStroke(1.dp, BorderSubtle),
        shadowElevation = 2.dp
    ) {
        Column(modifier = Modifier.fillMaxWidth()) {
            // Card Header
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(start = 12.dp, end = 6.dp, top = 10.dp, bottom = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                    Icon(
                        imageVector = Icons.Default.ViewInAr,
                        contentDescription = null,
                        tint = TealPrimary,
                        modifier = Modifier.size(19.dp)
                    )
                    Spacer(Modifier.width(6.dp))
                    Column {
                        Text(
                            text = "SmartBin C1 3D 交互模型",
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.Bold,
                            color = TextPrimary
                        )
                        Text(
                            text = "单指 360° 旋转 · 双指缩放 · 点模块直控",
                            fontSize = 10.5.sp,
                            color = TextSecondary
                        )
                    }
                }

                Row(verticalAlignment = Alignment.CenterVertically) {
                    // X-Ray Shell toggle pill
                    Surface(
                        onClick = {
                            if (hideUpperShell) {
                                hideUpperShell = false
                                xrayShell = true
                                targetCenterZ = 115f
                            } else {
                                xrayShell = !xrayShell
                            }
                        },
                        shape = RoundedCornerShape(9.dp),
                        color = if (xrayShell && !hideUpperShell) InfoBlueContainer else Color(0xFFF1F5F9),
                        border = BorderStroke(1.dp, if (xrayShell && !hideUpperShell) InfoBlue else BorderSubtle)
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 7.dp, vertical = 4.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Icon(
                                Icons.Default.Layers,
                                contentDescription = "透视外壳",
                                tint = if (xrayShell && !hideUpperShell) InfoBlue else TextSecondary,
                                modifier = Modifier.size(13.dp)
                            )
                            Spacer(Modifier.width(3.dp))
                            Text(
                                text = "透视",
                                fontSize = 11.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = if (xrayShell && !hideUpperShell) InfoBlue else TextSecondary
                            )
                        }
                    }

                    IconButton(
                        onClick = { showAnnotations = !showAnnotations },
                        modifier = Modifier.size(30.dp)
                    ) {
                        Icon(
                            imageVector = if (showAnnotations) Icons.Default.Visibility else Icons.Default.VisibilityOff,
                            contentDescription = "显示/隐藏标注",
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
                            contentDescription = "刷新",
                            tint = if (uiState.isConnected) TealPrimary else TextSecondary.copy(alpha = 0.4f),
                            modifier = Modifier.size(17.dp)
                        )
                    }
                }
            }

            // Camera Preset Chips Row
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 10.dp, vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                CameraPreset.entries.forEach { preset ->
                    val selected = activePreset == preset
                    Surface(
                        onClick = { applyPreset(preset) },
                        shape = RoundedCornerShape(999.dp),
                        color = if (selected) TealPrimary else Color(0xFFF1F5F9),
                        border = BorderStroke(1.dp, if (selected) TealPrimary else BorderSubtle)
                    ) {
                        Text(
                            text = preset.label,
                            fontSize = 11.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = if (selected) Color.White else TextSecondary,
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                        )
                    }
                }
            }

            // 60 FPS Interactive Rotatable 3D Viewport + Anti-Overlap Dynamic Module Callouts
            BoxWithConstraints(
                modifier = Modifier
                    .fillMaxWidth()
                    .aspectRatio(0.84f)
                    .background(
                        Brush.verticalGradient(
                            colors = listOf(Color(0xFFF8FAFC), Color(0xFFEFF6FA))
                        )
                    )
                    .pointerInput(Unit) {
                        detectTransformGestures { _, pan, zoomChange, _ ->
                            isDragging = true
                            activePreset = null
                            targetYaw = (targetYaw - pan.x * 0.42f)
                            targetPitch = (targetPitch + pan.y * 0.34f).coerceIn(-30f, 82f)
                            if (abs(zoomChange - 1f) > 0.002f) {
                                targetZoom = (targetZoom * zoomChange).coerceIn(0.70f, 1.50f)
                            }
                        }
                    }
            ) {
                val density = LocalDensity.current
                val stageW = constraints.maxWidth.toFloat()
                val stageH = constraints.maxHeight.toFloat()

                val cam = Camera3D(
                    yawDeg = animYaw,
                    pitchDeg = animPitch,
                    zoom = animZoom,
                    center = Vec3(154f, 110f, animCenterZ)
                )

                val chipWidthDp = 86.dp
                val chipHeightDp = 34.dp
                val edgeMarginDp = 4.dp
                val chipW = with(density) { chipWidthDp.toPx() }
                val chipH = with(density) { chipHeightDp.toPx() }
                val edgeMargin = with(density) { edgeMarginDp.toPx() }

                val baseSpan = if (hideUpperShell) 555f else 600f
                val projectedFaces = remember(sceneFaces, cam, stageW, stageH, shellAlpha, baseSpan) {
                    SmartBin3DEngine.renderProjectedFaces(
                        faces = sceneFaces,
                        cam = cam,
                        viewportW = stageW,
                        viewportH = stageH,
                        upperShellAlpha = shellAlpha,
                        baseSpanMm = baseSpan
                    )
                }

                val topSafePx = with(density) { 36.dp.toPx() }
                val botSafePx = stageH - with(density) { 28.dp.toPx() }

                val layoutSlots = remember(badges, cam, stageW, stageH, hideUpperShell) {
                    val inputs = badges.map { b ->
                        val p = SmartBin3DEngine.projectPoint(b.id.worldPos, cam, stageW, stageH, baseSpan)
                        CalloutLayoutInput(
                            key = b.id.name,
                            anchorX = p.sx,
                            anchorY = p.sy,
                            depth = p.depth,
                            preferredSide = b.preferredSide
                        )
                    }
                    SmartBin3DEngine.layoutCallouts(
                        inputs = inputs,
                        centerX = stageW * 0.5f,
                        topBound = topSafePx + chipH * 0.5f,
                        bottomBound = botSafePx - chipH * 0.5f,
                        minSpacing = chipH + with(density) { 5.dp.toPx() }
                    )
                }

                val badgeByKey = remember(badges) { badges.associateBy { it.id.name } }
                val dashEffect = remember { PathEffect.dashPathEffect(floatArrayOf(8f, 6f), 0f) }

                // 1. Real-Time 3D Mesh + Dynamic Leader Lines Canvas
                Canvas(modifier = Modifier.fillMaxSize()) {
                    // Soft subtle contact floor shadow below the 3D cart
                    val shadowPt = SmartBin3DEngine.projectPoint(Vec3(154f, 110f, -52f), cam, size.width, size.height, baseSpan)
                    val shadowRx = size.width * 0.25f * animZoom
                    val shadowRy = shadowRx * 0.36f
                    drawOval(
                        brush = Brush.radialGradient(
                            colors = listOf(Color(0x220F172A), Color.Transparent),
                            center = Offset(shadowPt.sx, shadowPt.sy),
                            radius = shadowRx.coerceAtLeast(10f)
                        ),
                        topLeft = Offset(shadowPt.sx - shadowRx, shadowPt.sy - shadowRy),
                        size = androidx.compose.ui.geometry.Size(shadowRx * 2f, shadowRy * 2f)
                    )

                    // Draw painter-sorted shaded 3D faces with exterior-only crisp thin CAD edge strokes
                    val polyPath = Path()
                    val edgeStroke = Stroke(width = 1.05f, join = StrokeJoin.Round)
                    for (i in projectedFaces.indices) {
                        val pf = projectedFaces[i]
                        polyPath.reset()
                        polyPath.moveTo(pf.x0, pf.y0)
                        polyPath.lineTo(pf.x1, pf.y1)
                        polyPath.lineTo(pf.x2, pf.y2)
                        if (pf.isQuad) polyPath.lineTo(pf.x3, pf.y3)
                        polyPath.close()
                        drawPath(path = polyPath, color = Color(pf.shadedArgb), style = Fill)
                        val ec = Color(pf.edgeArgb)
                        if (!pf.isQuad || pf.edgeMask == 0x0F) {
                            drawPath(path = polyPath, color = ec, style = edgeStroke)
                        } else if (pf.edgeMask != 0) {
                            if ((pf.edgeMask and 1) != 0) drawLine(ec, Offset(pf.x0, pf.y0), Offset(pf.x1, pf.y1), strokeWidth = 1.05f)
                            if ((pf.edgeMask and 2) != 0) drawLine(ec, Offset(pf.x1, pf.y1), Offset(pf.x2, pf.y2), strokeWidth = 1.05f)
                            if ((pf.edgeMask and 4) != 0) drawLine(ec, Offset(pf.x2, pf.y2), Offset(pf.x3, pf.y3), strokeWidth = 1.05f)
                            if ((pf.edgeMask and 8) != 0) drawLine(ec, Offset(pf.x3, pf.y3), Offset(pf.x0, pf.y0), strokeWidth = 1.05f)
                        }
                    }

                    // Draw non-crossing dynamic elbow leader lines + 3D target pins
                    if (showAnnotations) {
                        val elbowPad = 10f
                        for (slot in layoutSlots) {
                            val badge = badgeByKey[slot.key] ?: continue
                            val isSelected = selectedModule == badge.id
                            val edgeX = if (slot.side == GutterSide.LEFT) {
                                edgeMargin + chipW
                            } else {
                                size.width - edgeMargin - chipW
                            }
                            val elbowX = if (slot.side == GutterSide.LEFT) {
                                edgeX + elbowPad
                            } else {
                                edgeX - elbowPad
                            }

                            val linePath = Path().apply {
                                moveTo(edgeX, slot.centerY)
                                lineTo(elbowX, slot.centerY)
                                lineTo(slot.anchorX, slot.anchorY)
                            }
                            val strokeW = if (isSelected || badge.isAlert) 3.0f else 1.8f
                            val lineAlpha = when {
                                isSelected || badge.isAlert -> 1.0f
                                slot.isFrontFacing -> 0.88f
                                else -> 0.42f
                            }
                            val effect = if (slot.isFrontFacing || isSelected || badge.isAlert) null else dashEffect

                            // White halo keeps leader lines crisp over dark wheels & blue console
                            if (slot.isFrontFacing || isSelected || badge.isAlert) {
                                drawPath(
                                    path = linePath,
                                    color = Color.White.copy(alpha = 0.85f),
                                    style = Stroke(width = strokeW + 2.6f, cap = StrokeCap.Round, join = StrokeJoin.Round)
                                )
                            }
                            drawPath(
                                path = linePath,
                                color = badge.accent.copy(alpha = lineAlpha),
                                style = Stroke(
                                    width = strokeW,
                                    cap = StrokeCap.Round,
                                    join = StrokeJoin.Round,
                                    pathEffect = effect
                                )
                            )

                            val pinR = if (isSelected || badge.isAlert) 6.0f else if (slot.isFrontFacing) 4.6f else 3.6f
                            if (slot.isFrontFacing || isSelected || badge.isAlert) {
                                drawCircle(color = Color.White, radius = pinR + 2.2f, center = Offset(slot.anchorX, slot.anchorY))
                                drawCircle(color = badge.accent, radius = pinR, center = Offset(slot.anchorX, slot.anchorY))
                            } else {
                                drawCircle(
                                    color = badge.accent.copy(alpha = 0.6f),
                                    radius = pinR,
                                    center = Offset(slot.anchorX, slot.anchorY),
                                    style = Stroke(width = 2.0f)
                                )
                            }
                        }
                    }
                }

                // 2. Top-Center Live Status Pills
                Row(
                    modifier = Modifier
                        .align(Alignment.TopCenter)
                        .padding(top = 6.dp),
                    horizontalArrangement = Arrangement.spacedBy(5.dp)
                ) {
                    StatusPill(
                        text = "桶盖：${uiState.status.lidState.label}",
                        containerColor = if (lidIsOpen) InfoBlueContainer else SuccessGreenContainer,
                        contentColor = if (lidIsOpen) InfoBlue else SuccessGreen
                    )
                    StatusPill(
                        text = if (uiState.status.armed) "已解锁" else "锁定",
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

                // 3. Dynamic Non-Overlapping Interactive Module Callout Chips (Fixed Gutters, Sorted by Projected Y)
                if (showAnnotations) {
                    layoutSlots.forEach { slot ->
                        val badge = badgeByKey[slot.key] ?: return@forEach
                        val isSelected = selectedModule == badge.id
                        val xPx = if (slot.side == GutterSide.LEFT) edgeMargin else (stageW - edgeMargin - chipW)
                        val yPx = slot.centerY - chipH * 0.5f

                        Surface(
                            shape = RoundedCornerShape(9.dp),
                            color = when {
                                badge.isAlert -> DangerRedContainer.copy(alpha = 0.96f)
                                isSelected -> TealContainer.copy(alpha = 0.98f)
                                slot.isFrontFacing -> Color.White.copy(alpha = 0.94f)
                                else -> Color.White.copy(alpha = 0.80f)
                            },
                            border = BorderStroke(
                                width = if (isSelected || badge.isAlert) 1.6.dp else 1.dp,
                                color = when {
                                    isSelected || badge.isAlert -> badge.accent
                                    slot.isFrontFacing -> badge.accent.copy(alpha = 0.52f)
                                    else -> BorderSubtle
                                }
                            ),
                            shadowElevation = if (isSelected) 4.dp else if (slot.isFrontFacing) 1.5.dp else 0.dp,
                            modifier = Modifier
                                .offset { IntOffset(xPx.roundToInt(), yPx.roundToInt()) }
                                .size(width = chipWidthDp, height = chipHeightDp)
                                .clip(RoundedCornerShape(9.dp))
                                .clickable { focusOnModule(badge.id) }
                        ) {
                            Column(
                                modifier = Modifier
                                    .fillMaxSize()
                                    .padding(horizontal = 5.dp, vertical = 2.dp),
                                verticalArrangement = Arrangement.Center
                            ) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Box(
                                        modifier = Modifier
                                            .size(5.5.dp)
                                            .clip(CircleShape)
                                            .background(
                                                if (slot.isFrontFacing || isSelected || badge.isAlert) badge.accent
                                                else badge.accent.copy(alpha = 0.45f)
                                            )
                                    )
                                    Spacer(Modifier.width(3.5.dp))
                                    Text(
                                        text = badge.shortTitle,
                                        fontSize = 9.5.sp,
                                        fontWeight = FontWeight.Bold,
                                        color = if (slot.isFrontFacing || isSelected || badge.isAlert) TextPrimary else TextSecondary,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                }
                                Text(
                                    text = badge.liveText,
                                    fontSize = 8.8.sp,
                                    fontWeight = if (badge.isAlert) FontWeight.Bold else FontWeight.Medium,
                                    color = if (badge.isAlert) DangerRed else badge.accent,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.padding(start = 9.dp)
                                )
                            }
                        }
                    }
                }

                // 4. Bottom-Center Live 3D Angle Compass Badge
                val normYaw = (((animYaw.roundToInt() % 360) + 540) % 360) - 180
                Surface(
                    shape = RoundedCornerShape(999.dp),
                    color = Color(0xCC0F172A),
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .padding(bottom = 5.dp)
                ) {
                    Text(
                        text = "方位 ${normYaw}° · 俯仰 ${animPitch.roundToInt()}° · ${(animZoom * 100).roundToInt()}%",
                        color = Color.White,
                        fontSize = 10.sp,
                        fontWeight = FontWeight.Medium,
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 3.dp)
                    )
                }
            }
        }
    }
}

private fun buildLiveBadges(uiState: SmartBinUiState, chassisOnly: Boolean): List<ModuleLiveBadge> {
    val st = uiState.status
    val cfg = uiState.config
    val raw = uiState.raw
    val connected = uiState.isConnected

    val lidAlert = st.lidState == LidState.HELD || (st.faultMask and (1L shl 4)) != 0L
    val rangeOn = cfg.isSensorEnabled(SensorId.RANGE)
    val beamOn = cfg.isSensorEnabled(SensorId.BEAM)
    val dhtOn = cfg.isSensorEnabled(SensorId.DHT)
    val lightSensorOn = cfg.isSensorEnabled(SensorId.LIGHT)
    val nearOn = cfg.isSensorEnabled(SensorId.NEAR)
    val collOn = cfg.isSensorEnabled(SensorId.COLL)
    val obsOn = cfg.isSensorEnabled(SensorId.OBS)
    val mpuOn = cfg.isSensorEnabled(SensorId.MPU)
    val rfidOn = cfg.isSensorEnabled(SensorId.RFID)
    val lineOn = cfg.isSensorEnabled(SensorId.LINE)

    val mutedGray = Color(0xFF64748B)
    val fullAlert = rangeOn && st.fullState == FullState.YES
    val beamAlert = beamOn && raw.beamBlocked
    val estopAlert = raw.estopActive || (st.faultMask and (1L shl 0)) != 0L
    val collAlert = collOn && (raw.collisionActive || (st.faultMask and (1L shl 1)) != 0L)
    val obsAlert = obsOn && (raw.obstacleDetected || (st.faultMask and (1L shl 7)) != 0L)
    val batAlert = (st.vbatMv in 1..6999) || (st.faultMask and (1L shl 3)) != 0L
    val tiltAlert = mpuOn && (abs(raw.rollDeg) >= 18f || abs(raw.pitchDeg) >= 18f || (st.faultMask and (1L shl 2)) != 0L)
    val lightOn = cfg.lightOnNow || raw.lightOutputOn
    val linePattern = "${if (raw.lineLeft) 1 else 0}${if (raw.lineCenter) 1 else 0}${if (raw.lineRight) 1 else 0}"

    if (!chassisOnly) {
        return listOf(
            ModuleLiveBadge(
                SmartBinModuleId.LID_SERVO, "桶盖·SG90",
                if (!connected) "待连接" else st.lidState.label,
                if (lidAlert) DangerRed else Color(0xFFD97706), lidAlert, GutterSide.LEFT
            ),
            ModuleLiveBadge(
                SmartBinModuleId.ULTRASONIC, "满桶超声",
                when {
                    !connected -> "HC-SR04"
                    !rangeOn -> "已关闭"
                    st.rangeMm > 0 -> "${st.rangeMm}mm ${st.fullState.label}"
                    else -> st.fullState.label
                },
                if (!rangeOn && connected) mutedGray else if (fullAlert) DangerRed else InfoBlue, fullAlert, GutterSide.LEFT
            ),
            ModuleLiveBadge(
                SmartBinModuleId.F3_BEAM, "F3 对射",
                when {
                    !connected -> "投放检测"
                    !beamOn -> "已关闭"
                    beamAlert -> "遮挡!"
                    else -> "通光"
                },
                if (!beamOn && connected) mutedGray else if (beamAlert) DangerRed else TealPrimary, beamAlert, GutterSide.LEFT
            ),
            ModuleLiveBadge(
                SmartBinModuleId.DHT11, "DHT11",
                when {
                    connected && !dhtOn -> "已关闭"
                    raw.dhtValid -> "%.1f°C %.0f%%".format(raw.tempC, raw.humidityPct)
                    else -> "温湿度"
                },
                if (connected && !dhtOn) mutedGray else Color(0xFF0284C7), false, GutterSide.LEFT
            ),
            ModuleLiveBadge(
                SmartBinModuleId.LIGHT_LED, "光敏·照明",
                when {
                    !connected -> "自动光控"
                    !lightSensorOn -> "光敏关·${if (lightOn) "亮" else "灭"}"
                    else -> "${if (lightOn) "亮" else "灭"}·${raw.lightRaw}"
                },
                if (connected && !lightSensorOn && !lightOn) mutedGray else if (lightOn) WarningAmber else Color(0xFF4F46E5),
                false, GutterSide.LEFT
            ),
            ModuleLiveBadge(
                SmartBinModuleId.DRIVE_BATTERY, "双驱·电池",
                if (st.vbatMv > 0) "%.2fV".format(st.batteryVolts) else "2S驱动",
                if (batAlert) DangerRed else SuccessGreen, batAlert, GutterSide.LEFT
            ),
            ModuleLiveBadge(
                SmartBinModuleId.NEAR_IR, "靠近红外",
                when {
                    !connected -> "挥手开盖"
                    !nearOn -> "已关闭"
                    raw.nearDetected -> "检测到手!"
                    else -> "无遮挡"
                },
                if (connected && !nearOn) mutedGray else if (raw.nearDetected) InfoBlue else Color(0xFFD97706),
                false, GutterSide.RIGHT
            ),
            ModuleLiveBadge(
                SmartBinModuleId.ESTOP, "急停开关",
                if (!connected) "PB13" else if (estopAlert) "急停触发!" else "正常",
                if (estopAlert) DangerRed else SuccessGreen, estopAlert, GutterSide.RIGHT
            ),
            ModuleLiveBadge(
                SmartBinModuleId.OLED_PANEL, "OLED面板",
                if (!connected) "6种模式" else st.mode.label,
                if (connected && !st.oledOnline) DangerRed else TealPrimary, connected && !st.oledOnline, GutterSide.RIGHT
            ),
            ModuleLiveBadge(
                SmartBinModuleId.RFID_RC522, "RC522刷卡",
                when {
                    !connected -> "RFID"
                    !rfidOn -> "已关闭"
                    !st.rfidOnline -> "离线!"
                    uiState.lastCardEvent?.userId != null -> "卡#${uiState.lastCardEvent.userId}"
                    else -> "${uiState.users.size}用户"
                },
                if (connected && !rfidOn) mutedGray else if (connected && !st.rfidOnline) DangerRed else Color(0xFF0F766E),
                connected && rfidOn && !st.rfidOnline, GutterSide.RIGHT
            ),
            ModuleLiveBadge(
                SmartBinModuleId.SPEAKER_AUDIO, "语音喇叭",
                if (!connected) "DFPlayer" else if (cfg.mute) "静音" else "音量${cfg.volume}%",
                if (raw.audioFailed) DangerRed else Color(0xFF7C3AED), raw.audioFailed, GutterSide.RIGHT
            ),
            ModuleLiveBadge(
                SmartBinModuleId.BUMPER_TRACK, "碰撞·循迹",
                when {
                    !connected -> "保护/循迹"
                    !collOn && !lineOn -> "已关闭"
                    collAlert -> "碰撞!"
                    obsAlert -> "有障碍!"
                    !lineOn -> "循迹关"
                    !collOn -> "碰关·$linePattern"
                    else -> "循迹$linePattern"
                },
                if (connected && !collOn && !lineOn) mutedGray else if (collAlert || obsAlert) DangerRed else Color(0xFFDC2626),
                collAlert || obsAlert, GutterSide.RIGHT
            )
        )
    }

    return listOf(
        ModuleLiveBadge(
            SmartBinModuleId.DRIVE_BATTERY, "2S锂电池",
            if (st.vbatMv > 0) "%.2fV".format(st.batteryVolts) else "J1供电",
            if (batAlert) DangerRed else InfoBlue, batAlert, GutterSide.LEFT
        ),
        ModuleLiveBadge(
            SmartBinModuleId.MCP_NOR, "MCP·NOR",
            if (!connected) "扩展/存储" else "SEQ#${st.seq}",
            if (connected && !st.mcpOnline) DangerRed else TealPrimary, connected && !st.mcpOnline, GutterSide.LEFT
        ),
        ModuleLiveBadge(
            SmartBinModuleId.SPEAKER_AUDIO, "语音喇叭",
            if (!connected) "DFPlayer" else if (cfg.mute) "静音" else "${cfg.volume}%",
            if (raw.audioFailed) DangerRed else Color(0xFF7C3AED), raw.audioFailed, GutterSide.LEFT
        ),
        ModuleLiveBadge(
            SmartBinModuleId.BUMPER_TRACK, "碰撞横杠",
            when {
                !connected -> "J24微动"
                !collOn -> "已关闭"
                collAlert -> "触发!"
                else -> "正常"
            },
            if (connected && !collOn) mutedGray else if (collAlert) DangerRed else Color(0xFFDC2626), collAlert, GutterSide.LEFT
        ),
        ModuleLiveBadge(
            SmartBinModuleId.OBSTACLE_IR, "前方避障",
            when {
                !connected -> "J23 PB8"
                !obsOn -> "已关闭"
                obsAlert -> "有障!"
                else -> "畅通"
            },
            if (connected && !obsOn) mutedGray else if (obsAlert) DangerRed else Color(0xFFBD7955), obsAlert, GutterSide.LEFT
        ),
        ModuleLiveBadge(
            SmartBinModuleId.STM32_MPU, "STM32·MPU",
            when {
                !connected -> "主控+姿态"
                !mpuOn -> "姿态已关"
                else -> "%.1f°/%.1f°".format(raw.rollDeg, raw.pitchDeg)
            },
            if (connected && !mpuOn) mutedGray else if (tiltAlert) DangerRed else Color(0xFF1E40AF), tiltAlert, GutterSide.RIGHT
        ),
        ModuleLiveBadge(
            SmartBinModuleId.HC05_BT, "HC-05蓝牙",
            uiState.connectionState.label,
            if (connected) SuccessGreen else TextSecondary, false, GutterSide.RIGHT
        ),
        ModuleLiveBadge(
            SmartBinModuleId.TB6612_DRV, "TB6612驱",
            if (!connected) "M04驱动" else if (st.armed) "解锁" else "锁定",
            if (st.armed) WarningAmber else Color(0xFFBE123C), false, GutterSide.RIGHT
        ),
        ModuleLiveBadge(
            SmartBinModuleId.BUCK_TRACKER, "降压·循迹",
            when {
                !connected -> "5V+循迹"
                !lineOn -> "循迹已关"
                else -> "探头$linePattern"
            },
            if (connected && !lineOn) mutedGray else Color(0xFF059669), false, GutterSide.RIGHT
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
    onSetSensorEnabled: (SensorId, Boolean) -> Unit,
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
            Column {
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
                    val on = cfg.isSensorEnabled(SensorId.RANGE)
                    SensorToggleCard(
                        sensor = SensorId.RANGE,
                        checked = on,
                        enabled = enabled,
                        onCheckedChange = { onSetSensorEnabled(SensorId.RANGE, it) }
                    )
                    InfoLine("当前桶内测距", if (!on) "传感器已主动关闭" else if (st.rangeMm > 0) "${st.rangeMm} mm" else "--")
                    InfoLine("满桶判定状态", if (!on) "已停用" else st.fullState.label, isDanger = on && st.fullState == FullState.YES)
                    InfoLine("阈值设置", "判满 ≤ ${cfg.fullMm} mm · 解除 ≥ ${cfg.clearMm} mm")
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
                    val on = cfg.isSensorEnabled(SensorId.BEAM)
                    SensorToggleCard(
                        sensor = SensorId.BEAM,
                        checked = on,
                        enabled = enabled,
                        onCheckedChange = { onSetSensorEnabled(SensorId.BEAM, it) }
                    )
                    InfoLine(
                        "投递口对射 (PA12)",
                        when {
                            !on -> "传感器已主动关闭"
                            raw.beamBlocked -> "光束被遮挡 (0)"
                            else -> "通光畅通 (1)"
                        },
                        isDanger = on && raw.beamBlocked
                    )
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
                    val on = cfg.isSensorEnabled(SensorId.DHT)
                    SensorToggleCard(
                        sensor = SensorId.DHT,
                        checked = on,
                        enabled = enabled,
                        onCheckedChange = { onSetSensorEnabled(SensorId.DHT, it) }
                    )
                    InfoLine("采样状态", if (!on) "传感器已主动关闭" else if (raw.dhtValid) "有效 (DHT=1)" else "无效/等待中 (DHT=0)")
                    InfoLine("当前温度", if (on && raw.dhtValid) "%.1f °C".format(raw.tempC) else "--")
                    InfoLine("当前相对湿度", if (on && raw.dhtValid) "%.1f %%".format(raw.humidityPct) else "--")
                    OutlinedButton(
                        onClick = { onDismiss(); onNavigateToTab(3) },
                        modifier = Modifier.fillMaxWidth()
                    ) { Text("查看完整传感器监控页") }
                }

                SmartBinModuleId.LIGHT_LED -> {
                    val lightSensorOn = cfg.isSensorEnabled(SensorId.LIGHT)
                    SensorToggleCard(
                        sensor = SensorId.LIGHT,
                        checked = lightSensorOn,
                        enabled = enabled,
                        onCheckedChange = { onSetSensorEnabled(SensorId.LIGHT, it) }
                    )
                    val on = cfg.lightOnNow || raw.lightOutputOn
                    InfoLine("白灯状态 (GPA5)", if (on) "点亮 ON" else "熄灭 OFF")
                    InfoLine("照明模式", cfg.lightMode.label)
                    InfoLine(
                        "光敏 ADC 原始值",
                        if (!lightSensorOn) "光敏采样已关闭" else "${raw.lightRaw}（开灯 ${cfg.lightOn} / 关灯 ${cfg.lightOff}）"
                    )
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
                    val on = cfg.isSensorEnabled(SensorId.NEAR)
                    SensorToggleCard(
                        sensor = SensorId.NEAR,
                        checked = on,
                        enabled = enabled,
                        onCheckedChange = { onSetSensorEnabled(SensorId.NEAR, it) }
                    )
                    InfoLine(
                        "顶部靠近传感器 (GPB3)",
                        if (!on) "传感器已主动关闭" else if (raw.nearDetected) "检测到手部靠近" else "无遮挡"
                    )
                    InfoLine("当前模式", st.mode.label)
                    Button(
                        onClick = { onSwitchMode(OperatingMode.CONVENIENCE) },
                        enabled = enabled,
                        colors = ButtonDefaults.buttonColors(containerColor = TealPrimary),
                        modifier = Modifier.fillMaxWidth()
                    ) { Text("一键切至「便捷开盖模式」（挥手直接开盖）") }
                }

                SmartBinModuleId.ESTOP -> {
                    InfoLine("硬件保护策略", "强制启用（不可软件关闭）")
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
                    val on = cfg.isSensorEnabled(SensorId.RFID)
                    SensorToggleCard(
                        sensor = SensorId.RFID,
                        checked = on,
                        enabled = enabled,
                        onCheckedChange = { onSetSensorEnabled(SensorId.RFID, it) }
                    )
                    InfoLine(
                        "RC522 状态",
                        if (!on) "刷卡轮询已暂停" else if (st.rfidOnline) "在线 (0x${raw.rfidVersion})" else "离线",
                        isDanger = on && !st.rfidOnline
                    )
                    InfoLine("已同步用户数", "${uiState.users.size} / 64")
                    uiState.lastCardEvent?.let { c -> InfoLine("最近刷卡 UID", c.uid) }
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
                    val collOn = cfg.isSensorEnabled(SensorId.COLL)
                    val obsOn = cfg.isSensorEnabled(SensorId.OBS)
                    val lineOn = cfg.isSensorEnabled(SensorId.LINE)
                    if (module == SmartBinModuleId.BUMPER_TRACK) {
                        SensorToggleCard(SensorId.COLL, collOn, enabled) { onSetSensorEnabled(SensorId.COLL, it) }
                        SensorToggleCard(SensorId.LINE, lineOn, enabled) { onSetSensorEnabled(SensorId.LINE, it) }
                        SensorToggleCard(SensorId.OBS, obsOn, enabled) { onSetSensorEnabled(SensorId.OBS, it) }
                    } else if (module == SmartBinModuleId.OBSTACLE_IR) {
                        SensorToggleCard(SensorId.OBS, obsOn, enabled) { onSetSensorEnabled(SensorId.OBS, it) }
                    } else {
                        SensorToggleCard(SensorId.LINE, lineOn, enabled) { onSetSensorEnabled(SensorId.LINE, it) }
                    }
                    InfoLine(
                        "碰撞横杠 PB12",
                        if (!collOn) "传感器已主动关闭" else if (raw.collisionActive) "触发碰撞!" else "未碰撞",
                        isDanger = collOn && raw.collisionActive
                    )
                    InfoLine(
                        "前方避障 PB8",
                        if (!obsOn) "传感器已主动关闭" else if (raw.obstacleDetected) "检测到障碍!" else "前方畅通",
                        isDanger = obsOn && raw.obstacleDetected
                    )
                    InfoLine(
                        "三路循迹探头",
                        if (!lineOn) {
                            "传感器已主动关闭"
                        } else {
                            "左=${if (raw.lineLeft) "黑线(灭)" else "白底(亮)"}  " +
                                "中=${if (raw.lineCenter) "黑线(灭)" else "白底(亮)"}  " +
                                "右=${if (raw.lineRight) "黑线(灭)" else "白底(亮)"}"
                        }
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
                    val mpuOn = cfg.isSensorEnabled(SensorId.MPU)
                    if (module == SmartBinModuleId.STM32_MPU) {
                        SensorToggleCard(
                            sensor = SensorId.MPU,
                            checked = mpuOn,
                            enabled = enabled,
                            onCheckedChange = { onSetSensorEnabled(SensorId.MPU, it) }
                        )
                    }
                    InfoLine("固件版本", cfg.firmwareVersion)
                    InfoLine(
                        "MPU6050 姿态",
                        if (!mpuOn) "姿态采样已主动关闭" else "Roll %.1f° / Pitch %.1f°".format(raw.rollDeg, raw.pitchDeg)
                    )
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
private fun SensorToggleCard(
    sensor: SensorId,
    checked: Boolean,
    enabled: Boolean,
    onCheckedChange: (Boolean) -> Unit
) {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(12.dp),
        color = if (checked) TealContainer.copy(alpha = 0.55f) else Color(0xFFF1F5F9),
        border = BorderStroke(1.dp, if (checked) TealPrimary.copy(alpha = 0.45f) else BorderSubtle)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Column(modifier = Modifier.weight(1f).padding(end = 8.dp)) {
                Text(
                    text = "${sensor.label} · ${if (checked) "已开启" else "已关闭"}",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Bold,
                    color = if (checked) TealPrimary else TextSecondary
                )
                Text(
                    text = sensor.desc,
                    fontSize = 11.sp,
                    color = TextSecondary
                )
            }
            Switch(
                checked = checked,
                enabled = enabled,
                onCheckedChange = onCheckedChange
            )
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
