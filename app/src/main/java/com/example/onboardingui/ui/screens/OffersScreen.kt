package com.example.onboardingui.ui.screens
import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.ui.theme.AppTheme
import com.example.onboardingui.network.AppColors
import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.*
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.onboardingui.AppConfig
import com.example.onboardingui.ui.components.FullScreenLoader
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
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



data class VoucherItem(
    val code: String, val title: String, val description: String,
    val discountType: String, val discountValue: Double,
    val maxDiscountCap: Double?, val scope: String,
    val minOrderAmount: Double, val expiryDate: String,
    val firstOrderOnly: Boolean, val remainingUses: Int?
)

@Composable
@OptIn(ExperimentalMaterial3Api::class)
fun OffersScreen(token: String = "", onBack: () -> Unit = {}) {
    val scope     = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    val context   = LocalContext.current
    val prefs     = remember { context.getSharedPreferences("collected_vouchers", android.content.Context.MODE_PRIVATE) }
    var collectedSet by remember { mutableStateOf(prefs.all.entries.filter { it.value == true }.map { it.key }.toSet()) }
    val baseUrl   = AppConfig.BASE_URL
    var vouchers     by remember { mutableStateOf<List<VoucherItem>>(emptyList()) }
    var loading      by remember { mutableStateOf(true) }
    var error        by remember { mutableStateOf("") }
    var copied       by remember { mutableStateOf("") }
    var isRefreshing by remember { mutableStateOf(false) }

    LaunchedEffect(copied) { if (copied.isNotEmpty()) { delay(2000); copied = "" } }

    suspend fun loadData() {
        loading = true; error = ""
        try {
            val resp = withContext(Dispatchers.IO) {
                val conn = URL("$baseUrl/api/v1/payments/coupons/").openConnection() as HttpURLConnection
                conn.requestMethod = "GET"; conn.connectTimeout = 10_000; conn.readTimeout = 10_000
                JSONObject(conn.inputStream.bufferedReader().readText())
            }
            if (resp.optBoolean("success")) {
                val arr = resp.optJSONArray("data") ?: return
                vouchers = (0 until arr.length()).map {
                    val c = arr.getJSONObject(it)
                    VoucherItem(
                        code = c.optString("code"), title = c.optString("title").ifEmpty { c.optString("code") },
                        description = c.optString("description"), discountType = c.optString("discount_type"),
                        discountValue = c.optDouble("discount_value", 0.0),
                        maxDiscountCap = if (c.isNull("max_discount_cap")) null else c.optDouble("max_discount_cap"),
                        scope = c.optString("scope", "sitewide"), minOrderAmount = c.optDouble("min_order_amount", 0.0),
                        expiryDate = c.optString("expiry_date"), firstOrderOnly = c.optBoolean("first_order_only", false),
                        remainingUses = if (c.isNull("remaining_uses")) null else c.optInt("remaining_uses")
                    )
                }
            } else error = "Could not load vouchers."
        } catch (e: Exception) { error = com.example.onboardingui.network.LocaleManager.t("network_error_retry") }
        finally { loading = false; isRefreshing = false }
    }
    LaunchedEffect(Unit) { loadData() }

    Scaffold(
        containerColor = Color(0xFFF5F5F5),
        topBar = {
            Box(
                Modifier.fillMaxWidth()
                    .background(Brush.horizontalGradient(listOf(
                        Color(0xFFBF360C), Color(0xFFE65100), Color(0xFFFF8F00))))
                    .statusBarsPadding()
                    .padding(horizontal = 4.dp, vertical = 10.dp)
            ) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Filled.ArrowBack, null, tint = Color.White)
                    }
                    Column(Modifier.weight(1f)) {
                        Text(com.example.onboardingui.network.LocaleManager.t("voucher_center"), color = Color.White,
                            fontSize = (18f * AccessibilityManager.fontSizeMultiplier).sp,
                            fontWeight = FontWeight.Black)
                        Text("${vouchers.size} vouchers available",
                            color = Color.White.copy(0.85f),
                            fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp)
                    }
                    Surface(shape = RoundedCornerShape(20.dp),
                        color = Color.White.copy(0.2f),
                        modifier = Modifier.padding(end = 8.dp)) {
                        Row(Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            Icon(Icons.Filled.LocalOffer, null,
                                tint = Color.White, modifier = Modifier.size(13.dp))
                            Text("${collectedSet.size} Collected",
                                color = Color.White, fontSize = 11.sp,
                                fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }
        }
    ) { pd ->
        when {
            loading -> FullScreenLoader()
            error.isNotEmpty() -> Box(Modifier.fillMaxSize().padding(pd), contentAlignment = Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(Icons.Filled.WifiOff, null, tint = Color(0xFF8A7060), modifier = Modifier.size(48.dp))
                    Text(error, color = Color(0xFF8A7060), textAlign = TextAlign.Center)
                    Button(onClick = { error = ""; loading = true },
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100)),
                        shape = RoundedCornerShape(12.dp)) { Text(com.example.onboardingui.network.LocaleManager.t("retry"), color = Color.White) }
                }
            }
            else -> PullToRefreshBox(isRefreshing = isRefreshing,
                onRefresh = { isRefreshing = true; scope.launch { loadData() } },
                modifier = Modifier.fillMaxSize().padding(pd)) {
                LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 32.dp)) {
                    val storeV = vouchers.filter { !it.firstOrderOnly && it.scope == "sitewide" }
                    val catV   = vouchers.filter { it.scope == "category" }
                    val newV   = vouchers.filter { it.firstOrderOnly }
                    data class VGrp(val title: String, val color: Color, val icon: androidx.compose.ui.graphics.vector.ImageVector, val items: List<VoucherItem>)
                    val allGroups = listOf(
                        VGrp(com.example.onboardingui.network.LocaleManager.t("store_vouchers"), Color(0xFFE65100), Icons.Filled.LocalOffer, storeV),
                        VGrp(com.example.onboardingui.network.LocaleManager.t("category_vouchers"), Color(0xFF1565C0), Icons.Filled.Category, catV),
                        VGrp(com.example.onboardingui.network.LocaleManager.t("new_user_vouchers"), Color(0xFF2E7D32), Icons.Filled.CardGiftcard, newV)
                    )
                    allGroups.forEach { group ->
                        if (group.items.isNotEmpty()) {
                            item(key = group.title) {
                                Column(Modifier.fillMaxWidth()) {
                                    Box(Modifier.fillMaxWidth().height(3.dp)
                                        .background(Brush.horizontalGradient(listOf(group.color, group.color.copy(0.3f)))))
                                    Row(
                                        Modifier.fillMaxWidth().background(group.color.copy(0.06f))
                                            .padding(horizontal = 14.dp, vertical = 12.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.SpaceBetween
                                    ) {
                                        Row(verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                            Surface(shape = RoundedCornerShape(10.dp),
                                                color = group.color, modifier = Modifier.size(40.dp)) {
                                                Box(contentAlignment = Alignment.Center) {
                                                    Icon(group.icon, null, tint = Color.White, modifier = Modifier.size(22.dp))
                                                }
                                            }
                                            Text(group.title, fontWeight = FontWeight.ExtraBold,
                                                fontSize = 15.sp, color = Color(0xFF1A1A1A))
                                        }
                                        Surface(shape = RoundedCornerShape(20.dp), color = group.color.copy(0.12f)) {
                                            Text("${group.items.size}", color = group.color, fontSize = 12.sp,
                                                fontWeight = FontWeight.ExtraBold,
                                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp))
                                        }
                                    }
                                }
                            }
                            item(key = group.title + "_row") {
                                LazyRow(
                                    contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp),
                                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                                ) {
                                    items(group.items, key = { it.code }) { v ->
                                        VoucherCard(
                                            voucher = v,
                                            isCopied = copied == v.code,
                                            isCollected = v.code in collectedSet,
                                            onCopy = { clipboard.setText(AnnotatedString(v.code)); copied = v.code },
                                            onCollect = {
                                                val cur = v.code in collectedSet
                                                prefs.edit().putBoolean(v.code, !cur).apply()
                                                collectedSet = if (cur) collectedSet - v.code else collectedSet + v.code
                                            }
                                        )
                                    }
                                }
                            }
                            item(key = group.title + "_sp") {
                                Spacer(Modifier.height(8.dp).fillMaxWidth().background(Color(0xFFF5F5F5)))
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun VoucherCard(voucher: VoucherItem, isCopied: Boolean,
    isCollected: Boolean = false, onCopy: () -> Unit, onCollect: () -> Unit = {}) {
    val isPercent = voucher.discountType == "percent"
    val now = System.currentTimeMillis()
    val fmt = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.getDefault())
    val expMs = try { fmt.parse(voucher.expiryDate.take(19))?.time ?: Long.MAX_VALUE } catch (e: Exception) { Long.MAX_VALUE }
    val expiringSoon = (expMs - now) in 0..(7L * 24 * 60 * 60 * 1000)
    val expiry = try { SimpleDateFormat("dd MMM yy", Locale.getDefault()).format(Date(expMs)) } catch (e: Exception) { "" }
    val bgColor = Color(0xFFE65100)
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = Color.White,
        border = BorderStroke(1.dp, bgColor.copy(0.25f)),
        shadowElevation = 4.dp,
        modifier = Modifier.width(185.dp).padding(vertical = 4.dp)
    ) {
        Column {
            Box(
                Modifier.fillMaxWidth().height(52.dp)
                    .background(bgColor, RoundedCornerShape(topStart = 14.dp, topEnd = 14.dp)),
                contentAlignment = Alignment.Center
            ) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.Center) {
                    if (isPercent) {
                        Text("${voucher.discountValue.toInt()}", color = Color.White, fontSize = 24.sp,
                            fontWeight = FontWeight.Black, lineHeight = 24.sp)
                        Column {
                            Text("%", color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Black)
                            Text("OFF", color = Color.White.copy(0.85f), fontSize = 8.sp, fontWeight = FontWeight.Bold)
                        }
                    } else {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text("PKR", color = Color.White.copy(0.85f), fontSize = 9.sp, fontWeight = FontWeight.Bold)
                            Text("${voucher.discountValue.toInt()}", color = Color.White,
                                fontSize = if (voucher.discountValue >= 1000) 20.sp else 24.sp,
                                fontWeight = FontWeight.Black, lineHeight = 24.sp)
                            Text("OFF", color = Color.White.copy(0.85f), fontSize = 8.sp, fontWeight = FontWeight.Bold)
                        }
                    }
                }
                Row(Modifier.align(Alignment.TopEnd).padding(4.dp), horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                    if (expiringSoon) {
                        Surface(shape = RoundedCornerShape(4.dp), color = Color(0xFFD32F2F)) {
                            Text("EXPIRING", color = Color.White, fontSize = 7.sp, fontWeight = FontWeight.ExtraBold,
                                modifier = Modifier.padding(horizontal = 4.dp, vertical = 2.dp))
                        }
                    }
                    if (voucher.firstOrderOnly) {
                        Surface(shape = RoundedCornerShape(4.dp), color = Color.White.copy(0.25f)) {
                            Text("NEW USER", color = Color.White, fontSize = 7.sp, fontWeight = FontWeight.ExtraBold,
                                modifier = Modifier.padding(horizontal = 4.dp, vertical = 2.dp))
                        }
                    }
                }
                if (isCollected) {
                    Box(Modifier.matchParentSize()
                        .background(Color.Black.copy(0.38f), RoundedCornerShape(topStart = 14.dp, topEnd = 14.dp)),
                        contentAlignment = Alignment.Center) {
                        Surface(shape = RoundedCornerShape(3.dp), color = Color.Transparent,
                            border = BorderStroke(2.dp, Color.White), modifier = Modifier.rotate(-20f)) {
                            Text(com.example.onboardingui.network.LocaleManager.t("collected"), color = Color.White, fontSize = 12.sp,
                                fontWeight = FontWeight.ExtraBold, letterSpacing = 2.sp,
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp))
                        }
                    }
                }
            }
            Column(Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 7.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(voucher.title, fontWeight = FontWeight.Bold, fontSize = 13.sp,
                    color = Color(0xFF1A1A1A), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Surface(shape = RoundedCornerShape(5.dp), color = bgColor.copy(0.09f),
                    border = BorderStroke(1.dp, bgColor.copy(0.35f))) {
                    Text(voucher.code, color = bgColor, fontSize = 11.sp,
                        fontWeight = FontWeight.ExtraBold, letterSpacing = 1.sp,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp))
                }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.Bottom) {
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        if (voucher.minOrderAmount > 0) {
                            Text("Min. PKR ${voucher.minOrderAmount.toInt()}", fontSize = 9.sp, color = Color(0xFF8A7060))
                        }
                        if (expiry.isNotEmpty()) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                                Icon(Icons.Filled.Schedule, null,
                                    tint = if (expiringSoon) Color(0xFFD32F2F) else Color(0xFF8A7060),
                                    modifier = Modifier.size(10.dp))
                                Text(expiry, fontSize = 10.sp,
                                    color = if (expiringSoon) Color(0xFFD32F2F) else Color(0xFF8A7060))
                            }
                        }
                    }
                    Surface(
                        shape = RoundedCornerShape(8.dp),
                        color = if (isCollected) Color.White else bgColor,
                        border = if (isCollected) BorderStroke(1.5.dp, bgColor) else null,
                        shadowElevation = if (isCollected) 0.dp else 2.dp,
                        modifier = Modifier.height(30.dp).wrapContentWidth().clickable { onCollect() }
                    ) {
                        Row(Modifier.padding(horizontal = 10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            Icon(if (isCollected) Icons.Filled.Check else Icons.Filled.ConfirmationNumber, null,
                                tint = if (isCollected) bgColor else Color.White, modifier = Modifier.size(14.dp))
                            Text(if (isCollected) com.example.onboardingui.network.LocaleManager.t("collected") else com.example.onboardingui.network.LocaleManager.t("collect"),
                                color = if (isCollected) bgColor else Color.White,
                                fontSize = 12.sp, fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }
        }
    }
}
