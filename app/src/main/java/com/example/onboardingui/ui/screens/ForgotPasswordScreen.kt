package com.example.onboardingui.ui.screens

import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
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
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.onboardingui.AppConfig
import com.example.onboardingui.R
import com.example.onboardingui.network.AccessibilityManager
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.net.HttpURLConnection
import java.net.URL

@Composable
fun ForgotPasswordScreen(onBack: () -> Unit, onSuccess: (String) -> Unit) {
    var email by remember { mutableStateOf("") }
    var isLoading by remember { mutableStateOf(false) }
    var errorMsg by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val focusManager = androidx.compose.ui.platform.LocalFocusManager.current
    val scroll = rememberScrollState()

    val cardOffset = remember { Animatable(140f) }
    val topAlpha = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        topAlpha.animateTo(1f, tween(500, easing = FastOutSlowInEasing))
        cardOffset.animateTo(0f, tween(480, 80, FastOutSlowInEasing))
    }

    fun doRequest() {
        if (email.isBlank() || !email.contains("@")) { errorMsg = com.example.onboardingui.network.LocaleManager.t("enter_valid_email"); return }
        scope.launch {
            isLoading = true; errorMsg = null
            try {
                val result = withContext(Dispatchers.IO) {
                    val url = URL("${AppConfig.BASE_URL}/api/v1/auth/password/reset/")
                    val conn = url.openConnection() as HttpURLConnection
                    conn.requestMethod = "POST"
                    conn.setRequestProperty("Content-Type", "application/json")
                    conn.doOutput = true
                    conn.connectTimeout = 10000; conn.readTimeout = 10000
                    conn.outputStream.write("""{"email":"${email.trim()}"}""".toByteArray())
                    val code = conn.responseCode
                    val body = try {
                        if (code == 200 || code == 201)
                            conn.inputStream.bufferedReader().readText()
                        else
                            conn.errorStream?.bufferedReader()?.readText() ?: ""
                    } catch(e: Exception) { "" }
                    Pair(code, body)
                }
                val (code, body) = result
                if (code == 200 || code == 201) {
                    onSuccess(email.trim())
                } else {
                    errorMsg = try {
                        val json = org.json.JSONObject(body)
                        json.optString("error", com.example.onboardingui.network.LocaleManager.t("something_went_wrong"))
                    } catch(e: Exception) { com.example.onboardingui.network.LocaleManager.t("something_went_wrong") }
                }
            } catch (e: Exception) {
                errorMsg = com.example.onboardingui.network.LocaleManager.t("connection_failed_internet")
            } finally {
                isLoading = false
            }
        }
    }

    Box(Modifier.fillMaxSize()) {
        Box(Modifier.fillMaxSize().background(
            Brush.verticalGradient(listOf(Color(0xFFBF360C), Color(0xFFE65100), Color(0xFFE65100), Color(0xFFFF9800)))
        ))
        Box(Modifier.size(300.dp).offset((-80).dp, (-80).dp).clip(CircleShape).background(Color.White.copy(0.06f)))
        Box(Modifier.size(200.dp).align(Alignment.TopEnd).offset(60.dp, 40.dp).clip(CircleShape).background(Color.Black.copy(0.08f)))

        Column(Modifier.fillMaxSize().statusBarsPadding()) {
            Box(
                Modifier.fillMaxWidth().height(200.dp).graphicsLayer { alpha = topAlpha.value },
                contentAlignment = Alignment.CenterStart
            ) {
                Column(Modifier.padding(horizontal = 28.dp)) {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Default.ArrowBack, null, tint = Color.White, modifier = Modifier.size(24.dp))
                    }
                    Spacer(Modifier.height(4.dp))
                    Box(
                        Modifier.size(60.dp).clip(RoundedCornerShape(16.dp)).background(Color.White.copy(0.2f)),
                        contentAlignment = Alignment.Center
                    ) {
                        Icon(Icons.Default.LockReset, null, tint = Color.White, modifier = Modifier.size(32.dp))
                    }
                    Spacer(Modifier.height(12.dp))
                    Text(com.example.onboardingui.network.LocaleManager.t("forgot_password"), color = Color.White, fontSize = (26f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Black, letterSpacing = (-1.0).sp)
                    Spacer(Modifier.height(4.dp))
                    Text("We'll send a reset link to your email", color = Color.White.copy(0.7f), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp)
                }
            }

            Column(
                Modifier.fillMaxWidth().weight(1f).imePadding()
                    .clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp))
                    .background(Color.White)
                    .graphicsLayer { translationY = cardOffset.value }
            ) {
                Box(Modifier.fillMaxWidth().padding(top = 10.dp), contentAlignment = Alignment.Center) {
                    Box(Modifier.width(36.dp).height(4.dp).clip(CircleShape).background(Color(0xFFE0D5D0)))
                }

                Column(
                    Modifier.fillMaxWidth().weight(1f).verticalScroll(scroll)
                        .padding(horizontal = 24.dp).padding(top = 24.dp, bottom = 8.dp)
                ) {
                    Text(com.example.onboardingui.network.LocaleManager.t("reset_password"), color = Color(0xFF1A0800), fontSize = (24f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Black, letterSpacing = (-0.8).sp)
                    Text("Enter your email and we'll send you a reset link.", color = Color(0xFF8A7060), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, modifier = Modifier.padding(top = 3.dp, bottom = 20.dp))

                    AnimatedVisibility(errorMsg != null) {
                        Column {
                            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(Color(0xFFFFDAD6)).padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Icon(Icons.Default.Warning, null, tint = Color(0xFF93000A), modifier = Modifier.size(16.dp))
                                Text(errorMsg ?: "", color = Color(0xFF93000A), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, modifier = Modifier.weight(1f))
                            }
                            Spacer(Modifier.height(14.dp))
                        }
                    }

                    OutlinedTextField(
                        value = email, onValueChange = { email = it; errorMsg = null },
                        modifier = Modifier.fillMaxWidth(), singleLine = true,
                        placeholder = { Text("your@email.com", color = Color(0xFFBBAA9F), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp) },
                        leadingIcon = { Icon(Icons.Default.Email, null, tint = Color(0xFFC96A00), modifier = Modifier.size(18.dp)) },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email, imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { focusManager.clearFocus(); doRequest() }),
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = Color(0xFFE65100), unfocusedBorderColor = Color(0xFFFFF3E0),
                            focusedContainerColor = Color(0xFFF5F5F5), unfocusedContainerColor = Color(0xFFF5F5F5),
                            cursorColor = Color(0xFFE65100), focusedTextColor = Color(0xFF1A0800), unfocusedTextColor = Color(0xFF1A0800)
                        )
                    )
                }

                Column(Modifier.fillMaxWidth().background(Color.White).padding(horizontal = 24.dp, vertical = 16.dp)) {
                    Button(
                        onClick = { focusManager.clearFocus(); doRequest() },
                        enabled = !isLoading,
                        modifier = Modifier.fillMaxWidth().height(54.dp),
                        shape = RoundedCornerShape(14.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100), disabledContainerColor = Color(0xFFE65100).copy(0.5f)),
                        elevation = ButtonDefaults.buttonElevation(4.dp)
                    ) {
                        if (isLoading) CircularProgressIndicator(color = Color.White, modifier = Modifier.size(22.dp), strokeWidth = 2.5.dp)
                        else Text(com.example.onboardingui.network.LocaleManager.t("send_reset_link"), color = Color.White, fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold)
                    }
                    Spacer(Modifier.height(12.dp))
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
                        Text(com.example.onboardingui.network.LocaleManager.t("remember_password"), color = Color(0xFF8A7060), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp)
                        TextButton(onClick = onBack, contentPadding = PaddingValues(0.dp)) {
                            Text(com.example.onboardingui.network.LocaleManager.t("login"), color = Color(0xFFE65100), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.ExtraBold)
                        }
                    }
                }
            }
        }
    }
}
