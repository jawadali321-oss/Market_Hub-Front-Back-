package com.example.onboardingui.ui.screens
import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.ui.theme.AppTheme
import com.example.onboardingui.network.AppColors
import com.example.onboardingui.ui.components.FullScreenLoader


import androidx.compose.foundation.*
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.foundation.shape.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.*
import androidx.compose.ui.unit.*
import coil.compose.AsyncImage
import java.text.SimpleDateFormat
import java.util.*
import kotlinx.coroutines.delay
import coil.request.ImageRequest
import kotlinx.coroutines.*
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
private val C_BG      @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundPrimary
private val C_SURFACE @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundCard
private val C_ON_BG   @androidx.compose.runtime.Composable get() = AppTheme.colors.textPrimary
private val C_GRAY    @androidx.compose.runtime.Composable get() = AppTheme.colors.textHint
private val C_DIVIDER @androidx.compose.runtime.Composable get() = AppTheme.colors.divider
private val C_ERROR   @androidx.compose.runtime.Composable get() = AppTheme.colors.errorColor


private val MH_P get() = Color(0xFFE65100)
private val MH_PC get() = Color(0xFFE65100)
private val MH_BG get() = Color(0xFFF5F5F5)
private val MH_SURF get() = Color(0xFFF5F5F5)
private val MH_CON get() = Color(0xFFFFF3E0)
private val MH_CONH = Color(0xFFFFF3E0)
private val MH_ON get() = Color(0xFF1A1A1A)
private val MH_SEC get() = Color(0xFF757575)
private val MH_OUT  = Color(0xFFE0E0E0)
private val MH_ERR get() = Color(0xFFB00020)
private val MH_TER  = Color(0xFF00639C)

private data class PDImg(val cdnUrl: String, val isPrimary: Boolean)
private data class PDVar(val id: String, val sku: String, val attrs: Map<String,String>, val stock: Int, val effectivePrice: String)
private data class PDRev(val buyerName: String, val rating: Int, val body: String, val verified: Boolean)
private data class PDProd(
    val id: String, val title: String, val description: String,
    val price: String, val currentPrice: String, val currency: String,
    val discountPct: Double, val isOnSale: Boolean, val stock: Int,
    val images: List<PDImg>, val variants: List<PDVar>,
    val sellerId: String, val sellerName: String, val categoryName: String, val categoryId: Int,
    val avgRating: Double
)

private suspend fun pdGet(url: String, token: String = ""): JSONObject? =
    withContext(Dispatchers.IO) {
        try {
            val c = URL(url).openConnection() as HttpURLConnection
            c.requestMethod = "GET"; c.connectTimeout = 10_000; c.readTimeout = 10_000
            if (token.isNotEmpty()) c.setRequestProperty("Authorization", "Bearer $token")
            if (c.responseCode == 200) JSONObject(c.inputStream.bufferedReader().readText()) else null
        } catch (e: Exception) { null }
    }

private suspend fun pdPost(url: String, body: String, token: String): Boolean =
    withContext(Dispatchers.IO) {
        try {
            val c = URL(url).openConnection() as HttpURLConnection
            c.requestMethod = "POST"
            c.setRequestProperty("Authorization", "Bearer $token")
            c.setRequestProperty("Content-Type", "application/json")
            c.doOutput = true; c.outputStream.write(body.toByteArray())
            c.responseCode in 200..201
        } catch (e: Exception) { false }
    }

private fun parsePD(json: JSONObject?): PDProd? {
    val d = json?.optJSONObject("data") ?: return null
    val imgs = buildList {
        val arr = d.optJSONArray("images") ?: return@buildList
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            add(PDImg(o.optString("url").ifEmpty { o.optString("cdn_url") }, o.optBoolean("is_primary")))
        }
    }
    val vars = buildList {
        val arr = d.optJSONArray("variants") ?: return@buildList
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            val attrs = buildMap<String,String> {
                o.optJSONObject("attributes")?.let { a -> a.keys().forEach { k -> put(k, a.optString(k)) } }
            }
            add(PDVar(o.optString("id"), o.optString("sku"), attrs, o.optInt("stock"), o.optString("effective_price")))
        }
    }
    return PDProd(
        id = d.optString("id"), title = d.optString("title"),
        description = d.optString("description"),
        price = d.optString("price"), currentPrice = d.optString("current_price"),
        currency = d.optString("currency","PKR"),
        discountPct = d.optDouble("discount_pct", 0.0),
        isOnSale = d.optBoolean("is_on_sale"), stock = d.optInt("stock"),
        images = imgs, variants = vars,
        sellerId = d.optString("seller_id"),
        sellerName = d.optString("seller_name"),
        categoryName = d.optString("category_name"),
        categoryId = d.optInt("category"),
        avgRating = d.optDouble("avg_rating", 0.0)
    )
}

private fun parsePDRevs(json: JSONObject?): List<PDRev> {
    val arr = json?.optJSONArray("results") ?: json?.optJSONArray("data") ?: return emptyList()
    return buildList {
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            add(PDRev(o.optString("buyer_name","Anonymous"), o.optInt("rating",5),
                o.optString("body"), o.optBoolean("is_verified_purchase")))
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun ProductDetailScreen(
    productId: String = "",
    token: String = "",
    baseUrl: String = "https://rinsing-corsage-astonish.ngrok-free.dev",
    onBack: () -> Unit = {},
    onChatSeller: (sellerId: String, sellerName: String, productTitle: String, productImage: String) -> Unit = { _, _, _, _ -> },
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
    orderId: String = "",
    cartTotal: String = ""
) {
    val scope = rememberCoroutineScope()
    var product     by remember { mutableStateOf<PDProd?>(null) }
    var reviews     by remember { mutableStateOf(listOf<PDRev>()) }
    var loading     by remember { mutableStateOf(true) }
    var imgIdx      by remember { mutableStateOf(0) }
    var qty         by remember { mutableStateOf(1) }
    var selVar      by remember { mutableStateOf<PDVar?>(null) }
    var snack       by remember { mutableStateOf("") }
    var cartLoading by remember { mutableStateOf(false) }
    var wishlist    by remember { mutableStateOf(false) }

    LaunchedEffect(productId) {
        loading = true
        val p = parsePD(pdGet("$baseUrl/api/v1/products/$productId/", token))
        product = p; selVar = p?.variants?.firstOrNull()
        reviews = parsePDRevs(pdGet("$baseUrl/api/v1/products/$productId/reviews/"))
        loading = false
    }
    LaunchedEffect(snack) { if (snack.isNotEmpty()) { delay(2500); snack = "" } }

    Scaffold(
        containerColor = Color(0xFFF5F5F5),
        topBar = {
            Surface(color = MH_SURF, shadowElevation = 2.dp) {
                Row(
                    Modifier.fillMaxWidth().statusBarsPadding().height(64.dp).padding(horizontal = 16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        IconButton(onClick = onBack,
                            modifier = Modifier.size(40.dp).clip(CircleShape)
                                .background(Color(0xFFFFF3E0))) {
                            Icon(Icons.Filled.ArrowBack, null, tint = Color(0xFFE65100))
                        }
                        Spacer(Modifier.width(12.dp))
                        Text("MarketHub", fontWeight = FontWeight.ExtraBold,
                            fontSize = (22f * AccessibilityManager.fontSizeMultiplier).sp, color = Color(0xFFE65100))
                    }
                    Row {


                    }
                }
            }
        },
        bottomBar = {
            if (!loading && product != null) {
                Surface(color = MH_SURF, shadowElevation = 12.dp,
                    border = BorderStroke(0.5.dp, MH_OUT.copy(0.3f))) {
                    Row(
                        Modifier.fillMaxWidth().navigationBarsPadding()
                            .padding(horizontal = 16.dp, vertical = 12.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        OutlinedButton(
                            onClick = {
                                scope.launch {
                                    cartLoading = true
                                    val p = product!!
                                    val vid = selVar?.id?.takeIf { it.isNotEmpty() }
                                    val body = if (vid != null)
                                        """{"product_id":"${p.id}","variant_id":"$vid","quantity":$qty}"""
                                    else """{"product_id":"${p.id}","quantity":$qty}"""
                                    val ok = pdPost("$baseUrl/api/v1/cart/items/", body, token)
                                    if (ok) { snack = com.example.onboardingui.network.LocaleManager.t("added_to_cart"); delay(600); onAddToCart() } else { snack = "Failed — try again" }
                                    cartLoading = false
                                }
                            },
                            modifier = Modifier.weight(1f).height(52.dp),
                            shape = RoundedCornerShape(12.dp),
                            border = BorderStroke(1.5.dp, MH_P),
                            enabled = !cartLoading
                        ) {
                            if (cartLoading)
                                CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp, color = Color(0xFFE65100))
                            else Text(com.example.onboardingui.network.LocaleManager.t("add_to_cart"), color = Color(0xFFE65100), fontWeight = FontWeight.SemiBold, fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp)
                        }
                        Button(
                            onClick = {
                                scope.launch {
                                    val p = product!!
                                    val vid = selVar?.id?.takeIf { it.isNotEmpty() }
                                    val body = if (vid != null)
                                        """{"product_id":"${p.id}","variant_id":"$vid","quantity":$qty}"""
                                    else """{"product_id":"${p.id}","quantity":$qty}"""
                                    pdPost("$baseUrl/api/v1/cart/items/", body, token)
                                    onCheckout(p.id)
                                }
                            },
                            modifier = Modifier.weight(1f).height(52.dp),
                            shape = RoundedCornerShape(12.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100)),
                            enabled = !cartLoading
                        ) { Text(com.example.onboardingui.network.LocaleManager.t("buy_now"), color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp) }
                    }
                }
            }
        }
    ) { pad ->
        when {
            loading -> FullScreenLoader()
            product == null -> Box(Modifier.fillMaxSize().padding(pad), contentAlignment = Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Icon(Icons.Filled.ErrorOutline, null, tint = MH_SEC, modifier = Modifier.size(52.dp))
                    Text(com.example.onboardingui.network.LocaleManager.t("product_not_found"), color = MH_SEC, fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp)
                    Button(onClick = onBack,
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100))) {
                        Text(com.example.onboardingui.network.LocaleManager.t("go_back"), color = Color.White)
                    }
                }
            }
            else -> {
                val p = product!!
                Box(Modifier.fillMaxSize()) {
                    LazyColumn(Modifier.padding(pad)) {

                        // Hero Image
                        item {
                            val imgs = p.images.sortedByDescending { it.isPrimary }
                            val pagerState = rememberPagerState(pageCount = { imgs.size.coerceAtLeast(1) })
                            Box(Modifier.fillMaxWidth().height(320.dp).background(Color(0xFFFFF3E0))) {
                                if (imgs.isEmpty()) {
                                    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                                        Icon(Icons.Filled.Image, null, tint = MH_OUT, modifier = Modifier.size(80.dp))
                                    }
                                } else {
                                    HorizontalPager(
                                        state = pagerState,
                                        modifier = Modifier.fillMaxSize()
                                    ) { page ->
                                        AsyncImage(
                                            ImageRequest.Builder(LocalContext.current)
                                                .data(imgs[page].cdnUrl)
                                                .crossfade(true).build(),
                                            null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop
                                        )
                                    }
                                    if (imgs.size > 1) {
                                        Row(Modifier.align(Alignment.BottomCenter).padding(bottom = 16.dp),
                                            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                            imgs.indices.forEach { i ->
                                                Box(Modifier
                                                    .size(if (i == pagerState.currentPage) 20.dp else 8.dp, 8.dp)
                                                    .clip(RoundedCornerShape(4.dp))
                                                    .background(if (i == pagerState.currentPage) MH_P else MH_OUT))
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // Title + Price + Rating
                        item {
                            Column(Modifier.padding(horizontal = 16.dp, vertical = 20.dp),
                                verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Text(p.categoryName.uppercase(), fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = Color(0xFFE65100),
                                    fontWeight = FontWeight.SemiBold, letterSpacing = 1.sp)
                                Text(p.title, fontSize = (26f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold,
                                    color = MH_ON, lineHeight = 32.sp)
                                Spacer(Modifier.height(4.dp))
                                Row(verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                    Text("${p.currency} ${p.currentPrice}", fontSize = (24f * AccessibilityManager.fontSizeMultiplier).sp,
                                        fontWeight = FontWeight.Bold, color = Color(0xFFE65100))
                                    if (p.isOnSale && p.price != p.currentPrice) {
                                        Text("${p.currency} ${p.price}", fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp, color = MH_SEC,
                                            style = androidx.compose.ui.text.TextStyle(
                                                textDecoration = TextDecoration.LineThrough))
                                        Surface(shape = RoundedCornerShape(8.dp),
                                            color = MH_P.copy(alpha = 0.1f)) {
                                            Text("${p.discountPct.toInt()}% OFF", fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp,
                                                color = Color(0xFFE65100), fontWeight = FontWeight.Bold,
                                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp))
                                        }
                                    }
                                }
                                Divider(color = MH_OUT.copy(0.3f))
                            }
                        }

                        // Quantity
                        item {
                            Column(Modifier.padding(horizontal = 16.dp, vertical = 16.dp)) {
                                Text("Quantity", fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.SemiBold, color = MH_ON)
                                Spacer(Modifier.height(10.dp))
                                Row(Modifier.clip(RoundedCornerShape(12.dp)).background(Color(0xFFFFF3E0)).padding(4.dp),
                                    verticalAlignment = Alignment.CenterVertically) {
                                    IconButton(onClick = { if (qty > 1) qty-- },
                                        modifier = Modifier.size(40.dp)) {
                                        Icon(Icons.Filled.Remove, null,
                                            tint = if (qty > 1) MH_ON else MH_OUT)
                                    }
                                    Text("$qty", modifier = Modifier.width(48.dp),
                                        textAlign = TextAlign.Center, fontSize = (20f * AccessibilityManager.fontSizeMultiplier).sp,
                                        fontWeight = FontWeight.SemiBold, color = MH_ON)
                                    IconButton(onClick = { if (qty < p.stock) qty++ },
                                        modifier = Modifier.size(40.dp)) {
                                        Icon(Icons.Filled.Add, null,
                                            tint = if (qty < p.stock) MH_ON else MH_OUT)
                                    }
                                }
                            }
                            Divider(color = MH_OUT.copy(0.3f))
                        }

                        // Seller Card
                        if (p.sellerName.isNotEmpty()) {
                            item {
                                Surface(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 16.dp),
                                    shape = RoundedCornerShape(16.dp),
                                    color = MH_CON,
                                    border = BorderStroke(1.dp, MH_OUT.copy(0.3f))) {
                                    Row(Modifier.padding(16.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.SpaceBetween) {
                                        Row(verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                            Box(Modifier.size(52.dp).clip(CircleShape).background(Color(0xFFFFF3E0)),
                                                contentAlignment = Alignment.Center) {
                                                Text(p.sellerName.take(1).uppercase(),
                                                    fontSize = (22f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold, color = Color(0xFFE65100))
                                            }
                                            Column {
                                                Text(p.sellerName, fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp,
                                                    fontWeight = FontWeight.SemiBold, color = MH_ON)
                                                Row(verticalAlignment = Alignment.CenterVertically,
                                                    horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                                                    Icon(Icons.Filled.Verified, null,
                                                        tint = MH_TER, modifier = Modifier.size(13.dp))
                                                    Text(com.example.onboardingui.network.LocaleManager.t("verified_seller"), fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp,
                                                        color = MH_TER, fontWeight = FontWeight.Medium)
                                                }
                                            }
                                        }
                                        // Chat with Seller button
                                        if (p.sellerId.isNotEmpty()) {
                                            OutlinedButton(
                                                onClick = {
                                                    val img = p.images.firstOrNull()?.cdnUrl ?: ""
                                                    onChatSeller(p.sellerId, p.sellerName, p.title, img)
                                                },
                                                shape = RoundedCornerShape(10.dp),
                                                border = BorderStroke(1.5.dp, Color(0xFFE65100)),
                                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                                            ) {
                                                Icon(Icons.Filled.Chat, null,
                                                    tint = Color(0xFFE65100), modifier = Modifier.size(16.dp))
                                                Spacer(Modifier.width(4.dp))
                                                Text(com.example.onboardingui.network.LocaleManager.t("chat"), color = Color(0xFFE65100),
                                                    fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                                            }
                                        }

                                    }
                                }
                                Divider(color = MH_OUT.copy(0.3f))
                            }
                        }

                        // Description
                        if (p.description.isNotEmpty()) {
                            item {
                                Column(Modifier.padding(horizontal = 16.dp, vertical = 16.dp),
                                    verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Text(com.example.onboardingui.network.LocaleManager.t("description"), fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp,
                                        fontWeight = FontWeight.SemiBold, color = MH_ON)
                                    Text(p.description, fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp,
                                        color = MH_SEC, lineHeight = 22.sp)
                                }
                                Divider(color = MH_OUT.copy(0.3f))
                            }
                        }

                        // Reviews
                        if (reviews.isNotEmpty()) {
                            item {
                                Column(Modifier.padding(horizontal = 16.dp, vertical = 16.dp),
                                    verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                    Text("Customer Reviews (${reviews.size})", fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp,
                                        fontWeight = FontWeight.SemiBold, color = MH_ON)
                                    reviews.take(3).forEach { r ->
                                        Surface(Modifier.fillMaxWidth(),
                                            shape = RoundedCornerShape(12.dp),
                                            color = MH_CON,
                                            border = BorderStroke(1.dp, MH_OUT.copy(0.4f))) {
                                            Column(Modifier.padding(14.dp),
                                                verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                                Row(Modifier.fillMaxWidth(),
                                                    verticalAlignment = Alignment.CenterVertically,
                                                    horizontalArrangement = Arrangement.SpaceBetween) {
                                                    Row(verticalAlignment = Alignment.CenterVertically,
                                                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                                        Box(Modifier.size(32.dp).clip(CircleShape).background(Color(0xFFFFF3E0)),
                                                            contentAlignment = Alignment.Center) {
                                                            Text(r.buyerName.take(1).uppercase(),
                                                                fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold, color = Color(0xFFE65100))
                                                        }
                                                        Column {
                                                            Text(r.buyerName, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp,
                                                                fontWeight = FontWeight.Medium, color = MH_ON)
                                                            if (r.verified)
                                                                Text("✓ Verified Purchase", fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp,
                                                                    color = Color(0xFF2E7D32))
                                                        }
                                                    }
                                                    Row {
                                                        repeat(5) { i ->
                                                            Icon(Icons.Filled.Star, null,
                                                                tint = if (i < r.rating) MH_PC else MH_OUT,
                                                                modifier = Modifier.size(14.dp))
                                                        }
                                                    }
                                                }
                                                if (r.body.isNotEmpty())
                                                    Text(r.body, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = MH_SEC,
                                                        lineHeight = 20.sp, maxLines = 3,
                                                        overflow = TextOverflow.Ellipsis)
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // Snackbar
                    if (snack.isNotEmpty()) {
                        Snackbar(
                            modifier = Modifier.align(Alignment.BottomCenter)
                                .padding(16.dp).navigationBarsPadding(),
                            containerColor = if (snack.contains(com.example.onboardingui.network.LocaleManager.t("added"))) MH_P else MH_ERR
                        ) { Text(snack, color = Color.White) }
                    }
                }
            }
        }
    }
}
