package com.example.onboardingui.ui.screens
import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.ui.theme.AppTheme
import com.example.onboardingui.network.AppColors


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
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.*
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.onboardingui.R
import com.example.onboardingui.model.RegisterRequest
import com.example.onboardingui.network.RetrofitClient
import kotlinx.coroutines.launch
private val C_BG      @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundPrimary
private val C_SURFACE @androidx.compose.runtime.Composable get() = AppTheme.colors.backgroundCard
private val C_ON_BG   @androidx.compose.runtime.Composable get() = AppTheme.colors.textPrimary
private val C_GRAY    @androidx.compose.runtime.Composable get() = AppTheme.colors.textHint
private val C_DIVIDER @androidx.compose.runtime.Composable get() = AppTheme.colors.divider
private val C_ERROR   @androidx.compose.runtime.Composable get() = AppTheme.colors.errorColor


@Composable
fun RegisterScreen(onBack: () -> Unit) {
    var selectedRole           by remember { mutableStateOf("buyer") }
    var displayName            by remember { mutableStateOf("") }
    var email                  by remember { mutableStateOf("") }
    var password               by remember { mutableStateOf("") }
    var confirmPassword        by remember { mutableStateOf("") }
    var passwordVisible        by remember { mutableStateOf(false) }
    var confirmVisible         by remember { mutableStateOf(false) }
    var termsAccepted          by remember { mutableStateOf(false) }
    var isLoading              by remember { mutableStateOf(false) }
    var errorMsg               by remember { mutableStateOf<String?>(null) }
    var successMsg             by remember { mutableStateOf<String?>(null) }

    val scope        = rememberCoroutineScope()
    val focusManager = LocalFocusManager.current
    val scroll       = rememberScrollState()

    val cardOffset = remember { Animatable(140f) }
    val topAlpha   = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        topAlpha.animateTo(1f, tween(500, easing = FastOutSlowInEasing))
        cardOffset.animateTo(0f, tween(480, 80, FastOutSlowInEasing))
    }

    val hasMinLength   = password.length >= 8
    val hasUppercase   = password.any { it.isUpperCase() }
    val hasDigit       = password.any { it.isDigit() }
    val hasSpecial     = password.any { it in "!@#\$%^&*(),.?\":{}|<>" }
    val passwordStrong = hasMinLength && hasUppercase && hasDigit && hasSpecial

    fun doRegister() {
        errorMsg = null
        when {
            displayName.isBlank()                    -> { errorMsg = com.example.onboardingui.network.LocaleManager.t("please_enter_name"); return }
            email.isBlank() || !email.contains("@") -> { errorMsg = com.example.onboardingui.network.LocaleManager.t("enter_valid_email"); return }
            !passwordStrong                          -> { errorMsg = "Password: 8+ chars, uppercase, digit & special char."; return }
            password != confirmPassword              -> { errorMsg = "Passwords don't match."; return }
            !termsAccepted                           -> { errorMsg = com.example.onboardingui.network.LocaleManager.t("please_accept_terms"); return }
        }
        scope.launch {
            isLoading = true
            try {
                val resp = RetrofitClient.api.register(
                    RegisterRequest(
                        email = email.trim(), password = password,
                        passwordConfirm = confirmPassword,
                        displayName = displayName.trim(), role = selectedRole
                    )
                )
                val body = resp.body()
                if (resp.isSuccessful && body?.success == true) {
                    successMsg = "done"
                } else {
                    val errStr = try {
                        org.json.JSONObject(resp.errorBody()?.string() ?: "").optString("error", com.example.onboardingui.network.LocaleManager.t("registration_failed"))
                    } catch (e: Exception) { body?.error ?: com.example.onboardingui.network.LocaleManager.t("registration_failed") }
                    errorMsg = errStr
                }
            } catch (e: Exception) { errorMsg = com.example.onboardingui.network.LocaleManager.t("connection_failed_internet") }
            finally { isLoading = false }
        }
    }

    // ── Success screen ──────────────────────────────────────────────────
    if (successMsg != null) {
        Box(Modifier.fillMaxSize().background(Color(0xFFF5F5F5)), contentAlignment = Alignment.Center) {
            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.padding(32.dp)) {
                Box(Modifier.size(80.dp).clip(CircleShape).background(Color(0xFF2E7D32).copy(0.1f)),
                    contentAlignment = Alignment.Center) {
                    Text("✓", color = Color(0xFF2E7D32), fontSize = (40f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold)
                }
                Spacer(Modifier.height(24.dp))
                Text(com.example.onboardingui.network.LocaleManager.t("account_created"), color = Color(0xFF1A0800), fontSize = (24f * AccessibilityManager.fontSizeMultiplier).sp,
                    fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
                Spacer(Modifier.height(12.dp))
                Text(com.example.onboardingui.network.LocaleManager.t("verify_email_at"), color = Color(0xFF8A7060), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, textAlign = TextAlign.Center)
                Spacer(Modifier.height(4.dp))
                Text(email, color = Color(0xFFE65100), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp,
                    fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center)
                Spacer(Modifier.height(32.dp))
                Button(onClick = onBack, modifier = Modifier.fillMaxWidth().height(54.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE65100)),
                    shape = RoundedCornerShape(14.dp)) {
                    Text(com.example.onboardingui.network.LocaleManager.t("go_to_login"), color = Color.White, fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold)
                }
            }
        }
        return
    }

    // ── Main screen ─────────────────────────────────────────────────────
    Box(Modifier.fillMaxSize()) {
        Box(Modifier.fillMaxSize().background(
            Brush.verticalGradient(listOf(Color(0xFFBF360C), Color(0xFFE65100), Color(0xFFE65100), Color(0xFFFF9800)))
        ))
        Box(Modifier.size(300.dp).offset((-80).dp, (-80).dp).clip(CircleShape).background(Color.White.copy(0.06f)))
        Box(Modifier.size(200.dp).align(Alignment.TopEnd).offset(60.dp, 40.dp).clip(CircleShape).background(Color.Black.copy(0.08f)))

        Column(Modifier.fillMaxSize().statusBarsPadding()) {

            // ── TOP — fixed, never moves ────────────────────────────
            Box(
                Modifier.fillMaxWidth().height(200.dp)
                    .graphicsLayer { alpha = topAlpha.value },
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
                    Text("MarketHub", color = Color.White, fontSize = (32f * AccessibilityManager.fontSizeMultiplier).sp,
                        fontWeight = FontWeight.Black, letterSpacing = (-1.2).sp)
                    Spacer(Modifier.height(4.dp))
                    Text(com.example.onboardingui.network.LocaleManager.t("create_your_account"),
                        color = Color.White.copy(0.7f), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp)
                }
            }

            // ── CARD — shrinks with keyboard ────────────────────────
            Column(
                Modifier
                    .fillMaxWidth()
                    .weight(1f)
                    .imePadding()
                    .clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp))
                    .background(Color.White)
                    .graphicsLayer { translationY = cardOffset.value }
            ) {
                // Drag handle
                Box(Modifier.fillMaxWidth().padding(top = 10.dp), contentAlignment = Alignment.Center) {
                    Box(Modifier.width(36.dp).height(4.dp).clip(CircleShape).background(Color(0xFFE0D5D0)))
                }

                // ── Scrollable fields ───────────────────────────────
                Column(
                    Modifier
                        .fillMaxWidth()
                        .weight(1f)
                        .verticalScroll(scroll)
                        .padding(horizontal = 24.dp)
                        .padding(top = 14.dp, bottom = 8.dp)
                ) {
                    Text(com.example.onboardingui.network.LocaleManager.t("welcome"), color = Color(0xFF1A0800), fontSize = (24f * AccessibilityManager.fontSizeMultiplier).sp,
                        fontWeight = FontWeight.Black, letterSpacing = (-0.8).sp)
                    Text(com.example.onboardingui.network.LocaleManager.t("fill_details"),
                        color = Color(0xFF8A7060), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp,
                        modifier = Modifier.padding(top = 3.dp, bottom = 14.dp))

                    // Role toggle
                    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
                        .background(Color(0xFFFFF3E0)).padding(4.dp)) {
                        listOf("buyer" to com.example.onboardingui.network.LocaleManager.t("buyer"), "seller" to com.example.onboardingui.network.LocaleManager.t("seller")).forEach { (value, label) ->
                            val isSelected = selectedRole == value
                            val bg by animateColorAsState(
                                if (isSelected) Color(0xFFE65100) else Color.Transparent, tween(200), label = value)
                            Box(Modifier.weight(1f).clip(RoundedCornerShape(9.dp)).background(bg)
                                .clickable { selectedRole = value }.padding(vertical = 11.dp),
                                contentAlignment = Alignment.Center) {
                                Text(label,
                                    color = if (isSelected) Color.White else Color(0xFF8A7060),
                                    fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp,
                                    fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium)
                            }
                        }
                    }
                    Spacer(Modifier.height(14.dp))

                    // Error
                    AnimatedVisibility(errorMsg != null) {
                        Column {
                            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
                                .background(Color(0xFFFFDAD6)).padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                Icon(Icons.Default.Warning, null, tint = Color(0xFF93000A), modifier = Modifier.size(16.dp))
                                Text(errorMsg ?: "", color = Color(0xFF93000A), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, modifier = Modifier.weight(1f))
                            }
                            Spacer(Modifier.height(12.dp))
                        }
                    }

                    // Full Name
                    OutlinedTextField(
                        value = displayName,
                        onValueChange = { displayName = it; errorMsg = null },
                        modifier = Modifier.fillMaxWidth(), singleLine = true,
                        placeholder = { Text(com.example.onboardingui.network.LocaleManager.t("full_name"), color = Color(0xFFBBAA9F), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp) },
                        leadingIcon = { Icon(Icons.Default.Person, null, tint = Color(0xFFC96A00), modifier = Modifier.size(18.dp)) },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Text, imeAction = ImeAction.Next),
                        keyboardActions = KeyboardActions(onNext = { focusManager.moveFocus(FocusDirection.Down) }),
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = Color(0xFFE65100), unfocusedBorderColor = Color(0xFFFFF3E0),
                            focusedContainerColor = Color(0xFFF5F5F5), unfocusedContainerColor = Color(0xFFF5F5F5),
                            cursorColor = Color(0xFFE65100), focusedTextColor = Color(0xFF1A0800), unfocusedTextColor = Color(0xFF1A0800)
                        )
                    )
                    Spacer(Modifier.height(10.dp))

                    // Email
                    OutlinedTextField(
                        value = email,
                        onValueChange = { email = it; errorMsg = null },
                        modifier = Modifier.fillMaxWidth(), singleLine = true,
                        placeholder = { Text(com.example.onboardingui.network.LocaleManager.t("email_address"), color = Color(0xFFBBAA9F), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp) },
                        leadingIcon = { Icon(Icons.Default.Email, null, tint = Color(0xFFC96A00), modifier = Modifier.size(18.dp)) },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email, imeAction = ImeAction.Next),
                        keyboardActions = KeyboardActions(onNext = { focusManager.moveFocus(FocusDirection.Down) }),
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = Color(0xFFE65100), unfocusedBorderColor = Color(0xFFFFF3E0),
                            focusedContainerColor = Color(0xFFF5F5F5), unfocusedContainerColor = Color(0xFFF5F5F5),
                            cursorColor = Color(0xFFE65100), focusedTextColor = Color(0xFF1A0800), unfocusedTextColor = Color(0xFF1A0800)
                        )
                    )
                    Spacer(Modifier.height(10.dp))

                    // Password
                    OutlinedTextField(
                        value = password,
                        onValueChange = { password = it; errorMsg = null },
                        modifier = Modifier.fillMaxWidth(), singleLine = true,
                        placeholder = { Text("Password", color = Color(0xFFBBAA9F), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp) },
                        leadingIcon = { Icon(Icons.Default.Lock, null, tint = Color(0xFFC96A00), modifier = Modifier.size(18.dp)) },
                        trailingIcon = {
                            IconButton(onClick = { passwordVisible = !passwordVisible }) {
                                Icon(if (passwordVisible) Icons.Default.VisibilityOff else Icons.Default.Visibility,
                                    null, tint = Color(0xFF9E9E9E), modifier = Modifier.size(18.dp))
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

                    // Password strength dots
                    if (password.isNotEmpty()) {
                        Spacer(Modifier.height(6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            listOf(hasMinLength to "8+", hasUppercase to "ABC", hasDigit to "123", hasSpecial to "#@!").forEach { (met, label) ->
                                Row(verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Box(Modifier.size(6.dp).clip(CircleShape)
                                        .background(if (met) Color(0xFF2E7D32) else Color(0xFFE0E0E0)))
                                    Text(label, color = if (met) Color(0xFF2E7D32) else Color(0xFF9E9E9E), fontSize = (10f * AccessibilityManager.fontSizeMultiplier).sp)
                                }
                            }
                        }
                    }
                    Spacer(Modifier.height(10.dp))

                    // Confirm Password
                    OutlinedTextField(
                        value = confirmPassword,
                        onValueChange = { confirmPassword = it; errorMsg = null },
                        modifier = Modifier.fillMaxWidth(), singleLine = true,
                        placeholder = { Text(com.example.onboardingui.network.LocaleManager.t("confirm_password"), color = Color(0xFFBBAA9F), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp) },
                        leadingIcon = { Icon(Icons.Default.Lock, null, tint = Color(0xFFC96A00), modifier = Modifier.size(18.dp)) },
                        trailingIcon = {
                            IconButton(onClick = { confirmVisible = !confirmVisible }) {
                                Icon(if (confirmVisible) Icons.Default.VisibilityOff else Icons.Default.Visibility,
                                    null, tint = Color(0xFF9E9E9E), modifier = Modifier.size(18.dp))
                            }
                        },
                        visualTransformation = if (confirmVisible) VisualTransformation.None else PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { focusManager.clearFocus() }),
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = if (confirmPassword.isNotEmpty() && confirmPassword != password) Color(0xFFB00020) else Color(0xFFE65100),
                            unfocusedBorderColor = if (confirmPassword.isNotEmpty() && confirmPassword != password) Color(0xFFB00020) else Color(0xFFFFF3E0),
                            focusedContainerColor = Color(0xFFF5F5F5), unfocusedContainerColor = Color(0xFFF5F5F5),
                            cursorColor = Color(0xFFE65100), focusedTextColor = Color(0xFF1A0800), unfocusedTextColor = Color(0xFF1A0800)
                        )
                    )
                    Spacer(Modifier.height(12.dp))

                    // Terms
                    Row(verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        Checkbox(
                            checked = termsAccepted,
                            onCheckedChange = { termsAccepted = it; errorMsg = null },
                            colors = CheckboxDefaults.colors(
                                checkedColor = Color(0xFFE65100), uncheckedColor = Color(0xFF9E9E9E))
                        )
                        Text(com.example.onboardingui.network.LocaleManager.t("i_agree_terms"),
                            color = Color(0xFF8A7060), fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, lineHeight = 17.sp)
                    }
                }

                // ── Create Account — pinned, always visible ─────────
                Column(
                    Modifier.fillMaxWidth().background(Color.White)
                        .padding(horizontal = 24.dp, vertical = 16.dp)
                ) {
                    Button(
                        onClick = { focusManager.clearFocus(); doRegister() },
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
                            CircularProgressIndicator(color = Color.White, modifier = Modifier.size(22.dp), strokeWidth = 2.5.dp)
                        } else {
                            Text(com.example.onboardingui.network.LocaleManager.t("create_account"), color = Color.White, fontSize = (16f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold)
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center,
                        verticalAlignment = Alignment.CenterVertically) {
                        Text(com.example.onboardingui.network.LocaleManager.t("already_have_account"), color = Color(0xFF8A7060), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp)
                        TextButton(onClick = onBack, contentPadding = PaddingValues(0.dp)) {
                            Text(com.example.onboardingui.network.LocaleManager.t("login"), color = Color(0xFFE65100), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.ExtraBold)
                        }
                    }
                }
            }
        }
    }
}
