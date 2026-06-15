package com.example.onboardingui.ui.screens

import com.example.onboardingui.ui.theme.AppTheme
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.grid.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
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
private val BP_ORANGE   @androidx.compose.runtime.Composable get() = AppTheme.colors.accentColor
private val BP_ORANGE_D @androidx.compose.runtime.Composable get() = AppTheme.colors.accentColor
private val BP_ORANGE_M @androidx.compose.runtime.Composable get() = AppTheme.colors.accentColor.copy(alpha = 0.2f)
private val BP_ORANGE_L @androidx.compose.runtime.Composable get() = AppTheme.colors.accentColor.copy(alpha = 0.1f)
private val BP_BG       @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundPrimary
private val BP_WHITE    @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundCard
private val BP_SEC      @androidx.compose.runtime.Composable get() = AppTheme.colors.textHint
private val BP_GREEN    @androidx.compose.runtime.Composable get() = AppTheme.colors.successColor


private val C_SURFACE @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundCard
private val C_GRAY    @androidx.compose.runtime.Composable get() = AppTheme.colors.textHint
private val C_ERROR   @androidx.compose.runtime.Composable get() = AppTheme.colors.errorColor




private data class BPProduct(
    val id: String, val title: String,
    val price: String, val currentPrice: String,
    val discountPct: Double, val isOnSale: Boolean,
    val image: String?, val categoryName: String,
    val currency: String
)

private suspend fun bpFetch(url: String, token: String): List<BPProduct> =
    withContext(Dispatchers.IO) {
        try {
            val c = URL(url).openConnection() as HttpURLConnection
            c.requestMethod = "GET"
            c.connectTimeout = 10000; c.readTimeout = 10000
            if (token.isNotEmpty()) c.setRequestProperty("Authorization", "Bearer $token")
            if (c.responseCode != 200) return@withContext emptyList()
            val arr = JSONObject(c.inputStream.bufferedReader().readText()).optJSONArray("data") ?: return@withContext emptyList()
            (0 until arr.length()).map {
                val p = arr.getJSONObject(it)
                BPProduct(
                    id = p.optString("id"),
                    title = p.optString("title"),
                    price = p.optString("price"),
                    currentPrice = p.optString("current_price"),
                    discountPct = p.optDouble("discount_pct", 0.0),
                    isOnSale = p.optBoolean("is_on_sale", false),
                    image = p.optString("primary_image").takeIf { s -> s.isNotEmpty() && s != "null" },
                    categoryName = p.optString("category_name"),
                    currency = p.optString("currency", "PKR")
                )
            }
        } catch (e: Exception) { emptyList() }
    }

private fun buildUrl(baseUrl: String, actionType: String, actionValue: String): String {
    return when (actionType) {
        "sale"         -> "$baseUrl/api/v1/products/?on_sale=true&ordering=-discount_pct&page_size=40"
        "new_arrivals" -> "$baseUrl/api/v1/products/?ordering=-created_at&page_size=40"
        "category"     -> "$baseUrl/api/v1/products/?category_slug=$actionValue&ordering=-view_count&page_size=40"
        "search"       -> "$baseUrl/api/v1/products/search/?q=$actionValue&page_size=40"
        "product"      -> "$baseUrl/api/v1/products/$actionValue/"
        else           -> "$baseUrl/api/v1/products/?page_size=40"
    }
}

@Composable
fun BannerProductsScreen(
    token: String = "",
    linkUrl: String = "",
    actionType: String = "none",
    actionValue: String = "",
    title: String = "Products",
    baseUrl: String = com.example.onboardingui.AppConfig.BASE_URL,
    onBack: () -> Unit = {},
    onProductClick: (String) -> Unit = {}
) {
    var products by remember { mutableStateOf<List<BPProduct>>(emptyList()) }
    var loading  by remember { mutableStateOf(true) }

    LaunchedEffect(linkUrl) {
        loading = true
        products = bpFetch(buildUrl(baseUrl, actionType, actionValue), token)
        loading = false
    }

    Scaffold(
        containerColor = BP_BG,
        topBar = {
            Box(
                Modifier.fillMaxWidth()
                    .background(Brush.horizontalGradient(listOf(BP_ORANGE_D, BP_ORANGE, BP_ORANGE_M)))
                    .statusBarsPadding()
                    .padding(horizontal = 4.dp, vertical = 8.dp)
            ) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Filled.ArrowBack, null, tint = Color.White)
                    }
                    Column(Modifier.weight(1f)) {
                        Text(title, color = Color.White, fontSize = 20.sp,
                            fontWeight = FontWeight.Black)
                        if (!loading)
                            Text("${products.size} products",
                                color = Color.White.copy(0.85f), fontSize = 12.sp)
                    }
                }
            }
        }
    ) { pad ->
        when {
            loading -> Box(Modifier.fillMaxSize().padding(pad), Alignment.Center) {
                CircularProgressIndicator(color = BP_ORANGE)
            }
            products.isEmpty() -> Box(Modifier.fillMaxSize().padding(pad), Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Icon(Icons.Filled.SearchOff, null, tint = BP_SEC,
                        modifier = Modifier.size(64.dp))
                    Text(com.example.onboardingui.network.LocaleManager.t("no_products_found"), fontSize = 18.sp,
                        fontWeight = FontWeight.Bold, color = Color(0xFF1A1A1A))
                    Button(onClick = onBack,
                        colors = ButtonDefaults.buttonColors(containerColor = BP_ORANGE),
                        shape = RoundedCornerShape(12.dp)) {
                        Text(com.example.onboardingui.network.LocaleManager.t("go_back"), color = Color.White, fontWeight = FontWeight.Bold)
                    }
                }
            }
            else -> LazyVerticalGrid(
                columns = GridCells.Fixed(2),
                modifier = Modifier.fillMaxSize().padding(pad),
                contentPadding = PaddingValues(12.dp),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                items(products) { p ->
                    Surface(
                        modifier = Modifier.fillMaxWidth().clickable { onProductClick(p.id) },
                        shape = RoundedCornerShape(14.dp),
                        color = BP_WHITE,
                        shadowElevation = 3.dp
                    ) {
                        Column {
                            Box(
                                Modifier.fillMaxWidth().height(150.dp)
                                    .background(BP_ORANGE_L,
                                        RoundedCornerShape(topStart = 14.dp, topEnd = 14.dp))
                            ) {
                                AsyncImage(
                                    ImageRequest.Builder(LocalContext.current)
                                        .data(p.image).crossfade(true).build(),
                                    null,
                                    Modifier.fillMaxSize()
                                        .clip(RoundedCornerShape(topStart = 14.dp, topEnd = 14.dp)),
                                    contentScale = ContentScale.Crop
                                )
                                if (p.isOnSale && p.discountPct > 0) {
                                    Surface(
                                        shape = RoundedCornerShape(bottomEnd = 10.dp),
                                        color = BP_ORANGE,
                                        modifier = Modifier.align(Alignment.TopStart)
                                    ) {
                                        Text("-${p.discountPct.toInt()}%",
                                            color = Color.White, fontSize = 11.sp,
                                            fontWeight = FontWeight.ExtraBold,
                                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp))
                                    }
                                }
                            }
                            Column(Modifier.padding(10.dp),
                                verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(p.title, fontSize = 13.sp,
                                    fontWeight = FontWeight.SemiBold,
                                    color = Color(0xFF1A1A1A),
                                    maxLines = 2, overflow = TextOverflow.Ellipsis)
                                Text(p.categoryName, fontSize = 11.sp, color = BP_SEC)
                                Row(verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                    Text("${p.currency} ${p.currentPrice.toDoubleOrNull()?.toLong() ?: p.currentPrice}",
                                        fontSize = 14.sp, fontWeight = FontWeight.ExtraBold,
                                        color = BP_ORANGE)
                                    if (p.isOnSale) {
                                        Text("${p.currency} ${p.price.toDoubleOrNull()?.toLong() ?: p.price}",
                                            fontSize = 11.sp, color = BP_SEC,
                                            textDecoration = TextDecoration.LineThrough)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
