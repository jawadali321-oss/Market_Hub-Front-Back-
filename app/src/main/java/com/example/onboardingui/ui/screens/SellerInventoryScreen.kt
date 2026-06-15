package com.example.onboardingui.ui.screens
import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.ui.theme.AppTheme
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.sp
private val C_BG      @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundPrimary
private val C_SURFACE @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundCard
private val C_ON_BG   @androidx.compose.runtime.Composable get() = AppTheme.colors.textPrimary
private val C_GRAY    @androidx.compose.runtime.Composable get() = AppTheme.colors.textHint
private val C_DIVIDER @androidx.compose.runtime.Composable get() = AppTheme.colors.divider
private val C_ERROR   @androidx.compose.runtime.Composable get() = AppTheme.colors.errorColor

@Composable
fun SellerInventoryScreen(
    onBack: () -> Unit = {},
    onLogout: () -> Unit = {},
    onSuccess: () -> Unit = {},
    onSaved: () -> Unit = {},
    onProductClick: (String) -> Unit = {},
    onOrderClick: (String) -> Unit = {},
    onAddProduct: () -> Unit = {},
    onKycClick: () -> Unit = {},
    onTrackOrder: (String) -> Unit = {},
    onContinueShopping: () -> Unit = {},
    onCheckout: (String) -> Unit = {},
    onAddToCart: () -> Unit = {},
    onBuyNow: () -> Unit = {},
    onOrderPlaced: (String) -> Unit = {},
    productId: String = "",
    orderId: String = "",
    cartTotal: String = ""
) {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text("SellerInventoryScreen", fontSize = (20f * AccessibilityManager.fontSizeMultiplier).sp)
            Button(onClick = onBack) { Text(com.example.onboardingui.network.LocaleManager.t("back")) }
        }
    }
}
