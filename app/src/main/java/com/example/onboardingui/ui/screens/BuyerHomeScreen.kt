package com.example.onboardingui.ui.screens

import com.example.onboardingui.network.TokenManager
import com.example.onboardingui.ui.theme.AppTheme
import androidx.compose.animation.core.*
import androidx.compose.foundation.*
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.foundation.shape.*
import androidx.compose.material.icons.Icons
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.filled.GridView
import androidx.compose.material.icons.filled.Devices
import androidx.compose.material.icons.filled.Style
import androidx.compose.material.icons.filled.FitnessCenter
import androidx.compose.material.icons.filled.Diamond
import androidx.compose.material.icons.filled.PhoneIphone
import androidx.compose.material3.*
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.draw.*
import androidx.compose.ui.graphics.*
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.*
import coil.compose.AsyncImage
import coil.request.ImageRequest
import kotlinx.coroutines.*
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

// ── Colors ────────────────────────────────────────────────────────
private val C_PRIMARY @androidx.compose.runtime.Composable get() = AppTheme.colors.accentColor
private val C_WHITE   @androidx.compose.runtime.Composable get() = AppTheme.colors.interactiveText
private val C_ORANGE  @androidx.compose.runtime.Composable get() = AppTheme.colors.accentColor
private val C_BG          = Color(0xFFF5F5F5)
private val C_SURFACE     = Color(0xFFFFFFFF)
private val C_CONT        = Color(0xFFFFF3E0)
private val C_CONT_HIGH   = Color(0xFFFFF3E0)
private val C_ON          = Color(0xFF241912)
private val C_SEC         = Color(0xFF757575)
private val C_OUT         = Color(0xFFE0E0E0)
private val C_ERROR       = Color(0xFFD32F2F)
private val C_GREEN       = Color(0xFF2E7D32)
private val C_DIVIDER     = Color(0xFFEEEEEE)

// ── Models ────────────────────────────────────────────────────────
data class BHCategory(val id: Int, val name: String, val slug: String, val iconUrl: String = "")
data class BHProduct(
    val id: String, val title: String,
    val price: String, val currentPrice: String,
    val discountPct: Double, val isOnSale: Boolean,
    val image: String?, val categoryName: String,
    val avgRating: Double, val currency: String,
    val stock: Int = 0
)
data class BHBanner(val id: Int = 0, val title: String, val subtitle: String, val badge: String, val imageUrl: String, val actionType: String, val actionValue: String, val variant: String = "A")
data class BHUser(val name: String, val avatar: String)
data class BHCoupon(val code: String, val title: String, val discountType: String, val discountValue: String, val minOrder: String, val expiryDate: String = "", val firstOrderOnly: Boolean = false)

// ── Network ───────────────────────────────────────────────────────
private suspend fun bhGet(url: String, token: String? = null): JSONObject? =
    withContext(Dispatchers.IO) {
        try {
            val liveToken = TokenManager.getToken() ?: token
            val c = URL(url).openConnection() as HttpURLConnection
            c.requestMethod = "GET"
            liveToken?.let { c.setRequestProperty("Authorization", "Bearer $it") }
            c.connectTimeout = 10000; c.readTimeout = 10000
            if (c.responseCode == 200) JSONObject(c.inputStream.bufferedReader().readText()) else null
        } catch (e: Exception) { null }
    }

private fun parseProducts(json: JSONObject?): List<BHProduct> {
    json ?: return emptyList()
    return try {
        val arr = json.optJSONArray("data") ?: return emptyList()
        (0 until arr.length()).map {
            val p = arr.getJSONObject(it)
            BHProduct(
                id = p.optString("id"),
                title = p.optString("title"),
                price = p.optString("price"),
                currentPrice = p.optString("current_price").ifEmpty { p.optString("price") },
                discountPct = p.optDouble("discount_pct", 0.0),
                isOnSale = p.optBoolean("is_on_sale", false),
                image = p.optString("primary_image").ifEmpty { null },
                categoryName = p.optString("category_name"),
                avgRating = p.optDouble("avg_rating", 0.0),
                currency = p.optString("currency", "PKR"),
                stock = p.optInt("stock", 99)
            )
        }
    } catch (e: Exception) { emptyList() }
}

// ── Main Screen ───────────────────────────────────────────────────
@OptIn(ExperimentalFoundationApi::class, ExperimentalMaterial3Api::class)
@Composable
fun BuyerHomeScreen(
    token: String,
    baseUrl: String = "https://rinsing-corsage-astonish.ngrok-free.dev",
    onNavigateSearch: () -> Unit = {},
    onNavigateMessages: () -> Unit = {},
    onNotifClick: () -> Unit = {},
    onNavigateCart: () -> Unit = {},
    onNavigateOrders: () -> Unit = {},
    onNavigateProfile: () -> Unit = {},
    onNavigateOffers: () -> Unit = {},
    onProductClick: (String) -> Unit = {},
    onBannerClick: (bannerId: Int, actionType: String, actionValue: String, title: String) -> Unit = { _, _, _, _ -> },
    onLogout: () -> Unit = {}
) {
    val scope = rememberCoroutineScope()

    var loading       by remember { mutableStateOf(true) }
    var isRefreshing  by remember { mutableStateOf(false) }
    var user          by remember { mutableStateOf(BHUser("", "")) }
    var categories    by remember { mutableStateOf(listOf<BHCategory>()) }
    var products      by remember { mutableStateOf(listOf<BHProduct>()) }
    var saleProducts  by remember { mutableStateOf(listOf<BHProduct>()) }
    var banners       by remember { mutableStateOf(listOf<BHBanner>()) }
    var coupons       by remember { mutableStateOf(listOf<BHCoupon>()) }
    var cartCount     by remember { mutableStateOf(0) }
    var notifCount    by remember { mutableStateOf(0) }
    var selCat        by remember { mutableStateOf(0) }

    // Flash Sale Timer
    var tH by remember { mutableStateOf(2) }
    var tM by remember { mutableStateOf(45) }
    var tS by remember { mutableStateOf(0) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(1000); tS--
            if (tS < 0) { tS = 59; tM-- }
            if (tM < 0) { tM = 59; tH-- }
            if (tH < 0) { tH = 23; tM = 59; tS = 59 }
        }
    }

    // Notification permission
    val context = LocalContext.current
    val notifLauncher = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.RequestPermission()
    ) {}
    LaunchedEffect(Unit) {
        if (android.os.Build.VERSION.SDK_INT >= 33 &&
            androidx.core.content.ContextCompat.checkSelfPermission(
                context, android.Manifest.permission.POST_NOTIFICATIONS
            ) != android.content.pm.PackageManager.PERMISSION_GRANTED
        ) { notifLauncher.launch(android.Manifest.permission.POST_NOTIFICATIONS) }
    }

    suspend fun loadData() {
        coroutineScope {
            val dUser  = async { bhGet("$baseUrl/api/v1/auth/me/", token) }
            val dCats  = async { bhGet("$baseUrl/api/v1/categories/", token) }
            val dProds = async { bhGet("$baseUrl/api/v1/products/?ordering=-created_at&page_size=50", token) }
            val dSale  = async { bhGet("$baseUrl/api/v1/products/?on_sale=true&page_size=10", token) }
            val dCart  = async { bhGet("$baseUrl/api/v1/cart/", token) }
            val dNotif = async { bhGet("$baseUrl/api/v1/notifications/", token) }
            val dBann  = async { bhGet("$baseUrl/api/v1/banners/", token) }
            val dCoup  = async { bhGet("$baseUrl/api/v1/payments/coupons/", token) }

            dUser.await()?.optJSONObject("data")?.let { d ->
                user = BHUser(d.optString("display_name",""), d.optString("avatar_url",""))
            }
            dCats.await()?.let { j ->
                val arr = j.optJSONArray("data")
                if (arr != null) {
                    val list = mutableListOf<BHCategory>()
                    for (i in 0 until arr.length()) {
                        val c = arr.getJSONObject(i)
                        list.add(BHCategory(c.optInt("id"), c.optString("name"), c.optString("slug"), c.optString("icon_url","")))
                    }
                    categories = list
                }
            }
            val rProds = parseProducts(dProds.await())
            if (rProds.isNotEmpty()) products = rProds
            val rSale = parseProducts(dSale.await())
            if (rSale.isNotEmpty()) saleProducts = rSale
            dBann.await()?.let { j ->
                val arr = j.optJSONArray("data")
                if (arr != null && arr.length() > 0) {
                    banners = (0 until arr.length()).map {
                        val b = arr.getJSONObject(it)
                        BHBanner(b.optInt("id",0), b.optString("title",""), b.optString("subtitle",""), b.optString("badge",""), b.optString("image_url",""), b.optString("action_type","none"), b.optString("action_value",""), b.optString("variant","A"))
                    }
                }
            }
            dCoup.await()?.let { j ->
                val arr = j.optJSONArray("data")
                if (arr != null) {
                    coupons = (0 until arr.length()).map {
                        val c = arr.getJSONObject(it)
                        BHCoupon(c.optString("code"), c.optString("title"), c.optString("discount_type"), c.optString("discount_value"), c.optString("min_order_amount"), c.optString("expiry_date",""), c.optBoolean("first_order_only",false))
                    }
                }
            }
            cartCount = dCart.await()?.optJSONObject("data")?.optInt("item_count", 0) ?: 0
            notifCount = dNotif.await()?.optJSONObject("data")?.optInt("unread_count", 0) ?: 0
        }
    }

    LaunchedEffect(Unit) {
        loading = true
        loadData()
        loading = false
    }

    val displayProducts = remember(products, selCat, categories) {
        when {
            selCat == 0 -> products
            else -> products.filter {
                it.categoryName.lowercase() == categories.find { c -> c.id == selCat }?.name?.lowercase()
            }
        }
    }

    Scaffold(
        containerColor = C_BG,
        topBar = { BHTopBar(user, cartCount, notifCount, onNavigateCart, onNotifClick) },
        bottomBar = { BHBottomNav(cartCount, onNavigateMessages, onNavigateCart, onNavigateOrders, onNavigateProfile, onNavigateOffers) }
    ) { pad ->
        if (loading) {
            Box(Modifier.fillMaxSize().padding(pad), contentAlignment = Alignment.Center) {
                CircularProgressIndicator(color = C_ORANGE, strokeWidth = 3.dp)
            }
        } else {
            PullToRefreshBox(
                isRefreshing = isRefreshing,
                onRefresh = {
                    isRefreshing = true
                    scope.launch { loadData(); isRefreshing = false }
                },
                modifier = Modifier.padding(pad).fillMaxSize()
            ) {
                LazyColumn(Modifier.fillMaxSize()) {

                    // Search Bar
                    item {
                        BHSearchBar(onNavigateSearch)
                    }

                    // Banner Carousel
                    if (banners.isNotEmpty()) {
                        item {
                            val heroBanners = banners.filter { it.variant != "S" }
                        val pagerState = rememberPagerState(pageCount = { heroBanners.size })
                            LaunchedEffect(pagerState) {
                                while (true) {
                                    delay(3500)
                                    pagerState.animateScrollToPage((pagerState.currentPage + 1) % heroBanners.size)
                                }
                            }
                            HorizontalPager(state = pagerState, modifier = Modifier.fillMaxWidth()) { page ->
                                BHBannerCard(heroBanners[page], onShopNow = { link ->
                                    val bannerTitle = when {
                                        link == "on_sale" -> com.example.onboardingui.network.LocaleManager.t("sale_products")
                                        link == "new_arrivals" -> com.example.onboardingui.network.LocaleManager.t("new_arrivals")
                                        link.startsWith("category:") -> link.removePrefix("category:").replaceFirstChar { it.uppercase() }
                                        else -> "Products"
                                    }
                                    onBannerClick(heroBanners[page].id, heroBanners[page].actionType, heroBanners[page].actionValue, bannerTitle)
                                })
                            }
                                                        // Dots
                            Row(
                                Modifier.fillMaxWidth().padding(vertical = 8.dp),
                                horizontalArrangement = Arrangement.Center
                            ) {
                                repeat(heroBanners.size) { i ->
                                    Box(
                                        Modifier.padding(horizontal = 3.dp)
                                            .size(if (i == pagerState.currentPage) 20.dp else 6.dp, 6.dp)
                                            .clip(RoundedCornerShape(3.dp))
                                            .background(if (i == pagerState.currentPage) C_ORANGE else C_OUT)
                                    )
                                }
                            }
                        }
                    }

                    // Slim Banners
                    val slimList = banners.filter { it.variant == "S" }
                    if (slimList.isNotEmpty()) {
                        item {
                            Column(modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 4.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                slimList.forEach { b ->
                                    BHSlimBannerCard(b) { onBannerClick(b.id, b.actionType, b.actionValue, b.title) }
                                }
                            }
                        }
                    }
                    // Trust Bar
                    item { BHTrustBar() }

                    // Categories
                    if (categories.isNotEmpty()) {
                        item { BHCategoryRow(categories, selCat, onSelect = { selCat = it }, onSeeAll = { onBannerClick(0, "category", "", com.example.onboardingui.network.LocaleManager.t("all_categories")) }, onNavigateCategory = { cat -> onBannerClick(0, "category", cat.slug, cat.name) }) }
                    }

                    // Vouchers
                    if (coupons.isNotEmpty()) {
                        item { BHVouchersSection(coupons, onSeeAll = onNavigateOffers) }
                    }

                    // Flash Sale
                    if (saleProducts.isNotEmpty()) {
                        item { BHFlashSaleSection(saleProducts, onProductClick) }
                    }

                    // Divider
                    item { Spacer(Modifier.height(8.dp)) }

                    // Recommended
                    item {
                        Row(
                            Modifier.fillMaxWidth().background(C_WHITE)
                                .padding(horizontal = 16.dp, vertical = 12.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(com.example.onboardingui.network.LocaleManager.t("recommended_for_you"), fontWeight = FontWeight.Bold, fontSize = 16.sp, color = C_ON)
// Text(com.example.onboardingui.network.LocaleManager.t("view_all"), fontSize = 12.sp, color = C_ORANGE, fontWeight = FontWeight.Medium)
                        }
                    }

                    // Product Grid
                    if (displayProducts.isEmpty()) {
                        item {
                            Box(Modifier.fillMaxWidth().padding(40.dp), contentAlignment = Alignment.Center) {
                                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                    Icon(Icons.Filled.ShoppingBag, null, tint = C_OUT, modifier = Modifier.size(60.dp))
                                    Spacer(Modifier.height(12.dp))
                                    Text(com.example.onboardingui.network.LocaleManager.t("no_products_yet"), color = C_SEC, fontSize = 14.sp)
                                }
                            }
                        }
                    } else {
                        val rows = displayProducts.chunked(2)
                        items(rows) { row ->
                            Row(
                                Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 4.dp),
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                row.forEach { p -> BHProductCard(p, Modifier.weight(1f), onProductClick) }
                                if (row.size == 1) Spacer(Modifier.weight(1f))
                            }
                        }
                    }

                    item { Spacer(Modifier.height(80.dp)) }
                }
            }
        }
    }
}

// ── Top Bar ───────────────────────────────────────────────────────
@Composable
private fun BHTopBar(user: BHUser, cartCount: Int, notifCount: Int, onCart: () -> Unit, onNotif: () -> Unit) {
    Surface(color = C_PRIMARY, shadowElevation = 4.dp) {
        Row(
            Modifier.fillMaxWidth().statusBarsPadding()
                .height(56.dp).padding(horizontal = 16.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Text("MarketHub", fontWeight = FontWeight.ExtraBold, fontSize = 22.sp, color = C_WHITE)
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                // Notif
                Box {
                    IconButton(onClick = onNotif) {
                        Icon(Icons.Filled.Notifications, null, tint = C_WHITE, modifier = Modifier.size(24.dp))
                    }
                    if (notifCount > 0) {
                        Box(
                            Modifier.align(Alignment.TopEnd).offset(x = 2.dp, y = (-2).dp)
                                .size(18.dp).clip(CircleShape).background(C_ERROR),
                            contentAlignment = Alignment.Center
                        ) { Text(if (notifCount > 99) "99+" else "$notifCount", color = C_WHITE, fontSize = 8.sp, fontWeight = FontWeight.Bold) }
                    }
                }
                // Cart
                Box {
                    IconButton(onClick = onCart) {
                        Icon(Icons.Filled.ShoppingCart, null, tint = C_WHITE, modifier = Modifier.size(24.dp))
                    }
                    if (cartCount > 0) {
                        Box(
                            Modifier.align(Alignment.TopEnd).offset(x = 2.dp, y = (-2).dp)
                                .size(18.dp).clip(CircleShape).background(C_ORANGE),
                            contentAlignment = Alignment.Center
                        ) { Text(if (cartCount > 99) "99+" else "$cartCount", color = C_WHITE, fontSize = 8.sp, fontWeight = FontWeight.Bold) }
                    }
                }
                // Avatar
                Box(
                    Modifier.size(32.dp).clip(CircleShape).background(C_CONT_HIGH),
                    contentAlignment = Alignment.Center
                ) {
                    if (user.avatar.isNotEmpty()) {
                        AsyncImage(model = user.avatar, contentDescription = null,
                            modifier = Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
                    } else {
                        Text(user.name.take(1).uppercase().ifEmpty { "U" },
                            color = C_PRIMARY, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                    }
                }
            }
        }
    }
}

// ── Search Bar ────────────────────────────────────────────────────
@Composable
private fun BHSearchBar(onClick: () -> Unit) {
    Surface(color = C_PRIMARY) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Surface(
                modifier = Modifier.weight(1f).height(40.dp).clickable { onClick() },
                shape = RoundedCornerShape(6.dp),
                color = C_WHITE
            ) {
                Row(
                    Modifier.fillMaxSize().padding(horizontal = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Icon(Icons.Filled.Search, null, tint = C_SEC, modifier = Modifier.size(18.dp))
                    Text(com.example.onboardingui.network.LocaleManager.t("search"), fontSize = 13.sp, color = C_SEC)
                }
            }
            Surface(
                shape = RoundedCornerShape(6.dp),
                color = C_ORANGE,
                modifier = Modifier.height(40.dp).clickable { onClick() }
            ) {
                Box(Modifier.padding(horizontal = 14.dp), contentAlignment = Alignment.Center) {
                    Text(com.example.onboardingui.network.LocaleManager.t("search"), color = C_WHITE, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}

// ── Banner Card ───────────────────────────────────────────────────
@Composable
private fun BHSlimBannerCard(banner: BHBanner, onShopNow: (String) -> Unit) {
    val bgColor = when (banner.badge) {
        "HOT"  -> Color(0xFFB71C1C)
        com.example.onboardingui.network.LocaleManager.t("new_tag")  -> Color(0xFF1565C0)
        com.example.onboardingui.network.LocaleManager.t("sale") -> Color(0xFFE65100)
        else   -> Color(0xFF2E7D32)
    }
    val accentColor = when (banner.badge) {
        "HOT"  -> Color(0xFFFF5252)
        com.example.onboardingui.network.LocaleManager.t("new_tag")  -> Color(0xFF40C4FF)
        com.example.onboardingui.network.LocaleManager.t("sale") -> Color(0xFFFFAB40)
        else   -> Color(0xFF69F0AE)
    }
    val icon = ""
    val gradientColors = when (banner.badge) {
        "HOT"  -> listOf(Color(0xFFB71C1C), Color(0xFFE53935))
        com.example.onboardingui.network.LocaleManager.t("new_tag")  -> listOf(Color(0xFF1565C0), Color(0xFF1E88E5))
        com.example.onboardingui.network.LocaleManager.t("sale") -> listOf(Color(0xFFE65100), Color(0xFFFF6D00))
        else   -> listOf(Color(0xFF1B5E20), Color(0xFF388E3C))
    }
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(80.dp)
            .clip(RoundedCornerShape(14.dp))
            .clickable { onShopNow(banner.actionValue) }
    ) {
        if (banner.imageUrl.isNotEmpty()) {
            AsyncImage(
                model = ImageRequest.Builder(androidx.compose.ui.platform.LocalContext.current)
                    .data(banner.imageUrl).crossfade(true).build(),
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize()
            )
        } else {
            Box(modifier = Modifier.fillMaxSize().background(brush = androidx.compose.ui.graphics.Brush.horizontalGradient(gradientColors)))
        }
        // Dark overlay
        Box(modifier = Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.5f)))
        Row(
            modifier = Modifier
                .fillMaxSize()
                .padding(horizontal = 16.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(banner.title, color = C_WHITE, fontSize = 14.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                if (banner.subtitle.isNotEmpty())
                    Text(banner.subtitle, color = C_WHITE.copy(0.85f), fontSize = 11.sp, maxLines = 1)
            }
            if (banner.badge.isNotEmpty()) {
                Text(
                    banner.badge,
                    color = C_WHITE,
                    fontSize = 10.sp,
                    fontWeight = FontWeight.Bold,
                    modifier = Modifier
                        .background(Color.White.copy(0.25f), RoundedCornerShape(6.dp))
                        .padding(horizontal = 10.dp, vertical = 5.dp)
                )
            }
        }
    }
}


@Composable
private fun BHBannerCard(banner: BHBanner, onShopNow: (String) -> Unit) {
    if (banner.variant == "S") {
        BHSlimBannerCard(banner, onShopNow)
        return
    }
    Box(
        Modifier.fillMaxWidth().height(180.dp)
    ) {
        if (banner.imageUrl.isNotEmpty()) {
            AsyncImage(
                model = ImageRequest.Builder(LocalContext.current)
                    .data(banner.imageUrl).crossfade(400)
                    .memoryCacheKey(banner.imageUrl).build(),
                contentDescription = null,
                modifier = Modifier.fillMaxSize(),
                contentScale = ContentScale.Crop
            )
            Box(Modifier.fillMaxSize().background(
                Brush.horizontalGradient(listOf(Color.Black.copy(0.6f), Color.Transparent))
            ))
        } else {
            Box(Modifier.fillMaxSize().background(
                Brush.linearGradient(listOf(C_PRIMARY, C_ORANGE))
            ))
        }
        Column(
            Modifier.align(Alignment.CenterStart).padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(banner.title, color = C_WHITE, fontSize = 20.sp,
                fontWeight = FontWeight.ExtraBold, lineHeight = 24.sp)
            if (banner.subtitle.isNotEmpty()) {
                Text(banner.subtitle, color = C_WHITE.copy(0.85f), fontSize = 12.sp)
            }
            if (banner.actionType != "none") {
                Surface(
                    shape = RoundedCornerShape(6.dp),
                    color = C_ORANGE,
                    modifier = Modifier.clickable { onShopNow("") }
                ) {
                    Text(com.example.onboardingui.network.LocaleManager.t("buy_now"), color = C_WHITE, fontSize = 12.sp,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 7.dp))
                }
            }
        }
        // Page indicator top right
        Surface(
            Modifier.align(Alignment.BottomEnd).padding(10.dp),
            shape = RoundedCornerShape(4.dp),
            color = Color.Black.copy(0.5f)
        ) {
            Text("${banner.title.take(3)}", color = C_WHITE, fontSize = 10.sp,
                modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp))
        }
    }
}

// ── Trust Bar ─────────────────────────────────────────────────────
@Composable
private fun BHTrustBar() {
    Surface(color = C_WHITE, border = BorderStroke(0.5.dp, C_DIVIDER)) {
        Row(
            Modifier.fillMaxWidth().padding(vertical = 10.dp),
            horizontalArrangement = Arrangement.SpaceEvenly,
            verticalAlignment = Alignment.CenterVertically
        ) {
            BHTrustItem(Icons.Filled.Security, com.example.onboardingui.network.LocaleManager.t("safe_payment"))
            Box(Modifier.width(1.dp).height(20.dp).background(C_DIVIDER))
            BHTrustItem(Icons.Filled.LocalShipping, com.example.onboardingui.network.LocaleManager.t("shipping"))
            Box(Modifier.width(1.dp).height(20.dp).background(C_DIVIDER))
            BHTrustItem(Icons.Filled.Autorenew, com.example.onboardingui.network.LocaleManager.t("free_shipping"))
        }
    }
}

@Composable
private fun BHTrustItem(icon: androidx.compose.ui.graphics.vector.ImageVector, label: String) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Icon(icon, null, tint = C_GREEN, modifier = Modifier.size(14.dp))
        Text(label, fontSize = 11.sp, color = C_SEC, fontWeight = FontWeight.Medium)
    }
}

// ── Category Row ──────────────────────────────────────────────────
@Composable
private fun BHCategoryRow(cats: List<BHCategory>, sel: Int, onSelect: (Int) -> Unit, onSeeAll: () -> Unit = {}, onNavigateCategory: (BHCategory) -> Unit = {}) {
    Surface(color = C_WHITE) {
        Column(Modifier.fillMaxWidth().padding(vertical = 12.dp)) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(com.example.onboardingui.network.LocaleManager.t("categories"), fontWeight = FontWeight.Bold, fontSize = 14.sp, color = C_ON)
// Text(com.example.onboardingui.network.LocaleManager.t("view_all"), fontSize = 12.sp, color = C_ORANGE, modifier = Modifier.clickable { onSeeAll() })
            }
            Spacer(Modifier.height(10.dp))
            LazyRow(
                contentPadding = PaddingValues(horizontal = 16.dp),
                horizontalArrangement = Arrangement.spacedBy(16.dp)
            ) {
                item {
                    BHCatItem(0, com.example.onboardingui.network.LocaleManager.t("all"), "", sel == 0) { onSelect(0) }
                }
                items(cats) { cat ->
                    BHCatItem(cat.id, cat.name, cat.iconUrl, sel == cat.id) { onSelect(cat.id); onNavigateCategory(cat) }
                }
            }
        }
    }
}

@Composable
private fun BHCatItem(id: Int, name: String, iconUrl: String, selected: Boolean, onClick: () -> Unit) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = Modifier
            .clickable { onClick() }
            .width(60.dp)
    ) {
        val catIcon = when (name) {
            com.example.onboardingui.network.LocaleManager.t("all")           -> Icons.Filled.Apps
            com.example.onboardingui.network.LocaleManager.t("electronics")   -> Icons.Filled.Computer
            com.example.onboardingui.network.LocaleManager.t("fashion")       -> Icons.Filled.Star
            "Home & Living" -> Icons.Filled.Home
            com.example.onboardingui.network.LocaleManager.t("sports")        -> Icons.Filled.DirectionsRun
            com.example.onboardingui.network.LocaleManager.t("accessories")   -> Icons.Filled.Favorite
            "Mobile Phones" -> Icons.Filled.Phone
            else            -> Icons.Filled.Category
        }
        val catColors = when (name) {
            com.example.onboardingui.network.LocaleManager.t("all")           -> listOf(android.graphics.Color.parseColor("#E65100"), android.graphics.Color.parseColor("#FF6D00"))
            com.example.onboardingui.network.LocaleManager.t("electronics")   -> listOf(android.graphics.Color.parseColor("#1565C0"), android.graphics.Color.parseColor("#1E88E5"))
            com.example.onboardingui.network.LocaleManager.t("fashion")       -> listOf(android.graphics.Color.parseColor("#6A1B9A"), android.graphics.Color.parseColor("#AB47BC"))
            "Home & Living" -> listOf(android.graphics.Color.parseColor("#2E7D32"), android.graphics.Color.parseColor("#66BB6A"))
            com.example.onboardingui.network.LocaleManager.t("sports")        -> listOf(android.graphics.Color.parseColor("#D84315"), android.graphics.Color.parseColor("#FF7043"))
            com.example.onboardingui.network.LocaleManager.t("accessories")   -> listOf(android.graphics.Color.parseColor("#00838F"), android.graphics.Color.parseColor("#26C6DA"))
            "Mobile Phones" -> listOf(android.graphics.Color.parseColor("#283593"), android.graphics.Color.parseColor("#5C6BC0"))
            else            -> listOf(android.graphics.Color.parseColor("#4E342E"), android.graphics.Color.parseColor("#8D6E63"))
        }
        val c1 = Color(catColors[0])
        val c2 = Color(catColors[1])
        Box(
            Modifier.size(56.dp).clip(CircleShape)
                .background(brush = Brush.verticalGradient(listOf(c1, c2)))
                .clickable { onClick() },
            contentAlignment = Alignment.Center
        ) {
            Icon(catIcon, null, tint = Color.White, modifier = Modifier.size(26.dp))
        }
        Spacer(Modifier.height(4.dp))
        Text(name, fontSize = 10.sp, color = if (selected) C_ORANGE else C_ON,
            fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal,
            maxLines = 1, overflow = TextOverflow.Ellipsis,
            textAlign = androidx.compose.ui.text.style.TextAlign.Center)
    }
}

private fun estimatedSavings(coupon: BHCoupon): Double {
    val avgCart = 2000.0
    val value = coupon.discountValue.toDoubleOrNull() ?: 0.0
    val rawSavings = if (coupon.discountType == "percent") (value / 100.0) * avgCart else value
    val minOrder = coupon.minOrder.toDoubleOrNull() ?: 0.0
    // Penalize high min order — harder to use
    val penalty = minOrder * 0.1
    return rawSavings - penalty
}

private fun sortCouponsForHome(coupons: List<BHCoupon>): List<BHCoupon> {
    val now = System.currentTimeMillis()
    val sevenDays = 7L * 24 * 60 * 60 * 1000
    val fmt = java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", java.util.Locale.getDefault())
    return coupons.sortedWith(Comparator { a, b ->
        val expA = try { fmt.parse(a.expiryDate.take(19))?.time ?: Long.MAX_VALUE } catch (e: Exception) { Long.MAX_VALUE }
        val expB = try { fmt.parse(b.expiryDate.take(19))?.time ?: Long.MAX_VALUE } catch (e: Exception) { Long.MAX_VALUE }
        val aSoon = (expA - now) in 0..sevenDays
        val bSoon = (expB - now) in 0..sevenDays
        // Priority 1: expiring soon
        if (aSoon != bSoon) return@Comparator if (aSoon) -1 else 1
        // Priority 2: highest estimated PKR savings
        val savA = estimatedSavings(a)
        val savB = estimatedSavings(b)
        if (savA != savB) return@Comparator savB.compareTo(savA)
        // Priority 3: lowest min order (easier to use)
        val minA = a.minOrder.toDoubleOrNull() ?: 0.0
        val minB = b.minOrder.toDoubleOrNull() ?: 0.0
        minA.compareTo(minB)
    }).take(6)
}

private fun getVoucherTag(coupon: BHCoupon): String {
    val now = System.currentTimeMillis()
    val sevenDays = 7L * 24 * 60 * 60 * 1000
    val fmt = java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", java.util.Locale.getDefault())
    val exp = try { fmt.parse(coupon.expiryDate.take(19))?.time ?: Long.MAX_VALUE } catch (e: Exception) { Long.MAX_VALUE }
    return when {
        (exp - now) in 0..sevenDays -> "EXPIRING"
        coupon.firstOrderOnly -> "NEW USER"
        (coupon.discountValue.toDoubleOrNull() ?: 0.0) >= 30.0 -> com.example.onboardingui.network.LocaleManager.t("hot_deal")
        else -> ""
    }
}

@Composable
private fun BHVouchersSection(coupons: List<BHCoupon>, onSeeAll: () -> Unit = {}) {
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences("collected_vouchers", android.content.Context.MODE_PRIVATE) }
    var refreshKey by remember { mutableStateOf(0) }
    Surface(color = C_WHITE) {
        Column(Modifier.fillMaxWidth().padding(vertical = 10.dp)) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(com.example.onboardingui.network.LocaleManager.t("promo_code"), fontWeight = FontWeight.Bold, fontSize = 14.sp, color = C_ON)
                Row(verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.clickable { onSeeAll() }) {
                    Text(com.example.onboardingui.network.LocaleManager.t("more_vouchers"), fontSize = 11.sp, color = C_ORANGE, fontWeight = FontWeight.Medium)
                    Icon(Icons.Filled.ChevronRight, null, tint = C_ORANGE, modifier = Modifier.size(14.dp))
                }
            }
            Spacer(Modifier.height(4.dp))
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text("Showing top 6 of ${coupons.size} vouchers", fontSize = 11.sp, color = C_SEC)
                Surface(
                    shape = RoundedCornerShape(4.dp),
                    border = BorderStroke(1.dp, C_ORANGE),
                    color = C_WHITE,
                    modifier = Modifier.clickable {
                        val editor = prefs.edit()
                        val allCollected = sortCouponsForHome(coupons).all { prefs.getBoolean(it.code, false) }
                        sortCouponsForHome(coupons).take(6).forEach { editor.putBoolean(it.code, !allCollected) }
                        editor.apply()
                        refreshKey++
                    }
                ) {
                    val allCollected = sortCouponsForHome(coupons).all { prefs.getBoolean(it.code, false) }
                    Text(if (allCollected) com.example.onboardingui.network.LocaleManager.t("uncollect_all") else com.example.onboardingui.network.LocaleManager.t("apply"),
                        fontSize = 11.sp, color = C_ORANGE, fontWeight = FontWeight.Bold,
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp))
                }
            }
            Spacer(Modifier.height(10.dp))
            val sorted = sortCouponsForHome(coupons)
            LazyRow(
                contentPadding = PaddingValues(horizontal = 16.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                items(sorted, key = { it.code }) { coupon ->
                    BHVoucherCard(coupon = coupon, refreshKey = refreshKey)
                }
            }
        }
    }
}

@Composable
private fun BHVoucherCard(coupon: BHCoupon, modifier: Modifier = Modifier, refreshKey: Int = 0) {
    val isPercent = coupon.discountType == "percent"
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences("collected_vouchers", android.content.Context.MODE_PRIVATE) }
    var collected by remember(refreshKey, coupon.code) { mutableStateOf(prefs.getBoolean(coupon.code, false)) }
    val tag = getVoucherTag(coupon)
    val bgColor = Color(0xFFE65100)
    val expiry = try {
        val sdf = java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", java.util.Locale.getDefault())
        java.text.SimpleDateFormat("dd MMM yy", java.util.Locale.getDefault())
            .format(sdf.parse(coupon.expiryDate.take(19)) ?: java.util.Date())
    } catch (e: Exception) { "" }
    val discountVal = coupon.discountValue.toDoubleOrNull() ?: 0.0

    Surface(
        shape = RoundedCornerShape(14.dp),
        color = Color.White,
        border = BorderStroke(1.dp, bgColor.copy(0.25f)),
        shadowElevation = 4.dp,
        modifier = modifier.width(185.dp).padding(vertical = 4.dp)
    ) {
        Column {
            // Top colored banner
            Box(
                Modifier.fillMaxWidth().height(52.dp)
                    .background(bgColor, RoundedCornerShape(topStart = 14.dp, topEnd = 14.dp)),
                contentAlignment = Alignment.Center
            ) {
                Row(verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.Center) {
                    if (isPercent) {
                        Text("${discountVal.toInt()}", color = Color.White, fontSize = 24.sp,
                            fontWeight = FontWeight.Black, lineHeight = 24.sp)
                        Column {
                            Text("%", color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Black)
                            Text("OFF", color = Color.White.copy(0.85f), fontSize = 8.sp, fontWeight = FontWeight.Bold)
                        }
                    } else {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text("PKR", color = Color.White.copy(0.85f), fontSize = 9.sp, fontWeight = FontWeight.Bold)
                            Text("${discountVal.toInt()}", color = Color.White,
                                fontSize = if (discountVal >= 1000) 20.sp else 24.sp,
                                fontWeight = FontWeight.Black, lineHeight = 24.sp)
                            Text("OFF", color = Color.White.copy(0.85f), fontSize = 8.sp, fontWeight = FontWeight.Bold)
                        }
                    }
                }
                // Badges top right
                Row(Modifier.align(Alignment.TopEnd).padding(4.dp),
                    horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                    if (tag.isNotEmpty()) {
                        Surface(shape = RoundedCornerShape(4.dp), color = when(tag) {
                            "EXPIRING" -> Color(0xFFD32F2F)
                            "NEW USER" -> Color.White.copy(0.25f)
                            else -> Color.White.copy(0.25f)
                        }) {
                            Text(tag, color = Color.White, fontSize = 7.sp,
                                fontWeight = FontWeight.ExtraBold,
                                modifier = Modifier.padding(horizontal = 4.dp, vertical = 2.dp))
                        }
                    }
                }
                // COLLECTED stamp
                if (collected) {
                    Box(Modifier.matchParentSize()
                        .background(Color.Black.copy(0.38f),
                            RoundedCornerShape(topStart = 14.dp, topEnd = 14.dp)),
                        contentAlignment = Alignment.Center) {
                        Surface(shape = RoundedCornerShape(3.dp), color = Color.Transparent,
                            border = BorderStroke(2.dp, Color.White),
                            modifier = Modifier.rotate(-20f)) {
                            Text(com.example.onboardingui.network.LocaleManager.t("collected"), color = Color.White, fontSize = 11.sp,
                                fontWeight = FontWeight.ExtraBold, letterSpacing = 2.sp,
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp))
                        }
                    }
                }
            }
            // Bottom info
            Column(Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 7.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(coupon.title, fontWeight = FontWeight.Bold, fontSize = 13.sp,
                    color = Color(0xFF1A1A1A), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Surface(shape = RoundedCornerShape(5.dp), color = bgColor.copy(0.09f),
                    border = BorderStroke(1.dp, bgColor.copy(0.35f))) {
                    Text(coupon.code, color = bgColor, fontSize = 11.sp,
                        fontWeight = FontWeight.ExtraBold, letterSpacing = 1.sp,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp))
                }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.Bottom) {
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        if (coupon.minOrder != "0.00") {
                            Text("Min. PKR ${coupon.minOrder.toDoubleOrNull()?.toInt() ?: coupon.minOrder}",
                                fontSize = 9.sp, color = C_SEC)
                        }
                        if (expiry.isNotEmpty()) {
                            Row(verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                                Icon(Icons.Filled.Schedule, null, tint = C_SEC, modifier = Modifier.size(10.dp))
                                Text(expiry, fontSize = 9.sp, color = C_SEC)
                            }
                        }
                    }
                    Surface(
                        shape = RoundedCornerShape(8.dp),
                        color = if (collected) Color.White else bgColor,
                        border = if (collected) BorderStroke(1.5.dp, bgColor) else null,
                        shadowElevation = if (collected) 0.dp else 2.dp,
                        modifier = Modifier.height(30.dp).wrapContentWidth().clickable {
                            val newVal = !collected
                            collected = newVal
                            prefs.edit().putBoolean(coupon.code, newVal).apply()
                        }
                    ) {
                        Row(Modifier.padding(horizontal = 10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            Icon(
                                if (collected) Icons.Filled.Check else Icons.Filled.ConfirmationNumber,
                                null,
                                tint = if (collected) bgColor else Color.White,
                                modifier = Modifier.size(14.dp)
                            )
                            Text(if (collected) com.example.onboardingui.network.LocaleManager.t("collected") else com.example.onboardingui.network.LocaleManager.t("collect"),
                                color = if (collected) bgColor else Color.White,
                                fontSize = 12.sp, fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }
        }
    }
}


// ── Flash Sale ────────────────────────────────────────────────────
@Composable
private fun BHFlashSaleSection(products: List<BHProduct>, onClick: (String) -> Unit) {
    Surface(color = C_WHITE) {
        Column(Modifier.fillMaxWidth().padding(vertical = 12.dp)) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(Icons.Filled.Bolt, null, tint = C_ORANGE, modifier = Modifier.size(22.dp))
                    Text(com.example.onboardingui.network.LocaleManager.t("hot_deals"), fontWeight = FontWeight.ExtraBold, fontSize = 18.sp, color = C_ON)

                }
// Text("Shop More >", fontSize = 12.sp, color = C_ORANGE, fontWeight = FontWeight.Medium)
            }
            Spacer(Modifier.height(10.dp))
            LazyRow(
                contentPadding = PaddingValues(horizontal = 16.dp),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                items(products.take(8)) { p -> BHFlashCard(p, onClick) }
            }
        }
    }
}

@Composable
private fun BHTimerBox(v: String) {
    Box(
        Modifier.clip(RoundedCornerShape(4.dp)).background(C_ON)
            .padding(horizontal = 5.dp, vertical = 3.dp)
    ) { Text(v, color = C_WHITE, fontSize = 11.sp, fontWeight = FontWeight.Bold) }
}

@Composable
private fun BHFlashCard(p: BHProduct, onClick: (String) -> Unit) {
    Surface(
        onClick = { onClick(p.id) },
        shape = RoundedCornerShape(8.dp),
        color = C_WHITE,
        border = BorderStroke(1.dp, C_DIVIDER),
        shadowElevation = 1.dp,
        modifier = Modifier.width(130.dp)
    ) {
        Column {
            Box(Modifier.fillMaxWidth().height(130.dp)) {
                if (p.image != null) {
                    AsyncImage(
                        model = ImageRequest.Builder(LocalContext.current).data(p.image).crossfade(true).build(),
                        null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop
                    )
                } else {
                    Box(Modifier.fillMaxSize().background(C_CONT), contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.ShoppingBag, null, tint = C_OUT, modifier = Modifier.size(40.dp))
                    }
                }
                if (p.discountPct > 0) {
                    Surface(
                        Modifier.padding(6.dp).align(Alignment.TopStart),
                        RoundedCornerShape(3.dp), C_ERROR
                    ) {
                        Text("-${p.discountPct.toInt()}%", color = C_WHITE, fontSize = 10.sp,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier.padding(horizontal = 4.dp, vertical = 2.dp))
                    }
                }
                if (p.stock in 1..10) {
                    Box(
                        Modifier.align(Alignment.BottomCenter).fillMaxWidth()
                            .background(Color.Black.copy(0.55f)).padding(vertical = 3.dp),
                        contentAlignment = Alignment.Center
                    ) { Text("Only ${p.stock} left", color = C_WHITE, fontSize = 10.sp) }
                }
            }
            Column(Modifier.padding(8.dp)) {
                Text(p.title, fontSize = 11.sp, color = C_ON, maxLines = 1,
                    overflow = TextOverflow.Ellipsis)
                Spacer(Modifier.height(2.dp))
                Text("${p.currency} ${p.currentPrice}", fontWeight = FontWeight.ExtraBold,
                    fontSize = 14.sp, color = C_ERROR)
                if (p.isOnSale && p.price != p.currentPrice) {
                    Text("${p.currency} ${p.price}", fontSize = 10.sp, color = C_SEC,
                        style = androidx.compose.ui.text.TextStyle(textDecoration = TextDecoration.LineThrough))
                }
            }
        }
    }
}

// ── Product Card ──────────────────────────────────────────────────
@Composable
private fun BHProductCard(p: BHProduct, modifier: Modifier = Modifier, onClick: (String) -> Unit) {
    Surface(
        onClick = { onClick(p.id) },
        shape = RoundedCornerShape(8.dp),
        color = C_WHITE,
        border = BorderStroke(1.dp, C_DIVIDER),
        shadowElevation = 1.dp,
        modifier = modifier
    ) {
        Column {
            Box(Modifier.fillMaxWidth().aspectRatio(1f)) {
                if (p.image != null) {
                    AsyncImage(
                        model = ImageRequest.Builder(LocalContext.current).data(p.image).crossfade(true).build(),
                        null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop
                    )
                } else {
                    Box(Modifier.fillMaxSize().background(C_CONT), contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.ShoppingBag, null, tint = C_OUT, modifier = Modifier.size(40.dp))
                    }
                }
                if (p.discountPct > 0) {
                    Surface(Modifier.padding(6.dp).align(Alignment.TopStart), RoundedCornerShape(3.dp), C_ERROR) {
                        Text("-${p.discountPct.toInt()}%", color = C_WHITE, fontSize = 9.sp,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier.padding(horizontal = 4.dp, vertical = 2.dp))
                    }
                }
                Box(
                    Modifier.align(Alignment.TopEnd).padding(6.dp)
                        .size(26.dp).clip(CircleShape).background(C_WHITE.copy(0.9f)),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(Icons.Filled.FavoriteBorder, null, tint = C_SEC, modifier = Modifier.size(14.dp))
                }
            }
            Column(Modifier.padding(8.dp)) {
                Text(p.title, fontSize = 12.sp, color = C_ON, fontWeight = FontWeight.Medium,
                    maxLines = 2, overflow = TextOverflow.Ellipsis, lineHeight = 16.sp)
                Spacer(Modifier.height(4.dp))
                if (p.avgRating > 0) {
                    Row(verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                        repeat(5) { i ->
                            Icon(
                                if (i < p.avgRating.toInt()) Icons.Filled.Star else Icons.Filled.StarBorder,
                                null, tint = Color(0xFFFFC107), modifier = Modifier.size(11.dp)
                            )
                        }
                        Text("(${String.format("%.1f", p.avgRating)})", fontSize = 10.sp, color = C_SEC)
                    }
                    Spacer(Modifier.height(4.dp))
                }
                Text("${p.currency} ${p.currentPrice}", fontWeight = FontWeight.ExtraBold,
                    fontSize = 15.sp, color = C_ERROR)
                if (p.isOnSale && p.price != p.currentPrice) {
                    Text("${p.currency} ${p.price}", fontSize = 11.sp, color = C_SEC,
                        style = androidx.compose.ui.text.TextStyle(textDecoration = TextDecoration.LineThrough))
                }
            }
        }
    }
}

// ── Bottom Nav ────────────────────────────────────────────────────
@Composable
private fun BHBottomNav(
    cartCount: Int,
    onMessages: () -> Unit, onCart: () -> Unit,
    onOrders: () -> Unit, onProfile: () -> Unit, onOffers: () -> Unit
) {
    Surface(color = C_WHITE, shadowElevation = 8.dp,
        border = BorderStroke(0.5.dp, C_DIVIDER)) {
        Row(
            Modifier.fillMaxWidth().navigationBarsPadding().height(58.dp).padding(horizontal = 4.dp),
            horizontalArrangement = Arrangement.SpaceAround,
            verticalAlignment = Alignment.CenterVertically
        ) {
            BHNavItem(Icons.Filled.Home, com.example.onboardingui.network.LocaleManager.t("products"), true) {}
            BHNavItem(Icons.Filled.Message, com.example.onboardingui.network.LocaleManager.t("notifications"), false, onMessages)
            Box {
                BHNavItem(Icons.Filled.ShoppingCart, com.example.onboardingui.network.LocaleManager.t("cart"), false, onCart)
                if (cartCount > 0) Badge(
                    Modifier.align(Alignment.TopEnd).offset(x = 10.dp, y = (-2).dp),
                    containerColor = C_ORANGE
                ) { Text("$cartCount", fontSize = 9.sp) }
            }
            BHNavItem(Icons.Filled.List, com.example.onboardingui.network.LocaleManager.t("orders"), false, onOrders)
            BHNavItem(Icons.Filled.LocalOffer, com.example.onboardingui.network.LocaleManager.t("discount"), false, onOffers)
            BHNavItem(Icons.Filled.Person, com.example.onboardingui.network.LocaleManager.t("profile"), false, onProfile)
        }
    }
}

@Composable
private fun BHNavItem(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    label: String, selected: Boolean,
    onClick: () -> Unit = {}
) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = Modifier.clickable(onClick = onClick).padding(horizontal = 8.dp, vertical = 4.dp)
    ) {
        Icon(icon, null,
            tint = if (selected) C_ORANGE else C_SEC,
            modifier = Modifier.size(if (selected) 26.dp else 22.dp))
        Text(label, fontSize = 9.sp,
            color = if (selected) C_ORANGE else C_SEC,
            fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal)
    }
}
