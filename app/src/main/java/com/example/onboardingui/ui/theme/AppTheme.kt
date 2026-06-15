package com.example.onboardingui.ui.theme

import androidx.compose.runtime.*
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

@Immutable
data class AppColors(
    val surfaceHeaderBrush: Brush,
    val avatarBackgroundBrush: Brush,
    val backgroundPrimary: Color,
    val backgroundCard: Color,
    val textPrimary: Color,
    val textSecondary: Color,
    val textHint: Color,
    val accentColor: Color,
    val accentVariant: Color,
    val divider: Color,
    val borderStroke: Color,
    val borderThickness: Dp,
    val interactiveText: Color,
    val errorColor: Color,
    val successColor: Color,
    val badgeColor: Color,
    val controlTrackActive: Color,
    val controlTrackInactive: Color,
)

val NormalBrandColors = AppColors(
    surfaceHeaderBrush    = Brush.horizontalGradient(listOf(Color(0xFFBF360C), Color(0xFFE65100), Color(0xFFFF6D00))),
    avatarBackgroundBrush = Brush.verticalGradient(listOf(Color(0xFFFF6D00), Color(0xFFE65100))),
    backgroundPrimary     = Color(0xFFF5F5F5),
    backgroundCard        = Color(0xFFFFFFFF),
    textPrimary           = Color(0xFF241912),
    textSecondary         = Color(0xFF5D4037),
    textHint              = Color(0xFF8A8A8A),
    accentColor           = Color(0xFFE65100),
    accentVariant         = Color(0xFFFF6D00),
    divider               = Color(0xFFEEE5DF),
    borderStroke          = Color.Transparent,
    borderThickness       = 0.dp,
    interactiveText       = Color.White,
    errorColor            = Color(0xFFB71C1C),
    successColor          = Color(0xFF2E7D32),
    badgeColor            = Color(0xFFB71C1C),
    controlTrackActive    = Color(0xFFE65100),
    controlTrackInactive  = Color(0xFFEEE5DF),
)

val HighContrastColors = AppColors(
    surfaceHeaderBrush    = Brush.linearGradient(listOf(Color.Black, Color.Black)),
    avatarBackgroundBrush = Brush.linearGradient(listOf(Color.Black, Color.Black)),
    backgroundPrimary     = Color.Black,
    backgroundCard        = Color.Black,
    textPrimary           = Color.White,
    textSecondary         = Color.White,
    textHint              = Color.White,
    accentColor           = Color.White,
    accentVariant         = Color.White,
    divider               = Color.White,
    borderStroke          = Color.White,
    borderThickness       = 2.dp,
    interactiveText       = Color.Black,
    errorColor            = Color(0xFFFF6B6B),
    successColor          = Color(0xFF69FF69),
    badgeColor            = Color.White,
    controlTrackActive    = Color.White,
    controlTrackInactive  = Color(0xFF444444),
)

val LocalAppColors = staticCompositionLocalOf { NormalBrandColors }

object AppTheme {
    val colors: AppColors
        @Composable
        @ReadOnlyComposable
        get() = LocalAppColors.current
}

@Composable
fun MarketHubTheme(
    highContrast: Boolean = com.example.onboardingui.network.AccessibilityManager.highContrast,
    content: @Composable () -> Unit
) {
    val colors = if (highContrast) HighContrastColors else NormalBrandColors
    CompositionLocalProvider(LocalAppColors provides colors, content = content)
}
