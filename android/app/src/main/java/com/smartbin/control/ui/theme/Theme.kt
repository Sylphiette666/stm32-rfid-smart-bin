package com.smartbin.control.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

val TealPrimary = Color(0xFF0F766E)
val TealDark = Color(0xFF115E59)
val TealContainer = Color(0xFFCCFBF1)
val OnTealContainer = Color(0xFF042F2E)

val SlateSecondary = Color(0xFF334155)
val SlateContainer = Color(0xFFE2E8F0)

val DangerRed = Color(0xFFDC2626)
val DangerRedContainer = Color(0xFFFEE2E2)
val WarningAmber = Color(0xFFD97706)
val WarningAmberContainer = Color(0xFFFEF3C7)
val SuccessGreen = Color(0xFF15803D)
val SuccessGreenContainer = Color(0xFFDCFCE7)
val InfoBlue = Color(0xFF1D4ED8)
val InfoBlueContainer = Color(0xFFDBEAFE)

val SurfaceBg = Color(0xFFF1F5F9)
val CardBg = Color(0xFFFFFFFF)
val BorderSubtle = Color(0xFFE2E8F0)
val TextPrimary = Color(0xFF0F172A)
val TextSecondary = Color(0xFF475569)

private val SmartBinColorScheme = lightColorScheme(
    primary = TealPrimary,
    onPrimary = Color.White,
    primaryContainer = TealContainer,
    onPrimaryContainer = OnTealContainer,
    secondary = SlateSecondary,
    onSecondary = Color.White,
    secondaryContainer = SlateContainer,
    onSecondaryContainer = TextPrimary,
    error = DangerRed,
    onError = Color.White,
    errorContainer = DangerRedContainer,
    onErrorContainer = Color(0xFF7F1D1D),
    background = SurfaceBg,
    onBackground = TextPrimary,
    surface = CardBg,
    onSurface = TextPrimary,
    surfaceVariant = Color(0xFFF8FAFC),
    onSurfaceVariant = TextSecondary,
    outline = BorderSubtle
)

private val SmartBinTypography = Typography(
    titleLarge = TextStyle(fontSize = 20.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.2).sp),
    titleMedium = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.SemiBold),
    titleSmall = TextStyle(fontSize = 14.sp, fontWeight = FontWeight.SemiBold),
    bodyMedium = TextStyle(fontSize = 14.sp, lineHeight = 20.sp),
    bodySmall = TextStyle(fontSize = 12.sp, lineHeight = 17.sp),
    labelMedium = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.Medium)
)

@Composable
fun SmartBinTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = SmartBinColorScheme,
        typography = SmartBinTypography,
        content = content
    )
}
