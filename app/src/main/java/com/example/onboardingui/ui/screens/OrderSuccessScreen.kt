package com.example.onboardingui.ui.screens
import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.ui.theme.AppTheme
import com.example.onboardingui.network.AppColors


import androidx.compose.animation.core.*
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.example.onboardingui.AppConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.*
private val C_BG      @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundPrimary
private val C_SURFACE @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundCard
private val C_ON_BG   @androidx.compose.runtime.Composable get() = AppTheme.colors.textPrimary
private val C_GRAY    @androidx.compose.runtime.Composable get() = AppTheme.colors.textHint
private val C_DIVIDER @androidx.compose.runtime.Composable get() = AppTheme.colors.divider
private val C_ERROR   @androidx.compose.runtime.Composable get() = AppTheme.colors.errorColor


private val OSC_PRIMARY get() = AppColors.primary()
private val OSC_PRIMARY_CONT get() = AppColors.primaryCont()
private val OSC_BG get() = AppColors.bg()
private val OSC_SURFACE get() = AppColors.bg()
private val OSC_SURF_CONT get() = AppColors.surfCont()
private val OSC_SURF_HIGH    = Color(0xFFFAE4D8)
private val OSC_SURF_VARIANT = Color(0xFFF4DED2)
private val OSC_ON_SURFACE get() = AppColors.onSurface()
private val OSC_SECONDARY get() = AppColors.secondary()
private val OSC_OUTLINE_VAR  = Color(0xFFDEC1AF)

data class OSItem(
    val title: String,
    val imageUrl: String,
    val price: String,
    val quantity: Int
)

data class OSOrder(
    val id: String,
    val status: String,
    val subtotal: String,
    val shippingCost: String,
    val discountAmount: String,
    val totalAmount: String,
    val currency: String,
    val fullName: String,
    val street: String,
    val city: String,
    val country: String,
    val items: List<OSItem>
)

private suspend fun fetchOSOrder(orderId: String, token: String): OSOrder? =
    withContext(Dispatchers.IO) {
        try {
            val url = URL("${AppConfig.BASE_URL}/api/v1/orders/$orderId/")
            val conn = url.openConnection() as HttpURLConnection
            conn.requestMethod = "GET"
            conn.setRequestProperty("Authorization", "Bearer $token")
            conn.connectTimeout = 12_000
            conn.readTimeout = 12_000
            if (conn.responseCode != 200) return@withContext null
            val j = JSONObject(conn.inputStream.bufferedReader().readText())
            val d = j.optJSONObject("data") ?: return@withContext null
            val addr = d.optJSONObject("shipping_address") ?: JSONObject()
            val arr = d.optJSONArray("items")
            val items = mutableListOf<OSItem>()
            if (arr != null) for (i in 0 until arr.length()) {
                val it = arr.getJSONObject(i)
                val snap = it.optJSONObject("product_snapshot") ?: JSONObject()
                items.add(OSItem(
                    title    = snap.optString("title", "Product"),
                    imageUrl = snap.optString("image_url", ""),
                    price    = snap.optString("price", "0"),
                    quantity = it.optInt("quantity", 1)
                ))
            }
            OSOrder(
                id             = d.optString("id"),
                status         = d.optString("status"),
                subtotal       = d.optString("subtotal"),
                shippingCost   = d.optString("shipping_cost"),
                discountAmount = d.optString("discount_amount"),
                totalAmount    = d.optString("total_amount"),
                currency       = d.optString("currency", "PKR"),
                fullName       = addr.optString("full_name"),
                street         = addr.optString("street"),
                city           = addr.optString("city"),
                country        = addr.optString("country"),
                items          = items
            )
        } catch (e: Exception) { null }
    }

private fun calcEstDelivery(): String {
    val cal = Calendar.getInstance()
    cal.add(Calendar.DAY_OF_YEAR, 5)
    return SimpleDateFormat("MMM dd, yyyy", Locale.getDefault()).format(cal.time)
}

private fun fmtAmt(amount: String, currency: String): String {
    return try {
        val n = amount.toDouble().toLong()
        "$currency ${"%,d".format(n)}"
    } catch (e: Exception) { "$currency $amount" }
}

@Composable
fun OrderSuccessScreen(
    orderId: String = "",
    cartTotal: String = "",
    token: String = "",
    onContinueShopping: () -> Unit = {},
    onTrackOrder: (String) -> Unit = {},
    onBack: () -> Unit = {},
    onLogout: () -> Unit = {},
    onSuccess: () -> Unit = {},
    onSaved: () -> Unit = {},
    onProductClick: (String) -> Unit = {},
    onOrderClick: (String) -> Unit = {},
    onAddProduct: () -> Unit = {},
    onKycClick: () -> Unit = {},
    onCheckout: (String) -> Unit = {},
    onAddToCart: () -> Unit = {},
    onBuyNow: () -> Unit = {},
    onOrderPlaced: (String) -> Unit = {},
    productId: String = ""
) {
    var order   by remember { mutableStateOf<OSOrder?>(null) }
    var loading by remember { mutableStateOf(true) }
    val estDelivery = remember { calcEstDelivery() }
    val shortId = orderId.take(8).uppercase()

    val inf = rememberInfiniteTransition(label = "pulse")
    val sc by inf.animateFloat(
        initialValue = 1f, targetValue = 1.07f,
        animationSpec = infiniteRepeatable(tween(900, easing = EaseInOut), RepeatMode.Reverse),
        label = "sc"
    )

    LaunchedEffect(orderId) {
        if (orderId.isNotEmpty() && token.isNotEmpty())
            order = fetchOSOrder(orderId, token)
        loading = false
    }

    Scaffold(
        containerColor = Color(0xFFF5F5F5),
        topBar = {
            Box(
                Modifier.fillMaxWidth()
                    .background(androidx.compose.ui.graphics.Brush.horizontalGradient(
                        listOf(Color(0xFFBF360C), Color(0xFFE65100), Color(0xFFFFE0B2))))
                    .statusBarsPadding()
                    .padding(horizontal = 4.dp, vertical = 8.dp)
            ) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                    IconButton(onClick = onContinueShopping) {
                        Icon(Icons.Filled.ArrowBack, null, tint = Color.White)
                    }
                    Text(com.example.onboardingui.network.LocaleManager.t("order_confirmed"), fontWeight = FontWeight.Black,
                        fontSize = 20.sp, color = Color.White)
                }
            }
        }
    ) { pad ->
        LazyColumn(
            Modifier.fillMaxSize().padding(pad),
            contentPadding = PaddingValues(bottom = 32.dp)
        ) {
            // Hero
            item {
                Column(
                    Modifier.fillMaxWidth().background(Color(0xFFF5F5F5)).padding(vertical = 28.dp),
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Box(
                        Modifier.scale(sc).size(100.dp)
                            .background(Color(0xFFE65100), CircleShape),
                        contentAlignment = Alignment.Center
                    ) {
                        Icon(Icons.Filled.CheckCircle, null,
                            tint = Color.White, modifier = Modifier.size(58.dp))
                    }
                    Spacer(Modifier.height(16.dp))
                    Text(com.example.onboardingui.network.LocaleManager.t("order_placed"), fontWeight = FontWeight.ExtraBold,
                        fontSize = (28f * AccessibilityManager.fontSizeMultiplier).sp, color = OSC_ON_SURFACE)
                    Spacer(Modifier.height(4.dp))
                    Text(com.example.onboardingui.network.LocaleManager.t("thank_you"),
                        fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, color = OSC_SECONDARY)
                }
            }

            // Order ID + Est Delivery
            item {
                Card(
                    Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp),
                    colors = CardDefaults.cardColors(containerColor = Color.White),
                    shape = RoundedCornerShape(14.dp),
                    elevation = CardDefaults.cardElevation(3.dp)
                ) {
                    Row(
                        Modifier.fillMaxWidth().padding(16.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column {
                            Text(com.example.onboardingui.network.LocaleManager.t("reference_number"), fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp,
                                color = OSC_SECONDARY, fontWeight = FontWeight.Medium)
                            Spacer(Modifier.height(4.dp))
                            Text("#$shortId", fontWeight = FontWeight.ExtraBold,
                                fontSize = (22f * AccessibilityManager.fontSizeMultiplier).sp, color = OSC_ON_SURFACE)
                        }
                        Column(horizontalAlignment = Alignment.End) {
                            Text(com.example.onboardingui.network.LocaleManager.t("est_delivery"), fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp,
                                color = OSC_SECONDARY, fontWeight = FontWeight.Medium)
                            Spacer(Modifier.height(4.dp))
                            Text(estDelivery, fontWeight = FontWeight.Bold,
                                fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, color = Color(0xFFE65100))
                        }
                    }
                }
            }

            // Loading
            if (loading) {
                item {
                    Box(Modifier.fillMaxWidth().padding(32.dp),
                        contentAlignment = Alignment.Center) {
                        CircularProgressIndicator(color = Color(0xFFE65100))
                    }
                }
            } else {
                // Items
                val displayItems = order?.items ?: emptyList()
                if (displayItems.isNotEmpty()) {
                    item {
                        Card(
                            Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp),
                            colors = CardDefaults.cardColors(containerColor = OSC_SURFACE),
                            shape = RoundedCornerShape(14.dp),
                            border = BorderStroke(1.dp, OSC_OUTLINE_VAR),
                            elevation = CardDefaults.cardElevation(2.dp)
                        ) {
                            Column(Modifier.padding(16.dp)) {
                                Text(com.example.onboardingui.network.LocaleManager.t("items_ordered"), fontWeight = FontWeight.Bold,
                                    fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp, color = OSC_ON_SURFACE)
                                Spacer(Modifier.height(12.dp))
                                displayItems.forEachIndexed { idx, item ->
                                    Row(Modifier.fillMaxWidth(),
                                        verticalAlignment = Alignment.CenterVertically) {
                                        AsyncImage(
                                            model = item.imageUrl,
                                            contentDescription = null,
                                            modifier = Modifier.size(64.dp)
                                                .clip(RoundedCornerShape(10.dp))
                                                .background(Color(0xFFFFF3E0)),
                                            contentScale = ContentScale.Crop
                                        )
                                        Spacer(Modifier.width(12.dp))
                                        Column(Modifier.weight(1f)) {
                                            Text(item.title, fontWeight = FontWeight.SemiBold,
                                                fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, color = OSC_ON_SURFACE,
                                                maxLines = 2, overflow = TextOverflow.Ellipsis)
                                            Spacer(Modifier.height(2.dp))
                                            Text("Qty: ${item.quantity}",
                                                fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = OSC_SECONDARY)
                                        }
                                        Text(
                                            fmtAmt(item.price, order?.currency ?: "PKR"),
                                            fontWeight = FontWeight.Bold,
                                            fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, color = Color(0xFFE65100)
                                        )
                                    }
                                    if (idx < displayItems.lastIndex)
                                        HorizontalDivider(Modifier.padding(vertical = 10.dp),
                                            color = OSC_OUTLINE_VAR)
                                }
                            }
                        }
                    }
                }

                // Price Summary
                item {
                    val cur = order?.currency ?: "PKR"
                    Card(
                        Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp),
                        colors = CardDefaults.cardColors(containerColor = Color.White),
                        shape = RoundedCornerShape(14.dp),
                        elevation = CardDefaults.cardElevation(3.dp)
                    ) {
                        Column(Modifier.padding(16.dp)) {
                            Text(com.example.onboardingui.network.LocaleManager.t("price_summary"), fontWeight = FontWeight.Bold,
                                fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp, color = OSC_ON_SURFACE)
                            Spacer(Modifier.height(10.dp))
                            OSPriceRow(com.example.onboardingui.network.LocaleManager.t("subtotal"),
                                fmtAmt(order?.subtotal ?: cartTotal, cur))
                            if ((order?.shippingCost?.toDoubleOrNull() ?: 0.0) > 0)
                                OSPriceRow(com.example.onboardingui.network.LocaleManager.t("shipping"),
                                    fmtAmt(order?.shippingCost ?: "0", cur))
                            if ((order?.discountAmount?.toDoubleOrNull() ?: 0.0) > 0)
                                OSPriceRow(com.example.onboardingui.network.LocaleManager.t("discount"),
                                    "- ${fmtAmt(order?.discountAmount ?: "0", cur)}",
                                    OSC_PRIMARY)
                            HorizontalDivider(Modifier.padding(vertical = 8.dp),
                                color = OSC_OUTLINE_VAR)
                            Row(Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween) {
                                Text(com.example.onboardingui.network.LocaleManager.t("total_paid"), fontWeight = FontWeight.ExtraBold,
                                    fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, color = OSC_ON_SURFACE)
                                Text(fmtAmt(order?.totalAmount ?: cartTotal, cur),
                                    fontWeight = FontWeight.ExtraBold,
                                    fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, color = Color(0xFFE65100))
                            }
                        }
                    }
                }

                // Shipping Address
                if (order != null) {
                    item {
                        Card(
                            Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp),
                            colors = CardDefaults.cardColors(containerColor = OSC_SURFACE),
                            shape = RoundedCornerShape(14.dp),
                            border = BorderStroke(1.dp, OSC_OUTLINE_VAR),
                            elevation = CardDefaults.cardElevation(2.dp)
                        ) {
                            Row(Modifier.padding(16.dp),
                                verticalAlignment = Alignment.Top) {
                                Box(
                                    Modifier.size(42.dp)
                                        .background(Color(0xFFFFF3E0), RoundedCornerShape(10.dp)),
                                    contentAlignment = Alignment.Center
                                ) {
                                    Icon(Icons.Filled.LocationOn, null,
                                        tint = Color(0xFFE65100), modifier = Modifier.size(22.dp))
                                }
                                Spacer(Modifier.width(12.dp))
                                Column {
                                    Text(com.example.onboardingui.network.LocaleManager.t("delivery_address"), fontWeight = FontWeight.Bold,
                                        fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp, color = OSC_ON_SURFACE)
                                    Spacer(Modifier.height(4.dp))
                                    Text(order!!.fullName, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp,
                                        fontWeight = FontWeight.SemiBold, color = OSC_ON_SURFACE)
                                    Text("${order!!.street}, ${order!!.city}",
                                        fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = OSC_SECONDARY)
                                    Text(order!!.country,
                                        fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = OSC_SECONDARY)
                                }
                            }
                        }
                    }
                }
            }

            // Buttons
            item {
                Column(
                    Modifier.padding(horizontal = 16.dp, vertical = 16.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Button(
                        onClick = { onTrackOrder(orderId) },
                        modifier = Modifier.fillMaxWidth().height(52.dp),
                        shape = RoundedCornerShape(14.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100))
                    ) {
                        Icon(Icons.Filled.LocalShipping, null,
                            tint = Color.White, modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(8.dp))
                        Text(com.example.onboardingui.network.LocaleManager.t("track_order"), fontWeight = FontWeight.Bold,
                            fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp, color = Color.White)
                    }
                    OutlinedButton(
                        onClick = onContinueShopping,
                        modifier = Modifier.fillMaxWidth().height(52.dp),
                        shape = RoundedCornerShape(14.dp),
                        border = BorderStroke(1.5.dp, Color(0xFFE65100))
                    ) {
                        Text(com.example.onboardingui.network.LocaleManager.t("continue_shopping"), fontWeight = FontWeight.Bold,
                            fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp, color = Color(0xFFE65100))
                    }
                }
            }
        }
    }
}

@Composable
private fun OSPriceRow(
    label: String, value: String,
    valueColor: Color = Color(0xFF1A1A1A)
) {
    Row(
        Modifier.fillMaxWidth().padding(vertical = 3.dp),
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(label, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = OSC_SECONDARY)
        Text(value, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = valueColor, fontWeight = FontWeight.Medium)
    }
}
