package com.example.onboardingui
import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.ui.theme.MarketHubTheme
import com.example.onboardingui.ui.theme.AppTheme

import android.content.Context
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.LayoutDirection
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.activity.OnBackPressedCallback
import androidx.activity.compose.setContent
import androidx.compose.animation.*
import androidx.compose.animation.core.tween
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.*
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.platform.LocalDensity
import com.example.onboardingui.network.TokenManager
import androidx.activity.compose.BackHandler
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import com.example.onboardingui.ui.screens.*

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        installSplashScreen()
        androidx.core.view.WindowCompat.setDecorFitsSystemWindows(window, false)
        TokenManager.init(this)
        // FCM token on app start
        com.google.firebase.messaging.FirebaseMessaging.getInstance().token.addOnSuccessListener { token ->
            val savedToken = getSharedPreferences("fcm_prefs", android.content.Context.MODE_PRIVATE).getString("last_token", "")
            if (token != savedToken) {
                getSharedPreferences("fcm_prefs", android.content.Context.MODE_PRIVATE).edit().putString("last_token", token).apply()
                val authToken = com.example.onboardingui.network.TokenManager.getToken()
                if (!authToken.isNullOrEmpty()) {
                    kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.IO).launch {
                        try {
                            val url = java.net.URL("${com.example.onboardingui.AppConfig.BASE_URL}/api/v1/auth/devices/")
                            val conn = url.openConnection() as java.net.HttpURLConnection
                            conn.requestMethod = "POST"
                            conn.setRequestProperty("Authorization", "Bearer $authToken")
                            conn.setRequestProperty("Content-Type", "application/json")
                            conn.doOutput = true
                            conn.outputStream.write("""{"fcm_token":"$token"}""".toByteArray())
                            conn.responseCode
                        } catch (e: Exception) { e.printStackTrace() }
                    }
                }
            }
        }
        val prefs = getSharedPreferences("app_prefs", Context.MODE_PRIVATE)
        val onboardingDone = prefs.getBoolean("onboarding_done", false)
        val intentData = intent?.data
        val isDeepLink = intentData?.scheme == "onboardingui" && intentData?.host == "login"
        val googleToken = intentData?.getQueryParameter("access_token")
        val googleRefresh = intentData?.getQueryParameter("refresh_token") ?: ""
        val googleRole = intentData?.getQueryParameter("role") ?: "buyer"
        if (googleToken != null) {
            com.example.onboardingui.network.TokenManager.saveToken(googleToken)
            com.example.onboardingui.network.TokenManager.saveRefreshToken(googleRefresh)
            com.example.onboardingui.network.TokenManager.saveRole(googleRole)
            val googleUserId = intentData?.getQueryParameter("user_id") ?: ""
            if (googleUserId.isNotEmpty()) com.example.onboardingui.network.TokenManager.saveUserId(googleUserId)
        }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                // Compose BackHandler handle karega
            }
        })
        setContent {
            val fontScale = com.example.onboardingui.network.AccessibilityManager.fontSizeMultiplier
            val context = androidx.compose.ui.platform.LocalContext.current
            val configuration = android.content.res.Configuration(context.resources.configuration)
            configuration.fontScale = fontScale
            val scaledContext = context.createConfigurationContext(configuration)
            val baseTypography = MaterialTheme.typography
            val scaledTypography = baseTypography.copy(
                displayLarge = baseTypography.displayLarge.copy(fontSize = baseTypography.displayLarge.fontSize * fontScale),
                displayMedium = baseTypography.displayMedium.copy(fontSize = baseTypography.displayMedium.fontSize * fontScale),
                displaySmall = baseTypography.displaySmall.copy(fontSize = baseTypography.displaySmall.fontSize * fontScale),
                headlineLarge = baseTypography.headlineLarge.copy(fontSize = baseTypography.headlineLarge.fontSize * fontScale),
                headlineMedium = baseTypography.headlineMedium.copy(fontSize = baseTypography.headlineMedium.fontSize * fontScale),
                headlineSmall = baseTypography.headlineSmall.copy(fontSize = baseTypography.headlineSmall.fontSize * fontScale),
                titleLarge = baseTypography.titleLarge.copy(fontSize = baseTypography.titleLarge.fontSize * fontScale),
                titleMedium = baseTypography.titleMedium.copy(fontSize = baseTypography.titleMedium.fontSize * fontScale),
                titleSmall = baseTypography.titleSmall.copy(fontSize = baseTypography.titleSmall.fontSize * fontScale),
                bodyLarge = baseTypography.bodyLarge.copy(fontSize = baseTypography.bodyLarge.fontSize * fontScale),
                bodyMedium = baseTypography.bodyMedium.copy(fontSize = baseTypography.bodyMedium.fontSize * fontScale),
                bodySmall = baseTypography.bodySmall.copy(fontSize = baseTypography.bodySmall.fontSize * fontScale),
                labelLarge = baseTypography.labelLarge.copy(fontSize = baseTypography.labelLarge.fontSize * fontScale),
                labelMedium = baseTypography.labelMedium.copy(fontSize = baseTypography.labelMedium.fontSize * fontScale),
                labelSmall = baseTypography.labelSmall.copy(fontSize = baseTypography.labelSmall.fontSize * fontScale),
            )
            val hc = com.example.onboardingui.network.AccessibilityManager.highContrast
            val lc = com.example.onboardingui.network.AccessibilityManager.lowContrast
            val baseScheme = androidx.compose.material3.lightColorScheme()
            val colorScheme = when {
                hc -> androidx.compose.material3.lightColorScheme(
                    primary = androidx.compose.ui.graphics.Color.Black,
                    onPrimary = androidx.compose.ui.graphics.Color.White,
                    primaryContainer = androidx.compose.ui.graphics.Color(0xFFDDDDDD),
                    background = androidx.compose.ui.graphics.Color.White,
                    surface = androidx.compose.ui.graphics.Color.White,
                    onBackground = androidx.compose.ui.graphics.Color.Black,
                    onSurface = androidx.compose.ui.graphics.Color.Black,
                    secondary = androidx.compose.ui.graphics.Color.Black,
                    onSecondary = androidx.compose.ui.graphics.Color.White,
                    error = androidx.compose.ui.graphics.Color.Red,
                )
                lc -> androidx.compose.material3.lightColorScheme(
                    primary = androidx.compose.ui.graphics.Color(0xFFFF9800),
                    onPrimary = androidx.compose.ui.graphics.Color.White,
                    primaryContainer = androidx.compose.ui.graphics.Color(0xFFFFF3E0),
                    background = androidx.compose.ui.graphics.Color(0xFFFAFAFA),
                    surface = androidx.compose.ui.graphics.Color(0xFFFAFAFA),
                    onBackground = androidx.compose.ui.graphics.Color(0xFF9E9E9E),
                    onSurface = androidx.compose.ui.graphics.Color(0xFF9E9E9E),
                    secondary = androidx.compose.ui.graphics.Color(0xFFFFCC02),
                    onSecondary = androidx.compose.ui.graphics.Color.White,
                )
                else -> baseScheme
            }
            val density = androidx.compose.ui.platform.LocalDensity.current
            androidx.compose.runtime.CompositionLocalProvider(
                androidx.compose.ui.platform.LocalDensity provides androidx.compose.ui.unit.Density(
                    density = density.density,
                    fontScale = fontScale
                )
            ) {
                val isHighContrast by androidx.compose.runtime.derivedStateOf { com.example.onboardingui.network.AccessibilityManager.highContrast }
                MarketHubTheme(highContrast = isHighContrast) {
                    MaterialTheme(typography = scaledTypography, colorScheme = colorScheme) {
                        val currentLang = com.example.onboardingui.network.LocaleManager.translations
                        val isRtl = currentLang.isNotEmpty() && com.example.onboardingui.network.TokenManager.getLanguage() in listOf("ur", "ar")
                        val layoutDir = if (isRtl) androidx.compose.ui.unit.LayoutDirection.Rtl else androidx.compose.ui.unit.LayoutDirection.Ltr
                        androidx.compose.runtime.CompositionLocalProvider(
                            androidx.compose.ui.platform.LocalLayoutDirection provides layoutDir
                        ) {
                            AppNav(onboardingDone, isDeepLink, googleToken, googleRole)
                        }
                    }
                }
            }
    }
}

sealed class Screen {
    object Splash : Screen()
    object Onboarding : Screen()
    object Login : Screen()
    object Register : Screen()
    object BuyerHome : Screen()
    data class ProductDetail(val productId: String) : Screen()
    object Cart : Screen()
    data class Checkout(val total: Double, val discount: Double, val coupon: String, val ts: Long = System.currentTimeMillis()) : Screen()
    data class OrderSuccess(val orderId: String, val total: Double) : Screen()
    data class OrderTracking(val orderId: String, val fromTab: Int = 0) : Screen()
    data class OrdersList(val initialTab: Int = 0) : Screen()
    object SellerHome : Screen()
    object Offers : Screen()
    data class BannerProducts(val actionType: String, val actionValue: String, val title: String) : Screen()
    object Notifications : Screen()
    object Profile : Screen()
    object ForgotPassword : Screen()
    data class ResetPassword(val email: String, val otp: String) : Screen()
    data class OtpVerify(val email: String) : Screen()
    object SearchFilter : Screen()
    object ChatInbox : Screen()
    data class ChatConversation(val conversationId: String, val otherUserName: String, val sellerId: String = "", val autoMessage: String = "", val productTitle: String = "", val productImage: String = "", val productPrice: String = "", val orderId: String = "", val orderStatus: String = "", val isArchivedInit: Boolean = false) : Screen()
}

@Composable
fun AppNav(onboardingDone: Boolean, isDeepLink: Boolean = false, googleToken: String? = null, googleRole: String = "buyer") {
    val context = androidx.compose.ui.platform.LocalContext.current
    var screen by remember { mutableStateOf<Screen>(Screen.Splash) }
    val backStack = remember { mutableStateListOf<Screen>() }
    var showVerifyBanner by remember { mutableStateOf(false) }
    var cartRefreshKey by remember { mutableStateOf(0) }

    fun navigate(to: Screen) {
        backStack.add(screen)
        screen = to
    }
    fun goBack() {
        screen = if (backStack.isNotEmpty()) backStack.removeLast() else Screen.BuyerHome
    }

    LaunchedEffect(Unit) {
        if (googleToken != null) {
            screen = if (googleRole == "seller") Screen.SellerHome else Screen.BuyerHome
            return@LaunchedEffect
        }
        if (isDeepLink) { screen = Screen.Login; return@LaunchedEffect }
        val token = com.example.onboardingui.network.TokenManager.getToken()
        val role  = com.example.onboardingui.network.TokenManager.getRole()
        screen = if (token != null) {
            if (role == "seller") Screen.SellerHome else Screen.BuyerHome
        } else {
            if (!onboardingDone) Screen.Onboarding else Screen.Login
        }
    }
    LaunchedEffect(Unit) {
        val lang = com.example.onboardingui.network.TokenManager.getLanguage()
        com.example.onboardingui.network.LocaleManager.load(lang)
        val token = com.example.onboardingui.network.TokenManager.getToken() ?: return@LaunchedEffect
        kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
            try {
                val url = java.net.URL("https://rinsing-corsage-astonish.ngrok-free.dev/api/v1/auth/me/")
                val c = url.openConnection() as java.net.HttpURLConnection
                c.setRequestProperty("Authorization", "Bearer $token")
                c.connectTimeout = 5000; c.readTimeout = 5000
                if (c.responseCode == 200) {
                    val j = org.json.JSONObject(c.inputStream.bufferedReader().readText())
                    val d = j.optJSONObject("data")
                    if (d != null) {
                        com.example.onboardingui.network.AccessibilityManager.loadFromApi(
                            d.optString("font_size", "normal"),
                            d.optBoolean("high_contrast", false),
                            d.optBoolean("reduce_motion", false)
                        )
                    }
                }
            } catch (e: Exception) { e.printStackTrace() }
        }
    }


    // Heartbeat — app open hote hi start, kisi bhi screen pe online rahe
    LaunchedEffect(Unit) {
        while (true) {
            val token = com.example.onboardingui.network.TokenManager.getToken() ?: run {
                kotlinx.coroutines.delay(30000)
                return@run
            }
            try {
                kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                    val url = java.net.URL("${com.example.onboardingui.AppConfig.BASE_URL}/api/v1/auth/heartbeat/")
                    val conn = url.openConnection() as java.net.HttpURLConnection
                    conn.requestMethod = "POST"
                    conn.setRequestProperty("Authorization", "Bearer $token")
                    conn.connectTimeout = 5000; conn.readTimeout = 5000
                    conn.responseCode
                    conn.disconnect()
                }
            } catch (_: Exception) {}
            kotlinx.coroutines.delay(30000)
        }
    }

    BackHandler(enabled = backStack.isNotEmpty()) { goBack() }

    AnimatedContent(
        targetState = screen,
        transitionSpec = {
            val enter = when {
                initialState is Screen.Splash || initialState is Screen.Onboarding ->
                    fadeIn(tween(if (com.example.onboardingui.network.AccessibilityManager.reduceMotion) 0 else 300))
                targetState is Screen.BuyerHome ->
                    slideInHorizontally(tween(300, easing = androidx.compose.animation.core.EaseOutCubic)) { -it / 3 } + fadeIn(tween(if (com.example.onboardingui.network.AccessibilityManager.reduceMotion) 0 else 300))
                targetState is Screen.Login ->
                    slideInHorizontally(tween(300, easing = androidx.compose.animation.core.EaseOutCubic)) { -it / 3 } + fadeIn(tween(if (com.example.onboardingui.network.AccessibilityManager.reduceMotion) 0 else 300))
                else ->
                    slideInHorizontally(tween(300, easing = androidx.compose.animation.core.EaseOutCubic)) { it / 3 } + fadeIn(tween(if (com.example.onboardingui.network.AccessibilityManager.reduceMotion) 0 else 300))
            }
            val exit = when {
                initialState is Screen.Splash || initialState is Screen.Onboarding ->
                    fadeOut(tween(if (com.example.onboardingui.network.AccessibilityManager.reduceMotion) 0 else 200))
                targetState is Screen.BuyerHome ->
                    if (com.example.onboardingui.network.AccessibilityManager.reduceMotion) fadeOut(tween(0)) else slideOutHorizontally(tween(300, easing = androidx.compose.animation.core.EaseOutCubic)) { it / 3 } + fadeOut(tween(300))
                targetState is Screen.Login ->
                    if (com.example.onboardingui.network.AccessibilityManager.reduceMotion) fadeOut(tween(0)) else slideOutHorizontally(tween(300, easing = androidx.compose.animation.core.EaseOutCubic)) { it / 3 } + fadeOut(tween(300))
                else ->
                    if (com.example.onboardingui.network.AccessibilityManager.reduceMotion) fadeOut(tween(0)) else slideOutHorizontally(tween(300, easing = androidx.compose.animation.core.EaseOutCubic)) { -it / 3 } + fadeOut(tween(300))
            }
            enter togetherWith exit
        },
        label = "nav"
    ) { currentScreen ->
        when (currentScreen) {
            is Screen.Splash -> { }

            is Screen.Onboarding -> OnboardingScreen {
                context.getSharedPreferences("app_prefs", android.content.Context.MODE_PRIVATE)
                    .edit().putBoolean("onboarding_done", true).apply()
                backStack.clear()
                screen = Screen.Login
            }

            is Screen.Login -> LoginScreen(
                showVerifyBanner = showVerifyBanner,
                onBannerDismiss = { showVerifyBanner = false },
                onLoginSuccess = { role ->
                    backStack.clear()
                    screen = if (role == "seller") Screen.SellerHome else Screen.BuyerHome
                },
                onRegisterClick = { navigate(Screen.Register) },
                onForgotClick = { navigate(Screen.ForgotPassword) }
            )

            is Screen.Register -> RegisterScreen(
                onBack = { goBack() }
            )

            is Screen.BuyerHome -> BuyerHomeScreen(
                token = com.example.onboardingui.network.TokenManager.getToken() ?: "",
                onNavigateSearch = { navigate(Screen.SearchFilter) },
                onNavigateMessages = { navigate(Screen.ChatInbox) },
                onNotifClick = { navigate(Screen.Notifications) },
                onNavigateCart = { navigate(Screen.Cart) },
                onNavigateOrders = { navigate(Screen.OrdersList()) },
                onNavigateOffers = { navigate(Screen.Offers) },
                onNavigateProfile = { navigate(Screen.Profile) },
                onProductClick = { id -> navigate(Screen.ProductDetail(id)) },
                onBannerClick = { bannerId, actionType, actionValue, title ->
                    if (bannerId > 0) {
                        kotlinx.coroutines.GlobalScope.launch(kotlinx.coroutines.Dispatchers.IO) {
                            try {
                                val baseUrl = "https://rinsing-corsage-astonish.ngrok-free.dev"
                                val c = java.net.URL("$baseUrl/api/v1/banners/$bannerId/click/").openConnection() as java.net.HttpURLConnection
                                c.requestMethod = "POST"; c.connectTimeout = 5000; c.readTimeout = 5000
                                c.responseCode; c.disconnect()
                            } catch (_: Exception) {}
                        }
                    }
                    when (actionType) {
                        "product" -> navigate(Screen.ProductDetail(actionValue))
                        "url" -> {
                            val i = android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(actionValue))
                            context.startActivity(i)
                        }
                        "screen" -> when (actionValue) {
                            "cart"   -> navigate(Screen.Cart)
                            "orders" -> navigate(Screen.OrdersList())
                            "offers" -> navigate(Screen.Offers)
                            else     -> navigate(Screen.BannerProducts(actionType, actionValue, title))
                        }
                        else -> navigate(Screen.BannerProducts(actionType, actionValue, title))
                    }
                },
                onLogout = { com.example.onboardingui.network.TokenManager.clear(); backStack.clear(); screen = Screen.Login }
            )

            is Screen.ProductDetail -> ProductDetailScreen(
                productId = currentScreen.productId,
                token = com.example.onboardingui.network.TokenManager.getToken() ?: "",
                onBack = { goBack() },
                onAddToCart = { navigate(Screen.Cart) },
                onCheckout = { navigate(Screen.Checkout(0.0, 0.0, "")) },
                onChatSeller = { sellerId, sellerName, productTitle, productImage ->
                    navigate(Screen.ChatConversation(
                        conversationId = "pending_${'$'}sellerId",
                        otherUserName = sellerName,
                        sellerId = sellerId,
                        autoMessage = "Hi! I'm interested in \"" + productTitle + "\". Can you tell me more about it?",
                        productTitle = productTitle,
                        productImage = productImage
                    ))
                }
            )

            is Screen.Checkout -> {
                val cs = currentScreen
                key(cs.ts) {
                    CheckoutScreen(
                        token = com.example.onboardingui.network.TokenManager.getToken() ?: "",
                        cartTotal = cs.total,
                        discountAmount = cs.discount,
                        couponCode = cs.coupon,
                        onBack = { goBack() },
                        onOrderPlaced = { orderId, orderTotal ->
                            cartRefreshKey++
                            backStack.clear()
                            screen = Screen.OrderSuccess(orderId, orderTotal)
                        }
                    )
                }
            }

            is Screen.OrderSuccess -> {
                val os = currentScreen
                OrderSuccessScreen(
                    orderId = os.orderId,
                    cartTotal = os.total.toString(),
                    token = com.example.onboardingui.network.TokenManager.getToken() ?: "",
                    onContinueShopping = { backStack.clear(); screen = Screen.BuyerHome },
                    onTrackOrder = { navigate(Screen.OrderTracking(os.orderId)) }
                )
            }

            is Screen.OrdersList -> {
                val ol = currentScreen
                OrdersListScreen(
                    token = com.example.onboardingui.network.TokenManager.getToken() ?: "",
                    initialTab = ol.initialTab,
                    onTrackOrder = { orderId, tab -> navigate(Screen.OrderTracking(orderId, tab)) },
                    onContinueShopping = { backStack.clear(); screen = Screen.BuyerHome },
                    onBack = { goBack() }
                )
            }

            is Screen.OrderTracking -> {
                val ot = currentScreen
                OrderTrackingScreen(
                    token = com.example.onboardingui.network.TokenManager.getToken() ?: "",
                    orderId = ot.orderId,
                    onBack = { goBack() },
                    onChatSeller = { sellerId, sellerName, orderId, orderStatus, pTitle, pImage ->
                        navigate(Screen.ChatConversation(
                            conversationId = "pending_${'$'}sellerId",
                            otherUserName = sellerName,
                            sellerId = sellerId,
                            autoMessage = "Hi! I have a query regarding my recent order. Can you help me?",
                            orderId = orderId,
                            orderStatus = orderStatus,
                            productTitle = pTitle,
                            productImage = pImage
                        ))
                    }
                )
            }

            is Screen.SearchFilter -> SearchFilterScreen(
                token = com.example.onboardingui.network.TokenManager.getToken() ?: "",
                onBack = { goBack() },
                onProductClick = { id -> navigate(Screen.ProductDetail(id)) }
            )

            is Screen.ForgotPassword -> ForgotPasswordScreen(
                onBack = { goBack() },
                onSuccess = { email -> navigate(Screen.OtpVerify(email)) }
            )

            is Screen.OtpVerify -> OtpScreen(
                email = currentScreen.email,
                onBack = { goBack() },
                onVerified = { otp -> navigate(Screen.ResetPassword(currentScreen.email, otp)) }
            )

            is Screen.ResetPassword -> ResetPasswordScreen(
                email = currentScreen.email,
                otp = currentScreen.otp,
                onBack = { goBack() },
                onSuccess = { backStack.clear(); screen = Screen.Login }
            )

            is Screen.Profile -> ProfileScreen(
                onBack = { goBack() },
                onLogout = { com.example.onboardingui.network.TokenManager.clear(); backStack.clear(); screen = Screen.Login }
            )

            is Screen.Notifications -> NotificationsScreen(
                onBack = { goBack() },
                onOrderClick = { id -> navigate(Screen.OrdersList()) },
                onTrackOrder = { id -> navigate(Screen.OrderTracking(id)) },
                onContinueShopping = { navigate(Screen.Offers) },
                onProductClick = { id -> navigate(Screen.ProductDetail(id)) },
                onBuyNow = { navigate(Screen.BannerProducts("on_sale", "true", "Flash Sale")) },
                onBuyNowDirect = { id -> navigate(Screen.Checkout(0.0, 0.0, "")) }
            )

            is Screen.BannerProducts -> {
                val bp = currentScreen
                BannerProductsScreen(
                    token = com.example.onboardingui.network.TokenManager.getToken() ?: "",
                    actionType = bp.actionType,
                    actionValue = bp.actionValue,
                    title = bp.title,
                    onBack = { goBack() },
                    onProductClick = { id -> navigate(Screen.ProductDetail(id)) }
                )
            }

            is Screen.ChatInbox -> ChatInboxScreen(
                onBack = { goBack() },
                onConversationClick = { id, name, isArchived -> navigate(Screen.ChatConversation(id, name, isArchivedInit = isArchived)) }
            )

            is Screen.ChatConversation -> key(currentScreen.conversationId, currentScreen.isArchivedInit) {
                ChatConversationScreen(
                    conversationId = currentScreen.conversationId,
                    otherUserName = currentScreen.otherUserName,
                    sellerId = currentScreen.sellerId,
                    autoMessage = currentScreen.autoMessage,
                    productTitle = currentScreen.productTitle,
                    productImage = currentScreen.productImage,
                    orderId = currentScreen.orderId,
                    orderStatus = currentScreen.orderStatus,
                    isArchivedInit = currentScreen.isArchivedInit,
                    onBack = { goBack() }
                )
            }

            is Screen.Offers -> OffersScreen(
                token = com.example.onboardingui.network.TokenManager.getToken() ?: "",
                onBack = { goBack() }
            )

            is Screen.Cart -> CartScreen(
                refreshKey = cartRefreshKey,
                token = com.example.onboardingui.network.TokenManager.getToken() ?: "",
                onBack = { goBack() },
                onCheckout = { total, discount, coupon ->
                    navigate(Screen.Checkout(total, discount, coupon))
                }
            )

            is Screen.SellerHome -> SellerDashboardScreen(
                onLogout = {
                    com.example.onboardingui.network.TokenManager.clear()
                    backStack.clear()
                    screen = Screen.Login
                }
            )
        }
    }
}
}
