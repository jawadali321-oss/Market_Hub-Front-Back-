package com.example.onboardingui.ui.screens

import androidx.compose.animation.core.*
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.onboardingui.network.AccessibilityManager
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@Composable
fun OtpScreen(email: String, onBack: () -> Unit, onVerified: (String) -> Unit) {
    val otpDigits = remember { mutableStateListOf("", "", "", "", "", "") }
    var isLoading by remember { mutableStateOf(false) }
    var errorMsg by remember { mutableStateOf<String?>(null) }
    var timer by remember { mutableStateOf(60) }
    val scope = rememberCoroutineScope()
    val focusRequesters = remember { List(6) { FocusRequester() } }

    val cardOffset = remember { Animatable(140f) }
    val topAlpha = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        topAlpha.animateTo(1f, tween(500))
        cardOffset.animateTo(0f, tween(480, 80))
        focusRequesters[0].requestFocus()
    }

    LaunchedEffect(timer) {
        if (timer > 0) { delay(1000); timer-- }
    }

    val otp = otpDigits.joinToString("")

    fun doVerify() {
        if (otp.length < 6) { errorMsg = "Enter all 6 digits."; return }
        scope.launch {
            isLoading = true
            errorMsg = null
            try {
                val result = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                    val url = java.net.URL("${com.example.onboardingui.AppConfig.BASE_URL}/api/v1/auth/password/reset/verify-otp/")
                    val conn = url.openConnection() as java.net.HttpURLConnection
                    conn.requestMethod = "POST"
                    conn.setRequestProperty("Content-Type", "application/json")
                    conn.doOutput = true
                    conn.connectTimeout = 10000; conn.readTimeout = 10000
                    conn.outputStream.write("""{"otp":"$otp"}""".toByteArray())
                    val code = conn.responseCode
                    if (code == 200 || code == 201) "ok"
                    else {
                        val err = conn.errorStream?.bufferedReader()?.readText() ?: ""
                        try { org.json.JSONObject(err).optString("error", com.example.onboardingui.network.LocaleManager.t("invalid_otp")) } catch(e: Exception) { com.example.onboardingui.network.LocaleManager.t("invalid_otp") }
                    }
                }
                if (result == "ok") {
                    onVerified(otp)
                } else {
                    errorMsg = result
                    otpDigits.indices.forEach { otpDigits[it] = "" }
                    scope.launch { focusRequesters[0].requestFocus() }
                }
            } catch (e: Exception) {
                errorMsg = com.example.onboardingui.network.LocaleManager.t("connection_failed")
            } finally {
                isLoading = false
            }
        }
    }

    Box(Modifier.fillMaxSize()) {
        Box(Modifier.fillMaxSize().background(
            Brush.verticalGradient(listOf(Color(0xFFBF360C), Color(0xFFE65100), Color(0xFFFF9800)))
        ))
        Box(Modifier.size(280.dp).offset((-70).dp, (-70).dp).clip(CircleShape).background(Color.White.copy(0.06f)))

        Column(Modifier.fillMaxSize().statusBarsPadding()) {
            Box(Modifier.fillMaxWidth().height(210.dp).graphicsLayer { alpha = topAlpha.value },
                contentAlignment = Alignment.CenterStart) {
                Column(Modifier.padding(horizontal = 28.dp)) {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Default.ArrowBack, null, tint = Color.White, modifier = Modifier.size(24.dp))
                    }
                    Spacer(Modifier.height(4.dp))
                    Box(Modifier.size(60.dp).clip(RoundedCornerShape(16.dp)).background(Color.White.copy(0.2f)),
                        contentAlignment = Alignment.Center) {
                        Icon(Icons.Default.MarkEmailRead, null, tint = Color.White, modifier = Modifier.size(32.dp))
                    }
                    Spacer(Modifier.height(12.dp))
                    Text(com.example.onboardingui.network.LocaleManager.t("check_your_email"), color = Color.White, fontSize = (26f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Black, letterSpacing = (-1.0).sp)
                    Spacer(Modifier.height(4.dp))
                    Text("OTP sent to $email", color = Color.White.copy(0.7f), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp)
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
                    Modifier.fillMaxWidth().weight(1f).padding(horizontal = 24.dp).padding(top = 24.dp),
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Text(com.example.onboardingui.network.LocaleManager.t("enter_otp"), color = Color(0xFF1A0800), fontSize = (24f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Black, modifier = Modifier.fillMaxWidth())
                    Text("Enter the 6-digit code sent to your email.", color = Color(0xFF8A7060), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, modifier = Modifier.fillMaxWidth().padding(top = 4.dp, bottom = 28.dp))

                    if (errorMsg != null) {
                        Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(Color(0xFFFFDAD6)).padding(12.dp),
                            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Icon(Icons.Default.Warning, null, tint = Color(0xFF93000A), modifier = Modifier.size(16.dp))
                            Text(errorMsg ?: "", color = Color(0xFF93000A), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp)
                        }
                        Spacer(Modifier.height(16.dp))
                    }

                    // 6 OTP boxes
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        otpDigits.forEachIndexed { index, digit ->
                            OutlinedTextField(
                                value = digit,
                                onValueChange = { v ->
                                    val ch = v.filter { it.isDigit() }.takeLast(1)
                                    otpDigits[index] = ch
                                    errorMsg = null
                                    if (ch.isNotEmpty() && index < 5) {
                                        scope.launch { focusRequesters[index + 1].requestFocus() }
                                    }
                                    if (ch.isEmpty() && index > 0) {
                                        scope.launch { focusRequesters[index - 1].requestFocus() }
                                    }
                                },
                                modifier = Modifier.weight(1f).aspectRatio(1f).focusRequester(focusRequesters[index]),
                                singleLine = true,
                                textStyle = androidx.compose.ui.text.TextStyle(
                                    fontSize = (22f * AccessibilityManager.fontSizeMultiplier).sp,
                                    fontWeight = FontWeight.Bold,
                                    textAlign = TextAlign.Center,
                                    color = Color(0xFF1A0800)
                                ),
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                                shape = RoundedCornerShape(12.dp),
                                colors = OutlinedTextFieldDefaults.colors(
                                    focusedBorderColor = Color(0xFFE65100),
                                    unfocusedBorderColor = if (digit.isNotEmpty()) Color(0xFFE65100).copy(0.5f) else Color(0xFFE0D5D0),
                                    focusedContainerColor = Color(0xFFFFF8F5),
                                    unfocusedContainerColor = if (digit.isNotEmpty()) Color(0xFFFFF3E0) else Color(0xFFF5F5F5),
                                    cursorColor = Color(0xFFE65100)
                                )
                            )
                        }
                    }

                    Spacer(Modifier.height(20.dp))
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
                        Text("Didn't receive it? ", color = Color(0xFF8A7060), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp)
                        if (timer > 0) {
                            Text("Resend in ${timer}s", color = Color(0xFFB0A090), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold)
                        } else {
                            TextButton(onClick = { timer = 60; onBack() }, contentPadding = PaddingValues(0.dp)) {
                                Text(com.example.onboardingui.network.LocaleManager.t("resend_otp"), color = Color(0xFFE65100), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.ExtraBold)
                            }
                        }
                    }
                }

                Column(Modifier.fillMaxWidth().background(Color.White).padding(horizontal = 24.dp, vertical = 16.dp)) {
                    Button(
                        onClick = { doVerify() },
                        enabled = !isLoading && otp.length == 6,
                        modifier = Modifier.fillMaxWidth().height(54.dp),
                        shape = RoundedCornerShape(14.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100), disabledContainerColor = Color(0xFFE65100).copy(0.4f)),
                        elevation = ButtonDefaults.buttonElevation(4.dp)
                    ) {
                        if (isLoading) CircularProgressIndicator(color = Color.White, modifier = Modifier.size(22.dp), strokeWidth = 2.5.dp)
                        else Text(com.example.onboardingui.network.LocaleManager.t("verify_otp"), color = Color.White, fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
    }
}
