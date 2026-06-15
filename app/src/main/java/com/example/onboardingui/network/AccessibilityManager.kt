package com.example.onboardingui.network

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color
import kotlin.math.pow

object AccessibilityManager {
    var fontSizeMultiplier: Float by mutableFloatStateOf(1.0f)
    var highContrast: Boolean by mutableStateOf(false)
    var lowContrast: Boolean by mutableStateOf(false)
    var reduceMotion: Boolean by mutableStateOf(false)

    // 0.0 = standard (4.5:1), 1.0 = enhanced (7:1+)
    var contrastLevel: Float by mutableFloatStateOf(0.5f)

    // WCAG 2.1 relative luminance
    private fun linearize(c: Float): Float {
        return if (c <= 0.04045f) c / 12.92f
        else ((c + 0.055f) / 1.055f).pow(2.4f)
    }

    private fun luminance(r: Float, g: Float, b: Float): Float {
        return 0.2126f * linearize(r) + 0.7152f * linearize(g) + 0.0722f * linearize(b)
    }

    fun contrastRatio(fg: Color, bg: Color): Float {
        val l1 = luminance(fg.red, fg.green, fg.blue)
        val l2 = luminance(bg.red, bg.green, bg.blue)
        val lighter = maxOf(l1, l2)
        val darker = minOf(l1, l2)
        return (lighter + 0.05f) / (darker + 0.05f)
    }

    // Dynamic primary color based on contrastLevel
    // contrastLevel 0.0 = orange (4.5:1 on white), 1.0 = dark brown (7:1+ on white)
    fun primaryColor(): Color {
        return when {
            highContrast -> Color.Black          // 21:1
            lowContrast  -> Color(0xFFFFB74D)    // ~3:1
            else -> {
                // Interpolate hue-preserving: E65100 -> 7A2800
                // Lightness goes down as contrast increases
                val r = lerp(0.902f, 0.478f, contrastLevel)
                val g = lerp(0.318f, 0.157f, contrastLevel)
                val b = lerp(0.000f, 0.000f, contrastLevel)
                Color(r, g, b)
            }
        }
    }

    private fun lerp(a: Float, b: Float, t: Float) = a + (b - a) * t.coerceIn(0f, 1f)

    fun applyFontSize(size: String) {
        fontSizeMultiplier = when (size) {
            "small"  -> 0.85f
            "large"  -> 1.2f
            "xlarge" -> 1.4f
            else     -> 1.0f
        }
    }

    fun loadFromApi(fontsize: String, contrast: Boolean, motion: Boolean) {
        applyFontSize(fontsize)
        highContrast = contrast
        reduceMotion = motion
    }
}
