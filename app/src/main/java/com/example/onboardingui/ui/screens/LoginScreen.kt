package com.example.onboardingui.ui.screens

import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.ui.theme.AppTheme
import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusDirection
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.*
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import android.content.Intent
import android.net.Uri
import com.example.onboardingui.AppConfig
import com.example.onboardingui.R
import com.example.onboardingui.model.LoginRequest
import com.example.onboardingui.network.RetrofitClient
import com.example.onboardingui.network.TokenManager
import kotlinx.coroutines.launch

@Composable
fun LoginScreen(
    onLoginSuccess: (String) -> Unit,
    onRegisterClick: () -> Unit,
    onForgotClick: () -> Unit = {},
    showVerifyBanner: Boolean = false,
    onBannerDismiss: () -> Unit = {}
) {
    var email           by remember { mutableStateOf("") }
    var password        by remember { mutableStateOf("") }
    var totpCode        by remember { mutableStateOf("") }
    var passwordVisible by remember { mutableStateOf(false) }
    var isLoading       by remember { mutableStateOf(false) }
    var isGoogleLoading by remember { mutableStateOf(false) }
    var errorMsg        by remember { mutableStateOf<String?>(null) }
    var requires2FA     by remember { mutableStateOf(false) }
    val scope           = rememberCoroutineScope()
    val focusManager    = LocalFocusManager.current
    val context         = LocalContext.current
    val scroll          = rememberScrollState()
    var googleLoading   by remember { mutableStateOf(false) }

    val cardOffset = remember { Animatable(140f) }
    val topAlpha   = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        topAlpha.animateTo(1f, tween(500, easing = FastOutSlowInEasing))
        cardOffset.animateTo(0f, tween(480, 80, FastOutSlowInEasing))
    }

    fun doLogin() {
        if (email.isBlank() || password.isBlank()) { errorMsg = com.example.onboardingui.network.LocaleManager.t("please_fill_all"); return }
        scope.launch {
            isLoading = true; errorMsg = null
            try {
                val resp = RetrofitClient.api.login(
                    LoginRequest(email.trim(), password, if (requires2FA) totpCode.trim() else null)
                )
                val body = resp.body()
                if (resp.isSuccessful && body?.success == true) {
                    val data = body.data!!
                    TokenManager.saveToken(data.accessToken)
                    TokenManager.saveRefreshToken(data.refreshToken ?: "")
                    TokenManager.saveRole(data.user.role)
                    TokenManager.saveUserId(data.user.id)
                    com.google.firebase.messaging.FirebaseMessaging.getInstance().token
                        .addOnSuccessListener { fcmToken ->
                            kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.IO).launch {
                                try {
                                    val url = java.net.URL("${AppConfig.BASE_URL}/api/v1/auth/devices/")
                                    val conn = url.openConnection() as java.net.HttpURLConnection
                                    conn.requestMethod = "POST"
                                    conn.setRequestProperty("Authorization","Bearer ${data.accessToken}")
                                    conn.setRequestProperty("Content-Type","application/json")
                                    conn.doOutput = true
                                    conn.outputStream.write("""{"fcm_token":"$fcmToken"}""".toByteArray())
                                    conn.responseCode
                                } catch (e: Exception) { e.printStackTrace() }
                            }
                        }
                    onLoginSuccess(data.user.role)
                } else {
                    val errStr = body?.error?.takeIf { it.isNotBlank() } ?: try {
                        org.json.JSONObject(resp.errorBody()?.string() ?: "").optString("error","")
                    } catch (e: Exception) { "" }
                    errorMsg = when {
                        resp.code() == 429                                         -> com.example.onboardingui.network.LocaleManager.t("too_many_attempts")
                        errStr.contains("requires_2fa") || errStr.contains("2FA") -> { requires2FA = true; "Enter your 2FA code below." }
                        errStr.contains("verify your email")                       -> com.example.onboardingui.network.LocaleManager.t("please_verify_email")
                        errStr.contains("locked")                                  -> com.example.onboardingui.network.LocaleManager.t("account_locked")
                        errStr.contains("deactivated")                             -> com.example.onboardingui.network.LocaleManager.t("this_account_deactivated")
                        else                                                       -> com.example.onboardingui.network.LocaleManager.t("invalid_email_password")
                    }
                }
            } catch (e: Exception) { errorMsg = com.example.onboardingui.network.LocaleManager.t("connection_failed_internet") }
            finally { isLoading = false }
        }
    }

    fun doGoogleLogin() {
        scope.launch {
            isGoogleLoading = true
            errorMsg = null
            try {
                val resp = RetrofitClient.api.getGoogleAuthUrl()
                val body = resp.body()
                if (resp.isSuccessful && body?.success == true) {
                    val authUrl = body.data?.get("auth_url") as? String
                    if (!authUrl.isNullOrBlank()) {
                        val customTabIntent = androidx.browser.customtabs.CustomTabsIntent.Builder()
                            .setShowTitle(true)
                            .setUrlBarHidingEnabled(false)
                            .setToolbarColor(android.graphics.Color.parseColor("#E65100"))
                            .build()
                        isGoogleLoading = false
                        customTabIntent.launchUrl(context, android.net.Uri.parse(authUrl))
                    } else {
                        errorMsg = "Google login unavailable."
                        isGoogleLoading = false
                    }
                } else {
                    errorMsg = com.example.onboardingui.network.LocaleManager.t("google_login_failed")
                    isGoogleLoading = false
                }
            } catch (e: Exception) {
                errorMsg = com.example.onboardingui.network.LocaleManager.t("connection_failed_internet")
                isGoogleLoading = false
            }
        }
    }

    Box(Modifier.fillMaxSize()) {
        Box(Modifier.fillMaxSize().background(
            Brush.verticalGradient(listOf(
                Color(0xFFBF360C), Color(0xFFE65100), Color(0xFFE65100), Color(0xFFFF9800)
            ))
        ))
        Box(Modifier.size(300.dp).offset((-80).dp, (-80).dp).clip(CircleShape)
            .background(Color.White.copy(0.06f)))
        Box(Modifier.size(200.dp).align(Alignment.TopEnd).offset(60.dp, 40.dp).clip(CircleShape)
            .background(Color.Black.copy(0.08f)))

        Column(Modifier.fillMaxSize().statusBarsPadding()) {

            Box(
                Modifier.fillMaxWidth().height(200.dp).graphicsLayer { alpha = topAlpha.value },
                contentAlignment = Alignment.CenterStart
            ) {
                Column(Modifier.padding(horizontal = 28.dp)) {
                    Box(
                        Modifier.size(60.dp).clip(RoundedCornerShape(16.dp))
                            .background(Color.White.copy(0.2f)),
                        contentAlignment = Alignment.Center
                    ) {
                        Image(
                            painter = painterResource(R.drawable.ic_launcher_foreground),
                            contentDescription = "MarketHub",
                            modifier = Modifier.size(48.dp)
                        )
                    }
                    Spacer(Modifier.height(12.dp))
                    Text("MarketHub", color = Color.White,
                        fontSize = (32f * AccessibilityManager.fontSizeMultiplier).sp,
                        fontWeight = FontWeight.Black, letterSpacing = (-1.2).sp)
                    Spacer(Modifier.height(4.dp))
                    Text("Pakistan's fastest growing marketplace",
                        color = Color.White.copy(0.7f),
                        fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp)
                }
            }

            Column(
                Modifier
                    .fillMaxWidth()
                    .weight(1f)
                    .imePadding()
                    .clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp))
                    .background(Color.White)
                    .graphicsLayer { translationY = cardOffset.value }
            ) {
                Box(Modifier.fillMaxWidth().padding(top = 10.dp), contentAlignment = Alignment.Center) {
                    Box(Modifier.width(36.dp).height(4.dp).clip(CircleShape)
                        .background(Color(0xFFE0D5D0)))
                }

                Column(
                    Modifier
                        .fillMaxWidth()
                        .weight(1f)
                        .verticalScroll(scroll)
                        .padding(horizontal = 24.dp)
                        .padding(top = 12.dp, bottom = 8.dp)
                ) {
                    Text(com.example.onboardingui.network.LocaleManager.t("welcome_back"), color = Color(0xFF1A0800),
                        fontSize = (24f * AccessibilityManager.fontSizeMultiplier).sp,
                        fontWeight = FontWeight.Black, letterSpacing = (-0.8).sp)
                    Text(com.example.onboardingui.network.LocaleManager.t("sign_in_account"), color = Color(0xFF8A7060),
                        fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp,
                        modifier = Modifier.padding(top = 3.dp, bottom = 14.dp))

                    AnimatedVisibility(showVerifyBanner) {
                        Column {
                            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
                                .background(Color(0xFFE8F5E9)).padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                Text("✓", color = Color(0xFF2E7D32), fontWeight = FontWeight.Bold,
                                    fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp)
                                Text("Account created! Please verify your email.",
                                    color = Color(0xFF1B5E20),
                                    fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp,
                                    modifier = Modifier.weight(1f))
                                IconButton(onClick = onBannerDismiss, modifier = Modifier.size(24.dp)) {
                                    Icon(Icons.Default.Close, null, tint = Color(0xFF2E7D32),
                                        modifier = Modifier.size(14.dp))
                                }
                            }
                            Spacer(Modifier.height(14.dp))
                        }
                    }

                    AnimatedVisibility(errorMsg != null) {
                        Column {
                            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
                                .background(Color(0xFFFFDAD6)).padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                Icon(Icons.Default.Warning, null, tint = Color(0xFF93000A),
                                    modifier = Modifier.size(16.dp))
                                Text(errorMsg ?: "", color = Color(0xFF93000A),
                                    fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp,
                                    modifier = Modifier.weight(1f))
                            }
                            Spacer(Modifier.height(14.dp))
                        }
                    }

                    OutlinedTextField(
                        value = email, onValueChange = { email = it; errorMsg = null },
                        modifier = Modifier.fillMaxWidth(), singleLine = true,
                        placeholder = { Text("your@email.com", color = Color(0xFFBBAA9F),
                            fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp) },
                        leadingIcon = { Icon(Icons.Default.Email, null, tint = Color(0xFFC96A00),
                            modifier = Modifier.size(18.dp)) },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email,
                            imeAction = ImeAction.Next),
                        keyboardActions = KeyboardActions(onNext = { focusManager.moveFocus(FocusDirection.Down) }),
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = Color(0xFFE65100), unfocusedBorderColor = Color(0xFFFFF3E0),
                            focusedContainerColor = Color(0xFFF5F5F5), unfocusedContainerColor = Color(0xFFF5F5F5),
                            cursorColor = Color(0xFFE65100), focusedTextColor = Color(0xFF1A0800),
                            unfocusedTextColor = Color(0xFF1A0800)
                        )
                    )
                    Spacer(Modifier.height(12.dp))

                    OutlinedTextField(
                        value = password, onValueChange = { password = it; errorMsg = null },
                        modifier = Modifier.fillMaxWidth(), singleLine = true,
                        placeholder = { Text("Password", color = Color(0xFFBBAA9F),
                            fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp) },
                        leadingIcon = { Icon(Icons.Default.Lock, null, tint = Color(0xFFC96A00),
                            modifier = Modifier.size(18.dp)) },
                        trailingIcon = {
                            IconButton(onClick = { passwordVisible = !passwordVisible }) {
                                Icon(if (passwordVisible) Icons.Default.VisibilityOff else Icons.Default.Visibility,
                                    null, tint = Color(0xFF9E9E9E), modifier = Modifier.size(18.dp))
                            }
                        },
                        visualTransformation = if (passwordVisible) VisualTransformation.None else PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password,
                            imeAction = if (requires2FA) ImeAction.Next else ImeAction.Done),
                        keyboardActions = KeyboardActions(
                            onNext = { focusManager.moveFocus(FocusDirection.Down) },
                            onDone = { focusManager.clearFocus(); doLogin() }),
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = Color(0xFFE65100), unfocusedBorderColor = Color(0xFFFFF3E0),
                            focusedContainerColor = Color(0xFFF5F5F5), unfocusedContainerColor = Color(0xFFF5F5F5),
                            cursorColor = Color(0xFFE65100), focusedTextColor = Color(0xFF1A0800),
                            unfocusedTextColor = Color(0xFF1A0800)
                        )
                    )

                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                        TextButton(onClick = onForgotClick, contentPadding = PaddingValues(0.dp)) {
                            Text(com.example.onboardingui.network.LocaleManager.t("forgot_password"), color = Color(0xFFE65100),
                                fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp,
                                fontWeight = FontWeight.SemiBold)
                        }
                    }

                    AnimatedVisibility(requires2FA) {
                        Column {
                            Spacer(Modifier.height(8.dp))
                            OutlinedTextField(
                                value = totpCode,
                                onValueChange = { if (it.length <= 6) { totpCode = it; errorMsg = null } },
                                modifier = Modifier.fillMaxWidth(), singleLine = true,
                                placeholder = { Text("6-digit 2FA code", color = Color(0xFFBBAA9F),
                                    fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp) },
                                leadingIcon = { Icon(Icons.Default.Security, null, tint = Color(0xFFC96A00),
                                    modifier = Modifier.size(18.dp)) },
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number,
                                    imeAction = ImeAction.Done),
                                keyboardActions = KeyboardActions(onDone = { focusManager.clearFocus(); doLogin() }),
                                shape = RoundedCornerShape(14.dp),
                                colors = OutlinedTextFieldDefaults.colors(
                                    focusedBorderColor = Color(0xFFE65100), unfocusedBorderColor = Color(0xFFFFF3E0),
                                    focusedContainerColor = Color(0xFFF5F5F5), unfocusedContainerColor = Color(0xFFF5F5F5),
                                    cursorColor = Color(0xFFE65100), focusedTextColor = Color(0xFF1A0800),
                                    unfocusedTextColor = Color(0xFF1A0800)
                                )
                            )
                        }
                    }
                }

                Column(
                    Modifier
                        .fillMaxWidth()
                        .background(Color.White)
                        .padding(horizontal = 24.dp, vertical = 16.dp)
                ) {
                    Button(
                        onClick = { focusManager.clearFocus(); doLogin() },
                        enabled = !isLoading,
                        modifier = Modifier.fillMaxWidth().height(54.dp),
                        shape = RoundedCornerShape(14.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Color(0xFFE65100),
                            disabledContainerColor = Color(0xFFE65100).copy(0.5f)
                        ),
                        elevation = ButtonDefaults.buttonElevation(4.dp)
                    ) {
                        if (isLoading) {
                            CircularProgressIndicator(color = Color.White,
                                modifier = Modifier.size(22.dp), strokeWidth = 2.5.dp)
                        } else {
                            Text(com.example.onboardingui.network.LocaleManager.t("sign_in"), color = Color.White,
                                fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp,
                                fontWeight = FontWeight.Bold, letterSpacing = 0.5.sp)
                        }
                    }

                    Spacer(Modifier.height(12.dp))

                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Divider(Modifier.weight(1f), color = Color(0xFFE0D5D0))
                        Text("  or  ", color = Color(0xFF8A7060),
                            fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp)
                        Divider(Modifier.weight(1f), color = Color(0xFFE0D5D0))
                    }

                    Spacer(Modifier.height(12.dp))

                    OutlinedButton(
                        onClick = { doGoogleLogin() },
                        enabled = !isGoogleLoading,
                        modifier = Modifier.fillMaxWidth().height(54.dp),
                        shape = RoundedCornerShape(14.dp),
                        border = androidx.compose.foundation.BorderStroke(1.5.dp, Color(0xFFE0D5D0)),
                        colors = ButtonDefaults.outlinedButtonColors(containerColor = Color.White)
                    ) {
                        if (isGoogleLoading) {
                            CircularProgressIndicator(color = Color(0xFFE65100),
                                modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                        } else {
                            Row(verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.Center
                            ) {
                                Text("G", color = Color(0xFF4285F4),
                                    fontSize = (20f * AccessibilityManager.fontSizeMultiplier).sp,
                                    fontWeight = FontWeight.ExtraBold)
                                Spacer(Modifier.width(10.dp))
                                Text(com.example.onboardingui.network.LocaleManager.t("continue_with_google"), color = Color(0xFF1A0800),
                                    fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp,
                                    fontWeight = FontWeight.SemiBold)
                            }
                        }
                    }

                    Spacer(Modifier.height(12.dp))
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center,
                        verticalAlignment = Alignment.CenterVertically) {
                        Text("Don't have an account? ", color = Color(0xFF8A7060),
                            fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp)
                        TextButton(onClick = onRegisterClick, contentPadding = PaddingValues(0.dp)) {
                            Text(com.example.onboardingui.network.LocaleManager.t("register"), color = Color(0xFFE65100),
                                fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp,
                                fontWeight = FontWeight.ExtraBold)
                        }
                    }
                }
            }
        }
    }
}
