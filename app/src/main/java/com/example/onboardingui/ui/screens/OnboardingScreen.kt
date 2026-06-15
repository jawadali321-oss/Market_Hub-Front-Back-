package com.example.onboardingui.ui.screens
import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.ui.theme.AppTheme
import com.example.onboardingui.network.AppColors


import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.onboardingui.R
private val C_BG      @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundPrimary
private val C_SURFACE @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundCard
private val C_ON_BG   @androidx.compose.runtime.Composable get() = AppTheme.colors.textPrimary
private val C_GRAY    @androidx.compose.runtime.Composable get() = AppTheme.colors.textHint
private val C_DIVIDER @androidx.compose.runtime.Composable get() = AppTheme.colors.divider
private val C_ERROR   @androidx.compose.runtime.Composable get() = AppTheme.colors.errorColor


data class OnboardPage(
    val image: Int,
    val title: String,
    val subtitle: String,
    val badge: String,
    val accent: Color
)

val onboardPages = listOf(
    OnboardPage(R.drawable.onboard1,com.example.onboardingui.network.LocaleManager.t("discover_products"),"Explore a vast marketplace tailored for your needs. From daily essentials to premium gear, find everything in one place.",com.example.onboardingui.network.LocaleManager.t("curated_collections"),Color(0xFFE65100)),
    OnboardPage(R.drawable.onboard2,com.example.onboardingui.network.LocaleManager.t("best_deals"),"Unbeatable prices on thousands of products. Exclusive discounts just for you — save more on every single order.",com.example.onboardingui.network.LocaleManager.t("best_prices"),Color(0xFFE65100)),
    OnboardPage(R.drawable.onboard3,com.example.onboardingui.network.LocaleManager.t("fast_secure_checkout"),com.example.onboardingui.network.LocaleManager.t("shop_confidence"),com.example.onboardingui.network.LocaleManager.t("secure_checkout"),Color(0xFFBF360C))
)

@OptIn(ExperimentalAnimationApi::class)
@Composable
fun OnboardingScreen(onFinish: () -> Unit) {
    var currentPage by remember { mutableStateOf(0) }
    var goingForward by remember { mutableStateOf(true) }
    var dragOffset by remember { mutableStateOf(0f) }

    val imageScale = remember { Animatable(1.06f) }
    LaunchedEffect(currentPage) {
        imageScale.snapTo(1.06f)
        imageScale.animateTo(1f, tween(800, easing = FastOutSlowInEasing))
    }

    Box(modifier = Modifier.fillMaxSize()) {
        AnimatedContent(
            targetState = currentPage,
            transitionSpec = { fadeIn(tween(500)) togetherWith fadeOut(tween(300)) },
            label = "bg"
        ) { pg ->
            Image(
                painter = painterResource(id = onboardPages[pg].image),
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize().graphicsLayer { scaleX = imageScale.value; scaleY = imageScale.value }
            )
        }

        Box(modifier = Modifier.fillMaxSize().background(
            Brush.verticalGradient(
                colors = listOf(Color.Black.copy(alpha = 0.15f), Color.Black.copy(alpha = 0.5f), Color.Black.copy(alpha = 0.88f)),
                startY = 0f, endY = Float.POSITIVE_INFINITY
            )
        ))

        Row(
            modifier = Modifier.fillMaxWidth().statusBarsPadding().padding(horizontal = 24.dp, vertical = 16.dp),
            horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically
        ) {
            Text("MarketHub", color = Color.White, fontSize = (22f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.ExtraBold, letterSpacing = (-0.5).sp)
            Surface(onClick = onFinish, shape = RoundedCornerShape(20.dp), color = Color.White.copy(alpha = 0.18f)) {
                Text(com.example.onboardingui.network.LocaleManager.t("skip"), color = Color.White, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Medium,
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 7.dp))
            }
        }

        Column(
            modifier = Modifier.fillMaxWidth().align(Alignment.BottomCenter)
                .pointerInput(Unit) {
                    detectHorizontalDragGestures(
                        onDragEnd = {
                            if (dragOffset < -80 && currentPage < onboardPages.size - 1) { goingForward = true; currentPage++ }
                            else if (dragOffset > 80 && currentPage > 0) { goingForward = false; currentPage-- }
                            dragOffset = 0f
                        },
                        onHorizontalDrag = { _, amount -> dragOffset += amount }
                    )
                }
                .padding(horizontal = 20.dp).padding(bottom = 40.dp)
        ) {
            AnimatedContent(targetState = currentPage, label = "badge") { pg ->
                Surface(shape = RoundedCornerShape(20.dp), color = onboardPages[pg].accent) {
                    Text(onboardPages[pg].badge, color = Color.White, fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp,
                        fontWeight = FontWeight.Bold, letterSpacing = 0.5.sp,
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 6.dp))
                }
            }
            Spacer(Modifier.height(14.dp))

            AnimatedContent(
                targetState = currentPage,
                transitionSpec = {
                    if (goingForward)
                        (slideInHorizontally(tween(350)) { it / 3 } + fadeIn(tween(350))) togetherWith
                        (slideOutHorizontally(tween(300)) { -it / 3 } + fadeOut(tween(250)))
                    else
                        (slideInHorizontally(tween(350)) { -it / 3 } + fadeIn(tween(350))) togetherWith
                        (slideOutHorizontally(tween(300)) { it / 3 } + fadeOut(tween(250)))
                }, label = "title"
            ) { pg ->
                Text(onboardPages[pg].title, color = Color.White, fontSize = (34f * AccessibilityManager.fontSizeMultiplier).sp,
                    fontWeight = FontWeight.ExtraBold, lineHeight = 42.sp, letterSpacing = (-0.8).sp)
            }
            Spacer(Modifier.height(12.dp))

            AnimatedContent(currentPage,
                transitionSpec = { fadeIn(tween(400)) togetherWith fadeOut(tween(250)) },
                label = "sub"
            ) { pg ->
                Text(onboardPages[pg].subtitle, color = Color.White.copy(alpha = 0.75f), fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp, lineHeight = 23.sp)
            }
            Spacer(Modifier.height(32.dp))

            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    onboardPages.forEachIndexed { index, _ ->
                        val isActive = index == currentPage
                        val width by animateDpAsState(if (isActive) 28.dp else 7.dp,
                            spring(stiffness = Spring.StiffnessMedium), label = "dot")
                        Box(Modifier.height(7.dp).width(width).clip(CircleShape)
                            .background(if (isActive) Color(0xFFE65100) else Color.White.copy(alpha = 0.35f)))
                    }
                }
                Button(
                    onClick = { if (currentPage < onboardPages.size - 1) { goingForward = true; currentPage++ } else onFinish() },
                    colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100)),
                    shape = RoundedCornerShape(16.dp),
                    contentPadding = PaddingValues(horizontal = 28.dp, vertical = 16.dp),
                    elevation = ButtonDefaults.buttonElevation(defaultElevation = 8.dp)
                ) {
                    Text(if (currentPage == onboardPages.size - 1) com.example.onboardingui.network.LocaleManager.t("get_started") else com.example.onboardingui.network.LocaleManager.t("next"),
                        color = Color.White, fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold)
                    if (currentPage < onboardPages.size - 1) {
                        Spacer(Modifier.width(8.dp))
                        Icon(Icons.AutoMirrored.Filled.ArrowForward, null, tint = Color.White, modifier = Modifier.size(18.dp))
                    }
                }
            }
        }
    }
}
