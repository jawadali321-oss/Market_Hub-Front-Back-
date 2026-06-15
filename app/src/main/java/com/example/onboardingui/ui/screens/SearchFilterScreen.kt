package com.example.onboardingui.ui.screens

import com.example.onboardingui.network.AccessibilityManager
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

private val ORANGE = Color(0xFFE65100)
private val ORANGE_LIGHT = Color(0xFFFFF3E0)
private val BG = Color(0xFFF5F5F5)
private val T = com.example.onboardingui.network.LocaleManager

private data class SProduct(
    val id: String, val title: String, val price: String,
    val currentPrice: String, val discountPct: String,
    val isOnSale: Boolean, val imageUrl: String, val categoryName: String
)

private data class SCat(val id: Int, val name: String)

private suspend fun searchProducts(
    token: String, query: String, categoryId: Int?,
    minPrice: String, maxPrice: String, ordering: String, page: Int,
    onSale: Boolean = false, inStock: Boolean = false
): Pair<List<SProduct>, Boolean> = withContext(Dispatchers.IO) {
    try {
        val params = mutableListOf("page=$page", "page_size=20")
        if (query.isNotBlank()) params.add("search=${query.trim()}")
        if (categoryId != null) params.add("category=$categoryId")
        if (minPrice.isNotBlank()) params.add("min_price=$minPrice")
        if (maxPrice.isNotBlank()) params.add("max_price=$maxPrice")
        if (ordering.isNotBlank()) params.add("ordering=$ordering")
        if (onSale) params.add("on_sale=true")
        if (inStock) params.add("in_stock=true")
        val url = "https://rinsing-corsage-astonish.ngrok-free.dev/api/v1/products/?${params.joinToString("&")}"
        val c = URL(url).openConnection() as HttpURLConnection
        c.setRequestProperty("Authorization", "Bearer $token")
        c.connectTimeout = 8000; c.readTimeout = 8000
        if (c.responseCode == 200) {
            val j = JSONObject(c.inputStream.bufferedReader().readText())
            val arr = j.optJSONArray("data") ?: return@withContext Pair(emptyList(), false)
            val hasNext = j.optJSONObject("pagination")?.optBoolean("has_next", false) ?: false
            val list = (0 until arr.length()).map {
                val p = arr.getJSONObject(it)
                SProduct(
                    p.optString("id"), p.optString("title"),
                    p.optString("price"), p.optString("current_price"),
                    p.optString("discount_pct"), p.optBoolean("is_on_sale"),
                    p.optString("primary_image"), p.optString("category_name")
                )
            }
            Pair(list, hasNext)
        } else Pair(emptyList(), false)
    } catch (e: Exception) { Pair(emptyList(), false) }
}

private suspend fun fetchCategories(token: String): List<SCat> = withContext(Dispatchers.IO) {
    try {
        val c = URL("https://rinsing-corsage-astonish.ngrok-free.dev/api/v1/categories/").openConnection() as HttpURLConnection
        c.setRequestProperty("Authorization", "Bearer $token")
        c.connectTimeout = 5000; c.readTimeout = 5000
        if (c.responseCode == 200) {
            val arr = JSONObject(c.inputStream.bufferedReader().readText()).optJSONArray("data") ?: return@withContext emptyList()
            (0 until arr.length()).map {
                val cat = arr.getJSONObject(it)
                SCat(cat.optInt("id"), cat.optString("name"))
            }
        } else emptyList()
    } catch (e: Exception) { emptyList() }
}

@Composable
fun SearchFilterScreen(
    token: String = "",
    initialQuery: String = "",
    onBack: () -> Unit = {},
    onProductClick: (String) -> Unit = {},
    onCheckout: (String) -> Unit = {},
    onBuyNow: () -> Unit = {},
    onLogout: () -> Unit = {}, onSuccess: () -> Unit = {},
    onSaved: () -> Unit = {}, onOrderClick: (String) -> Unit = {},
    onAddProduct: () -> Unit = {}, onKycClick: () -> Unit = {},
    onTrackOrder: (String) -> Unit = {}, onContinueShopping: () -> Unit = {},
    onAddToCart: () -> Unit = {}, onOrderPlaced: (String) -> Unit = {},
    productId: String = "", orderId: String = "", cartTotal: String = ""
) {
    val scope = rememberCoroutineScope()
    val focusManager = LocalFocusManager.current
    val focusRequester = remember { FocusRequester() }

    var query by remember { mutableStateOf(initialQuery) }
    var selectedCat by remember { mutableStateOf<SCat?>(null) }
    var minPrice by remember { mutableStateOf("") }
    var maxPrice by remember { mutableStateOf("") }
    var ordering by remember { mutableStateOf("") }
    var onSale by remember { mutableStateOf(false) }
    var inStock by remember { mutableStateOf(false) }
    var showFilters by remember { mutableStateOf(false) }
    var products by remember { mutableStateOf<List<SProduct>>(emptyList()) }
    var categories by remember { mutableStateOf<List<SCat>>(emptyList()) }
    var isLoading by remember { mutableStateOf(false) }
    var hasNext by remember { mutableStateOf(false) }
    var page by remember { mutableStateOf(1) }
    var searchJob by remember { mutableStateOf<Job?>(null) }

    val sortOptions = listOf(
        T.t("relevance") to "",
        T.t("price_low_high") to "price",
        T.t("price_high_low") to "-price",
        T.t("newest") to "-created_at"
    )
    var selectedSort by remember { mutableStateOf(sortOptions[0]) }

    fun doSearch(resetPage: Boolean = true) {
        if (resetPage) page = 1
        searchJob?.cancel()
        searchJob = scope.launch {
            isLoading = true
            val (result, next) = searchProducts(token, query, selectedCat?.id, minPrice, maxPrice, ordering, page, onSale, inStock)
            if (resetPage) products = result else products = products + result
            hasNext = next
            isLoading = false
        }
    }

    LaunchedEffect(Unit) {
        categories = fetchCategories(token)
        doSearch()
        focusRequester.requestFocus()
    }

    LaunchedEffect(query) { delay(400); doSearch() }

    Column(Modifier.fillMaxSize().background(BG)) {

        // ── Orange Header ─────────────────────────────────────
        Box(
            Modifier.fillMaxWidth().background(
                Brush.verticalGradient(listOf(Color(0xFFE65100), Color(0xFFBF360C)))
            )
        ) {
            Column(Modifier.statusBarsPadding().padding(bottom = 12.dp)) {
                Row(
                    Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Filled.ArrowBack, null, tint = Color.White)
                    }
                    OutlinedTextField(
                        value = query,
                        onValueChange = { query = it },
                        placeholder = { Text(T.t("search_products"), color = Color.White.copy(alpha = 0.7f), fontSize = 14.sp) },
                        modifier = Modifier.weight(1f).focusRequester(focusRequester),
                        singleLine = true,
                        shape = RoundedCornerShape(24.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = Color.White,
                            unfocusedBorderColor = Color.White.copy(alpha = 0.5f),
                            focusedTextColor = Color.White,
                            unfocusedTextColor = Color.White,
                            cursorColor = Color.White
                        ),
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                        keyboardActions = KeyboardActions(onSearch = { focusManager.clearFocus(); doSearch() }),
                        leadingIcon = { Icon(Icons.Filled.Search, null, tint = Color.White.copy(alpha = 0.7f)) },
                        trailingIcon = {
                            if (query.isNotEmpty()) IconButton(onClick = { query = "" }) {
                                Icon(Icons.Filled.Close, null, tint = Color.White)
                            }
                        }
                    )
                    IconButton(onClick = { showFilters = !showFilters }) {
                        Icon(
                            Icons.Filled.Tune, null,
                            tint = if (showFilters || minPrice.isNotBlank() || maxPrice.isNotBlank())
                                Color(0xFFFFC107) else Color.White
                        )
                    }
                }

                // Category chips
                if (categories.isNotEmpty()) {
                    LazyRow(
                        contentPadding = PaddingValues(horizontal = 12.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        item {
                            SChip(
                                label = T.t("all"),
                                selected = selectedCat == null,
                                selectedColor = Color.White,
                                selectedTextColor = ORANGE,
                                unselectedColor = Color.White.copy(alpha = 0.2f),
                                unselectedTextColor = Color.White
                            ) { selectedCat = null; doSearch() }
                        }
                        items(categories) { cat ->
                            SChip(
                                label = cat.name,
                                selected = selectedCat?.id == cat.id,
                                selectedColor = Color.White,
                                selectedTextColor = ORANGE,
                                unselectedColor = Color.White.copy(alpha = 0.2f),
                                unselectedTextColor = Color.White
                            ) { selectedCat = if (selectedCat?.id == cat.id) null else cat; doSearch() }
                        }
                    }
                }
            }
        }

        // ── Filter bar ────────────────────────────────────────
        Surface(shadowElevation = 2.dp, color = Color.White) {
            Column {
                // Sort row
                LazyRow(
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    items(sortOptions) { opt ->
                        SChip(
                            label = opt.first,
                            selected = selectedSort == opt,
                            selectedColor = ORANGE,
                            selectedTextColor = Color.White,
                            unselectedColor = Color(0xFFF5F5F5),
                            unselectedTextColor = Color(0xFF1A1A1A)
                        ) { selectedSort = opt; ordering = opt.second; doSearch() }
                    }
                }

                // Quick filters
                Row(
                    Modifier.fillMaxWidth().padding(horizontal = 12.dp).padding(bottom = 8.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    SChip(
                        label = T.t("on_sale"),
                        selected = onSale,
                        selectedColor = ORANGE,
                        selectedTextColor = Color.White,
                        unselectedColor = ORANGE_LIGHT,
                        unselectedTextColor = ORANGE
                    ) { onSale = !onSale; doSearch() }

                    SChip(
                        label = T.t("top_rated"),
                        selected = ordering == "-avg_rating",
                        selectedColor = Color(0xFF1A1A1A),
                        selectedTextColor = Color.White,
                        unselectedColor = Color(0xFFF5F5F5),
                        unselectedTextColor = Color(0xFF1A1A1A)
                    ) { ordering = if (ordering == "-avg_rating") "" else "-avg_rating"; doSearch() }

                    SChip(
                        label = T.t("in_stock"),
                        selected = inStock,
                        selectedColor = Color(0xFF2E7D32),
                        selectedTextColor = Color.White,
                        unselectedColor = Color(0xFFE8F5E9),
                        unselectedTextColor = Color(0xFF2E7D32)
                    ) { inStock = !inStock; doSearch() }
                }

                // Price filter
                if (showFilters) {
                    Row(
                        Modifier.fillMaxWidth().padding(horizontal = 12.dp).padding(bottom = 10.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        OutlinedTextField(
                            value = minPrice,
                            onValueChange = { minPrice = it },
                            placeholder = { Text("Min PKR", fontSize = 12.sp, color = Color(0xFF9E9E9E)) },
                            modifier = Modifier.weight(1f),
                            singleLine = true,
                            shape = RoundedCornerShape(10.dp),
                            colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = ORANGE, unfocusedBorderColor = Color(0xFFE0E0E0)),
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number, imeAction = ImeAction.Next)
                        )
                        Text("—", color = Color(0xFF9E9E9E), fontWeight = FontWeight.Bold)
                        OutlinedTextField(
                            value = maxPrice,
                            onValueChange = { maxPrice = it },
                            placeholder = { Text("Max PKR", fontSize = 12.sp, color = Color(0xFF9E9E9E)) },
                            modifier = Modifier.weight(1f),
                            singleLine = true,
                            shape = RoundedCornerShape(10.dp),
                            colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = ORANGE, unfocusedBorderColor = Color(0xFFE0E0E0)),
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number, imeAction = ImeAction.Search),
                            keyboardActions = KeyboardActions(onSearch = { focusManager.clearFocus(); doSearch() })
                        )
                        Button(
                            onClick = { focusManager.clearFocus(); doSearch() },
                            colors = ButtonDefaults.buttonColors(containerColor = ORANGE),
                            shape = RoundedCornerShape(10.dp),
                            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 10.dp)
                        ) { Text(T.t("apply"), fontSize = 13.sp, fontWeight = FontWeight.Bold) }
                    }
                }
            }
        }

        // ── Results ───────────────────────────────────────────
        when {
            isLoading && products.isEmpty() -> {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(color = ORANGE)
                }
            }
            products.isEmpty() && !isLoading -> {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Icon(Icons.Filled.SearchOff, null, tint = Color(0xFFBDBDBD), modifier = Modifier.size(64.dp))
                        Text(T.t("no_products_found"), color = Color(0xFF757575), fontWeight = FontWeight.Medium, fontSize = 15.sp)
                        if (query.isNotBlank() || selectedCat != null || minPrice.isNotBlank() || maxPrice.isNotBlank()) {
                            OutlinedButton(
                                onClick = { query = ""; selectedCat = null; minPrice = ""; maxPrice = ""; ordering = ""; selectedSort = sortOptions[0]; doSearch() },
                                border = androidx.compose.foundation.BorderStroke(1.dp, ORANGE),
                                shape = RoundedCornerShape(20.dp)
                            ) { Text(T.t("clear_filters"), color = ORANGE) }
                        }
                    }
                }
            }
            else -> {
                LazyVerticalGrid(
                    columns = GridCells.Fixed(2),
                    contentPadding = PaddingValues(12.dp),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                    modifier = Modifier.fillMaxSize()
                ) {
                    items(products) { p -> SearchProductCard(p, onProductClick) }
                    if (hasNext) {
                        item {
                            LaunchedEffect(Unit) {
                                page++
                                val (more, next) = searchProducts(token, query, selectedCat?.id, minPrice, maxPrice, ordering, page)
                                products = products + more
                                hasNext = next
                            }
                            Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
                                CircularProgressIndicator(color = ORANGE, modifier = Modifier.size(24.dp))
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SChip(
    label: String,
    selected: Boolean,
    selectedColor: Color,
    selectedTextColor: Color,
    unselectedColor: Color,
    unselectedTextColor: Color,
    onClick: () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(20.dp),
        color = if (selected) selectedColor else unselectedColor,
        modifier = Modifier.clickable(onClick = onClick)
    ) {
        Text(
            label,
            fontSize = 12.sp,
            fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal,
            color = if (selected) selectedTextColor else unselectedTextColor,
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 7.dp)
        )
    }
}

@Composable
private fun SearchProductCard(p: SProduct, onClick: (String) -> Unit) {
    val disc = p.discountPct.toDoubleOrNull()?.toInt() ?: 0
    Card(
        modifier = Modifier.fillMaxWidth().clickable { onClick(p.id) },
        shape = RoundedCornerShape(12.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White),
        elevation = CardDefaults.cardElevation(2.dp)
    ) {
        Column {
            Box {
                AsyncImage(
                    ImageRequest.Builder(LocalContext.current).data(p.imageUrl).crossfade(true).build(),
                    null,
                    modifier = Modifier.fillMaxWidth().height(150.dp)
                        .clip(RoundedCornerShape(topStart = 12.dp, topEnd = 12.dp))
                        .background(Color(0xFFF5F5F5)),
                    contentScale = ContentScale.Crop
                )
                if (disc > 0) {
                    Surface(
                        shape = RoundedCornerShape(bottomEnd = 8.dp),
                        color = ORANGE,
                        modifier = Modifier.align(Alignment.TopStart)
                    ) {
                        Text("-$disc%", color = Color.White, fontSize = 11.sp,
                            fontWeight = FontWeight.ExtraBold,
                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 3.dp))
                    }
                }
            }
            Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(p.title, fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
                    maxLines = 2, overflow = TextOverflow.Ellipsis, color = Color(0xFF1A1A1A))
                if (p.isOnSale && disc > 0) {
                    Row(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text("PKR ${p.currentPrice.toDoubleOrNull()?.toLong() ?: p.currentPrice}",
                            color = ORANGE, fontWeight = FontWeight.ExtraBold, fontSize = 14.sp)
                        Text("PKR ${p.price.toDoubleOrNull()?.toLong() ?: p.price}",
                            color = Color(0xFF9E9E9E), fontSize = 11.sp,
                            style = androidx.compose.ui.text.TextStyle(textDecoration = androidx.compose.ui.text.style.TextDecoration.LineThrough))
                    }
                } else {
                    Text("PKR ${p.currentPrice.toDoubleOrNull()?.toLong() ?: p.currentPrice}",
                        color = ORANGE, fontWeight = FontWeight.ExtraBold, fontSize = 14.sp)
                }
                Text(p.categoryName, fontSize = 10.sp, color = Color(0xFF9E9E9E))
            }
        }
    }
}
