package com.example.onboardingui.ui.screens
import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.ui.theme.AppTheme
import com.example.onboardingui.network.AppColors
import com.example.onboardingui.ui.components.OrderListSkeleton


import com.example.onboardingui.AppConfig
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.indication
import androidx.compose.material.ripple.rememberRipple
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import kotlinx.coroutines.launch
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.material3.pulltorefresh.rememberPullToRefreshState
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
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


private val Pp get() = Color(0xFFE65100)
private val PPc get() = Color(0xFFE65100)
private val PBg get() = Color(0xFFF5F5F5)
private val PCh  = Color(0xFFFFF3E0)
private val POn get() = Color(0xFF1A1A1A)
private val PSec = Color(0xFF757575)
private val POut = Color(0xFFE0E0E0)
private val PGrn = Color(0xFF2E7D32)
private val PErr get() = Color(0xFFB00020)
private val PBlu = Color(0xFF1565C0)
private val PTel = Color(0xFF00639C)

private data class OlOrder(
    val id: String,
    val status: String,
    val totalAmount: Double,
    val currency: String,
    val itemCount: Int,
    val firstImage: String,
    val firstTitle: String,
    val createdAt: String?,
    val deliveredAt: String?,
    val cancelledAt: String?
)

private fun tabFor(s: String) = when(s) { "delivered" -> 1; "cancelled" -> 2; else -> 0 }
private fun sLabel(s: String) = when(s) {
    "new"->com.example.onboardingui.network.LocaleManager.t("placed"); "confirmed"->com.example.onboardingui.network.LocaleManager.t("confirmed"); "processing"->com.example.onboardingui.network.LocaleManager.t("processing")
    "shipped"->com.example.onboardingui.network.LocaleManager.t("shipped"); "delivered"->com.example.onboardingui.network.LocaleManager.t("delivered"); "cancelled"->com.example.onboardingui.network.LocaleManager.t("cancelled")
    else -> s.replaceFirstChar{it.uppercase()}
}
private fun sColor(s: String) = when(s) {
    "new","confirmed" -> PBlu; "processing" -> Color(0xFFE65100)
    "shipped" -> PTel; "delivered" -> PGrn; "cancelled" -> PErr; else -> PSec
}
private fun fmtDate(iso: String?): String {
    if (iso.isNullOrEmpty()) return ""
    return try {
        val sdf = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.getDefault())
        sdf.timeZone = TimeZone.getTimeZone("UTC")
        val d = sdf.parse(iso.substringBefore(".")) ?: return ""
        SimpleDateFormat("MMM dd, yyyy", Locale.getDefault()).format(d)
    } catch(e: Exception) { "" }
}

private suspend fun fetchOrders(baseUrl: String, token: String): List<OlOrder> =
    withContext(Dispatchers.IO) {
        try {
            val c = URL("$baseUrl/api/v1/orders/").openConnection() as HttpURLConnection
            c.requestMethod = "GET"; c.connectTimeout = 12000; c.readTimeout = 12000
            c.setRequestProperty("Authorization", "Bearer $token")
            if (c.responseCode != 200) return@withContext emptyList()
            val json = JSONObject(c.inputStream.bufferedReader().readText())
            val data = json.opt("data")
            val arr = when {
                data is org.json.JSONArray -> data
                data is JSONObject -> data.optJSONArray("results") ?: data.optJSONArray("items")
                else -> null
            } ?: return@withContext emptyList()
            buildList {
                for (i in 0 until arr.length()) {
                    val o = arr.getJSONObject(i)
                    val items = o.optJSONArray("items")
                    val snap = items?.optJSONObject(0)?.optJSONObject("product_snapshot")
                    add(OlOrder(
                        id = o.optString("id"),
                        status = o.optString("status","new"),
                        totalAmount = o.optString("total_amount","0").toDoubleOrNull() ?: 0.0,
                        currency = o.optString("currency","PKR"),
                        itemCount = items?.length() ?: 0,
                        firstImage = snap?.optString("image_url","") ?: "",
                        firstTitle = snap?.optString("title","Order") ?: "Order",
                        createdAt = o.optString("created_at").takeIf { it.isNotEmpty() && it != "null" },
                        deliveredAt = o.optString("delivered_at").takeIf { it.isNotEmpty() && it != "null" },
                        cancelledAt = o.optString("cancelled_at").takeIf { it.isNotEmpty() && it != "null" }
                    ))
                }
            }
        } catch(e: Exception) { emptyList() }
    }

@Composable
@OptIn(ExperimentalMaterial3Api::class)
fun OrdersListScreen(
    token: String = "",
    initialTab: Int = 0,
    baseUrl: String = AppConfig.BASE_URL,
    onBack: () -> Unit = {},
    onLogout: () -> Unit = {},
    onSuccess: () -> Unit = {},
    onSaved: () -> Unit = {},
    onProductClick: (String) -> Unit = {},
    onOrderClick: (String) -> Unit = {},
    onAddProduct: () -> Unit = {},
    onKycClick: () -> Unit = {},
    onTrackOrder: (String, Int) -> Unit = { _, _ -> },
    onContinueShopping: () -> Unit = {},
    onCheckout: (String) -> Unit = {},
    onAddToCart: () -> Unit = {},
    onBuyNow: () -> Unit = {},
    onOrderPlaced: (String) -> Unit = {},
    productId: String = "",
    orderId: String = "",
    cartTotal: String = ""
) {
    val tabs = listOf(com.example.onboardingui.network.LocaleManager.t("active"), com.example.onboardingui.network.LocaleManager.t("completed"), com.example.onboardingui.network.LocaleManager.t("cancelled"))
    var selectedTab by remember { mutableStateOf(initialTab) }
    var orders by remember { mutableStateOf<List<OlOrder>>(emptyList()) }
    var loading by remember { mutableStateOf(true) }
    var isRefreshing by remember { mutableStateOf(false) }
    val scope        = rememberCoroutineScope()

    suspend fun loadData() {
        orders = fetchOrders(baseUrl, token)
        loading = false
        isRefreshing = false
    }


    LaunchedEffect(Unit) { loadData() }

    val activeOrders    = orders.filter { tabFor(it.status) == 0 }
    val completedOrders = orders.filter { tabFor(it.status) == 1 }
    val cancelledOrders = orders.filter { tabFor(it.status) == 2 }
    val grouped = listOf(activeOrders, completedOrders, cancelledOrders)

    Scaffold(
        containerColor = PBg,
        topBar = {
            Surface(color = Color.White, shadowElevation = 1.dp) {
                Column {
                    Row(
                        Modifier.fillMaxWidth().statusBarsPadding()
                            .padding(horizontal = 16.dp, vertical = 14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            Box(
                                Modifier.size(36.dp).clip(CircleShape)
                                    .background(PCh)
                                    .clickable { onBack() },
                                contentAlignment = Alignment.Center
                            ) {
                                Icon(Icons.Filled.ArrowBack, com.example.onboardingui.network.LocaleManager.t("back"), tint = Pp,
                                    modifier = Modifier.size(18.dp))
                            }
                            Column {
                                Text(com.example.onboardingui.network.LocaleManager.t("my_orders"), fontWeight = FontWeight.Bold,
                                    fontSize = (20f * AccessibilityManager.fontSizeMultiplier).sp, color = POn)
                                Text(com.example.onboardingui.network.LocaleManager.t("track_purchases"),
                                    fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = PSec)
                            }
                        }
                        Box(Modifier.size(38.dp).clip(CircleShape).background(PCh),
                            contentAlignment = Alignment.Center) {
                            Icon(Icons.Filled.Person, null, tint = Pp,
                                modifier = Modifier.size(20.dp))
                        }
                    }
                    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
                        tabs.forEachIndexed { idx, label ->
                            val sel = selectedTab == idx
                            val cnt = grouped[idx].size
                            val tabColor by animateColorAsState(
                                targetValue = if (sel) Pp else PSec,
                                animationSpec = tween(200), label = ""
                            )
                            val indicatorAlpha by animateFloatAsState(
                                targetValue = if (sel) 1f else 0f,
                                animationSpec = spring(stiffness = Spring.StiffnessMediumLow), label = ""
                            )
                            Column(
                                Modifier.weight(1f)
                                    .clickable(indication = null, interactionSource = remember { MutableInteractionSource() }) { selectedTab = idx }
                                    .padding(bottom = 0.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                Row(verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Text(label,
                                        fontWeight = if (sel) FontWeight.Bold else FontWeight.Normal,
                                        fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp,
                                        color = if (sel) Pp else PSec)
                                    if (cnt > 0) {
                                        Surface(shape = CircleShape,
                                            color = if (sel) Pp else Color(0xFFEEEEEE)) {
                                            Text(cnt.toString(), fontSize = (10f * AccessibilityManager.fontSizeMultiplier).sp,
                                                fontWeight = FontWeight.Bold,
                                                color = if (sel) Color.White else PSec,
                                                modifier = Modifier.padding(horizontal = 5.dp, vertical = 1.dp))
                                        }
                                    }
                                }
                                Box(Modifier.fillMaxWidth().height(2.dp).padding(horizontal = 12.dp).background(
                                    Pp.copy(alpha = indicatorAlpha), RoundedCornerShape(1.dp)))
                            }
                        }
                    }
                    Divider(color = Color(0xFFEEEEEE))
                }
            }
        }
    ) { pad ->
        if (loading) { OrderListSkeleton() } else if (grouped[selectedTab].isEmpty()) {
            Box(Modifier.fillMaxSize().padding(pad), Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Icon(Icons.Filled.ShoppingBag, null, tint = POut,
                        modifier = Modifier.size(56.dp))
                    Text("No ${tabs[selectedTab]} Orders",
                        fontWeight = FontWeight.SemiBold, fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, color = PSec)
                    Text("Your ${tabs[selectedTab].lowercase()} orders will show here",
                        fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = POut)
                    if (selectedTab == 0)
                        Button(onClick = onContinueShopping,
                            colors = ButtonDefaults.buttonColors(containerColor = Pp),
                            shape = RoundedCornerShape(10.dp)) {
                            Text(com.example.onboardingui.network.LocaleManager.t("shop_now"), color = Color.White, fontWeight = FontWeight.Bold)
                        }
                }
            }
        } else {
            PullToRefreshBox(
                isRefreshing = isRefreshing,
                onRefresh = { isRefreshing = true; scope.launch { loadData() } },
                modifier = Modifier.fillMaxSize()
            ) {
                LazyColumn(
                    Modifier.fillMaxSize().padding(pad),
                    contentPadding = PaddingValues(vertical = 10.dp),
                    verticalArrangement = Arrangement.spacedBy(1.dp)
                ) {
                    items(grouped[selectedTab]) { order ->
                        CompactOrderCard(
                            order = order,
                            onTrack = { onTrackOrder(order.id, selectedTab) },
                            onBuyAgain = onContinueShopping
                        )
                    }
                    item { Spacer(Modifier.height(16.dp)) }
                }
            }
        }
    }
}

@Composable
private fun CompactOrderCard(order: OlOrder, onTrack: () -> Unit, onBuyAgain: () -> Unit) {
    val isDelivered = order.status == "delivered"
    val isCancelled = order.status == "cancelled"
    val sc = sColor(order.status)

    Surface(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 3.dp),
        shape = RoundedCornerShape(14.dp),
        color = Color.White,
        shadowElevation = 1.dp,
        border = androidx.compose.foundation.BorderStroke(0.5.dp, Color(0xFFEEEEEE))
    ) {
        Row(
            Modifier.fillMaxWidth().padding(10.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.Top
        ) {
            Box(
                Modifier.size(68.dp).clip(RoundedCornerShape(8.dp))
                    .background(Color(0xFFF5F5F5))
            ) {
                if (order.firstImage.isNotEmpty()) {
                    AsyncImage(
                        model = ImageRequest.Builder(LocalContext.current)
                            .data(order.firstImage).crossfade(true).build(),
                        contentDescription = null,
                        modifier = Modifier.fillMaxSize(),
                        contentScale = ContentScale.Crop
                    )
                } else {
                    Box(Modifier.fillMaxSize(), Alignment.Center) {
                        Icon(Icons.Filled.Image, null, tint = POut,
                            modifier = Modifier.size(32.dp))
                    }
                }
            }

            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Row(Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically) {
                    Text("Order #${order.id.takeLast(5).uppercase()}",
                        fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp, color = PSec)
                    Surface(shape = RoundedCornerShape(6.dp), color = sc.copy(0.1f)) {
                        Text(sLabel(order.status), fontSize = (10f * AccessibilityManager.fontSizeMultiplier).sp,
                            fontWeight = FontWeight.Bold, color = sc,
                            modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp))
                    }
                }

                Text(order.firstTitle, fontWeight = FontWeight.SemiBold,
                    fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, color = POn,
                    maxLines = 2, overflow = TextOverflow.Ellipsis)

                val dateStr = if (isDelivered && order.deliveredAt != null)
                    "Delivered ${fmtDate(order.deliveredAt)}"
                else if (order.createdAt != null) "Ordered ${fmtDate(order.createdAt)}"
                else ""
                if (dateStr.isNotEmpty())
                    Text(dateStr, fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp, color = PSec)

                Text("${order.itemCount} item${if(order.itemCount!=1)"s" else ""} • ${order.currency} ${String.format("%.0f", order.totalAmount)}",
                    fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = POn, fontWeight = FontWeight.Medium)

                Spacer(Modifier.height(4.dp))

                when {
                    isCancelled -> Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            Icon(Icons.Filled.Cancel, null, tint = PErr,
                                modifier = Modifier.size(13.dp))
                            Text(com.example.onboardingui.network.LocaleManager.t("order_cancelled"), fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = PErr,
                                fontWeight = FontWeight.Medium)
                        }
                        val cancelDate = fmtDate(order.cancelledAt)
                        if (cancelDate.isNotEmpty())
                            Text("Cancelled on $cancelDate", fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp, color = PSec)
                        Button(
                            onClick = onTrack,
                            modifier = Modifier.fillMaxWidth().height(34.dp),
                            shape = RoundedCornerShape(8.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF757575)),
                            elevation = ButtonDefaults.buttonElevation(0.dp, 0.dp),
                            contentPadding = PaddingValues(horizontal = 12.dp)
                        ) {
                            Icon(Icons.Filled.Info, null, tint = Color.White,
                                modifier = Modifier.size(14.dp))
                            Spacer(Modifier.width(5.dp))
                            Text(com.example.onboardingui.network.LocaleManager.t("view_details"), color = Color.White, fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp,
                                fontWeight = FontWeight.SemiBold)
                        }
                    }
                    isDelivered -> Row(Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(
                            onClick = onTrack,
                            modifier = Modifier.weight(1f).height(34.dp),
                            shape = RoundedCornerShape(50.dp),
                            border = androidx.compose.foundation.BorderStroke(1.dp, Pp),
                            contentPadding = PaddingValues(horizontal = 8.dp)
                        ) {
                            Text(com.example.onboardingui.network.LocaleManager.t("details"), color = Pp, fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp,
                                fontWeight = FontWeight.SemiBold)
                        }
                        Button(
                            onClick = onBuyAgain,
                            modifier = Modifier.weight(1f).height(34.dp),
                            shape = RoundedCornerShape(50.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = Pp),
                            elevation = ButtonDefaults.buttonElevation(0.dp, 0.dp),
                            contentPadding = PaddingValues(horizontal = 8.dp)
                        ) {
                            Text(com.example.onboardingui.network.LocaleManager.t("buy_again"), color = Color.White, fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp,
                                fontWeight = FontWeight.SemiBold)
                        }
                    }
                    else -> Button(
                        onClick = onTrack,
                        modifier = Modifier.fillMaxWidth().height(34.dp),
                        shape = RoundedCornerShape(50.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = Pp),
                        elevation = ButtonDefaults.buttonElevation(defaultElevation = 0.dp, pressedElevation = 0.dp),
                        contentPadding = PaddingValues(horizontal = 12.dp)
                    ) {
                        Icon(Icons.Filled.LocalShipping, null, tint = Color.White,
                            modifier = Modifier.size(14.dp))
                        Spacer(Modifier.width(5.dp))
                        Text(com.example.onboardingui.network.LocaleManager.t("track_order"), color = Color.White, fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp,
                            fontWeight = FontWeight.SemiBold)
                    }
                }
            }
        }
    }
}
