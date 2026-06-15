package com.example.onboardingui.ui.screens
import com.example.onboardingui.network.AccessibilityManager
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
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
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import androidx.compose.ui.platform.LocalContext
import com.example.onboardingui.model.NotificationItem
import com.example.onboardingui.network.TokenManager
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.*

private val ORANGE   = Color(0xFFE65100)
private val ORANGE_D = Color(0xFFBF360C)
private val ORANGE_M = Color(0xFFFFE0B2)
private val ORANGE_L = Color(0xFFFFF3E0)
private val BG       = Color(0xFFF2F2F2)
private val BASE_URL = "https://rinsing-corsage-astonish.ngrok-free.dev"

private data class FlashProduct(
    val id: String, val title: String, val price: String,
    val discountPct: String, val imageUrl: String?
)

private data class NStyle(
    val icon: ImageVector, val iconBg: Color, val iconTint: Color,
    val accent: Color, val tab: String, val action: String? = null
)

private fun nStyle(type: String?, tr: Map<String, String> = com.example.onboardingui.network.LocaleManager.translations): NStyle {
    fun t(k: String) = tr[k] ?: k
    return when (type) {
    "ORDER_PLACED"       -> NStyle(Icons.Filled.ShoppingBag,         Color(0xFFDEEAFF), Color(0xFF1565C0), Color(0xFF1565C0), t("orders"), t("view_order"))
    "ORDER_CONFIRMED"    -> NStyle(Icons.Filled.CheckCircle,          Color(0xFFD6F5E3), Color(0xFF1B5E20), Color(0xFF1B5E20), t("orders"), t("view_order"))
    "ORDER_SHIPPED"      -> NStyle(Icons.Filled.LocalShipping,        Color(0xFFEDE7F6), Color(0xFF6A1B9A), Color(0xFF6A1B9A), t("orders"), t("track_order"))
    "ORDER_DELIVERED"    -> NStyle(Icons.Filled.Inventory,            Color(0xFFD6F5E3), Color(0xFF1B5E20), Color(0xFF1B5E20), t("orders"), t("view_order"))
    "ORDER_CANCELLED"    -> NStyle(Icons.Filled.Cancel,               Color(0xFFFFE5E5), Color(0xFFB71C1C), Color(0xFFB71C1C), t("orders"))
    "RETURN_REQUESTED"   -> NStyle(Icons.Filled.AssignmentReturn,     Color(0xFFFFF0E0), ORANGE,            ORANGE,            t("orders"), t("view_return"))
    "REFUND_PROCESSED"   -> NStyle(Icons.Filled.AccountBalanceWallet, Color(0xFFD0F5F0), Color(0xFF004D40), Color(0xFF00695C), t("orders"), t("view_order"))
    "LOW_STOCK_ALERT"    -> NStyle(Icons.Filled.Warning,              Color(0xFFFFF0E0), ORANGE,            ORANGE,            t("system"))
    "PAYOUT_PROCESSED"   -> NStyle(Icons.Filled.Payments,             Color(0xFFD0F5F0), Color(0xFF004D40), Color(0xFF00695C), t("system"))
    "KYC_APPROVED"       -> NStyle(Icons.Filled.VerifiedUser,         Color(0xFFD6F5E3), Color(0xFF1B5E20), Color(0xFF1B5E20), t("system"))
    "KYC_REJECTED"       -> NStyle(Icons.Filled.GppBad,               Color(0xFFFFE5E5), Color(0xFFB71C1C), Color(0xFFB71C1C), t("system"))
    "REVIEW_REPLY"       -> NStyle(Icons.Filled.Reviews,              Color(0xFFDEEAFF), Color(0xFF1565C0), Color(0xFF1565C0), t("system"), t("view_review"))
    "PROMO_ANNOUNCEMENT" -> NStyle(Icons.Filled.LocalOffer,           Color(0xFFFFE4F0), Color(0xFF880E4F), Color(0xFFAD1457), t("promos"))
    else                 -> NStyle(Icons.Filled.Notifications,        Color(0xFFF0F0F0), Color(0xFF757575), Color(0xFF9E9E9E), t("system"))
    }
}

// Notification type -> title key mapping (uses existing backend keys)
private fun notifTitleKey(type: String?): String = when (type) {
    "ORDER_PLACED"       -> "order_placed"
    "ORDER_CONFIRMED"    -> "order_confirmed"
    "ORDER_SHIPPED"      -> "order_shipped"
    "ORDER_DELIVERED"    -> "order_delivered"
    "ORDER_CANCELLED"    -> "order_cancelled"
    "RETURN_REQUESTED"   -> "return_order"
    "REFUND_PROCESSED"   -> "refund_processed"
    "LOW_STOCK_ALERT"    -> "low_stock_alert"
    "PAYOUT_PROCESSED"   -> "payout_processed"
    "KYC_APPROVED"       -> "kyc_approved"
    "KYC_REJECTED"       -> "kyc_rejected"
    "REVIEW_REPLY"       -> "review_reply"
    "PROMO_ANNOUNCEMENT" -> "promo_announcement"
    else                 -> ""
}

private fun fmtTime(iso: String): String {
    return try {
        val fmts = listOf("yyyy-MM-dd'T'HH:mm:ss.SSSSSS'Z'","yyyy-MM-dd'T'HH:mm:ss'Z'","yyyy-MM-dd'T'HH:mm:ss.SSS'Z'")
        var d: Date? = null
        for (f in fmts) { try { val s = SimpleDateFormat(f, Locale.getDefault()).also { it.timeZone = TimeZone.getTimeZone("UTC") }; d = s.parse(iso); if (d != null) break } catch (_: Exception) {} }
        if (d == null) return iso
        val diff = (Date().time - d.time) / 1000
        when {
            diff < 60      -> com.example.onboardingui.network.LocaleManager.t("just_now")
            diff < 3600    -> "${diff/60}m ago"
            diff < 86400   -> "${diff/3600}h ago"
            diff < 172800  -> com.example.onboardingui.network.LocaleManager.t("yesterday")
            diff < 604800  -> "${diff/86400}d ago"
            else           -> com.example.onboardingui.network.LocaleManager.t("last_week")
        }
    } catch (_: Exception) { iso }
}

private suspend fun fetchNotifs(token: String): Pair<List<NotificationItem>, Int> =
    withContext(Dispatchers.IO) {
        try {
            val c = URL("$BASE_URL/api/v1/notifications/").openConnection() as HttpURLConnection
            c.setRequestProperty("Authorization", "Bearer $token")
            c.connectTimeout = 8000; c.readTimeout = 8000
            if (c.responseCode == 200) {
                val j = JSONObject(c.inputStream.bufferedReader().readText())
                val d = j.optJSONObject("data")
                val arr = d?.optJSONArray("items")
                val list = mutableListOf<NotificationItem>()
                if (arr != null) for (i in 0 until arr.length()) {
                    val o = arr.getJSONObject(i)
                    list.add(NotificationItem(o.optInt("id"), o.optString("type"), o.optString("title"), o.optString("body"), o.optBoolean("is_read", false), o.optString("deep_link"), o.optString("image_url").takeIf { it.isNotEmpty() }, o.optString("created_at")))
                }
                Pair(list, d?.optInt("unread_count", 0) ?: 0)
            } else Pair(emptyList(), 0)
        } catch (_: Exception) { Pair(emptyList(), 0) }
    }

private suspend fun fetchFlashProducts(token: String): List<FlashProduct> =
    withContext(Dispatchers.IO) {
        try {
            val c = URL("$BASE_URL/api/v1/products/?on_sale=true&page_size=10").openConnection() as HttpURLConnection
            c.connectTimeout = 8000; c.readTimeout = 8000
            c.setRequestProperty("Authorization", "Bearer $token")
            if (c.responseCode == 200) {
                val arr = JSONObject(c.inputStream.bufferedReader().readText()).optJSONArray("data") ?: return@withContext emptyList()
                (0 until arr.length()).map {
                    val p = arr.getJSONObject(it)
                    val imgs = p.optJSONArray("images")
                    val img = if (imgs != null && imgs.length() > 0) imgs.getJSONObject(0).optString("url") else p.optString("primary_image").takeIf { s -> s.isNotEmpty() && s != "null" }
                    FlashProduct(p.optString("id"), p.optString("title"), p.optString("current_price"), p.optString("discount_pct"), img)
                }
            } else emptyList()
        } catch (_: Exception) { emptyList() }
    }

private suspend fun markAll(token: String) = withContext(Dispatchers.IO) {
    try { val c = URL("$BASE_URL/api/v1/notifications/read-all/").openConnection() as HttpURLConnection; c.requestMethod="POST"; c.setRequestProperty("Authorization","Bearer $token"); c.setRequestProperty("Content-Type","application/json"); c.doOutput=true; c.outputStream.write("{}".toByteArray()); c.responseCode } catch (_: Exception) { -1 }
}

private suspend fun markOne(token: String, id: Int) = withContext(Dispatchers.IO) {
    try { val c = URL("$BASE_URL/api/v1/notifications/$id/read/").openConnection() as HttpURLConnection; c.requestMethod="PATCH"; c.setRequestProperty("Authorization","Bearer $token"); c.setRequestProperty("Content-Type","application/json"); c.doOutput=true; c.outputStream.write("{}".toByteArray()); c.responseCode } catch (_: Exception) { -1 }
}

@Composable
fun NotificationsScreen(
    onBack: () -> Unit = {}, onLogout: () -> Unit = {}, onSuccess: () -> Unit = {},
    onSaved: () -> Unit = {}, onProductClick: (String) -> Unit = {}, onOrderClick: (String) -> Unit = {},
    onAddProduct: () -> Unit = {}, onKycClick: () -> Unit = {}, onTrackOrder: (String) -> Unit = {},
    onContinueShopping: () -> Unit = {}, onCheckout: (String) -> Unit = {}, onAddToCart: () -> Unit = {},
    onBuyNow: () -> Unit = {}, onBuyNowDirect: (String) -> Unit = {}, onOrderPlaced: (String) -> Unit = {},
    productId: String = "", orderId: String = "", cartTotal: String = ""
) {
    val scope = rememberCoroutineScope()
    val token = remember { TokenManager.getToken() ?: "" }
    var notifs       by remember { mutableStateOf<List<NotificationItem>>(emptyList()) }
    var flashProducts by remember { mutableStateOf<List<FlashProduct>>(emptyList()) }
    var unread       by remember { mutableStateOf(0) }
    var loading      by remember { mutableStateOf(true) }
    var refreshing   by remember { mutableStateOf(false) }
    var tab          by remember { mutableStateOf(com.example.onboardingui.network.LocaleManager.t("all")) }
    val tabs = listOf(com.example.onboardingui.network.LocaleManager.t("all"), com.example.onboardingui.network.LocaleManager.t("orders"), com.example.onboardingui.network.LocaleManager.t("promos"), com.example.onboardingui.network.LocaleManager.t("system"))

    LaunchedEffect(token) {
        loading = true
        val (l, u) = fetchNotifs(token)
        notifs = l; unread = u
        flashProducts = fetchFlashProducts(token)
        loading = false
    }

    suspend fun doRefresh() {
        refreshing = true
        val (l, u) = fetchNotifs(token)
        notifs = l; unread = u
        flashProducts = fetchFlashProducts(token)
        refreshing = false
    }

    val tr = com.example.onboardingui.network.LocaleManager.translations
    val filtered = if (tab == com.example.onboardingui.network.LocaleManager.t("all")) notifs else notifs.filter { nStyle(it.type, tr).tab == tab }

    Column(Modifier.fillMaxSize().background(BG)) {
        // TopBar
        Box(
            Modifier.fillMaxWidth()
                .background(androidx.compose.ui.graphics.Brush.horizontalGradient(listOf(ORANGE_D, ORANGE, ORANGE_M)))
                .statusBarsPadding()
                .padding(horizontal = 4.dp, vertical = 8.dp)
        ) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onBack) {
                    Icon(Icons.Filled.ArrowBack, null, tint = Color.White)
                }
                Text(com.example.onboardingui.network.LocaleManager.t("notifications"), fontWeight = FontWeight.Bold,
                    fontSize = (20f * AccessibilityManager.fontSizeMultiplier).sp,
                    color = Color.White, modifier = Modifier.weight(1f))
                if (unread > 0) {
                    Text(com.example.onboardingui.network.LocaleManager.t("mark_all_read"), color = Color.White,
                        fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.clickable {
                            scope.launch { markAll(token); notifs = notifs.map { it.copy(isRead = true) }; unread = 0 }
                        }.padding(end = 8.dp))
                }
            }
        }

        if (loading) {
            Box(Modifier.fillMaxSize(), Alignment.Center) {
                CircularProgressIndicator(color = ORANGE, strokeWidth = 2.dp)
            }
        } else {
            @OptIn(ExperimentalMaterial3Api::class)
            PullToRefreshBox(
                isRefreshing = refreshing,
                onRefresh = { scope.launch { doRefresh() } },
                modifier = Modifier.fillMaxSize()
            ) {
                LazyColumn(Modifier.fillMaxSize()) {

                    // Hot Deals section
                    if (flashProducts.isNotEmpty()) {
                        item {
                            Column(Modifier.background(Color.White).padding(bottom = 8.dp)) {
                                Row(
                                    Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Icon(Icons.Filled.LocalOffer, null, tint = ORANGE, modifier = Modifier.size(20.dp))
                                        Text(com.example.onboardingui.network.LocaleManager.t("hot_deals"), fontWeight = FontWeight.ExtraBold,
                                            fontSize = 15.sp, color = Color(0xFF1A1A1A),
                                            letterSpacing = 1.sp)
                                    }
                                    Surface(shape = RoundedCornerShape(20.dp), color = ORANGE_L,
                                        modifier = Modifier.clickable { onBuyNow() }) {
                                        Row(Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                                            verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                                            Text(com.example.onboardingui.network.LocaleManager.t("view_all"), color = ORANGE, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                                            Icon(Icons.Filled.ArrowForward, null, tint = ORANGE, modifier = Modifier.size(12.dp))
                                        }
                                    }
                                }
                                LazyRow(
                                    contentPadding = PaddingValues(horizontal = 12.dp),
                                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                                ) {
                                    items(flashProducts) { p ->
                                        FlashProductCard(p, onProductClick,
                                            onBuyNow = { id, price -> onBuyNowDirect(id) })
                                    }
                                }
                                Spacer(Modifier.height(12.dp))
                            }
                        }
                    }

                    // Tabs - orange border pill style
                    item {
                        androidx.compose.foundation.lazy.LazyRow(
                            Modifier.fillMaxWidth().background(Color.White),
                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
                            horizontalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            items(tabs) { t ->
                                val selected = tab == t
                                Box(
                                    modifier = Modifier
                                        .clip(RoundedCornerShape(20.dp))
                                        .background(if (selected) ORANGE else Color.Transparent)
                                        .border(1.dp, ORANGE, RoundedCornerShape(20.dp))
                                        .clickable { tab = t }
                                        .padding(horizontal = 16.dp, vertical = 8.dp)
                                ) {
                                    Text(t,
                                        fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp,
                                        fontWeight = FontWeight.Medium,
                                        color = if (selected) Color.White else ORANGE)
                                }
                            }
                        }
                        Spacer(Modifier.height(4.dp))
                    }

                    // Notifications
                    if (filtered.isEmpty()) {
                        item {
                            Box(Modifier.fillMaxWidth().height(300.dp), Alignment.Center) {
                                Column(horizontalAlignment = Alignment.CenterHorizontally,
                                    verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Icon(Icons.Filled.NotificationsNone, null,
                                        Modifier.size(72.dp), tint = Color(0xFFCCCCCC))
                                    Text(com.example.onboardingui.network.LocaleManager.t("no_notifications"), color = Color(0xFF9E9E9E),
                                        fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp)
                                }
                            }
                        }
                    } else {
                        items(filtered, key = { it.id }) { n ->
                            NCard(n = n,
                                onOrderClick = onOrderClick,
                                onTrackOrder = onTrackOrder,
                                onOfferClick = onContinueShopping,
                                onTap = {
                                    if (!n.isRead) scope.launch {
                                        markOne(token, n.id)
                                        notifs = notifs.map { if (it.id == n.id) it.copy(isRead = true) else it }
                                        unread = maxOf(0, unread - 1)
                                    }
                                })
                            Spacer(Modifier.height(4.dp))
                        }
                        item { Spacer(Modifier.height(16.dp)) }
                    }
                }
            }
        }
    }
}

@Composable
private fun FlashProductCard(p: FlashProduct, onProductClick: (String) -> Unit, onBuyNow: (String, Double) -> Unit = { _, _ -> }) {
    val disc = p.discountPct.toDoubleOrNull()?.toInt() ?: 0
    val price = p.price.toDoubleOrNull()?.toLong() ?: 0
    val priceDouble = p.price.toDoubleOrNull() ?: 0.0
    Card(
        modifier = Modifier.width(150.dp).clickable { onProductClick(p.id) },
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White),
        elevation = CardDefaults.cardElevation(3.dp)
    ) {
        Box {
            AsyncImage(
                ImageRequest.Builder(LocalContext.current).data(p.imageUrl).crossfade(true).build(),
                null,
                modifier = Modifier.fillMaxWidth().height(130.dp)
                    .clip(RoundedCornerShape(topStart = 14.dp, topEnd = 14.dp))
                    .background(ORANGE_L),
                contentScale = ContentScale.Crop
            )
            if (disc > 0) {
                Surface(
                    shape = RoundedCornerShape(bottomEnd = 10.dp),
                    color = ORANGE,
                    modifier = Modifier.align(Alignment.TopStart)
                ) {
                    Text("-$disc%", color = Color.White, fontSize = 12.sp,
                        fontWeight = FontWeight.ExtraBold,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp))
                }
            }
        }
        Column(Modifier.padding(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text("PKR $price", color = ORANGE, fontWeight = FontWeight.ExtraBold, fontSize = 14.sp)
            Text(p.title, fontSize = 11.sp, color = Color(0xFF1A1A1A),
                maxLines = 2, overflow = TextOverflow.Ellipsis, lineHeight = 15.sp)
            Surface(
                shape = RoundedCornerShape(8.dp),
                color = ORANGE,
                modifier = Modifier.fillMaxWidth().clickable { onBuyNow(p.id, priceDouble) }
            ) {
                Text(com.example.onboardingui.network.LocaleManager.t("buy_now"), color = Color.White, fontSize = 11.sp,
                    fontWeight = FontWeight.Bold,
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                    modifier = Modifier.padding(vertical = 6.dp))
            }
        }
    }
}

@Composable
private fun NCard(n: NotificationItem, onTap: () -> Unit, onOrderClick: (String) -> Unit = {}, onTrackOrder: (String) -> Unit = {}, onOfferClick: () -> Unit = {}) {
    val s = nStyle(n.type)
    val deepLink = n.deepLink ?: ""
    val oid = when {
        deepLink.contains("/track") -> deepLink.substringAfterLast("orders/").substringBefore("/track")
        deepLink.contains("orders/") -> deepLink.substringAfterLast("orders/").substringBefore("/").trimEnd('/')
        else -> ""
    }
    val orderTypes = listOf("ORDER_PLACED","ORDER_CONFIRMED","ORDER_SHIPPED","ORDER_DELIVERED","ORDER_CANCELLED","RETURN_REQUESTED","REFUND_PROCESSED","REVIEW_REPLY")

    val borderColor = if (!n.isRead) s.accent else Color.Transparent
    Card(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 5.dp)
            .then(if (!n.isRead) Modifier.border(BorderStroke(2.dp, s.accent.copy(0.4f)), RoundedCornerShape(16.dp)) else Modifier)
            .clickable {
            onTap()
            when (n.type) {
                "ORDER_SHIPPED" -> onTrackOrder(oid)
                "ORDER_PLACED","ORDER_CONFIRMED","ORDER_DELIVERED",
                "ORDER_CANCELLED","RETURN_REQUESTED","REFUND_PROCESSED","REVIEW_REPLY" -> onOrderClick(oid)
                "PROMO_ANNOUNCEMENT" -> onOfferClick()
            }
        },
        shape = RoundedCornerShape(16.dp),
        elevation = CardDefaults.cardElevation(2.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White)
    ) {
        Row(
            modifier = Modifier.padding(16.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            // App icon style box - exactly like reference
            Box(
                modifier = Modifier.size(52.dp).clip(RoundedCornerShape(12.dp)).background(s.iconBg),
                contentAlignment = Alignment.Center
            ) {
                Icon(s.icon, null, tint = s.iconTint, modifier = Modifier.size(28.dp))
            }

            // Content
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(com.example.onboardingui.network.LocaleManager.translations.let { tr ->
                    val key = notifTitleKey(n.type); if (key.isNotEmpty()) tr[key] ?: n.title ?: "" else n.title ?: "" },
                    fontWeight = if (!n.isRead) FontWeight.ExtraBold else FontWeight.SemiBold,
                    fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp,
                    color = if (!n.isRead) Color(0xFF1A1A1A) else Color(0xFF3D3D3D),
                    maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(n.body ?: "",
                    color = Color(0xFF212121),
                    fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp,
                    maxLines = 2, overflow = TextOverflow.Ellipsis,
                    lineHeight = 18.sp)
                if (oid.isNotEmpty() && n.type in orderTypes) {
                    Text("Order #${oid.takeLast(8).uppercase()}",
                        fontSize = 11.sp, color = Color(0xFF9E9E9E),
                        fontWeight = FontWeight.Medium)
                }
                s.action?.let { actionLabel ->
                    Spacer(Modifier.height(2.dp))
                    Surface(shape = RoundedCornerShape(20.dp), color = ORANGE_L,
                        modifier = Modifier.clickable {
                            onTap()
                            when (actionLabel) {
                                com.example.onboardingui.network.LocaleManager.t("track_order") -> onTrackOrder(oid)
                                com.example.onboardingui.network.LocaleManager.t("view_order"),com.example.onboardingui.network.LocaleManager.t("view_return"),com.example.onboardingui.network.LocaleManager.t("view_review") -> onOrderClick(oid)
                            }
                        }) {
                        Row(Modifier.padding(horizontal = 12.dp, vertical = 5.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text(actionLabel, color = ORANGE, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                            Icon(Icons.Filled.ArrowForward, null, tint = ORANGE, modifier = Modifier.size(11.dp))
                        }
                    }
                }
            }

            // Time + unread dot
            Column(horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(fmtTime(n.createdAt), color = ORANGE, fontSize = 12.sp, fontWeight = FontWeight.Medium)
                if (!n.isRead) Box(Modifier.size(8.dp).clip(CircleShape).background(ORANGE))
            }
        }
    }
}

