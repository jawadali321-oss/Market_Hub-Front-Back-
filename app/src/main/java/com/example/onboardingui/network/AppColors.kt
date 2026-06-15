package com.example.onboardingui.network

import androidx.compose.ui.graphics.Color

object AppColors {
    fun primary(): Color = if (AccessibilityManager.highContrast) Color.Black else Color(0xFF964900)
    fun primaryCont(): Color = if (AccessibilityManager.highContrast) Color.Black else Color(0xFFF57C00)
    fun bg(): Color = if (AccessibilityManager.highContrast) Color.White else Color(0xFFFFF8F5)
    fun surface(): Color = if (AccessibilityManager.highContrast) Color.White else Color(0xFFFFF8F5)
    fun surfCont(): Color = if (AccessibilityManager.highContrast) Color(0xFFDDDDDD) else Color(0xFFFFEADE)
    fun onSurface(): Color = if (AccessibilityManager.highContrast) Color.Black else Color(0xFF241912)
    fun secondary(): Color = if (AccessibilityManager.highContrast) Color.Black else Color(0xFF5E5E5E)
    fun error(): Color = if (AccessibilityManager.highContrast) Color.Red else Color(0xFFBA1A1A)
    fun outline(): Color = if (AccessibilityManager.highContrast) Color(0xFF888888) else Color(0xFFDEC1AF)
}
