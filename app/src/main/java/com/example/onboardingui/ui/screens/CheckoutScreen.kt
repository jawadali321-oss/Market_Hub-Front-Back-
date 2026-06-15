package com.example.onboardingui.ui.screens
import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.ui.theme.AppTheme
import com.example.onboardingui.network.AppColors


import com.example.onboardingui.AppConfig
import androidx.activity.compose.BackHandler
import androidx.compose.animation.*
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.TextFieldValue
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
import androidx.activity.compose.rememberLauncherForActivityResult
import com.stripe.android.PaymentConfiguration
import android.Manifest
import android.content.pm.PackageManager
import android.location.Location
import androidx.core.content.ContextCompat
import androidx.activity.result.contract.ActivityResultContracts
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import android.webkit.WebView
import com.stripe.android.Stripe
import com.stripe.android.model.PaymentMethodCreateParams
import androidx.activity.compose.LocalActivityResultRegistryOwner
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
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
private val C_BG      @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundPrimary
private val C_SURFACE @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundCard
private val C_ON_BG   @androidx.compose.runtime.Composable get() = AppTheme.colors.textPrimary
private val C_GRAY    @androidx.compose.runtime.Composable get() = AppTheme.colors.textHint
private val C_DIVIDER @androidx.compose.runtime.Composable get() = AppTheme.colors.divider
private val C_ERROR   @androidx.compose.runtime.Composable get() = AppTheme.colors.errorColor


// ── Brand Colors ─────────────────────────────────────────────────
private val CKP get() = AppColors.primary()
private val CKPC get() = AppColors.primaryCont()
private val CKBG get() = AppColors.bg()
private val CKSURF get() = AppColors.bg()
private val CKCON  = Color(0xFFFFF1EA)
private val CKCONH = Color(0xFFFAE4D8)
private val CKON get() = AppColors.onSurface()
private val CKSEC get() = AppColors.secondary()
private val CKOUT  = Color(0xFFDEC1AF)
private val CKERR get() = AppColors.error()
private val CKTER  = Color(0xFF00639C)
private val CKVAR  = Color(0xFFF4DED2)

// ── Data Models ───────────────────────────────────────────────────
private data class CkAddress(
    val id: Int, val label: String, val fullName: String = "", val street: String,
    val city: String, val state: String, val country: String,
    val postalCode: String, val phone: String = "", val isDefault: Boolean
)

private data class CkItem(
    val id: Int, val title: String, val image: String,
    val sku: String?, val quantity: Int, val subtotal: Double
)

// ── Validation ────────────────────────────────────────────────────
private fun validateName(v: String): String? {
    if (v.isBlank()) return com.example.onboardingui.network.LocaleManager.t("full_name_required")
    if (v.trim().length < 3) return "Name must be at least 3 characters"
    if (!v.trim().matches(Regex("[a-zA-Z\\s]+"))) return "Name must contain only letters"
    return null
}

private fun validateStreet(v: String): String? {
    if (v.isBlank()) return com.example.onboardingui.network.LocaleManager.t("street_required")
    if (v.trim().length < 5) return "Enter a complete street address (min 5 chars)"
    return null
}

private fun validateCity(v: String): String? {
    if (v.isBlank()) return com.example.onboardingui.network.LocaleManager.t("city_required")
    if (v.trim().length < 2) return "Enter a valid city name"
    return null
}

private fun validatePostal(v: String): String? {
    if (v.isBlank()) return com.example.onboardingui.network.LocaleManager.t("postal_required")
    if (!v.trim().matches(Regex("\\d{5}"))) return "Postal code must be exactly 5 digits"
    return null
}

private fun validatePhone(v: String): String? {
    if (v.isBlank()) return com.example.onboardingui.network.LocaleManager.t("phone_required")
    val clean = v.replace(Regex("[\\s\\-]"), "")
    val ok = clean.matches(Regex("^(\\+92|0)3\\d{9}$"))
    if (!ok) return "Enter valid Pakistani number e.g. 03001234567"
    return null
}

private fun validateCountry(v: String): String? {
    if (v.isBlank()) return com.example.onboardingui.network.LocaleManager.t("country_required")
    return null
}

// ── Network ───────────────────────────────────────────────────────
private suspend fun ckGet(url: String, token: String): JSONObject? = withContext(Dispatchers.IO) {
    try {
        val c = URL(url).openConnection() as HttpURLConnection
        c.requestMethod = "GET"
        c.connectTimeout = 12_000; c.readTimeout = 12_000
        c.setRequestProperty("Authorization", "Bearer $token")
        if (c.responseCode == 200) JSONObject(c.inputStream.bufferedReader().readText()) else null
    } catch (e: Exception) { null }
}

private suspend fun ckPatch(url: String, body: String, token: String): Pair<Int, JSONObject?> =
    withContext(Dispatchers.IO) {
        try {
            val conn = java.net.URL(url).openConnection() as java.net.HttpURLConnection
            conn.requestMethod = "PATCH"
            conn.setRequestProperty("Authorization", "Bearer $token")
            conn.setRequestProperty("Content-Type", "application/json")
            conn.doOutput = true
            conn.outputStream.write(body.toByteArray())
            val code = conn.responseCode
            val stream = if (code < 400) conn.inputStream else conn.errorStream
            val text = stream?.bufferedReader()?.readText() ?: ""
            Pair(code, if (text.isNotEmpty()) JSONObject(text) else null)
        } catch (e: Exception) { Pair(0, null) }
    }

private suspend fun ckPost(url: String, body: String, token: String): Pair<Int, JSONObject?> =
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
        } catch (e: Exception) {
            Pair(0, null)
        }
    }


private suspend fun ckDelete(url: String, token: String): Int =
    withContext(Dispatchers.IO) {
        try {
            val c = URL(url).openConnection() as HttpURLConnection
            c.requestMethod = "DELETE"
            c.setRequestProperty("Authorization", "Bearer $token")
            c.connectTimeout = 12_000; c.readTimeout = 12_000
            c.responseCode
        } catch (e: Exception) { 0 }
    }

// ── CheckoutScreen ────────────────────────────────────────────────
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CheckoutScreen(
    token: String = "",
    baseUrl: String = AppConfig.BASE_URL,
    cartTotal: Double = 0.0,
    discountAmount: Double = 0.0,
    couponCode: String = "",
    onBack: () -> Unit = {},
    onOrderPlaced: (orderId: String, total: Double) -> Unit = { _, _ -> }
) {
    BackHandler { onBack() }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current

    // ── Cart & Address State ──────────────────────────────────────
    var cartItems      by remember { mutableStateOf<List<CkItem>>(emptyList()) }
    var savedAddresses by remember { mutableStateOf<List<CkAddress>>(emptyList()) }
    var selectedAddr   by remember { mutableStateOf<CkAddress?>(null) }
    var cartLoading    by remember { mutableStateOf(true) }
    var summaryOpen    by remember { mutableStateOf(true) }
    var showAddressForm by remember { mutableStateOf(false) }

    // ── Form Fields ───────────────────────────────────────────────
    var fullName   by remember { mutableStateOf("") }
    var street     by remember { mutableStateOf("") }
    var city       by remember { mutableStateOf("") }
    var postalCode by remember { mutableStateOf("") }
    var country    by remember { mutableStateOf(com.example.onboardingui.network.LocaleManager.t("pakistan")) }
    var phone      by remember { mutableStateOf("") }

    // ── Validation Errors (shown only after submit attempt) ───────
    var nameError   by remember { mutableStateOf("") }
    var streetError by remember { mutableStateOf("") }
    var cityError   by remember { mutableStateOf("") }
    var postalError by remember { mutableStateOf("") }
    var phoneError  by remember { mutableStateOf("") }
    var countryError by remember { mutableStateOf("") }

    // ── Payment & Submission ──────────────────────────────────────
    var payMethod    by remember { mutableStateOf("cod") }
    var clientSecret by remember { mutableStateOf("") }
    var cardNumber   by remember { mutableStateOf(TextFieldValue("")) }
    var cardExpiry   by remember { mutableStateOf(TextFieldValue("")) }
    var cardCvc      by remember { mutableStateOf(TextFieldValue("")) }
    var cardName     by remember { mutableStateOf("") }
    var placing      by remember { mutableStateOf(false) }
    var showConfirmDialog by remember { mutableStateOf(false) }
    var submitError  by remember { mutableStateOf("") }
    var pendingOrderId    by remember { mutableStateOf("") }
    var pendingOrderTotal by remember { mutableStateOf(0.0) }
    var show3DSUrl   by remember { mutableStateOf("") }
    var saveAddress  by remember { mutableStateOf(false) }

    val total = cartTotal - discountAmount

    // ── Load Data ─────────────────────────────────────────────────
    LaunchedEffect(Unit) {
        // 1. Load saved addresses
        val addrResp = ckGet("$baseUrl/api/v1/auth/addresses/", token)
        val addrArr = addrResp?.optJSONArray("data")
        if (addrArr != null) {
            val list = buildList {
                for (i in 0 until addrArr.length()) {
                    val o = addrArr.getJSONObject(i)
                    add(CkAddress(
                        id = o.optInt("id"),
                        label = o.optString("label", "Home"),
                        fullName = o.optString("full_name", ""),
                        street = o.optString("street"),
                        city = o.optString("city"),
                        state = o.optString("state"),
                        country = o.optString("country", com.example.onboardingui.network.LocaleManager.t("pakistan")),
                        postalCode = o.optString("postal_code"),
                        phone = o.optString("phone", ""),
                        isDefault = o.optBoolean("is_default")
                    ))
                }
            }
            savedAddresses = list
            val def = list.firstOrNull { it.isDefault } ?: list.firstOrNull()
            if (def != null) {
                selectedAddr = def
                street = def.street; city = def.city
                postalCode = def.postalCode; country = def.country
                if (def.phone.isNotEmpty()) phone = def.phone
                showAddressForm = false
            } else {
                showAddressForm = true
            }
        } else {
            showAddressForm = true
        }

        // 2. Load cart items for order summary
        val cartResp = ckGet("$baseUrl/api/v1/cart/", token)
        val arr = cartResp?.optJSONObject("data")?.optJSONArray("items")
        if (arr != null) {
            cartItems = buildList {
                for (i in 0 until arr.length()) {
                    val o = arr.getJSONObject(i)
                    add(CkItem(
                        id = o.optInt("id"),
                        title = o.optString("product_title"),
                        image = o.optString("product_image"),
                        sku = o.optString("sku").takeIf { it.isNotEmpty() },
                        quantity = o.optInt("quantity", 1),
                        subtotal = o.optDouble("subtotal", 0.0)
                    ))
                }
            }
        }
        cartLoading = false
    }

    // ── Location State ────────────────────────────────────────────
    var locationLoading by remember { mutableStateOf(false) }
    var locationError by remember { mutableStateOf("") }

    val locationPermLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { perms ->
        val granted = perms[android.Manifest.permission.ACCESS_FINE_LOCATION] == true ||
                      perms[android.Manifest.permission.ACCESS_COARSE_LOCATION] == true
        if (granted) {
            locationLoading = true
            val client = LocationServices.getFusedLocationProviderClient(context)
            client.getCurrentLocation(com.google.android.gms.location.Priority.PRIORITY_HIGH_ACCURACY, null)
                .addOnSuccessListener { loc ->
                    if (loc != null) {
                        scope.launch {
                            try {
                                val (mapStreet, liqAddr) = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                                    // MapTiler for street name (English only)
                                    val mapUrl = "https://api.maptiler.com/geocoding/${loc.longitude},${loc.latitude}.json?key=oe8mynmszPoJVAaWP5B4"
                                    val mapResp = ckGet(mapUrl, "")
                                    val mapText = mapResp?.optJSONArray("features")?.optJSONObject(0)?.optString("text") ?: ""
                                    val mapStreet = if (mapText.isNotEmpty() && mapText.all { it.code < 128 }) mapText else ""
                                    // LocationIQ for full address
                                    val liqUrl = "https://us1.locationiq.com/v1/reverse?key=pk.88adfa302f2bd6e36655b51aeff25843&lat=${loc.latitude}&lon=${loc.longitude}&format=json&accept-language=en"
                                    val liqConn = java.net.URL(liqUrl).openConnection() as java.net.HttpURLConnection
                                    liqConn.setRequestProperty("User-Agent", "MarketHubApp/1.0")
                                    val liqAddr = org.json.JSONObject(liqConn.inputStream.bufferedReader().readText()).optJSONObject("address")
                                    Pair(mapStreet, liqAddr)
                                }
                                if (liqAddr != null) {
                                    val nb = liqAddr.optString("neighbourhood").ifEmpty { liqAddr.optString("suburb") }
                                    val liqRoad = liqAddr.optString("road").ifEmpty { liqAddr.optString("pedestrian") }
                                    val bestStreet = if (mapStreet.isNotEmpty()) mapStreet else liqRoad
                                    street = if (bestStreet.isNotEmpty() && nb.isNotEmpty()) "$bestStreet, $nb" else if (bestStreet.isNotEmpty()) bestStreet else nb
                                    city = (liqAddr.optString("city").ifEmpty { liqAddr.optString("city_district").removeSuffix(" District").ifEmpty { liqAddr.optString("town").ifEmpty { liqAddr.optString("district").removeSuffix(" District").ifEmpty { liqAddr.optString("village") } } } }).replace(" City Tehsil","").replace(" Tehsil","")
                                    postalCode = liqAddr.optString("postcode")
                                    country = liqAddr.optString("country")
                                }
                                showAddressForm = true
                            } catch (e: Exception) {
                                locationError = "${e.javaClass.simpleName}: ${e.message}"
                            } finally {
                                locationLoading = false
                            }
                        }
                    } else {
                        locationError = com.example.onboardingui.network.LocaleManager.t("location_not_found")
                        locationLoading = false
                    }
                }
                .addOnFailureListener {
                    locationError = "GPS error: ${it.message}"
                    locationLoading = false
                }
        } else {
            locationError = com.example.onboardingui.network.LocaleManager.t("location_permission_denied")
        }
    }

    // ── Validate All Fields ───────────────────────────────────────
    fun validateAll(): Boolean {
        // If using saved address (not form), only validate phone
        if (selectedAddr != null && !showAddressForm) {
            phoneError = validatePhone(phone) ?: ""
            return phoneError.isEmpty()
        }

        nameError   = validateName(fullName)    ?: ""
        streetError = validateStreet(street)    ?: ""
        cityError   = validateCity(city)        ?: ""
        postalError = validatePostal(postalCode) ?: ""
        phoneError  = validatePhone(phone)       ?: ""
        countryError = validateCountry(country) ?: ""

        return nameError.isEmpty() && streetError.isEmpty() &&
               cityError.isEmpty() && postalError.isEmpty() &&
               phoneError.isEmpty() && countryError.isEmpty()
    }

    // ── Place Order ───────────────────────────────────────────────
    fun placeOrder() {
            val liveToken = com.example.onboardingui.network.TokenManager.getToken() ?: token
        submitError = ""
        if (!validateAll()) {
            submitError = "Please fix the errors above before placing your order."
            showAddressForm = true // open form to show errors
            return
        }
        if (cartItems.isEmpty() && !cartLoading) {
            submitError = com.example.onboardingui.network.LocaleManager.t("your_cart_empty")
            return
        }

        scope.launch {
            placing = true

            // Use selected saved address OR form data
            val addrObj = JSONObject().apply {
                if (selectedAddr != null && !showAddressForm) {
                    put("street", selectedAddr!!.street)
                    put("city", selectedAddr!!.city)
                    put("country", selectedAddr!!.country)
                    put("postal_code", selectedAddr!!.postalCode)
                    put("full_name", fullName.ifBlank { "" })
                    put("phone", phone.ifBlank { "" })
                } else {
                    put("full_name", fullName.trim())
                    put("street", street.trim())
                    put("city", city.trim())
                    put("country", country.trim())
                    put("postal_code", postalCode.trim())
                    put("phone", phone.trim())
                }
            }

            // Update phone in saved address if it was empty
            if (selectedAddr != null && phone.trim().isNotEmpty() && selectedAddr!!.phone.isEmpty()) {
                val updateBody = JSONObject().apply {
                    put("phone", phone.trim())
                }
                ckPatch("$baseUrl/api/v1/auth/addresses/${selectedAddr!!.id}/", updateBody.toString(), liveToken)
            }
            // Optionally save address
            if (saveAddress && selectedAddr == null) {
                val addrBody = JSONObject().apply {
                    put("label", "Address ${savedAddresses.size + 1}")
                    put("full_name", fullName.trim())
                    put("street", street.trim())
                    put("city", city.trim())
                    put("state", city.trim())
                    put("country", country.trim())
                    put("postal_code", postalCode.trim())
                    put("phone", phone.trim())
                    put("is_default", savedAddresses.isEmpty())
                }
                ckPost("$baseUrl/api/v1/auth/addresses/", addrBody.toString(), liveToken)
            }

            val bodyObj = JSONObject().apply {
                put("shipping_address", addrObj)
                if (couponCode.isNotEmpty()) put("coupon_code", couponCode)
                put("payment_method", payMethod)
                put("shipping_cost", "0.00")
                put("tax_amount", "0.00")
                put("currency", "PKR")
            }

            val (code, resp) = ckPost("$baseUrl/api/v1/checkout/", bodyObj.toString(), liveToken)
            when {
                (code == 201 || code == 200) && resp?.optBoolean("success") == true -> {
                    val data = resp?.optJSONObject("data")
                    pendingOrderId = data?.optString("order_id") ?: ""
                    pendingOrderTotal = data?.optString("total_amount")?.toDoubleOrNull() ?: total
                    val secret = data?.optString("client_secret") ?: ""
                    if (payMethod == "stripe" && secret.isNotEmpty()) {
                        try {
                            // Card validation pehle
                            val cardDigitsCheck = cardNumber.text.filter { it.isDigit() }
                            if (cardDigitsCheck.length < 16) {
                                submitError = "Please enter a valid 16-digit card number."
                                placing = false
                                return@launch
                            }
                            if (cardExpiry.text.length < 5) {
                                submitError = "Please enter card expiry (MM/YY)."
                                placing = false
                                return@launch
                            }
                            if (cardCvc.text.length < 3) {
                                submitError = com.example.onboardingui.network.LocaleManager.t("please_enter_valid_cvc")
                                placing = false
                                return@launch
                            }
                            PaymentConfiguration.init(context, "pk_test_51TXFiA23v30R2XnZCnr8V44fJgDDsfpsZ4zRztYQnYbtso47eKc6gQx7IEOFo2biEYkE4hFZIfhsec985IIFuRHc00PRoRjLvJ")
                            val stripeClient = Stripe(context, PaymentConfiguration.getInstance(context).publishableKey)
                            val cardDigits = cardNumber.text.filter { it.isDigit() }
                            val expParts = cardExpiry.text.split("/")
                            val expMonth = expParts.getOrNull(0)?.trim()?.toIntOrNull() ?: 12
                            val expYear = expParts.getOrNull(1)?.trim()?.toIntOrNull()?.let { if (it < 100) it + 2000 else it } ?: 2026
                            val cardParams = PaymentMethodCreateParams.createCard(
                                com.stripe.android.model.CardParams(
                                    number = cardDigits,
                                    expMonth = expMonth,
                                    expYear = expYear,
                                    cvc = cardCvc.text
                                )
                            )
                            val pm = withContext(Dispatchers.IO) {
                                stripeClient.createPaymentMethodSynchronous(cardParams)
                            }
                            if (pm == null) {
                                submitError = com.example.onboardingui.network.LocaleManager.t("card_invalid")
                                placing = false
                            } else {
                                val piId = secret.split("_secret_")[0]
                                val (confCode, confResp) = withContext(Dispatchers.IO) {
                                    try {
                                        val url2 = java.net.URL("$baseUrl/api/v1/payments/stripe/confirm/")
                                        val conn = url2.openConnection() as java.net.HttpURLConnection
                                        conn.requestMethod = "POST"
                                        conn.setRequestProperty("Authorization", "Bearer $token")
                                        conn.setRequestProperty("Content-Type", "application/json")
                                        conn.connectTimeout = 15_000; conn.readTimeout = 15_000
                                        conn.doOutput = true
                                        conn.outputStream.write("""{"payment_intent_id":"$piId","payment_method_id":"${pm.id}"}""".toByteArray())
                                        val code2 = conn.responseCode
                                        val stream = if (code2 in 200..299) conn.inputStream else conn.errorStream
                                        Pair(code2, org.json.JSONObject(stream.bufferedReader().readText()))
                                    } catch (e: Exception) { Pair(0, null) }
                                }
                                val status = confResp?.optString("status") ?: ""
                                when {
                                    status == "succeeded" -> onOrderPlaced(pendingOrderId, pendingOrderTotal)
                                    status == "requires_action" -> {
                                        val redirectUrl = confResp?.optJSONObject("next_action")
                                            ?.optJSONObject("redirect_to_url")?.optString("url") ?: ""
                                        if (redirectUrl.isNotEmpty()) {
                                            show3DSUrl = redirectUrl
                                        } else {
                                            submitError = "3D Secure required but URL missing."
                                            placing = false
                                        }
                                    }
                                    else -> {
                                        submitError = confResp?.optString("error") ?: com.example.onboardingui.network.LocaleManager.t("payment_failed")
                                        placing = false
                                    }
                                }
                            }
                        } catch (e: Exception) {
                            submitError = "Payment error: ${e.message}"
                            placing = false
                        }
                    } else {
                        onOrderPlaced(pendingOrderId, pendingOrderTotal)
                    }
                }
                code == 400 -> {
                    val errMsg = resp?.optString("error") ?: "Invalid order data."
                    submitError = errMsg
                }
                code == 0 -> submitError = com.example.onboardingui.network.LocaleManager.t("network_error_retry")
                else -> submitError = resp?.optString("error") ?: "Order failed (code $code). Try again."
            }
        }
    }

    // ── 3DS WebView Fullscreen ───────────────────────────────────
    if (show3DSUrl.isNotEmpty()) {
        androidx.compose.ui.window.Dialog(
            onDismissRequest = { show3DSUrl = ""; placing = false },
            properties = androidx.compose.ui.window.DialogProperties(
                usePlatformDefaultWidth = false,
                dismissOnBackPress = true,
                dismissOnClickOutside = false
            )
        ) {
            Surface(
                modifier = Modifier.fillMaxSize(),
                color = Color.White
            ) {
                androidx.compose.ui.viewinterop.AndroidView(
                        factory = { ctx ->
                            WebView(ctx).apply {
                                settings.javaScriptEnabled = true
                                settings.domStorageEnabled = true
                                settings.loadWithOverviewMode = true
                                settings.useWideViewPort = true
                                webViewClient = object : android.webkit.WebViewClient() {
                                    override fun shouldOverrideUrlLoading(view: WebView, url: String): Boolean {
                                        if (url.startsWith("markethub://payment/complete")) {
                                            show3DSUrl = ""
                                            scope.launch { onOrderPlaced(pendingOrderId, pendingOrderTotal) }
                                            return true
                                        }
                                        return false
                                    }
                                    override fun onPageFinished(view: WebView, url: String) {
                                        super.onPageFinished(view, url)
                                        if (url.startsWith("markethub://payment/complete")) {
                                            show3DSUrl = ""
                                            scope.launch { onOrderPlaced(pendingOrderId, pendingOrderTotal) }
                                        }
                                    }
                                }
                                loadUrl(show3DSUrl)
                            }
                        },
                        modifier = Modifier.fillMaxSize()
                )
            }
        }
    }

    // ── UI ────────────────────────────────────────────────────────
    Scaffold(
        containerColor = Color(0xFFF5F5F5),
        topBar = {
            Box(
                Modifier.fillMaxWidth()
                    .background(androidx.compose.ui.graphics.Brush.horizontalGradient(listOf(Color(0xFFBF360C), Color(0xFFE65100), Color(0xFFFFE0B2))))
                    .statusBarsPadding()
                    .padding(horizontal = 4.dp, vertical = 8.dp)
            ) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Filled.ArrowBack, null, tint = Color.White)
                    }
                    Column(Modifier.weight(1f)) {
                        Text(com.example.onboardingui.network.LocaleManager.t("checkout"), color = Color.White, fontSize = 20.sp,
                            fontWeight = FontWeight.Black)
                        Text(com.example.onboardingui.network.LocaleManager.t("review_your_order"), color = Color.White.copy(0.85f), fontSize = 12.sp)
                    }
                }
            }
        },
        bottomBar = {
            Surface(color = Color.White, shadowElevation = 16.dp) {
                Column(
                    Modifier.fillMaxWidth().navigationBarsPadding()
                        .padding(horizontal = 16.dp, vertical = 14.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    // Submit error banner
                    AnimatedVisibility(visible = submitError.isNotEmpty()) {
                        Row(
                            Modifier.fillMaxWidth()
                                .clip(RoundedCornerShape(10.dp))
                                .background(CKERR.copy(alpha = 0.08f))
                                .padding(horizontal = 12.dp, vertical = 8.dp),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Icon(Icons.Filled.ErrorOutline, null, tint = CKERR,
                                modifier = Modifier.size(16.dp))
                            Text(submitError, color = CKERR, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp,
                                fontWeight = FontWeight.Medium, modifier = Modifier.weight(1f))
                        }
                    }
                    Row(
                        Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column {
                            Text(com.example.onboardingui.network.LocaleManager.t("total_amount"), fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC)
                            Text("PKR ${String.format("%.0f", total)}",
                                fontSize = 24.sp, fontWeight = FontWeight.Black, color = Color(0xFFE65100))
                        }
                        if (showConfirmDialog) {
                            AlertDialog(
                                onDismissRequest = { showConfirmDialog = false },
                                title = { Text(com.example.onboardingui.network.LocaleManager.t("confirm_order"), fontWeight = FontWeight.Bold) },
                                text = { Text(com.example.onboardingui.network.LocaleManager.t("are_you_sure_place")) },
                                confirmButton = {
                                    Button(
                                        onClick = { showConfirmDialog = false; placeOrder() },
                                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100))
                                    ) { Text(com.example.onboardingui.network.LocaleManager.t("yes_place_order"), color = Color.White, fontWeight = FontWeight.Bold) }
                                },
                                dismissButton = {
                                    OutlinedButton(onClick = { showConfirmDialog = false }) {
                                        Text(com.example.onboardingui.network.LocaleManager.t("cancel"))
                                    }
                                }
                            )
                        }
                        Button(
                            onClick = { showConfirmDialog = true },
                            enabled = !placing && !cartLoading,
                            shape = RoundedCornerShape(14.dp),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = Color(0xFFE65100),
                                disabledContainerColor = Color(0xFFE65100).copy(alpha = 0.4f)
                            ),
                            modifier = Modifier.height(54.dp)
                        ) {
                            if (placing) {
                                CircularProgressIndicator(Modifier.size(20.dp),
                                    strokeWidth = 2.dp, color = Color.White)
                                Spacer(Modifier.width(8.dp))
                                Text(com.example.onboardingui.network.LocaleManager.t("placing"), color = Color.White,
                                    fontWeight = FontWeight.Bold, fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp)
                            } else {
                                Text(com.example.onboardingui.network.LocaleManager.t("place_order"), color = Color.White,
                                    fontWeight = FontWeight.Bold, fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp)
                                Spacer(Modifier.width(6.dp))
                                Icon(Icons.Filled.ArrowForward, null, tint = Color.White,
                                    modifier = Modifier.size(18.dp))
                            }
                        }
                    }
                }
            }
        }
    ) { pad ->
        LazyColumn(
            Modifier.fillMaxSize().padding(pad),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(20.dp)
        ) {

            // ═══════════════════════════════════════════════════════
            // SECTION 1: Delivery Address
            // ═══════════════════════════════════════════════════════
            item {
                Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically,
                    horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp)) {
                    Box(Modifier.width(4.dp).height(22.dp)
                        .background(Color(0xFFE65100), androidx.compose.foundation.shape.RoundedCornerShape(2.dp)))
                    Text(com.example.onboardingui.network.LocaleManager.t("delivery_address"), fontWeight = FontWeight.ExtraBold,
                        fontSize = 18.sp, color = Color(0xFF1A1A1A))
                }
            }

            item {
                Surface(
                    Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp),
                    color = Color.White, shadowElevation = 3.dp
                ) {
                    Column(Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(14.dp)) {

                        // Header row
                        Row(
                            Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Row(horizontalArrangement = Arrangement.spacedBy(10.dp),
                                verticalAlignment = Alignment.CenterVertically) {
                                Box(
                                    Modifier.size(40.dp).clip(RoundedCornerShape(10.dp))
                                        .background(Color(0xFFE65100)),
                                    contentAlignment = Alignment.Center
                                ) { Icon(Icons.Filled.LocationOn, null, tint = Color.White,
                                    modifier = Modifier.size(20.dp)) }
                                Text(com.example.onboardingui.network.LocaleManager.t("shipping_address"), fontWeight = FontWeight.SemiBold,
                                    fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, color = CKON)
                            }
                            // Change button — only if saved address is selected
                            if (selectedAddr != null || savedAddresses.isNotEmpty()) {
                                TextButton(onClick = { showAddressForm = !showAddressForm }) {
                                    Text(if (showAddressForm) com.example.onboardingui.network.LocaleManager.t("cancel") else com.example.onboardingui.network.LocaleManager.t("change"),
                                        color = CKP, fontWeight = FontWeight.Bold, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp)
                                }
                            }
                        }

                        // Saved address chips (only if addresses exist)
                        if (savedAddresses.isNotEmpty()) {
                            var addrToDelete by remember { mutableStateOf<CkAddress?>(null) }
                            if (addrToDelete != null) {
                                AlertDialog(
                                    onDismissRequest = { addrToDelete = null },
                                    title = { Text(com.example.onboardingui.network.LocaleManager.t("delete_address"), fontWeight = FontWeight.Bold) },
                                    text = { Text("Remove \"${addrToDelete!!.label}\" address?") },
                                    confirmButton = {
                                        Button(
                                            onClick = {
                                                val toDelete = addrToDelete!!
                                                addrToDelete = null
                                                scope.launch {
                                                    ckDelete("$baseUrl/api/v1/auth/addresses/${toDelete.id}/", token)
                                                    savedAddresses = savedAddresses.filter { it.id != toDelete.id }
                                                    if (selectedAddr?.id == toDelete.id) {
                                                        selectedAddr = savedAddresses.firstOrNull()
                                                        if (selectedAddr == null) showAddressForm = true
                                                    }
                                                }
                                            },
                                            colors = ButtonDefaults.buttonColors(containerColor = CKERR)
                                        ) { Text(com.example.onboardingui.network.LocaleManager.t("delete"), color = Color.White) }
                                    },
                                    dismissButton = {
                                        OutlinedButton(onClick = { addrToDelete = null }) { Text(com.example.onboardingui.network.LocaleManager.t("cancel")) }
                                    }
                                )
                            }
                            val scrollState = rememberScrollState()
                            Row(Modifier.horizontalScroll(scrollState),
                                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                savedAddresses.forEach { addr ->
                                    val sel = selectedAddr?.id == addr.id && !showAddressForm
                                    Surface(
                                        onClick = {
                                            selectedAddr = addr
                                            street = addr.street; city = addr.city
                                            postalCode = addr.postalCode; country = addr.country
                                            showAddressForm = false
                                            submitError = ""
                                        },
                                        shape = RoundedCornerShape(20.dp),
                                        color = if (sel) Color(0xFFFFF3E0) else Color.White,
                                        border = BorderStroke(
                                            if (sel) 2.dp else 1.dp,
                                            if (sel) Color(0xFFE65100) else Color(0xFFE0D0C8).copy(0.5f)
                                        )
                                    ) {
                                        Row(
                                            Modifier.padding(start = 12.dp, end = 8.dp, top = 9.dp, bottom = 9.dp),
                                            verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.spacedBy(5.dp)
                                        ) {
                                            Icon(
                                                if (sel) Icons.Filled.CheckCircle else Icons.Filled.LocationOn,
                                                null, tint = if (sel) Color(0xFFE65100) else Color(0xFF757575),
                                                modifier = Modifier.size(14.dp)
                                            )
                                            Text(
                                                addr.label, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp,
                                                color = if (sel) Color(0xFFE65100) else Color(0xFF1A1A1A),
                                                fontWeight = if (sel) FontWeight.SemiBold else FontWeight.Normal
                                            )
                                            Icon(
                                                Icons.Filled.Close, null,
                                                tint = CKSEC.copy(0.5f),
                                                modifier = Modifier
                                                    .size(14.dp)
                                                    .clickable(
                                                        interactionSource = remember { MutableInteractionSource() },
                                                        indication = null
                                                    ) { addrToDelete = addr }
                                            )
                                        }
                                    }
                                }
                                // Add new chip
                                Surface(
                                    onClick = {
                                        selectedAddr = null
                                        street = ""; city = ""; postalCode = ""
                                        country = com.example.onboardingui.network.LocaleManager.t("pakistan"); fullName = ""; phone = ""
                                        nameError = ""; streetError = ""; cityError = ""
                                        postalError = ""; phoneError = ""
                                        showAddressForm = true
                                    },
                                    shape = RoundedCornerShape(20.dp), color = Color.White,
                                    border = BorderStroke(1.dp, CKOUT.copy(0.5f))
                                ) {
                                    Row(Modifier.padding(horizontal = 14.dp, vertical = 9.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                        Icon(Icons.Filled.Add, null, tint = Color(0xFFE65100),
                                            modifier = Modifier.size(14.dp))
                                        Text(com.example.onboardingui.network.LocaleManager.t("new"), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = Color(0xFFE65100))
                                    }
                                }
                            }
                        }

                        // ── Saved Address Preview Card ─────────────────────
                        AnimatedVisibility(
                            visible = selectedAddr != null && !showAddressForm,
                            enter = expandVertically() + fadeIn(),
                            exit = shrinkVertically() + fadeOut()
                        ) {
                            selectedAddr?.let { addr ->
                                Column(
                                    Modifier.fillMaxWidth()
                                        .clip(RoundedCornerShape(12.dp))
                                        .background(Color(0xFFFFF3E0))
                                        .padding(14.dp),
                                    verticalArrangement = Arrangement.spacedBy(4.dp)
                                ) {
                                    Row(verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Surface(
                                            shape = RoundedCornerShape(6.dp),
                                            color = Color(0xFFFFF3E0)
                                        ) {
                                            Text(addr.label, fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp, color = CKP,
                                                fontWeight = FontWeight.Bold,
                                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp))
                                        }
                                        if (addr.isDefault) {
                                            Surface(shape = RoundedCornerShape(6.dp),
                                                color = Color(0xFFE65100)) {
                                                Text(com.example.onboardingui.network.LocaleManager.t("default"), fontSize = (10f * AccessibilityManager.fontSizeMultiplier).sp, color = Color.White,
                                                    fontWeight = FontWeight.Bold,
                                                    modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp))
                                            }
                                        }
                                    }
                                    if (addr.fullName.isNotEmpty()) Text(addr.fullName, fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, color = CKON, fontWeight = FontWeight.Bold)
                                    Text(addr.street, fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, color = CKON,
                                        fontWeight = FontWeight.SemiBold)
                                    Text("${addr.city}, ${addr.state.takeIf { it.isNotEmpty() }?.let { "$it, " } ?: ""}${addr.country}",
                                        fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC)
                                    Text("Postal: ${addr.postalCode}", fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC)
                                    if (addr.phone.isNotEmpty()) {
                                        Text("📞 ${addr.phone}", fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC)
                                    }
                                    if (!addr.isDefault) {
                                        Spacer(Modifier.height(4.dp))
                                        Row(
                                            Modifier.fillMaxWidth(),
                                            horizontalArrangement = Arrangement.End
                                        ) {
                                            Surface(
                                                onClick = {
                                                    scope.launch {
                                                        ckPatch(
                                                            "$baseUrl/api/v1/auth/addresses/${addr.id}/",
                                                            """{"is_default": true}""",
                                                            token
                                                        )
                                                        savedAddresses = savedAddresses.map {
                                                            it.copy(isDefault = it.id == addr.id)
                                                        }
                                                        selectedAddr = addr.copy(isDefault = true)
                                                    }
                                                },
                                                shape = RoundedCornerShape(8.dp),
                                                color = Color(0xFFFFF3E0),
                                                border = BorderStroke(1.dp, CKP.copy(0.4f))
                                            ) {
                                                Row(
                                                    Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                                                    verticalAlignment = Alignment.CenterVertically,
                                                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                                                ) {
                                                    Icon(Icons.Filled.Star, null, tint = CKP, modifier = Modifier.size(12.dp))
                                                    Text(com.example.onboardingui.network.LocaleManager.t("set_as_default"), fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp, color = CKP, fontWeight = FontWeight.SemiBold)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // ── Address Form (shown when no saved address OR change pressed) ──
                        AnimatedVisibility(
                            visible = showAddressForm,
                            enter = expandVertically() + fadeIn(),
                            exit = shrinkVertically() + fadeOut()
                        ) {
                            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                Divider(color = CKOUT.copy(0.3f))
                                // Detect Location Button
                                Button(
                                    onClick = {
                                        locationError = ""
                                        val fine = ContextCompat.checkSelfPermission(context, android.Manifest.permission.ACCESS_FINE_LOCATION)
                                        val coarse = ContextCompat.checkSelfPermission(context, android.Manifest.permission.ACCESS_COARSE_LOCATION)
                                        if (fine == PackageManager.PERMISSION_GRANTED || coarse == PackageManager.PERMISSION_GRANTED) {
                                            locationLoading = true
                                            val client = LocationServices.getFusedLocationProviderClient(context)
                                            client.getCurrentLocation(com.google.android.gms.location.Priority.PRIORITY_HIGH_ACCURACY, null)
                                                .addOnSuccessListener { loc ->
                                                    if (loc != null) {
                                                        scope.launch {
                                                            try {
                                                                val (mapStreet2, liqAddr2) = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                                                                    val mapUrl2 = "https://api.maptiler.com/geocoding/${loc.longitude},${loc.latitude}.json?key=oe8mynmszPoJVAaWP5B4"
                                                                    val mapResp2 = ckGet(mapUrl2, "")
                                                                    val mapText2 = mapResp2?.optJSONArray("features")?.optJSONObject(0)?.optString("text") ?: ""
                                                                    val mapStreet2 = if (mapText2.isNotEmpty() && mapText2.all { it.code < 128 }) mapText2 else ""
                                                                    val liqUrl2 = "https://us1.locationiq.com/v1/reverse?key=pk.88adfa302f2bd6e36655b51aeff25843&lat=${loc.latitude}&lon=${loc.longitude}&format=json&accept-language=en"
                                                                    val liqConn2 = java.net.URL(liqUrl2).openConnection() as java.net.HttpURLConnection
                                                                    liqConn2.setRequestProperty("User-Agent", "MarketHubApp/1.0")
                                                                    val liqAddr2 = org.json.JSONObject(liqConn2.inputStream.bufferedReader().readText()).optJSONObject("address")
                                                                    Pair(mapStreet2, liqAddr2)
                                                                }
                                                                if (liqAddr2 != null) {
                                                                    val nb2 = liqAddr2.optString("neighbourhood").ifEmpty { liqAddr2.optString("suburb") }
                                                                    val liqRoad2 = liqAddr2.optString("road").ifEmpty { liqAddr2.optString("pedestrian") }
                                                                    val bestStreet2 = if (mapStreet2.isNotEmpty()) mapStreet2 else liqRoad2
                                                                    street = if (bestStreet2.isNotEmpty() && nb2.isNotEmpty()) "$bestStreet2, $nb2" else if (bestStreet2.isNotEmpty()) bestStreet2 else nb2
                                                                    city = (liqAddr2.optString("city").ifEmpty { liqAddr2.optString("city_district").removeSuffix(" District").ifEmpty { liqAddr2.optString("town").ifEmpty { liqAddr2.optString("district").removeSuffix(" District").ifEmpty { liqAddr2.optString("village") } } } }).replace(" City Tehsil","").replace(" Tehsil","")
                                                                    postalCode = liqAddr2.optString("postcode")
                                                                    country = liqAddr2.optString("country")
                                                                }
                                                                showAddressForm = true
                                                            } catch (e: Exception) {
                                                                locationError = "Could not fetch address."
                                                            } finally { locationLoading = false }
                                                        }
                                                    } else { locationError = com.example.onboardingui.network.LocaleManager.t("enable_gps"); locationLoading = false }
                                                }
                                        } else {
                                            locationPermLauncher.launch(arrayOf(android.Manifest.permission.ACCESS_FINE_LOCATION, android.Manifest.permission.ACCESS_COARSE_LOCATION))
                                        }
                                    },
                                    modifier = Modifier.fillMaxWidth(),
                                    colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100)),
                                    shape = RoundedCornerShape(12.dp)
                                ) {
                                    if (locationLoading) {
                                        CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp, color = Color.White)
                                        Spacer(Modifier.width(8.dp))
                                        Text(com.example.onboardingui.network.LocaleManager.t("detecting"), color = Color.White, fontWeight = FontWeight.SemiBold)
                                    } else {
                                        Icon(Icons.Filled.MyLocation, null, tint = Color.White, modifier = Modifier.size(18.dp))
                                        Spacer(Modifier.width(8.dp))
                                        Text(com.example.onboardingui.network.LocaleManager.t("detect_location"), color = Color.White, fontWeight = FontWeight.SemiBold)
                                    }
                                }
                                if (locationError.isNotEmpty()) {
                                    Text(locationError, color = CKERR, fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp)
                                }

                                Text(com.example.onboardingui.network.LocaleManager.t("enter_delivery_details"),
                                    fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC, fontWeight = FontWeight.Medium)

                                // Full Name
                                CkField("Full Name *", fullName, Icons.Filled.Person,
                                    error = nameError) {
                                    fullName = it
                                    if (nameError.isNotEmpty()) nameError = validateName(it) ?: ""
                                }

                                // Street — multiline
                                OutlinedTextField(
                                    value = street,
                                    onValueChange = {
                                        street = it
                                        if (streetError.isNotEmpty()) streetError = validateStreet(it) ?: ""
                                    },
                                    label = { Text("Street Address *", fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp) },
                                    leadingIcon = { Icon(Icons.Filled.Home, null, tint = if (streetError.isNotEmpty()) CKERR else Color(0xFFE65100), modifier = Modifier.size(18.dp)) },
                                    trailingIcon = if (streetError.isNotEmpty()) {
                                        { Icon(Icons.Filled.ErrorOutline, null, tint = CKERR, modifier = Modifier.size(18.dp)) }
                                    } else if (street.isNotEmpty()) {
                                        { Icon(Icons.Filled.CheckCircle, null, tint = Color(0xFF2E7D32), modifier = Modifier.size(18.dp)) }
                                    } else null,
                                    modifier = Modifier.fillMaxWidth(),
                                    singleLine = false,
                                    maxLines = 3,
                                    isError = streetError.isNotEmpty(),
                                    shape = RoundedCornerShape(12.dp),
                                    colors = OutlinedTextFieldDefaults.colors(
                                        focusedBorderColor = if (streetError.isNotEmpty()) CKERR else Color(0xFFE65100),
                                        unfocusedBorderColor = if (streetError.isNotEmpty()) CKERR else CKOUT,
                                        focusedLabelColor = if (streetError.isNotEmpty()) CKERR else Color(0xFFE65100),
                                        unfocusedLabelColor = CKSEC,
                                        focusedTextColor = CKON, unfocusedTextColor = CKON
                                    )
                                )
                                if (streetError.isNotEmpty()) {
                                    Row(Modifier.padding(start = 4.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                        Icon(Icons.Filled.Info, null, tint = CKERR, modifier = Modifier.size(12.dp))
                                        Text(streetError, color = CKERR, fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Medium)
                                    }
                                }

                                // City
                                CkField("City *", city, Icons.Filled.LocationCity,
                                    error = cityError) {
                                    city = it
                                    if (cityError.isNotEmpty()) cityError = validateCity(it) ?: ""
                                }

                                // Postal
                                CkField("Postal *", postalCode,
                                    Icons.Filled.MarkunreadMailbox,
                                    keyboardType = KeyboardType.Number,
                                    error = postalError) {
                                    val d = it.filter { ch -> ch.isDigit() }.take(5)
                                    postalCode = d
                                    if (postalError.isNotEmpty())
                                        postalError = validatePostal(d) ?: ""
                                }

                                // Country
                                CkField("Country *", country, Icons.Filled.Flag,
                                    error = countryError) {
                                    country = it
                                    if (countryError.isNotEmpty()) countryError = validateCountry(it) ?: ""
                                }

                                // Phone
                                CkField("Phone *", phone, Icons.Filled.Phone,
                                    placeholder = "03001234567",
                                    keyboardType = KeyboardType.Phone,
                                    error = phoneError) {
                                    phone = it
                                    if (phoneError.isNotEmpty()) phoneError = validatePhone(it) ?: ""
                                }

                                // Save address toggle
                                if (selectedAddr == null) {
                                    Row(
                                        Modifier.fillMaxWidth()
                                            .clip(RoundedCornerShape(10.dp))
                                            .background(if (saveAddress) Color(0xFFFFE0B2) else Color(0xFFFFF3E0))
                                            .clickable { saveAddress = !saveAddress }
                                            .padding(horizontal = 12.dp, vertical = 8.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                                    ) {
                                        Checkbox(
                                            checked = saveAddress,
                                            onCheckedChange = { saveAddress = it },
                                            colors = CheckboxDefaults.colors(checkedColor = Color(0xFFE65100)),
                                            modifier = Modifier.size(20.dp)
                                        )
                                        Text(com.example.onboardingui.network.LocaleManager.t("save_address"),
                                            fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = CKON)
                                    }
                                }
                            }
                        }

                        // Phone field for saved address mode (still need phone for COD)
                        AnimatedVisibility(
                            visible = selectedAddr != null && !showAddressForm && (selectedAddr?.phone?.isEmpty() == true)
                        ) {
                            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                CkField("Phone Number *", phone, Icons.Filled.Phone,
                                    placeholder = "03001234567",
                                    keyboardType = KeyboardType.Phone,
                                    error = phoneError) {
                                    phone = it
                                    if (phoneError.isNotEmpty()) phoneError = validatePhone(it) ?: ""
                                }
                            }
                        }
                    }
                }
            }

            // ═══════════════════════════════════════════════════════
            // SECTION 2: Order Summary (Collapsible)
            // ═══════════════════════════════════════════════════════
            item {
                Surface(
                    Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp),
                    color = Color.White, shadowElevation = 3.dp
                ) {
                    Column {
                        Row(
                            Modifier.fillMaxWidth().clickable { summaryOpen = !summaryOpen }
                                .padding(16.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Row(horizontalArrangement = Arrangement.spacedBy(10.dp),
                                verticalAlignment = Alignment.CenterVertically) {
                                Icon(Icons.Filled.ShoppingBag, null, tint = Color(0xFFE65100),
                                    modifier = Modifier.size(20.dp))
                                Text(
                                    if (cartLoading) com.example.onboardingui.network.LocaleManager.t("order_summary")
                                    else "${com.example.onboardingui.network.LocaleManager.t("order_summary")} (${cartItems.size} item${if (cartItems.size != 1) "s" else ""})",
                                    fontWeight = FontWeight.SemiBold, fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, color = CKON
                                )
                            }
                            Icon(
                                if (summaryOpen) Icons.Filled.ExpandLess else Icons.Filled.ExpandMore,
                                null, tint = CKSEC
                            )
                        }

                        AnimatedVisibility(visible = summaryOpen) {
                            Column(
                                Modifier.padding(start = 16.dp, end = 16.dp, bottom = 16.dp),
                                verticalArrangement = Arrangement.spacedBy(12.dp)
                            ) {
                                if (cartLoading) {
                                    Box(Modifier.fillMaxWidth().padding(vertical = 12.dp),
                                        contentAlignment = Alignment.Center) {
                                        CircularProgressIndicator(Modifier.size(24.dp),
                                            strokeWidth = 2.dp, color = Color(0xFFE65100))
                                    }
                                } else if (cartItems.isEmpty()) {
                                    Row(verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Icon(Icons.Filled.Warning, null, tint = CKERR,
                                            modifier = Modifier.size(16.dp))
                                        Text(com.example.onboardingui.network.LocaleManager.t("cart_empty_exclaim"), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, color = CKERR)
                                    }
                                } else {
                                    cartItems.forEach { item ->
                                        Row(
                                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                                            verticalAlignment = Alignment.Top
                                        ) {
                                            Box(
                                                Modifier.size(72.dp)
                                                    .clip(RoundedCornerShape(10.dp))
                                                    .background(Color(0xFFFFF3E0))
                                            ) {
                                                AsyncImage(
                                                    ImageRequest.Builder(LocalContext.current)
                                                        .data(item.image.ifEmpty { null })
                                                        .crossfade(true).build(),
                                                    null, Modifier.fillMaxSize(),
                                                    contentScale = ContentScale.Crop
                                                )
                                            }
                                            Column(Modifier.weight(1f),
                                                verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                                Text(item.title, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp,
                                                    fontWeight = FontWeight.SemiBold, color = CKON,
                                                    maxLines = 2, overflow = TextOverflow.Ellipsis)
                                                if (!item.sku.isNullOrEmpty() && item.sku != "null")
                                                    Text(item.sku!!, fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC)
                                                Text("Qty: ${item.quantity}", fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC)
                                            }
                                            Text("PKR ${String.format("%.0f", item.subtotal)}",
                                                fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold, color = Color(0xFFE65100))
                                        }
                                    }
                                }

                                Divider(color = CKOUT.copy(0.4f))
                                CkTotalRow(com.example.onboardingui.network.LocaleManager.t("subtotal"), "PKR ${String.format("%.0f", cartTotal)}")
                                if (discountAmount > 0)
                                    CkTotalRow(com.example.onboardingui.network.LocaleManager.t("discount"), "-PKR ${String.format("%.0f", discountAmount)}", CKERR)
                                CkTotalRow(com.example.onboardingui.network.LocaleManager.t("shipping"), com.example.onboardingui.network.LocaleManager.t("free"), CKTER)
                                CkTotalRow("Tax (0%)", "PKR 0")
                                Divider(color = CKOUT.copy(0.4f))
                                Row(Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween) {
                                    Text(com.example.onboardingui.network.LocaleManager.t("total"), fontWeight = FontWeight.Bold,
                                        fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, color = CKON)
                                    Text("PKR ${String.format("%.0f", total)}",
                                        fontWeight = FontWeight.Black,
                                        fontSize = 20.sp, color = Color(0xFFE65100))
                                }
                            }
                        }
                    }
                }
            }

            // ═══════════════════════════════════════════════════════
            // SECTION 3: Payment Method
            // ═══════════════════════════════════════════════════════
            item {
                Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically,
                    horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp)) {
                    Box(Modifier.width(4.dp).height(22.dp)
                        .background(Color(0xFFE65100), androidx.compose.foundation.shape.RoundedCornerShape(2.dp)))
                    Text(com.example.onboardingui.network.LocaleManager.t("payment_method"), fontWeight = FontWeight.ExtraBold,
                        fontSize = 18.sp, color = Color(0xFF1A1A1A))
                }
            }
            item {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    CkPayOption(
                        icon = Icons.Filled.Payments,
                        label = com.example.onboardingui.network.LocaleManager.t("cash_on_delivery"),
                        subtitle = com.example.onboardingui.network.LocaleManager.t("pay_on_delivery"),
                        badge = null,
                        selected = payMethod == "cod"
                    ) { payMethod = "cod" }

                    CkPayOption(
                        icon = Icons.Filled.CreditCard,
                        label = com.example.onboardingui.network.LocaleManager.t("credit_debit_card"),
                        subtitle = com.example.onboardingui.network.LocaleManager.t("secure_payment_stripe"),
                        badge = null,
                        selected = payMethod == "stripe"
                    ) { payMethod = "stripe" }


                    // Card fields — stripe selected hone par
                    androidx.compose.animation.AnimatedVisibility(visible = payMethod == "stripe") {
                        Column(
                            Modifier.fillMaxWidth()
                                .clip(RoundedCornerShape(12.dp))
                                .background(Color(0xFFFFF3E0))
                                .padding(12.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            OutlinedTextField(
                                value = cardName,
                                onValueChange = { cardName = it },
                                label = { Text(com.example.onboardingui.network.LocaleManager.t("cardholder_name"), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp) },
                                placeholder = { Text("Ali Khan", fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC.copy(0.5f)) },
                                leadingIcon = { Icon(Icons.Filled.Person, null, tint = Color(0xFFE65100), modifier = Modifier.size(18.dp)) },
                                modifier = Modifier.fillMaxWidth(),
                                singleLine = true,
                                shape = RoundedCornerShape(10.dp),
                                colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Color(0xFFE65100), unfocusedBorderColor = CKOUT)
                            )
                            OutlinedTextField(
                                value = cardNumber,
                                onValueChange = { tfv ->
                                    val digits = tfv.text.filter { it.isDigit() }.take(16)
                                    val formatted = digits.chunked(4).joinToString(" ")
                                    cardNumber = TextFieldValue(formatted, TextRange(formatted.length))
                                },
                                label = { Text(com.example.onboardingui.network.LocaleManager.t("card_number"), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp) },
                                placeholder = { Text("4242 4242 4242 4242", fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC.copy(0.5f)) },
                                leadingIcon = { Icon(Icons.Filled.CreditCard, null, tint = Color(0xFFE65100), modifier = Modifier.size(18.dp)) },
                                modifier = Modifier.fillMaxWidth(),
                                singleLine = true,
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                                shape = RoundedCornerShape(10.dp),
                                colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Color(0xFFE65100), unfocusedBorderColor = CKOUT)
                            )
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                OutlinedTextField(
                                    value = cardExpiry,
                                    onValueChange = { tfv ->
                                        val digits = tfv.text.filter { it.isDigit() }.take(4)
                                        val fmt = if (digits.length >= 3) digits.take(2) + "/" + digits.drop(2) else digits
                                        cardExpiry = TextFieldValue(fmt, TextRange(fmt.length))
                                    },
                                    label = { Text("MM/YY", fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp) },
                                    placeholder = { Text("12/34", fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC.copy(0.5f)) },
                                    modifier = Modifier.weight(1f),
                                    singleLine = true,
                                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                                    shape = RoundedCornerShape(10.dp),
                                    colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Color(0xFFE65100), unfocusedBorderColor = CKOUT)
                                )
                                OutlinedTextField(
                                    value = cardCvc,
                                    onValueChange = { tfv ->
                                        val digits = tfv.text.filter { it.isDigit() }.take(4)
                                        cardCvc = TextFieldValue(digits, TextRange(digits.length))
                                    },
                                    label = { Text("CVC", fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp) },
                                    placeholder = { Text("123", fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC.copy(0.5f)) },
                                    modifier = Modifier.weight(1f),
                                    singleLine = true,
                                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                                    shape = RoundedCornerShape(10.dp),
                                    colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Color(0xFFE65100), unfocusedBorderColor = CKOUT)
                                )
                            }
                        }
                    }

                    CkPayOption(
                        icon = Icons.Filled.AccountBalanceWallet,
                        label = "PayPal",
                        subtitle = "Fast & secure checkout",
                        badge = com.example.onboardingui.network.LocaleManager.t("coming_soon"),
                        selected = false,
                        enabled = false
                    ) {}
                }
            }

            item { Spacer(Modifier.height(8.dp)) }
        }
    }
}

// ── Field with inline error ───────────────────────────────────────
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun CkField(
    label: String,
    value: String,
    icon: ImageVector,
    placeholder: String = "",
    keyboardType: KeyboardType = KeyboardType.Text,
    maxLength: Int = Int.MAX_VALUE,
    error: String = "",
    onValueChange: (String) -> Unit
) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        OutlinedTextField(
            value = value,
            onValueChange = { onValueChange(it) },
            label = { Text(label, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp) },
            placeholder = if (placeholder.isNotEmpty()) {{ Text(placeholder, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC.copy(0.6f)) }} else null,
            leadingIcon = {
                Icon(icon, null, tint = if (error.isNotEmpty()) CKERR else Color(0xFFE65100),
                    modifier = Modifier.size(18.dp))
            },
            trailingIcon = if (error.isNotEmpty()) {
                { Icon(Icons.Filled.ErrorOutline, null, tint = CKERR, modifier = Modifier.size(18.dp)) }
            } else if (value.isNotEmpty()) {
                { Icon(Icons.Filled.CheckCircle, null, tint = Color(0xFF2E7D32), modifier = Modifier.size(18.dp)) }
            } else null,
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
            isError = error.isNotEmpty(),
            keyboardOptions = KeyboardOptions(keyboardType = keyboardType),
            shape = RoundedCornerShape(12.dp),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = if (error.isNotEmpty()) CKERR else Color(0xFFE65100),
                unfocusedBorderColor = if (error.isNotEmpty()) CKERR else CKOUT,
                errorBorderColor = CKERR,
                focusedLabelColor = if (error.isNotEmpty()) CKERR else Color(0xFFE65100),
                unfocusedLabelColor = CKSEC,
                focusedTextColor = CKON, unfocusedTextColor = CKON
            )
        )
        if (error.isNotEmpty()) {
            Row(
                Modifier.padding(start = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                Icon(Icons.Filled.Info, null, tint = CKERR, modifier = Modifier.size(12.dp))
                Text(error, color = CKERR, fontSize = (11f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Medium)
            }
        }
    }
}

@Composable
private fun CkTotalRow(label: String, value: String, valueColor: Color = CKON) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = CKSEC)
        Text(value, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, color = valueColor, fontWeight = FontWeight.Medium)
    }
}

@Composable
private fun CkPayOption(
    icon: ImageVector,
    label: String,
    subtitle: String,
    badge: String?,
    selected: Boolean,
    enabled: Boolean = true,
    onClick: () -> Unit
) {
    Surface(
        modifier = Modifier.fillMaxWidth().clickable(enabled = enabled, onClick = onClick),
        shape = RoundedCornerShape(14.dp),
        color = when {
            selected -> Color(0xFFFFF3E0)
            !enabled -> CKBG
            else -> Color.White
        },
        border = BorderStroke(
            if (selected) 2.dp else 1.dp,
            if (selected) Color(0xFFE65100) else Color(0xFFE0D0C8).copy(if (enabled) 0.5f else 0.3f)
        )
    ) {
        Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            Box(
                Modifier.size(48.dp).clip(RoundedCornerShape(12.dp))
                    .background(if (selected) Color(0xFFE65100) else if (!enabled) Color(0xFFF5F5F5) else Color(0xFFF5F5F5)),
                contentAlignment = Alignment.Center
            ) {
                Icon(icon, null,
                    tint = if (selected) Color.White else if (!enabled) Color(0xFF9E9E9E).copy(0.5f) else Color(0xFF757575),
                    modifier = Modifier.size(24.dp))
            }
            Column(Modifier.weight(1f)) {
                Text(label, fontWeight = FontWeight.SemiBold, fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp,
                    color = if (enabled) CKON else CKSEC.copy(0.5f))
                Text(subtitle, fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp,
                    color = if (enabled) CKSEC else CKSEC.copy(0.4f))
            }
            when {
                selected -> Icon(Icons.Filled.CheckCircle, null, tint = Color(0xFFE65100),
                    modifier = Modifier.size(24.dp))
                badge != null -> Surface(shape = RoundedCornerShape(6.dp), color = Color(0xFFFFF3E0)) {
                    Text(badge, fontSize = (10f * AccessibilityManager.fontSizeMultiplier).sp, color = CKP, fontWeight = FontWeight.Bold,
                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp))
                }
            }
        }
    }
}
