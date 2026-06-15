package com.example.onboardingui.ui.screens
import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.ui.theme.AppTheme
import com.example.onboardingui.network.AppColors
import com.example.onboardingui.ui.components.FullScreenLoader
import androidx.activity.compose.BackHandler
import androidx.compose.animation.*
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.foundation.shape.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.*
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.*
import coil.compose.AsyncImage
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



// ── Colors ──────────────────────────────────────────────────────────────────
private val ORANGE     = Color(0xFFE65100)
private val ORANGE_D   = Color(0xFFBF360C)
private val ORANGE_L   = Color(0xFFFFF3E0)
private val ORANGE_M   = Color(0xFFFFE0B2)
private val CS_BG      = Color(0xFFFAF7F4)
private val CS_CARD    = Color(0xFFFFFFFF)
private val CS_ON      get() = AppColors.onSurface()
private val CS_SEC     = Color(0xFF757575)
private val CS_OUT     = Color(0xFFE0D0C8)
private val CS_GRN     = Color(0xFF2E7D32)
private val CS_GRN_L   = Color(0xFFE8F5E9)
private val CS_ERR     get() = AppColors.error()
private val CS_TER     = Color(0xFF0277BD)

// ── Data ─────────────────────────────────────────────────────────────────────
private data class CartItemData(
    val id: Int, val productId: String, val productTitle: String,
    val productImage: String, val sku: String?,
    val quantity: Int, val unitPrice: Double, val subtotal: Double
)
private data class CartData(val items: List<CartItemData>, val total: Double, val itemCount: Int)

// ── Network ──────────────────────────────────────────────────────────────────
private suspend fun csGet(url: String, token: String): JSONObject? = withContext(Dispatchers.IO) {
    try {
        val c = URL(url).openConnection() as HttpURLConnection
        c.requestMethod = "GET"; c.connectTimeout = 10_000; c.readTimeout = 10_000
        if (token.isNotEmpty()) c.setRequestProperty("Authorization", "Bearer $token")
        if (c.responseCode == 200) JSONObject(c.inputStream.bufferedReader().readText()) else null
    } catch (e: Exception) { null }
}
private suspend fun csPatch(url: String, body: String, token: String): Boolean = withContext(Dispatchers.IO) {
    try {
        val c = URL(url).openConnection() as HttpURLConnection
        c.requestMethod = "PATCH"
        c.setRequestProperty("Authorization", "Bearer $token")
        c.setRequestProperty("Content-Type", "application/json")
        c.doOutput = true; c.outputStream.write(body.toByteArray())
        c.responseCode in 200..299
    } catch (e: Exception) { false }
}
private suspend fun csDelete(url: String, token: String): Boolean = withContext(Dispatchers.IO) {
    try {
        val c = URL(url).openConnection() as HttpURLConnection
        c.requestMethod = "DELETE"
        c.setRequestProperty("Authorization", "Bearer $token")
        c.responseCode in 200..299
    } catch (e: Exception) { false }
}
private suspend fun csPost(url: String, body: String, token: String): JSONObject? = withContext(Dispatchers.IO) {
    try {
        val c = URL(url).openConnection() as HttpURLConnection
        c.requestMethod = "POST"
        c.setRequestProperty("Authorization", "Bearer $token")
        c.setRequestProperty("Content-Type", "application/json")
        c.doOutput = true; c.outputStream.write(body.toByteArray())
        val code = c.responseCode
        val stream = if (code in 200..299) c.inputStream else c.errorStream
        JSONObject(stream.bufferedReader().readText())
    } catch (e: Exception) { null }
}
private fun parseCart(json: JSONObject?): CartData? {
    val d = json?.optJSONObject("data") ?: return null
    val arr = d.optJSONArray("items") ?: return CartData(emptyList(), 0.0, 0)
    val items = buildList {
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            add(CartItemData(
                id = o.optInt("id"),
                productId = o.optString("product"),
                productTitle = o.optString("product_title"),
                productImage = o.optString("product_image"),
                sku = o.optString("sku").takeIf { it.isNotEmpty() && it != "null" && it != "None" },
                quantity = o.optInt("quantity", 1),
                unitPrice = o.optDouble("unit_price", 0.0),
                subtotal = o.optDouble("subtotal", 0.0)
            ))
        }
    }
    return CartData(items, d.optDouble("total", 0.0), d.optInt("item_count", items.size))
}

// ── Voucher Card ─────────────────────────────────────────────────────────────
@Composable
private fun VoucherChip(
    voucher: VoucherItem,
    isApplied: Boolean,
    isLoading: Boolean,
    anyApplied: Boolean,
    discountAmt: Double = 0.0,
    onApply: () -> Unit
) {
    val isPercent = voucher.discountType == "percent"
    Surface(
        shape = RoundedCornerShape(16.dp),
        color = CS_CARD,
        border = BorderStroke(
            if (isApplied) 2.dp else 1.dp,
            if (isApplied) ORANGE else CS_OUT
        ),
        shadowElevation = if (isApplied) 8.dp else 2.dp,
        modifier = Modifier.width(160.dp)
    ) {
        Column {
            // Top banner
            Box(
                Modifier.fillMaxWidth().height(70.dp)
                    .background(
                        Brush.verticalGradient(listOf(ORANGE, ORANGE_D)),
                        RoundedCornerShape(topStart = 16.dp, topEnd = 16.dp)
                    ),
                contentAlignment = Alignment.Center
            ) {
                if (voucher.discountValue > 0 && !isApplied) {
                    if (isPercent) {
                        Row(verticalAlignment = Alignment.Top,
                            horizontalArrangement = Arrangement.Center) {
                            Text("${voucher.discountValue.toInt()}",
                                color = Color.White, fontSize = 32.sp, fontWeight = FontWeight.Black,
                                lineHeight = 32.sp)
                            Column(modifier = Modifier.padding(top = 6.dp)) {
                                Text("%", color = Color.White, fontSize = 14.sp, fontWeight = FontWeight.Black)
                                Text("OFF", color = Color.White.copy(0.8f), fontSize = 8.sp,
                                    fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
                            }
                        }
                    } else {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text("PKR", color = Color.White.copy(0.8f), fontSize = 9.sp,
                                fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
                            Text("${voucher.discountValue.toInt()}",
                                color = Color.White,
                                fontSize = if (voucher.discountValue >= 1000) 22.sp else 28.sp,
                                fontWeight = FontWeight.Black, lineHeight = 28.sp)
                            Text("OFF", color = Color.White.copy(0.8f), fontSize = 8.sp,
                                fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
                        }
                    }
                } else if (!isApplied) {
                    Text(voucher.code, color = Color.White, fontSize = 13.sp,
                        fontWeight = FontWeight.ExtraBold, letterSpacing = 1.sp)
                }
                // Applied overlay
                if (isApplied) {
                    Box(Modifier.matchParentSize()
                        .background(ORANGE,
                            RoundedCornerShape(topStart = 16.dp, topEnd = 16.dp)),
                        contentAlignment = Alignment.Center) {
                        Row(verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            Icon(Icons.Filled.CheckCircle, null,
                                tint = Color.White, modifier = Modifier.size(16.dp))
                            Text(com.example.onboardingui.network.LocaleManager.t("applied"), color = Color.White, fontSize = 11.sp,
                                fontWeight = FontWeight.ExtraBold, letterSpacing = 1.5.sp)
                        }
                    }
                }
            }

            // Dashed divider
            Canvas(modifier = Modifier.fillMaxWidth().height(1.dp)) {
                val dashWidth = 8.dp.toPx(); val gapWidth = 4.dp.toPx()
                var x = 0f
                while (x < size.width) {
                    drawRect(color = Color(0xFFDDCCC4),
                        topLeft = androidx.compose.ui.geometry.Offset(x, 0f),
                        size = androidx.compose.ui.geometry.Size(dashWidth, 1f))
                    x += dashWidth + gapWidth
                }
            }

            // Bottom info
            Column(Modifier.fillMaxWidth().padding(10.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(voucher.title.ifEmpty { voucher.code },
                    fontWeight = FontWeight.Bold, fontSize = 12.sp,
                    color = Color(0xFF1A1A1A), maxLines = 1,
                    overflow = TextOverflow.Ellipsis)
                // Code chip
                Surface(shape = RoundedCornerShape(4.dp),
                    color = ORANGE_L,
                    border = BorderStroke(1.dp, ORANGE.copy(0.4f))) {
                    Text(voucher.code, color = ORANGE, fontSize = 10.sp,
                        fontWeight = FontWeight.ExtraBold, letterSpacing = 1.sp,
                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp))
                }
                Row(Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically) {
                    if (isApplied && discountAmt > 0.0)
                        Text("Saved PKR ${String.format("%.0f", discountAmt)}",
                            fontSize = 9.sp, color = CS_GRN, fontWeight = FontWeight.Bold)
                    else if (voucher.minOrderAmount > 0)
                        Text("Min PKR ${voucher.minOrderAmount.toInt()}",
                            fontSize = 9.sp, color = CS_SEC)
                    else Spacer(Modifier.width(1.dp))

                    if (!isApplied) {
                        Surface(
                            shape = RoundedCornerShape(8.dp),
                            color = if (anyApplied) CS_OUT else ORANGE,
                            modifier = Modifier.clickable(enabled = !anyApplied) { onApply() }
                        ) {
                            if (isLoading)
                                Box(Modifier.padding(horizontal = 14.dp, vertical = 7.dp)) {
                                    CircularProgressIndicator(Modifier.size(12.dp),
                                        strokeWidth = 2.dp, color = Color.White)
                                }
                            else
                                Text(com.example.onboardingui.network.LocaleManager.t("apply"), color = Color.White, fontSize = 11.sp,
                                    fontWeight = FontWeight.Bold,
                                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 7.dp))
                        }
                    }
                }
            }
        }
    }
}

// ── Main Screen ───────────────────────────────────────────────────────────────
@Composable
fun CartScreen(
    refreshKey: Int = 0,
    token: String = "",
    baseUrl: String = "https://rinsing-corsage-astonish.ngrok-free.dev",
    onBack: () -> Unit = {},
    onCheckout: (total: Double, discount: Double, coupon: String) -> Unit = { _, _, _ -> }
) {
    BackHandler { onBack() }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val collectedPrefs = remember { context.getSharedPreferences("collected_vouchers", android.content.Context.MODE_PRIVATE) }

    var cart          by remember { mutableStateOf<CartData?>(null) }
    var loading       by remember { mutableStateOf(true) }
    var allVouchers   by remember { mutableStateOf<List<VoucherItem>>(emptyList()) }
    var collectedCodes by remember { mutableStateOf(collectedPrefs.all.entries.filter { it.value == true }.map { it.key }) }
    var showVouchers  by remember { mutableStateOf(false) }
    var promoCode     by remember { mutableStateOf("") }
    var promoApplied  by remember { mutableStateOf(false) }
    var promoError    by remember { mutableStateOf("") }
    var promoLoading  by remember { mutableStateOf(false) }
    var discountAmt   by remember { mutableStateOf(0.0) }
    var snack         by remember { mutableStateOf("") }

    fun reload() {
        scope.launch {
            loading = true
            cart = parseCart(csGet("$baseUrl/api/v1/cart/", token))
            loading = false
        }
    }

    LaunchedEffect(refreshKey) {
        reload()
        val resp = csGet("$baseUrl/api/v1/payments/coupons/", token)
        val arr = resp?.optJSONArray("data")
        if (arr != null) allVouchers = (0 until arr.length()).map {
            val o = arr.getJSONObject(it)
            VoucherItem(
                code = o.optString("code"),
                title = o.optString("title").ifEmpty { o.optString("code") },
                description = o.optString("description"),
                discountType = o.optString("discount_type"),
                discountValue = o.optDouble("discount_value", 0.0),
                maxDiscountCap = if (o.isNull("max_discount_cap")) null else o.optDouble("max_discount_cap"),
                scope = o.optString("scope", "sitewide"),
                minOrderAmount = o.optDouble("min_order_amount", 0.0),
                expiryDate = o.optString("expiry_date"),
                firstOrderOnly = o.optBoolean("first_order_only", false),
                remainingUses = if (o.isNull("remaining_uses")) null else o.optInt("remaining_uses")
            )
        }
    }
    LaunchedEffect(snack) { if (snack.isNotEmpty()) { delay(2500); snack = "" } }

    val subtotal = cart?.items?.sumOf { it.subtotal } ?: 0.0
    val total    = subtotal - discountAmt

    fun applyVoucher(code: String) {
        promoCode = code
        scope.launch {
            promoLoading = true; promoError = ""
            val r = csPost("$baseUrl/api/v1/payments/coupons/validate/",
                """{"code":"$code","order_total":${String.format("%.2f", subtotal)}}""", token)
            if (r?.optBoolean("success") == true) {
                discountAmt = r.optJSONObject("data")?.optDouble("discount_amount", 0.0) ?: 0.0
                promoApplied = true; promoError = ""
            } else {
                promoError = r?.optString("error") ?: com.example.onboardingui.network.LocaleManager.t("invalid_code")
                promoCode = ""
            }
            promoLoading = false
        }
    }

    fun removeVoucher() {
        promoApplied = false; discountAmt = 0.0; promoCode = ""; promoError = ""
    }

    Scaffold(
        containerColor = Color(0xFFF5F5F5),
        topBar = {
            Box(
                Modifier.fillMaxWidth()
                    .background(Brush.horizontalGradient(listOf(ORANGE_D, ORANGE, Color(0xFFFF8F00))))
                    .statusBarsPadding()
                    .padding(horizontal = 4.dp, vertical = 8.dp)
            ) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Filled.ArrowBack, null, tint = Color.White)
                    }
                    Column(Modifier.weight(1f)) {
                        Text(com.example.onboardingui.network.LocaleManager.t("my_cart"), color = Color.White, fontSize = 20.sp,
                            fontWeight = FontWeight.Black)
                        if (!loading)
                            Text("${cart?.itemCount ?: 0} item${if ((cart?.itemCount ?: 0) != 1) "s" else ""}",
                                color = Color.White.copy(0.85f), fontSize = 12.sp)
                    }
                    if (!loading && (cart?.itemCount ?: 0) > 0) {
                        TextButton(onClick = {
                            scope.launch {
                                csDelete("$baseUrl/api/v1/cart/", token)
                                removeVoucher(); reload()
                            }
                        }) {
                            Icon(Icons.Filled.DeleteSweep, null,
                                tint = Color.White, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(4.dp))
                            Text(com.example.onboardingui.network.LocaleManager.t("clear_all"), color = Color.White,
                                fontSize = 13.sp, fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }
        },
        bottomBar = {
            if (!loading && (cart?.itemCount ?: 0) > 0) {
                Surface(color = Color.White, shadowElevation = 16.dp,
                    border = BorderStroke(1.dp, CS_OUT)) {
                    Column(Modifier.fillMaxWidth().navigationBarsPadding()
                        .padding(horizontal = 20.dp, vertical = 12.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        // Savings row
                        if (promoApplied && discountAmt > 0) {
                            Row(Modifier.fillMaxWidth()
                                .background(CS_GRN_L, RoundedCornerShape(8.dp))
                                .padding(horizontal = 12.dp, vertical = 6.dp),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically) {
                                Row(verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                    Icon(Icons.Filled.LocalOffer, null,
                                        tint = CS_GRN, modifier = Modifier.size(14.dp))
                                    Text(com.example.onboardingui.network.LocaleManager.t("you_save"), color = CS_GRN,
                                        fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                                }
                                Text("- PKR ${String.format("%.0f", discountAmt)}",
                                    color = CS_GRN, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                            }
                        }
                        Row(Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically) {
                            Column {
                                Text(com.example.onboardingui.network.LocaleManager.t("total"), color = CS_SEC, fontSize = 13.sp)
                                Text("PKR ${String.format("%.0f", total)}",
                                    color = ORANGE, fontSize = 24.sp,
                                    fontWeight = FontWeight.Black)
                            }
                            Button(
                                onClick = { onCheckout(total, discountAmt, promoCode) },
                                modifier = Modifier.height(52.dp),
                                shape = RoundedCornerShape(16.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = ORANGE),
                                elevation = ButtonDefaults.buttonElevation(4.dp)
                            ) {
                                Text(com.example.onboardingui.network.LocaleManager.t("checkout"), color = Color.White,
                                    fontWeight = FontWeight.ExtraBold, fontSize = 16.sp)
                                Spacer(Modifier.width(8.dp))
                                Icon(Icons.Filled.ArrowForward, null,
                                    tint = Color.White, modifier = Modifier.size(18.dp))
                            }
                        }
                    }
                }
            }
        }
    ) { pad ->
        Box(Modifier.fillMaxSize()) {
            when {
                loading -> FullScreenLoader()
                (cart?.items ?: emptyList()).isEmpty() -> {
                    Box(Modifier.fillMaxSize().padding(pad), contentAlignment = Alignment.Center) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.spacedBy(16.dp)) {
                            Box(Modifier.size(100.dp)
                                .background(ORANGE_L, CircleShape),
                                contentAlignment = Alignment.Center) {
                                Icon(Icons.Filled.ShoppingCart, null,
                                    tint = ORANGE, modifier = Modifier.size(52.dp))
                            }
                            Text(com.example.onboardingui.network.LocaleManager.t("cart_empty"), fontSize = 20.sp,
                                fontWeight = FontWeight.Bold, color = Color(0xFF1A1A1A))
                            Text("Add some products to get started!",
                                fontSize = 14.sp, color = CS_SEC)
                            Button(onClick = onBack,
                                colors = ButtonDefaults.buttonColors(containerColor = ORANGE),
                                shape = RoundedCornerShape(14.dp),
                                modifier = Modifier.height(48.dp)) {
                                Text(com.example.onboardingui.network.LocaleManager.t("start_shopping"), color = Color.White,
                                    fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                }
                else -> {
                    LazyColumn(
                        Modifier.fillMaxSize().padding(pad),
                        contentPadding = PaddingValues(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        // ── Cart Items ────────────────────────────────────────
                        items(cart!!.items, key = { it.id }) { item ->
                            Surface(
                                Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(16.dp),
                                color = CS_CARD,
                                shadowElevation = 3.dp
                            ) {
                                Row(Modifier.fillMaxWidth()) {
                                    // Orange left accent removed
                                    
                                    Row(Modifier.weight(1f).padding(12.dp),
                                        horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                        // Product image
                                        Box(Modifier.size(82.dp)
                                            .clip(RoundedCornerShape(12.dp))
                                            .background(ORANGE_L)) {
                                            AsyncImage(
                                                ImageRequest.Builder(LocalContext.current)
                                                    .data(item.productImage.ifEmpty { null })
                                                    .crossfade(true).build(),
                                                null, Modifier.fillMaxSize(),
                                                contentScale = ContentScale.Crop
                                            )
                                        }
                                        Column(Modifier.weight(1f),
                                            verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                            // Title + price
                                            Row(Modifier.fillMaxWidth(),
                                                horizontalArrangement = Arrangement.SpaceBetween,
                                                verticalAlignment = Alignment.Top) {
                                                Text(item.productTitle,
                                                    fontSize = 14.sp, fontWeight = FontWeight.SemiBold,
                                                    color = Color(0xFF1A1A1A),
                                                    modifier = Modifier.weight(1f).padding(end = 8.dp), maxLines = Int.MAX_VALUE)
                                                Text("PKR ${String.format("%.0f", item.unitPrice)}",
                                                    fontSize = 14.sp, fontWeight = FontWeight.ExtraBold,
                                                    color = ORANGE)
                                            }
                                            if (!item.sku.isNullOrEmpty()) {
                                                Text(item.sku, fontSize = 11.sp, color = CS_SEC)
                                            }
                                            // Qty + delete
                                            Row(Modifier.fillMaxWidth(),
                                                horizontalArrangement = Arrangement.SpaceBetween,
                                                verticalAlignment = Alignment.CenterVertically) {
                                                // Qty stepper
                                                Row(
                                                    Modifier.clip(RoundedCornerShape(10.dp))
                                                        .border(BorderStroke(1.5.dp, ORANGE.copy(0.5f)),
                                                            RoundedCornerShape(10.dp))
                                                        .background(ORANGE_L),
                                                    verticalAlignment = Alignment.CenterVertically
                                                ) {
                                                    IconButton(
                                                        onClick = {
                                                            if (item.quantity > 1) {
                                                                cart = cart?.copy(items = cart!!.items.map {
                                                                    if (it.id == item.id) it.copy(
                                                                        quantity = it.quantity - 1,
                                                                        subtotal = it.unitPrice * (it.quantity - 1))
                                                                    else it
                                                                })
                                                                scope.launch {
                                                                    val ok = csPatch("$baseUrl/api/v1/cart/items/${item.id}/",
                                                                        """{"quantity":${item.quantity - 1}}""", token)
                                                                    if (!ok) reload()
                                                                }
                                                            }
                                                        },
                                                        modifier = Modifier.size(36.dp)
                                                    ) {
                                                        Icon(Icons.Filled.Remove, null,
                                                            tint = if (item.quantity > 1) ORANGE else CS_OUT,
                                                            modifier = Modifier.size(16.dp))
                                                    }
                                                    Text("${item.quantity}",
                                                        modifier = Modifier.widthIn(min = 32.dp),
                                                        fontSize = 15.sp, fontWeight = FontWeight.Bold,
                                                        color = ORANGE_D, textAlign = TextAlign.Center)
                                                    IconButton(
                                                        onClick = {
                                                            cart = cart?.copy(items = cart!!.items.map {
                                                                if (it.id == item.id) it.copy(
                                                                    quantity = it.quantity + 1,
                                                                    subtotal = it.unitPrice * (it.quantity + 1))
                                                                else it
                                                            })
                                                            scope.launch {
                                                                val ok = csPatch("$baseUrl/api/v1/cart/items/${item.id}/",
                                                                    """{"quantity":${item.quantity + 1}}""", token)
                                                                if (!ok) reload()
                                                            }
                                                        },
                                                        modifier = Modifier.size(36.dp)
                                                    ) {
                                                        Icon(Icons.Filled.Add, null,
                                                            tint = ORANGE, modifier = Modifier.size(16.dp))
                                                    }
                                                }
                                                Row(verticalAlignment = Alignment.CenterVertically,
                                                    horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                                    Text("PKR ${String.format("%.0f", item.subtotal)}",
                                                        fontSize = 14.sp, fontWeight = FontWeight.ExtraBold,
                                                        color = Color(0xFF1A1A1A))
                                                    IconButton(
                                                        onClick = {
                                                            cart = cart?.copy(
                                                                items = cart!!.items.filter { it.id != item.id },
                                                                itemCount = cart!!.itemCount - 1)
                                                            snack = com.example.onboardingui.network.LocaleManager.t("item_removed")
                                                            scope.launch {
                                                                csDelete("$baseUrl/api/v1/cart/items/${item.id}/", token)
                                                            }
                                                        },
                                                        modifier = Modifier.size(36.dp)
                                                    ) {
                                                        Icon(Icons.Filled.Delete, null,
                                                            tint = CS_ERR, modifier = Modifier.size(20.dp))
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // ── My Vouchers ───────────────────────────────────────
                        if (collectedCodes.isNotEmpty()) {
                            item {
                                Surface(Modifier.fillMaxWidth(),
                                    shape = RoundedCornerShape(16.dp),
                                    color = CS_CARD,
                                    shadowElevation = 2.dp,
                                    border = BorderStroke(0.dp, Color.Transparent)) {
                                    Column(Modifier.padding(16.dp),
                                        verticalArrangement = Arrangement.spacedBy(12.dp)) {
                                        // Header
                                        Row(Modifier.fillMaxWidth()
                                            .clickable { showVouchers = !showVouchers },
                                            horizontalArrangement = Arrangement.SpaceBetween,
                                            verticalAlignment = Alignment.CenterVertically) {
                                            Row(verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                                Box(Modifier.size(38.dp)
                                                    .background(ORANGE, RoundedCornerShape(10.dp)),
                                                    contentAlignment = Alignment.Center) {
                                                    Icon(Icons.Filled.ConfirmationNumber, null,
                                                        tint = Color.White, modifier = Modifier.size(20.dp))
                                                }
                                                Column {
                                                    Text(com.example.onboardingui.network.LocaleManager.t("my_vouchers"), fontSize = 15.sp,
                                                        fontWeight = FontWeight.ExtraBold,
                                                        color = Color(0xFF1A1A1A))
                                                    Text("${collectedCodes.size} collected",
                                                        fontSize = 11.sp, color = CS_SEC)
                                                }
                                            }
                                            Row(verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                                Surface(shape = RoundedCornerShape(20.dp),
                                                    color = ORANGE) {
                                                    Text("${collectedCodes.size}",
                                                        color = Color.White, fontSize = 11.sp,
                                                        fontWeight = FontWeight.ExtraBold,
                                                        modifier = Modifier.padding(
                                                            horizontal = 9.dp, vertical = 3.dp))
                                                }
                                                Icon(
                                                    if (showVouchers) Icons.Filled.ExpandLess
                                                    else Icons.Filled.ExpandMore,
                                                    null, tint = ORANGE
                                                )
                                            }
                                        }
                                        // Cards
                                        if (showVouchers) {
                                            val toShow = allVouchers.filter { it.code in collectedCodes }
                                                .ifEmpty {
                                                    collectedCodes.map {
                                                        VoucherItem(it, it, "", "percent", 0.0,
                                                            null, "sitewide", 0.0, "", false, null)
                                                    }
                                                }
                                            LazyRow(
                                                contentPadding = PaddingValues(horizontal = 2.dp, vertical = 4.dp),
                                                horizontalArrangement = Arrangement.spacedBy(10.dp)
                                            ) {
                                                items(toShow, key = { it.code }) { v ->
                                                    VoucherChip(
                                                        voucher = v,
                                                        isApplied = promoCode == v.code && promoApplied,
                                                        isLoading = promoLoading && promoCode == v.code,
                                                        anyApplied = promoApplied,
                                                        discountAmt = discountAmt,
                                                        onApply = { applyVoucher(v.code) }
                                                    )
                                                }
                                            }
                                            if (promoError.isNotEmpty()) {
                                                Row(verticalAlignment = Alignment.CenterVertically,
                                                    horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                                    Icon(Icons.Filled.ErrorOutline, null,
                                                        tint = CS_ERR, modifier = Modifier.size(14.dp))
                                                    Text(promoError, fontSize = 12.sp, color = CS_ERR)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // ── Promo Code ────────────────────────────────────────
                        item {
                            Surface(Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(16.dp),
                                color = CS_CARD,
                                shadowElevation = 2.dp,
                                border = BorderStroke(0.dp, Color.Transparent)) {
                                Column(Modifier.padding(16.dp),
                                    verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                    Row(verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Box(Modifier.size(32.dp)
                                            .background(ORANGE_L, RoundedCornerShape(8.dp)),
                                            contentAlignment = Alignment.Center) {
                                            Icon(Icons.Filled.LocalOffer, null,
                                                tint = ORANGE, modifier = Modifier.size(16.dp))
                                        }
                                        Text(com.example.onboardingui.network.LocaleManager.t("have_promo"), fontSize = 14.sp,
                                            fontWeight = FontWeight.Bold, color = Color(0xFF1A1A1A))
                                    }
                                    if (!promoApplied) {
                                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp),
                                            verticalAlignment = Alignment.CenterVertically) {
                                            OutlinedTextField(
                                                value = promoCode,
                                                onValueChange = {
                                                    promoCode = it.uppercase()
                                                    promoError = ""
                                                },
                                                modifier = Modifier.weight(1f),
                                                placeholder = {
                                                    Text("e.g. SAVE30", color = CS_SEC,
                                                        fontWeight = FontWeight.Medium)
                                                },
                                                singleLine = true,
                                                shape = RoundedCornerShape(12.dp),
                                                colors = OutlinedTextFieldDefaults.colors(
                                                    focusedBorderColor = ORANGE,
                                                    unfocusedBorderColor = CS_OUT,
                                                    focusedTextColor = Color(0xFF1A1A1A),
                                                    unfocusedTextColor = Color(0xFF1A1A1A)
                                                )
                                            )
                                            Button(
                                                onClick = { applyVoucher(promoCode) },
                                                enabled = promoCode.isNotEmpty() && !promoLoading,
                                                shape = RoundedCornerShape(12.dp),
                                                modifier = Modifier.height(56.dp),
                                                colors = ButtonDefaults.buttonColors(
                                                    containerColor = ORANGE,
                                                    disabledContainerColor = CS_OUT)
                                            ) {
                                                if (promoLoading)
                                                    CircularProgressIndicator(Modifier.size(18.dp),
                                                        strokeWidth = 2.dp, color = Color.White)
                                                else
                                                    Text(com.example.onboardingui.network.LocaleManager.t("apply"), color = Color.White,
                                                        fontWeight = FontWeight.Bold, fontSize = 15.sp)
                                            }
                                        }
                                    } else {
                                        // Applied state
                                        Row(Modifier.fillMaxWidth()
                                            .background(CS_GRN_L, RoundedCornerShape(12.dp))
                                            .padding(horizontal = 14.dp, vertical = 10.dp),
                                            horizontalArrangement = Arrangement.SpaceBetween,
                                            verticalAlignment = Alignment.CenterVertically) {
                                            Row(verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                                Icon(Icons.Filled.CheckCircle, null,
                                                    tint = CS_GRN, modifier = Modifier.size(20.dp))
                                                Column {
                                                    Text(promoCode, fontWeight = FontWeight.ExtraBold,
                                                        fontSize = 14.sp, color = CS_GRN,
                                                        letterSpacing = 1.sp)
                                                    Text("Saved PKR ${String.format("%.0f", discountAmt)}",
                                                        fontSize = 12.sp, color = CS_GRN)
                                                }
                                            }
                                            TextButton(onClick = { removeVoucher() }) {
                                                Text(com.example.onboardingui.network.LocaleManager.t("remove"), color = CS_ERR,
                                                    fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                                            }
                                        }
                                    }
                                    if (promoError.isNotEmpty()) {
                                        Row(verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                            Icon(Icons.Filled.ErrorOutline, null,
                                                tint = CS_ERR, modifier = Modifier.size(14.dp))
                                            Text(promoError, fontSize = 12.sp, color = CS_ERR)
                                        }
                                    }
                                }
                            }
                        }

                        // ── Order Summary ─────────────────────────────────────
                        item {
                            Surface(Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(16.dp),
                                color = CS_CARD,
                                shadowElevation = 2.dp,
                                border = BorderStroke(0.dp, Color.Transparent)) {
                                Column(Modifier.padding(16.dp),
                                    verticalArrangement = Arrangement.spacedBy(12.dp)) {
                                    Row(verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Box(Modifier.width(4.dp).height(20.dp)
                                            .background(ORANGE, RoundedCornerShape(2.dp)))
                                        Text(com.example.onboardingui.network.LocaleManager.t("order_summary"), fontSize = 16.sp,
                                            fontWeight = FontWeight.ExtraBold,
                                            color = Color(0xFF1A1A1A))
                                    }
                                    HorizontalDivider(color = CS_OUT.copy(0.5f))
                                    Row(Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.SpaceBetween) {
                                        Text("Subtotal (${cart!!.itemCount} items)",
                                            color = CS_SEC, fontSize = 14.sp)
                                        Text("PKR ${String.format("%.0f", subtotal)}",
                                            fontSize = 14.sp, fontWeight = FontWeight.Medium,
                                            color = Color(0xFF1A1A1A))
                                    }
                                    if (promoApplied && discountAmt > 0) {
                                        Row(Modifier.fillMaxWidth(),
                                            horizontalArrangement = Arrangement.SpaceBetween) {
                                            Text("Discount ($promoCode)",
                                                color = CS_GRN, fontSize = 14.sp)
                                            Text("- PKR ${String.format("%.0f", discountAmt)}",
                                                fontSize = 14.sp, fontWeight = FontWeight.Medium,
                                                color = CS_GRN)
                                        }
                                    }
                                    Row(Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.SpaceBetween) {
                                        Text(com.example.onboardingui.network.LocaleManager.t("delivery"), color = CS_SEC, fontSize = 14.sp)
                                        Row(verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                            Icon(Icons.Filled.LocalShipping, null,
                                                tint = CS_TER, modifier = Modifier.size(14.dp))
                                            Text(com.example.onboardingui.network.LocaleManager.t("free"), fontSize = 14.sp,
                                                fontWeight = FontWeight.Bold, color = CS_TER)
                                        }
                                    }
                                    HorizontalDivider(color = CS_OUT.copy(0.5f))
                                    Row(Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.SpaceBetween,
                                        verticalAlignment = Alignment.CenterVertically) {
                                        Text(com.example.onboardingui.network.LocaleManager.t("total"), fontSize = 16.sp,
                                            fontWeight = FontWeight.Bold, color = Color(0xFF1A1A1A))
                                        Text("PKR ${String.format("%.0f", total)}",
                                            fontSize = 22.sp, fontWeight = FontWeight.Black,
                                            color = ORANGE)
                                    }
                                }
                            }
                        }
                        item { Spacer(Modifier.height(8.dp)) }
                    }
                }
            }

            // Snackbar
            if (snack.isNotEmpty()) {
                Snackbar(
                    modifier = Modifier.align(Alignment.BottomCenter)
                        .padding(16.dp).navigationBarsPadding(),
                    containerColor = Color(0xFF1A1A1A),
                    shape = RoundedCornerShape(12.dp)
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Icon(Icons.Filled.CheckCircle, null,
                            tint = CS_GRN, modifier = Modifier.size(16.dp))
                        Text(snack, color = Color.White, fontSize = 13.sp)
                    }
                }
            }
        }
    }
}
