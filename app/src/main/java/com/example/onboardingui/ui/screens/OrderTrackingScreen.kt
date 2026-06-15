package com.example.onboardingui.ui.screens
import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.ui.theme.AppTheme
import com.example.onboardingui.network.AppColors
import com.example.onboardingui.ui.components.FullScreenLoader


import com.example.onboardingui.AppConfig
import androidx.compose.animation.*
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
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


// ── Colors ───────────────────────────────────────────────────────
private val OT_P get() = AppColors.primary()
private val OT_PC get() = AppColors.primaryCont()
private val OT_BG get() = AppColors.bg()
private val OT_SURF get() = AppColors.bg()
private val OT_CON  = Color(0xFFFFF1EA)
private val OT_CONH = Color(0xFFFAE4D8)
private val OT_ON get() = AppColors.onSurface()
private val OT_SEC get() = AppColors.secondary()
private val OT_OUT  = Color(0xFFDEC1AF)
private val OT_ERR get() = AppColors.error()
private val OT_TER  = Color(0xFF00639C)
private val OT_VAR  = Color(0xFFF4DED2)
private val OT_GRN  = Color(0xFF2E7D32)

// ── Data Models ──────────────────────────────────────────────────
private data class OtShipment(
    val trackingNumber: String,
    val courier: String,
    val status: String
)

private data class OtItem(
    val id: Int,
    val title: String,
    val imageUrl: String,
    val sku: String,
    val quantity: Int,
    val unitPrice: Double,
    val subtotal: Double,
    val sellerId: String = "",
    val sellerName: String = "",
    val productSnapshot: org.json.JSONObject? = null
)

private data class OtAddress(
    val fullName: String,
    val street: String,
    val city: String,
    val province: String,
    val country: String,
    val postalCode: String,
    val phone: String
)

private data class OtOrder(
    val id: String,
    val status: String,
    val subtotal: Double,
    val shippingCost: Double,
    val discountAmount: Double,
    val taxAmount: Double,
    val totalAmount: Double,
    val currency: String,
    val paymentMethod: String,
    val couponCode: String?,
    val shippingAddress: OtAddress,
    val items: List<OtItem>,
    val shipment: OtShipment?,
    val createdAt: String?,
    val confirmedAt: String?,
    val shippedAt: String?,
    val deliveredAt: String?,
    val cancelledAt: String?
)

// ── Network ───────────────────────────────────────────────────────
private suspend fun otGet(url: String, token: String): JSONObject? =
    withContext(Dispatchers.IO) {
        try {
            val c = URL(url).openConnection() as HttpURLConnection
            c.requestMethod = "GET"
            c.connectTimeout = 12_000; c.readTimeout = 12_000
            c.setRequestProperty("Authorization", "Bearer $token")
            if (c.responseCode == 200)
                JSONObject(c.inputStream.bufferedReader().readText())
            else null
        } catch (e: Exception) { null }
    }

private suspend fun otPost(url: String, body: String, token: String): Pair<Int, JSONObject?> =
    withContext(Dispatchers.IO) {
        try {
            val c = URL(url).openConnection() as HttpURLConnection
            c.requestMethod = "POST"
            c.setRequestProperty("Authorization", "Bearer $token")
            c.setRequestProperty("Content-Type", "application/json")
            c.doOutput = true
            c.outputStream.write(body.toByteArray())
            val code = c.responseCode
            val stream = if (code in 200..299) c.inputStream else c.errorStream
            Pair(code, JSONObject(stream.bufferedReader().readText()))
        } catch (e: Exception) { Pair(0, null) }
    }

// ── Parse helpers ─────────────────────────────────────────────────
private fun parseOrder(json: JSONObject): OtOrder {
    val d = json.getJSONObject("data")
    val addr = d.optJSONObject("shipping_address") ?: JSONObject()
    val shipJson = d.optJSONObject("shipment")
    val itemsArr = d.optJSONArray("items")

    val items = buildList {
        if (itemsArr != null) {
            for (i in 0 until itemsArr.length()) {
                val o = itemsArr.getJSONObject(i)
                val snap = o.optJSONObject("product_snapshot") ?: JSONObject()
                add(OtItem(
                    id = o.optInt("id"),
                    title = snap.optString("title", "Product"),
                    imageUrl = snap.optString("image_url", ""),
                    sku = snap.optString("sku", ""),
                    quantity = o.optInt("quantity", 1),
                    unitPrice = snap.optString("price", "0").toDoubleOrNull() ?: 0.0,
                    subtotal = o.optString("subtotal", "0").toDoubleOrNull() ?: 0.0,
                    sellerId = o.optString("seller_id", ""),
                    sellerName = o.optString("seller_name", "Ali Seller")
                ))
            }
        }
    }

    return OtOrder(
        id = d.optString("id"),
        status = d.optString("status", "new"),
        subtotal = d.optString("subtotal", "0").toDoubleOrNull() ?: 0.0,
        shippingCost = d.optString("shipping_cost", "0").toDoubleOrNull() ?: 0.0,
        discountAmount = d.optString("discount_amount", "0").toDoubleOrNull() ?: 0.0,
        taxAmount = d.optString("tax_amount", "0").toDoubleOrNull() ?: 0.0,
        totalAmount = d.optString("total_amount", "0").toDoubleOrNull() ?: 0.0,
        currency = d.optString("currency", "PKR"),
        paymentMethod = d.optString("payment_method", "cod"),
        couponCode = d.optString("coupon_code").takeIf { it.isNotEmpty() && it != "null" },
        shippingAddress = OtAddress(
            fullName = addr.optString("full_name", ""),
            street = addr.optString("street", ""),
            city = addr.optString("city", ""),
            province = addr.optString("province", ""),
            country = addr.optString("country", ""),
            postalCode = addr.optString("postal_code", ""),
            phone = addr.optString("phone", "")
        ),
        items = items,
        shipment = shipJson?.let {
            OtShipment(
                trackingNumber = it.optString("tracking_number", ""),
                courier = it.optString("courier", "").uppercase(),
                status = it.optString("status", "")
            )
        },
        createdAt = d.optString("created_at").takeIf { it.isNotEmpty() && it != "null" },
        confirmedAt = d.optString("confirmed_at").takeIf { it.isNotEmpty() && it != "null" },
        shippedAt = d.optString("shipped_at").takeIf { it.isNotEmpty() && it != "null" },
        deliveredAt = d.optString("delivered_at").takeIf { it.isNotEmpty() && it != "null" },
        cancelledAt = d.optString("cancelled_at").takeIf { it.isNotEmpty() && it != "null" }
    )
}

private fun formatTs(iso: String?): String {
    if (iso.isNullOrEmpty()) return ""
    return try {
        val sdf = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.getDefault())
        sdf.timeZone = TimeZone.getTimeZone("UTC")
        val date = sdf.parse(iso.substringBefore(".")) ?: return ""
        val out = SimpleDateFormat("MMM dd, hh:mm a", Locale.getDefault())
        out.format(date)
    } catch (e: Exception) { "" }
}

private fun statusLabel(status: String) = when (status) {
    "new" -> com.example.onboardingui.network.LocaleManager.t("order_placed")
    "confirmed" -> com.example.onboardingui.network.LocaleManager.t("confirmed")
    "processing" -> com.example.onboardingui.network.LocaleManager.t("processing")
    "shipped" -> com.example.onboardingui.network.LocaleManager.t("shipped")
    "delivered" -> com.example.onboardingui.network.LocaleManager.t("delivered")
    "cancelled" -> com.example.onboardingui.network.LocaleManager.t("cancelled")
    else -> status.replaceFirstChar { it.uppercase() }
}

private fun statusBadgeColor(status: String) = when (status) {
    "new" -> Color(0xFF1565C0)
    "confirmed" -> Color(0xFF6A1B9A)
    "processing" -> Color(0xFFE65100)
    "shipped" -> Color(0xFF00639C)
    "delivered" -> Color(0xFF2E7D32)
    "cancelled" -> AppColors.error()
    else -> OT_SEC
}

// ── Timeline step data ────────────────────────────────────────────
data class TimelineStep(
    val label: String,
    val timestamp: String?,
    val icon: ImageVector,
    val isDone: Boolean,
    val isCurrent: Boolean,
    val extra: String? = null
)

private fun buildTimeline(order: OtOrder): List<TimelineStep> {
    val statusOrder = listOf("new", "confirmed", "processing", "shipped", "delivered")
    val currentIdx = statusOrder.indexOf(order.status).coerceAtLeast(0)

    return listOf(
        TimelineStep(
            label = com.example.onboardingui.network.LocaleManager.t("order_placed"),
            timestamp = formatTs(order.createdAt),
            icon = Icons.Filled.ShoppingCart,
            isDone = currentIdx >= 0,
            isCurrent = order.status == "new"
        ),
        TimelineStep(
            label = com.example.onboardingui.network.LocaleManager.t("confirmed"),
            timestamp = formatTs(order.confirmedAt),
            icon = Icons.Filled.CheckCircle,
            isDone = currentIdx >= 1,
            isCurrent = order.status == "confirmed"
        ),
        TimelineStep(
            label = com.example.onboardingui.network.LocaleManager.t("processing"),
            timestamp = if (currentIdx >= 2) formatTs(order.confirmedAt) else null,
            icon = Icons.Filled.Settings,
            isDone = currentIdx >= 2,
            isCurrent = order.status == "processing"
        ),
        TimelineStep(
            label = com.example.onboardingui.network.LocaleManager.t("shipped"),
            timestamp = formatTs(order.shippedAt),
            icon = Icons.Filled.LocalShipping,
            isDone = currentIdx >= 3,
            isCurrent = order.status == "shipped",
            extra = order.shipment?.let { "Carrier: ${it.courier} • ${it.trackingNumber}" }
        ),
        TimelineStep(
            label = com.example.onboardingui.network.LocaleManager.t("delivered"),
            timestamp = formatTs(order.deliveredAt),
            icon = Icons.Filled.Home,
            isDone = currentIdx >= 4,
            isCurrent = order.status == "delivered"
        )
    )
}

// ── Main Screen ───────────────────────────────────────────────────
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OrderTrackingScreen(
    token: String = "",
    baseUrl: String = AppConfig.BASE_URL,
    orderId: String = "",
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
    onChatSeller: (sellerId: String, sellerName: String, orderId: String, orderStatus: String, productTitle: String, productImage: String) -> Unit = { _, _, _, _, _, _ -> },
    onCheckout: (String) -> Unit = {},
    onAddToCart: () -> Unit = {},
    onBuyNow: () -> Unit = {},
    onOrderPlaced: (String) -> Unit = {},
    productId: String = "",
    cartTotal: String = ""
) {
    val scope = rememberCoroutineScope()
    var order by remember { mutableStateOf<OtOrder?>(null) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf("") }
    var cancelling by remember { mutableStateOf(false) }
    var showCancelDialog by remember { mutableStateOf(false) }
    var cancelMsg by remember { mutableStateOf("") }

    LaunchedEffect(orderId) {
        if (orderId.isEmpty()) { loading = false; error = "No order ID"; return@LaunchedEffect }
        val resp = otGet("$baseUrl/api/v1/orders/$orderId/", token)
        if (resp?.optBoolean("success") == true) {
            try { order = parseOrder(resp) }
            catch (e: Exception) { error = "Could not load order." }
        } else {
            error = "Order not found."
        }
        loading = false
    }

    // Cancel confirm dialog
    if (showCancelDialog) {
        AlertDialog(
            onDismissRequest = { showCancelDialog = false },
            title = { Text(com.example.onboardingui.network.LocaleManager.t("cancel_order"), fontWeight = FontWeight.Bold) },
            text = { Text("Are you sure you want to cancel this order?") },
            confirmButton = {
                Button(
                    onClick = {
                        showCancelDialog = false
                        scope.launch {
                            cancelling = true
                            val (code, resp) = otPost(
                                "$baseUrl/api/v1/orders/$orderId/cancel/",
                                "{}", token
                            )
                            if (code in 200..299 && resp?.optBoolean("success") == true) {
                                cancelMsg = "Order cancelled successfully."
                                // Reload order
                                val updated = otGet("$baseUrl/api/v1/orders/$orderId/", token)
                                if (updated?.optBoolean("success") == true) {
                                    try { order = parseOrder(updated) } catch (_: Exception) {}
                                }
                            } else {
                                cancelMsg = resp?.optString("error") ?: "Could not cancel order."
                            }
                            cancelling = false
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = OT_ERR)
                ) { Text("Yes, Cancel", color = Color.White, fontWeight = FontWeight.Bold) }
            },
            dismissButton = {
                OutlinedButton(onClick = { showCancelDialog = false }) { Text("Go Back") }
            }
        )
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
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Filled.ArrowBack, null, tint = Color.White)
                    }
                    Column(Modifier.weight(1f)) {
                        Text(com.example.onboardingui.network.LocaleManager.t("order_details"), color = Color.White, fontSize = 20.sp,
                            fontWeight = FontWeight.Black)
                    }
                    Box(Modifier.size(36.dp).clip(CircleShape)
                        .background(Color.White.copy(0.2f)),
                        contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.Person, null, tint = Color.White,
                            modifier = Modifier.size(20.dp))
                    }
                }
            }
        }
    ) { pad ->
        when {
            loading -> FullScreenLoader()
            error.isNotEmpty() -> Box(Modifier.fillMaxSize().padding(pad), Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Icon(Icons.Filled.ErrorOutline, null, tint = OT_ERR,
                        modifier = Modifier.size(48.dp))
                    Text(error, color = OT_ERR, fontWeight = FontWeight.Medium)
                    Button(onClick = onBack,
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100))) {
                        Text("Go Back", color = Color.White)
                    }
                }
            }
            order != null -> {
                val o = order!!
                LazyColumn(
                    Modifier.fillMaxSize().padding(pad),
                    contentPadding = PaddingValues(16.dp),
                    verticalArrangement = Arrangement.spacedBy(16.dp)
                ) {
                    // ── Header ────────────────────────────────────
                    item {
                        Row(Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.Top) {
                            Column(Modifier.weight(1f)) {
                                Text(
                                    "Order ID: ${o.id.take(8)}…",
                                    fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_SEC
                                )
                                Spacer(Modifier.height(4.dp))
                                Text(
                                    com.example.onboardingui.network.LocaleManager.t("placed") + " ${formatTs(o.createdAt)}",
                                    fontWeight = FontWeight.Bold,
                                    fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_ON
                                )
                                Spacer(Modifier.height(2.dp))
                                Text(
                                    "Total: ${o.currency} ${String.format("%.0f", o.totalAmount)}",
                                    fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_SEC
                                )
                            }
                            // Status badge
                            Surface(
                                shape = RoundedCornerShape(20.dp),
                                color = statusBadgeColor(o.status).copy(alpha = 0.12f),
                                border = androidx.compose.foundation.BorderStroke(
                                    1.dp, statusBadgeColor(o.status).copy(alpha = 0.4f)
                                )
                            ) {
                                Text(
                                    statusLabel(o.status),
                                    fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp,
                                    fontWeight = FontWeight.Bold,
                                    color = statusBadgeColor(o.status),
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp)
                                )
                            }
                        }
                    }

                    // Cancel msg
                    if (cancelMsg.isNotEmpty()) {
                        item {
                            Surface(
                                shape = RoundedCornerShape(10.dp),
                                color = if (cancelMsg.contains("success", true))
                                    OT_GRN.copy(0.1f) else OT_ERR.copy(0.1f)
                            ) {
                                Row(Modifier.fillMaxWidth().padding(12.dp),
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                    verticalAlignment = Alignment.CenterVertically) {
                                    Icon(
                                        if (cancelMsg.contains("success", true))
                                            Icons.Filled.CheckCircle else Icons.Filled.ErrorOutline,
                                        null,
                                        tint = if (cancelMsg.contains("success", true)) OT_GRN else OT_ERR,
                                        modifier = Modifier.size(16.dp)
                                    )
                                    Text(cancelMsg, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp,
                                        color = if (cancelMsg.contains("success", true)) OT_GRN else OT_ERR)
                                }
                            }
                        }
                    }

                    // ── Delivery Timeline ─────────────────────────
                    item {
                        OtCard {
                            Text(com.example.onboardingui.network.LocaleManager.t("delivery_timeline"), fontWeight = FontWeight.Bold,
                                fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_ON)
                            Spacer(Modifier.height(16.dp))
                            val steps = buildTimeline(o)
                            steps.forEachIndexed { idx, step ->
                                OtTimelineStep(
                                    step = step,
                                    isLast = idx == steps.lastIndex
                                )
                            }
                        }
                    }

                    // ── Tracking Number (if shipped) ──────────────
                    if (o.shipment != null && o.shipment.trackingNumber.isNotEmpty()) {
                        item {
                            OtCard {
                                Row(verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                    Box(
                                        Modifier.size(40.dp).clip(RoundedCornerShape(10.dp))
                                            .background(Color(0xFFFFF3E0)),
                                        contentAlignment = Alignment.Center
                                    ) { Icon(Icons.Filled.LocalShipping, null, tint = Color(0xFFE65100),
                                        modifier = Modifier.size(20.dp)) }
                                    Column {
                                        Text(com.example.onboardingui.network.LocaleManager.t("tracking_info"), fontWeight = FontWeight.Bold,
                                            fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_ON)
                                        Text(
                                            "${o.shipment.courier} • ${o.shipment.trackingNumber}",
                                            fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_SEC
                                        )
                                    }
                                }
                            }
                        }
                    }

                    // ── Shipping Address ──────────────────────────
                    item {
                        OtCard {
                            Row(verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                modifier = Modifier.padding(bottom = 12.dp)) {
                                Icon(Icons.Filled.LocationOn, null, tint = Color(0xFFE65100),
                                    modifier = Modifier.size(20.dp))
                                Text(com.example.onboardingui.network.LocaleManager.t("shipping_address"), fontWeight = FontWeight.Bold,
                                    fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, color = Color(0xFFE65100))
                            }
                            val a = o.shippingAddress
                            if (a.fullName.isNotEmpty())
                                Text(a.fullName, fontWeight = FontWeight.Bold,
                                    fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_ON)
                            Text(a.street, fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_ON)
                            Text(
                                buildString {
                                    append(a.city)
                                    if (a.province.isNotEmpty()) append(", ${a.province}")
                                    append(", ${a.country}")
                                },
                                fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_SEC
                            )
                            if (a.postalCode.isNotEmpty())
                                Text("Postal: ${a.postalCode}", fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_SEC)
                            if (a.phone.isNotEmpty()) {
                                Spacer(Modifier.height(4.dp))
                                Row(verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Icon(Icons.Filled.Phone, null, tint = OT_SEC,
                                        modifier = Modifier.size(14.dp))
                                    Text(a.phone, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_SEC)
                                }
                            }
                        }
                    }

                    // ── Payment Info ──────────────────────────────
                    item {
                        OtCard {
                            Row(verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                modifier = Modifier.padding(bottom = 12.dp)) {
                                Icon(Icons.Filled.Payments, null, tint = Color(0xFFE65100),
                                    modifier = Modifier.size(20.dp))
                                Text(com.example.onboardingui.network.LocaleManager.t("payment_info"), fontWeight = FontWeight.Bold,
                                    fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, color = Color(0xFFE65100))
                            }
                            Row(verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                Surface(
                                    shape = RoundedCornerShape(6.dp),
                                    color = OT_VAR
                                ) {
                                    Text(
                                        if (o.paymentMethod == "cod") "COD" else "CARD",
                                        fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold,
                                        color = OT_ON,
                                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                                    )
                                }
                                Column {
                                    Text(
                                        if (o.paymentMethod == "cod") com.example.onboardingui.network.LocaleManager.t("cash_on_delivery")
                                        else "Credit / Debit Card",
                                        fontWeight = FontWeight.Medium,
                                        fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_ON
                                    )
                                    Text(
                                        if (o.paymentMethod == "cod") com.example.onboardingui.network.LocaleManager.t("pay_when_order_arrives")
                                        else "Paid via Stripe",
                                        fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_SEC
                                    )
                                }
                            }
                            if (!o.couponCode.isNullOrEmpty()) {
                                Spacer(Modifier.height(8.dp))
                                Row(verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                    Icon(Icons.Filled.LocalOffer, null, tint = OT_GRN,
                                        modifier = Modifier.size(14.dp))
                                    Text("Coupon: ${o.couponCode}", fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_GRN,
                                        fontWeight = FontWeight.Medium)
                                }
                            }
                        }
                    }

                    // ── Order Items ───────────────────────────────
                    item {
                        Text(com.example.onboardingui.network.LocaleManager.t("order_summary") + " (${o.items.size} " + (if (o.items.size != 1) com.example.onboardingui.network.LocaleManager.t("items") else com.example.onboardingui.network.LocaleManager.t("item")) + ")",
                            fontWeight = FontWeight.Bold, fontSize = (18f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_ON)
                    }

                    items(o.items) { item ->
                        Surface(
                            shape = RoundedCornerShape(14.dp),
                            color = Color.White,
                            border = androidx.compose.foundation.BorderStroke(1.dp, OT_OUT.copy(0.4f)),
                            shadowElevation = 1.dp
                        ) {
                            Row(Modifier.fillMaxWidth().padding(12.dp),
                                horizontalArrangement = Arrangement.spacedBy(12.dp),
                                verticalAlignment = Alignment.Top) {
                                Box(
                                    Modifier.size(72.dp).clip(RoundedCornerShape(10.dp))
                                        .background(Color(0xFFFFF3E0))
                                ) {
                                    AsyncImage(
                                        ImageRequest.Builder(LocalContext.current)
                                            .data(item.imageUrl.ifEmpty { null })
                                            .crossfade(true).build(),
                                        contentDescription = item.title,
                                        modifier = Modifier.fillMaxSize(),
                                        contentScale = ContentScale.Crop
                                    )
                                }
                                Column(Modifier.weight(1f),
                                    verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Row(Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.SpaceBetween) {
                                        Text(item.title, fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp,
                                            fontWeight = FontWeight.SemiBold, color = OT_ON,
                                            maxLines = 2, overflow = TextOverflow.Ellipsis,
                                            modifier = Modifier.weight(1f))
                                        Text("${o.currency} ${String.format("%.0f", item.subtotal)}",
                                            fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold,
                                            color = Color(0xFFE65100))
                                    }
                                    if (item.sku.isNotEmpty())
                                        Text(item.sku, fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_SEC)
                                    Text(com.example.onboardingui.network.LocaleManager.t("qty") + ": ${item.quantity}", fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_SEC)
                                }
                            }
                        }
                    }

                    // ── Billing Summary ───────────────────────────
                    item {
                        Surface(
                            shape = RoundedCornerShape(14.dp),
                            color = OT_CONH
                        ) {
                            Column(Modifier.fillMaxWidth().padding(16.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                OtBillRow(com.example.onboardingui.network.LocaleManager.t("subtotal"),
                                    "${o.currency} ${String.format("%.0f", o.subtotal)}")
                                if (o.discountAmount > 0)
                                    OtBillRow("Discount",
                                        "- ${o.currency} ${String.format("%.0f", o.discountAmount)}",
                                        OT_ERR)
                                OtBillRow(
                                    com.example.onboardingui.network.LocaleManager.t("shipping"),
                                    if (o.shippingCost == 0.0) "FREE"
                                    else "${o.currency} ${String.format("%.0f", o.shippingCost)}",
                                    if (o.shippingCost == 0.0) OT_TER else OT_ON
                                )
                                OtBillRow(com.example.onboardingui.network.LocaleManager.t("tax"), "${o.currency} ${String.format("%.0f", o.taxAmount)}")
                                Divider(color = OT_OUT.copy(0.4f))
                                Row(Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween) {
                                    Text(com.example.onboardingui.network.LocaleManager.t("total"), fontWeight = FontWeight.Bold,
                                        fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, color = OT_ON)
                                    Text("${o.currency} ${String.format("%.0f", o.totalAmount)}",
                                        fontWeight = FontWeight.ExtraBold,
                                        fontSize = (18f * AccessibilityManager.fontSizeMultiplier).sp, color = Color(0xFFE65100))
                                }
                            }
                        }
                    }

                    // ── Actions ───────────────────────────────────
                    item {
                        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            // Contact Seller
                            Button(
                                onClick = {
                                    val sellerId = o.items.firstOrNull()?.sellerId ?: ""
                                    val sellerName = o.items.firstOrNull()?.sellerName ?: "Seller"
                                    if (sellerId.isNotEmpty()) {
                                        val firstItem = o.items.firstOrNull()
                                        val pTitle = firstItem?.title ?: ""
                                        val pImage = firstItem?.imageUrl ?: ""
                                        onChatSeller(sellerId, sellerName, orderId, o.status, pTitle, pImage)
                                    }
                                },
                                modifier = Modifier.fillMaxWidth().height(52.dp),
                                shape = RoundedCornerShape(14.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100))
                            ) {
                                Icon(Icons.Filled.Chat, null, tint = Color.White,
                                    modifier = Modifier.size(20.dp))
                                Spacer(Modifier.width(8.dp))
                                Text(com.example.onboardingui.network.LocaleManager.t("contact_seller"), color = Color.White,
                                    fontWeight = FontWeight.Bold, fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp)
                            }

                            // Cancel — only for new or confirmed
                            if (o.status == "new" || o.status == "confirmed") {
                                if (cancelling) {
                                    Box(Modifier.fillMaxWidth(), Alignment.Center) {
                                        CircularProgressIndicator(color = OT_ERR,
                                            modifier = Modifier.size(28.dp))
                                    }
                                } else {
                                    OutlinedButton(
                                        onClick = { showCancelDialog = true },
                                        modifier = Modifier.fillMaxWidth().height(52.dp),
                                        shape = RoundedCornerShape(14.dp),
                                        border = androidx.compose.foundation.BorderStroke(
                                            1.5.dp, OT_ERR)
                                    ) {
                                        Text(com.example.onboardingui.network.LocaleManager.t("cancel_order"), color = OT_ERR,
                                            fontWeight = FontWeight.Bold, fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp)
                                    }
                                }
                            }

                            // Return — only for delivered
                            if (o.status == "delivered") {
                                OutlinedButton(
                                    onClick = { /* TODO: return request */ },
                                    modifier = Modifier.fillMaxWidth().height(52.dp),
                                    shape = RoundedCornerShape(14.dp),
                                    border = androidx.compose.foundation.BorderStroke(
                                        1.5.dp, OT_P)
                                ) {
                                    Icon(Icons.Filled.Undo, null, tint = Color(0xFFE65100),
                                        modifier = Modifier.size(18.dp))
                                    Spacer(Modifier.width(8.dp))
                                    Text("Request Return", color = Color(0xFFE65100),
                                        fontWeight = FontWeight.Bold, fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp)
                                }
                            }
                        }
                    }

                    item { Spacer(Modifier.height(16.dp)) }
                }
            }
        }
    }
}

// ── Reusable composables ──────────────────────────────────────────
@Composable
fun OtCard(content: @Composable ColumnScope.() -> Unit) {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        color = Color.White,
        shadowElevation = 3.dp,
        
    ) {
        Column(Modifier.padding(16.dp), content = content)
    }
}

@Composable
fun OtBillRow(label: String, value: String, valueColor: Color = Color(0xFF1A1A1A)) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = AppColors.secondary())
        Text(value, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = valueColor, fontWeight = FontWeight.Medium)
    }
}

@Composable
fun OtTimelineStep(step: TimelineStep, isLast: Boolean) {
    val P = Color(0xFFE65100)
    val SEC = AppColors.secondary()
    val OUT = Color(0xFFDEC1AF)

    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            // Circle
            Box(
                modifier = Modifier
                    .size(36.dp)
                    .clip(CircleShape)
                    .background(
                        when {
                            step.isDone -> P
                            step.isCurrent -> P.copy(alpha = 0.2f)
                            else -> OUT.copy(0.3f)
                        }
                    )
                    .then(
                        if (step.isCurrent && !step.isDone)
                            Modifier.border(2.dp, P, CircleShape) else Modifier
                    ),
                contentAlignment = Alignment.Center
            ) {
                Icon(
                    step.icon, null,
                    tint = when {
                        step.isDone -> Color.White
                        step.isCurrent -> P
                        else -> OUT
                    },
                    modifier = Modifier.size(18.dp)
                )
            }
            // Connector line
            if (!isLast) {
                Box(
                    Modifier.width(2.dp).height(32.dp)
                        .background(if (step.isDone) P else OUT.copy(0.4f))
                )
            }
        }

        Column(Modifier.weight(1f).padding(bottom = if (isLast) 0.dp else 8.dp)) {
            Text(
                step.label,
                fontWeight = if (step.isDone || step.isCurrent) FontWeight.Bold else FontWeight.Normal,
                fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp,
                color = when {
                    step.isDone || step.isCurrent -> P
                    else -> SEC
                }
            )
            if (!step.timestamp.isNullOrEmpty()) {
                Text(step.timestamp, fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = SEC)
            }
            if (!step.extra.isNullOrEmpty()) {
                Spacer(Modifier.height(4.dp))
                Surface(shape = RoundedCornerShape(8.dp), color = Color(0xFFFFF3E0)) {
                    Text(step.extra, fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp, color = P, fontWeight = FontWeight.Medium,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp))
                }
            }

        }
    }
}
