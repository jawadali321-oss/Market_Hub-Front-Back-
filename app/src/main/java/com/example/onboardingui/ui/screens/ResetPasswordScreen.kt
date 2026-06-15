package com.example.onboardingui.ui.screens

import androidx.compose.animation.*
import androidx.compose.animation.core.*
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
import androidx.compose.ui.focus.FocusDirection
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.*
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.onboardingui.AppConfig
import com.example.onboardingui.network.AccessibilityManager
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.net.HttpURLConnection
import java.net.URL

@Composable
fun ResetPasswordScreen(email: String, otp: String, onBack: () -> Unit, onSuccess: () -> Unit) {
    val token = otp
    var newPassword by remember { mutableStateOf("") }
    var confirmPassword by remember { mutableStateOf("") }
    var passwordVisible by remember { mutableStateOf(false) }
    var confirmVisible by remember { mutableStateOf(false) }
    var isLoading by remember { mutableStateOf(false) }
    var errorMsg by remember { mutableStateOf<String?>(null) }
    var isDone by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val focusManager = androidx.compose.ui.platform.LocalFocusManager.current
    val scroll = rememberScrollState()

    val cardOffset = remember { Animatable(140f) }
    val topAlpha = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        topAlpha.animateTo(1f, tween(500, easing = FastOutSlowInEasing))
        cardOffset.animateTo(0f, tween(480, 80, FastOutSlowInEasing))
    }

    val hasMinLength = newPassword.length >= 8
    val hasUppercase = newPassword.any { it.isUpperCase() }
    val hasDigit = newPassword.any { it.isDigit() }
    val hasSpecial = newPassword.any { it in "!@#\$%^&*(),.?\":{}|<>" }
    val passwordStrong = hasMinLength && hasUppercase && hasDigit && hasSpecial

    fun doReset() {
        when {
            token.isBlank() -> { errorMsg = "Enter the reset token from your email."; return }
            newPassword.length > 128 -> { errorMsg = "Password must be under 128 characters."; return }
            !passwordStrong -> { errorMsg = "Password: 8+ chars, uppercase, digit & special char."; return }
            newPassword != confirmPassword -> { errorMsg = "Passwords don't match."; return }
        }
        scope.launch {
            isLoading = true; errorMsg = null
            try {
                val result = withContext(Dispatchers.IO) {
                    val url = URL("${AppConfig.BASE_URL}/api/v1/auth/password/reset/confirm/")
                    val conn = url.openConnection() as HttpURLConnection
                    conn.requestMethod = "POST"
                    conn.setRequestProperty("Content-Type", "application/json")
                    conn.doOutput = true
                    conn.connectTimeout = 10000; conn.readTimeout = 10000
                    val body = """{"otp":"${token.trim()}","new_password":"$newPassword","confirm_password":"$confirmPassword"}"""
                    conn.outputStream.write(body.toByteArray())
                    val code = conn.responseCode
                    if (code != 200 && code != 201) {
                        val err = conn.errorStream?.bufferedReader()?.readText() ?: ""
                        throw Exception(org.json.JSONObject(err).optString("error", com.example.onboardingui.network.LocaleManager.t("reset_failed")))
                    }
                    true
                }
                if (result) isDone = true
            } catch (e: Exception) {
                errorMsg = e.message ?: "Reset failed. Check your token."
            } finally {
                isLoading = false
            }
        }
    }

    // Success screen
    if (isDone) {
        Box(Modifier.fillMaxSize().background(Color(0xFFF5F5F5)), contentAlignment = Alignment.Center) {
            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.padding(32.dp)) {
                Box(Modifier.size(80.dp).clip(CircleShape).background(Color(0xFF2E7D32).copy(0.1f)), contentAlignment = Alignment.Center) {
                    Icon(Icons.Default.CheckCircle, null, tint = Color(0xFF2E7D32), modifier = Modifier.size(48.dp))
                }
                Spacer(Modifier.height(24.dp))
                Text(com.example.onboardingui.network.LocaleManager.t("password_reset_title"), color = Color(0xFF1A0800), fontSize = (24f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
                Spacer(Modifier.height(12.dp))
                Text("Your password has been reset successfully.", color = Color(0xFF8A7060), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, textAlign = TextAlign.Center)
                Spacer(Modifier.height(32.dp))
                Button(
                    onClick = onSuccess,
                    modifier = Modifier.fillMaxWidth().height(54.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100)),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Text(com.example.onboardingui.network.LocaleManager.t("go_to_login"), color = Color.White, fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold)
                }
            }
        }
        return
    }

    Box(Modifier.fillMaxSize()) {
        Box(Modifier.fillMaxSize().background(
            Brush.verticalGradient(listOf(Color(0xFFBF360C), Color(0xFFE65100), Color(0xFFE65100), Color(0xFFFF9800)))
        ))
        Box(Modifier.size(300.dp).offset((-80).dp, (-80).dp).clip(CircleShape).background(Color.White.copy(0.06f)))
        Box(Modifier.size(200.dp).align(Alignment.TopEnd).offset(60.dp, 40.dp).clip(CircleShape).background(Color.Black.copy(0.08f)))

        Column(Modifier.fillMaxSize().statusBarsPadding()) {
            Box(Modifier.fillMaxWidth().height(200.dp).graphicsLayer { alpha = topAlpha.value }, contentAlignment = Alignment.CenterStart) {
                Column(Modifier.padding(horizontal = 28.dp)) {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Default.ArrowBack, null, tint = Color.White, modifier = Modifier.size(24.dp))
                    }
                    Spacer(Modifier.height(4.dp))
                    Box(Modifier.size(60.dp).clip(RoundedCornerShape(16.dp)).background(Color.White.copy(0.2f)), contentAlignment = Alignment.Center) {
                        Icon(Icons.Default.Lock, null, tint = Color.White, modifier = Modifier.size(32.dp))
                    }
                    Spacer(Modifier.height(12.dp))
                    Text(com.example.onboardingui.network.LocaleManager.t("new_password"), color = Color.White, fontSize = (26f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Black, letterSpacing = (-1.0).sp)
                    Spacer(Modifier.height(4.dp))
                    Text("Set new password for $email", color = Color.White.copy(0.7f), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp)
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
                        .padding(horizontal = 24.dp).padding(top = 16.dp, bottom = 8.dp)
                ) {
                    Text(com.example.onboardingui.network.LocaleManager.t("set_new_password"), color = Color(0xFF1A0800), fontSize = (24f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Black, letterSpacing = (-0.8).sp)
                    Text(com.example.onboardingui.network.LocaleManager.t("set_strong_password"), color = Color(0xFF8A7060), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, modifier = Modifier.padding(top = 3.dp, bottom = 16.dp))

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

                    // New Password
                    OutlinedTextField(
                        value = newPassword, onValueChange = { newPassword = it; errorMsg = null },
                        modifier = Modifier.fillMaxWidth(), singleLine = true,
                        placeholder = { Text(com.example.onboardingui.network.LocaleManager.t("new_password"), color = Color(0xFFBBAA9F), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp) },
                        leadingIcon = { Icon(Icons.Default.Lock, null, tint = Color(0xFFC96A00), modifier = Modifier.size(18.dp)) },
                        trailingIcon = {
                            IconButton(onClick = { passwordVisible = !passwordVisible }) {
                                Icon(if (passwordVisible) Icons.Default.VisibilityOff else Icons.Default.Visibility, null, tint = Color(0xFF9E9E9E), modifier = Modifier.size(18.dp))
                            }
                        },
                        visualTransformation = if (passwordVisible) VisualTransformation.None else PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Next),
                        keyboardActions = KeyboardActions(onNext = { focusManager.moveFocus(FocusDirection.Down) }),
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = Color(0xFFE65100), unfocusedBorderColor = Color(0xFFFFF3E0),
                            focusedContainerColor = Color(0xFFF5F5F5), unfocusedContainerColor = Color(0xFFF5F5F5),
                            cursorColor = Color(0xFFE65100), focusedTextColor = Color(0xFF1A0800), unfocusedTextColor = Color(0xFF1A0800)
                        )
                    )
                    if (newPassword.isNotEmpty()) {
                        Spacer(Modifier.height(6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            listOf(hasMinLength to "8+", hasUppercase to "ABC", hasDigit to "123", hasSpecial to "#@!").forEach { (met, label) ->
                                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Box(Modifier.size(6.dp).clip(CircleShape).background(if (met) Color(0xFF2E7D32) else Color(0xFFE0E0E0)))
                                    Text(label, color = if (met) Color(0xFF2E7D32) else Color(0xFF9E9E9E), fontSize = (10f * AccessibilityManager.fontSizeMultiplier).sp)
                                }
                            }
                        }
                    }
                    Spacer(Modifier.height(12.dp))

                    // Confirm Password
                    OutlinedTextField(
                        value = confirmPassword, onValueChange = { confirmPassword = it; errorMsg = null },
                        modifier = Modifier.fillMaxWidth(), singleLine = true,
                        placeholder = { Text(com.example.onboardingui.network.LocaleManager.t("confirm_new_password"), color = Color(0xFFBBAA9F), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp) },
                        leadingIcon = { Icon(Icons.Default.Lock, null, tint = Color(0xFFC96A00), modifier = Modifier.size(18.dp)) },
                        trailingIcon = {
                            IconButton(onClick = { confirmVisible = !confirmVisible }) {
                                Icon(if (confirmVisible) Icons.Default.VisibilityOff else Icons.Default.Visibility, null, tint = Color(0xFF9E9E9E), modifier = Modifier.size(18.dp))
                            }
                        },
                        visualTransformation = if (confirmVisible) VisualTransformation.None else PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { focusManager.clearFocus(); doReset() }),
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = if (confirmPassword.isNotEmpty() && confirmPassword != newPassword) Color(0xFFB00020) else Color(0xFFE65100),
                            unfocusedBorderColor = if (confirmPassword.isNotEmpty() && confirmPassword != newPassword) Color(0xFFB00020) else Color(0xFFFFF3E0),
                            focusedContainerColor = Color(0xFFF5F5F5), unfocusedContainerColor = Color(0xFFF5F5F5),
                            cursorColor = Color(0xFFE65100), focusedTextColor = Color(0xFF1A0800), unfocusedTextColor = Color(0xFF1A0800)
                        )
                    )
                }

                Column(Modifier.fillMaxWidth().background(Color.White).padding(horizontal = 24.dp, vertical = 16.dp)) {
                    Button(
                        onClick = { focusManager.clearFocus(); doReset() },
                        enabled = !isLoading,
                        modifier = Modifier.fillMaxWidth().height(54.dp),
                        shape = RoundedCornerShape(14.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100), disabledContainerColor = Color(0xFFE65100).copy(0.5f)),
                        elevation = ButtonDefaults.buttonElevation(4.dp)
                    ) {
                        if (isLoading) CircularProgressIndicator(color = Color.White, modifier = Modifier.size(22.dp), strokeWidth = 2.5.dp)
                        else Text(com.example.onboardingui.network.LocaleManager.t("reset_password"), color = Color.White, fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
    }
}
