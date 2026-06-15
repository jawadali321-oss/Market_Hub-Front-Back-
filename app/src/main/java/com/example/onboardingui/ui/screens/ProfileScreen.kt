package com.example.onboardingui.ui.screens
import com.example.onboardingui.network.LocaleManager

import android.view.HapticFeedbackConstants
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.network.TokenManager
import com.example.onboardingui.ui.theme.AppTheme
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.net.HttpURLConnection
import java.net.URL

private val LANGUAGES = listOf(
    "en" to "English", "ur" to "اردو"
)

private suspend fun patchMe(token: String, body: String): Boolean = withContext(Dispatchers.IO) {
    try {
        val c = URL("https://rinsing-corsage-astonish.ngrok-free.dev/api/v1/auth/me/").openConnection() as HttpURLConnection
        c.requestMethod = "PATCH"
        c.setRequestProperty("Authorization", "Bearer $token")
        c.setRequestProperty("Content-Type", "application/json")
        c.doOutput = true
        c.outputStream.write(body.toByteArray())
        c.responseCode == 200
    } catch (e: Exception) { false }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ProfileScreen(
    onBack: () -> Unit = {},
    onLogout: () -> Unit = {},
    onSuccess: () -> Unit = {},
    onSaved: () -> Unit = {},
    onProductClick: (String) -> Unit = {},
    onOrderClick: (String) -> Unit = {},
    onAddProduct: () -> Unit = {},
    onKycClick: () -> Unit = {},
    onTrackOrder: (String) -> Unit = {},
    onContinueShopping: () -> Unit = {},
    onCheckout: (String) -> Unit = {},
    onAddToCart: () -> Unit = {},
    onBuyNow: () -> Unit = {},
    onOrderPlaced: (String) -> Unit = {},
    productId: String = "",
    orderId: String = "",
    cartTotal: String = ""
) {
    val scope = rememberCoroutineScope()
    val token by remember { derivedStateOf { TokenManager.getToken() ?: "" } }
    val snackbarHostState = remember { SnackbarHostState() }
    val colors = AppTheme.colors

    var selectedLang by remember { mutableStateOf(TokenManager.getLanguage()) }
    var langExpanded by remember { mutableStateOf(false) }
    var highContrast by remember { mutableStateOf(AccessibilityManager.highContrast) }
    var reduceMotion by remember { mutableStateOf(AccessibilityManager.reduceMotion) }
    var fontSlider  by remember { mutableFloatStateOf(AccessibilityManager.fontSizeMultiplier) }

    val fontLabel by remember { derivedStateOf { when {
        fontSlider <= 0.9f  -> com.example.onboardingui.network.LocaleManager.t("small")
        fontSlider <= 1.05f -> com.example.onboardingui.network.LocaleManager.t("normal")
        fontSlider <= 1.25f -> com.example.onboardingui.network.LocaleManager.t("large")
        else                -> com.example.onboardingui.network.LocaleManager.t("extra_large")
    }}}

    Scaffold(
        containerColor = colors.backgroundPrimary,
        snackbarHost = { SnackbarHost(snackbarHostState) },
        topBar = {
            Box(
                Modifier.fillMaxWidth()
                    .background(colors.surfaceHeaderBrush)
                    .statusBarsPadding()
                    .padding(horizontal = 4.dp, vertical = 8.dp)
            ) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Filled.ArrowBack, null, tint = Color.White)
                    }
                    Text(com.example.onboardingui.network.LocaleManager.t("settings"), color = Color.White, fontSize = 20.sp, fontWeight = FontWeight.Black)
                }
            }
        }
    ) { pad ->
        Column(
            Modifier.fillMaxSize().padding(pad).verticalScroll(rememberScrollState())
        ) {
            Spacer(Modifier.height(24.dp))

            // ── Avatar ────────────────────────────────────────
            Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                Box(
                    Modifier.size(80.dp).clip(CircleShape).background(colors.avatarBackgroundBrush),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(Icons.Filled.Person, null, tint = Color.White, modifier = Modifier.size(44.dp))
                }
                Spacer(Modifier.height(8.dp))
                Text(com.example.onboardingui.network.LocaleManager.t("my_account"), fontSize = 16.sp, fontWeight = FontWeight.Bold, color = colors.textPrimary)
            }

            Spacer(Modifier.height(24.dp))

            // ── Font Size Card ────────────────────────────────
            Card(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 4.dp)
                    .border(colors.borderThickness, colors.borderStroke, RoundedCornerShape(16.dp)),
                shape = RoundedCornerShape(16.dp),
                colors = CardDefaults.cardColors(containerColor = colors.backgroundCard),
                elevation = CardDefaults.cardElevation(defaultElevation = 2.dp)
            ) {
                Column(Modifier.padding(16.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Icon(Icons.Filled.FormatSize, null, tint = colors.accentColor, modifier = Modifier.size(20.dp))
                        Text(com.example.onboardingui.network.LocaleManager.t("font_size"), fontWeight = FontWeight.Bold, fontSize = 15.sp, color = colors.textPrimary)
                        Spacer(Modifier.weight(1f))
                        Surface(shape = RoundedCornerShape(8.dp), color = colors.accentColor.copy(0.15f)) {
                            Text(fontLabel, fontSize = 12.sp, color = colors.accentColor,
                                fontWeight = FontWeight.Bold,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp))
                        }
                    }
                    Spacer(Modifier.height(12.dp))
                    val view = androidx.compose.ui.platform.LocalView.current
                    Slider(
                        value = fontSlider,
                        onValueChange = { newVal ->
                            val prev = when {
                                fontSlider <= 0.9f  -> 0
                                fontSlider <= 1.05f -> 1
                                fontSlider <= 1.25f -> 2
                                else -> 3
                            }
                            val next = when {
                                newVal <= 0.9f  -> 0
                                newVal <= 1.05f -> 1
                                newVal <= 1.25f -> 2
                                else -> 3
                            }
                            if (prev != next) view.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK)
                            fontSlider = newVal
                        },
                        onValueChangeFinished = {
                            AccessibilityManager.fontSizeMultiplier = fontSlider
                            val code = when {
                                fontSlider <= 0.9f  -> "small"
                                fontSlider <= 1.05f -> "normal"
                                fontSlider <= 1.25f -> "large"
                                else -> "xlarge"
                            }
                            TokenManager.saveFontSize(code)
                            view.performHapticFeedback(HapticFeedbackConstants.CONFIRM)
                            scope.launch { patchMe(token, """{"font_size":"$code"}""") }
                        },
                        valueRange = 0.85f..1.5f,
                        steps = 0,
                        thumb = {
                            Box(
                                Modifier.size(28.dp).clip(CircleShape).background(colors.accentColor),
                                contentAlignment = Alignment.Center
                            ) {
                                Box(Modifier.size(10.dp).clip(CircleShape).background(colors.backgroundCard))
                            }
                        },
                        track = { sliderState ->
                            SliderDefaults.Track(
                                sliderState = sliderState,
                                modifier = Modifier.height(6.dp),
                                colors = SliderDefaults.colors(
                                    activeTrackColor   = colors.accentColor,
                                    inactiveTrackColor = colors.controlTrackInactive,
                                    thumbColor         = colors.accentColor
                                )
                            )
                        },
                        modifier = Modifier.fillMaxWidth()
                    )
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        listOf(com.example.onboardingui.network.LocaleManager.t("small"),com.example.onboardingui.network.LocaleManager.t("normal"),com.example.onboardingui.network.LocaleManager.t("large"),"X-Large").forEach {
                            Text(it, fontSize = 11.sp, color = colors.textHint)
                        }
                    }
                }
            }

            Spacer(Modifier.height(8.dp))

            // ── Language Card ─────────────────────────────────
            Card(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 4.dp)
                    .border(colors.borderThickness, colors.borderStroke, RoundedCornerShape(16.dp)),
                shape = RoundedCornerShape(16.dp),
                colors = CardDefaults.cardColors(containerColor = colors.backgroundCard),
                elevation = CardDefaults.cardElevation(defaultElevation = 2.dp)
            ) {
                Column(Modifier.padding(16.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Icon(Icons.Filled.Language, null, tint = colors.accentColor, modifier = Modifier.size(20.dp))
                        Text(com.example.onboardingui.network.LocaleManager.t("language"), fontWeight = FontWeight.Bold, fontSize = 15.sp, color = colors.textPrimary)
                    }
                    Spacer(Modifier.height(12.dp))
                    ExposedDropdownMenuBox(expanded = langExpanded, onExpandedChange = { langExpanded = !langExpanded }) {
                        OutlinedTextField(
                            value = LANGUAGES.find { it.first == selectedLang }?.second ?: "English",
                            onValueChange = {},
                            readOnly = true,
                            trailingIcon = {
                                Icon(
                                    imageVector = if (langExpanded) Icons.Filled.ArrowDropUp else Icons.Filled.ArrowDropDown,
                                    contentDescription = null,
                                    tint = colors.textPrimary
                                )
                            },
                            modifier = Modifier.menuAnchor().fillMaxWidth(),
                            shape = RoundedCornerShape(10.dp),
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor      = colors.accentColor,
                                unfocusedBorderColor    = if (colors.borderThickness > 0.dp) colors.borderStroke else colors.divider,
                                focusedTextColor        = colors.textPrimary,
                                unfocusedTextColor      = colors.textPrimary,
                                focusedContainerColor   = colors.backgroundCard,
                                unfocusedContainerColor = colors.backgroundCard,
                                focusedTrailingIconColor   = colors.textPrimary,
                                unfocusedTrailingIconColor = colors.textPrimary
                            )
                        )
                        ExposedDropdownMenu(
                            expanded = langExpanded,
                            onDismissRequest = { langExpanded = false },
                            modifier = Modifier
                                .background(colors.backgroundCard)
                                .border(colors.borderThickness, colors.borderStroke, RoundedCornerShape(4.dp))
                        ) {
                            LANGUAGES.forEach { (code, name) ->
                                DropdownMenuItem(
                                    text = { Text(name, fontSize = 14.sp, color = colors.textPrimary, fontWeight = FontWeight.Medium) },
                                    modifier = Modifier.background(colors.backgroundCard),
                                    onClick = {
                                        selectedLang = code; langExpanded = false
                                        scope.launch { LocaleManager.load(code) }
                                        scope.launch { patchMe(token, "{\"language\":\"$code\"}"); TokenManager.saveLanguage(code) }
                                    }
                                )
                            }
                        }
                    }
                }
            }

            Spacer(Modifier.height(8.dp))

            // ── Accessibility Card ────────────────────────────
            Card(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 4.dp)
                    .border(colors.borderThickness, colors.borderStroke, RoundedCornerShape(16.dp)),
                shape = RoundedCornerShape(16.dp),
                colors = CardDefaults.cardColors(containerColor = colors.backgroundCard),
                elevation = CardDefaults.cardElevation(defaultElevation = 2.dp)
            ) {
                Column(Modifier.padding(vertical = 4.dp)) {
                    Row(Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Icon(Icons.Filled.Accessibility, null, tint = colors.accentColor, modifier = Modifier.size(20.dp))
                        Text(com.example.onboardingui.network.LocaleManager.t("accessibility"), fontWeight = FontWeight.Bold, fontSize = 15.sp, color = colors.textPrimary)
                    }
                    HorizontalDivider(color = colors.divider, modifier = Modifier.padding(horizontal = 16.dp))
                    /* REDUCE MOTION TOGGLE - temporarily hidden
                    Row(
                        Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Filled.Animation, null, tint = colors.accentColor, modifier = Modifier.size(20.dp))
                            Column {
                                Text(com.example.onboardingui.network.LocaleManager.t("reduce_motion"), fontWeight = FontWeight.SemiBold, fontSize = 14.sp, color = colors.textPrimary)
                                Text(com.example.onboardingui.network.LocaleManager.t("minimize_animations"), fontSize = 12.sp, color = colors.textHint)
                            }
                        }
                        val motionView = androidx.compose.ui.platform.LocalView.current
                        Switch(
                            checked = reduceMotion,
                            onCheckedChange = {
                                reduceMotion = it
                                AccessibilityManager.reduceMotion = it
                                motionView.performHapticFeedback(HapticFeedbackConstants.CONFIRM)
                                scope.launch { patchMe(token, """{"reduce_motion":$it}""") }
                            },
                            colors = SwitchDefaults.colors(
                                checkedThumbColor   = colors.backgroundCard,
                                checkedTrackColor   = colors.accentColor,
                                uncheckedThumbColor = colors.accentColor,
                                uncheckedTrackColor = colors.controlTrackInactive
                            )
                        )
                    }
                    */ // END REDUCE MOTION TOGGLE
                }
            }

            Spacer(Modifier.height(24.dp))

            // ── Login & Security ──────────────────────────────
            var authProvider by remember { mutableStateOf("email") }
            LaunchedEffect(token) {
                if (token.isNotEmpty()) {
                    val ap = withContext(Dispatchers.IO) {
                        try {
                            val c = URL("https://rinsing-corsage-astonish.ngrok-free.dev/api/v1/auth/me/").openConnection() as HttpURLConnection
                            c.setRequestProperty("Authorization", "Bearer $token")
                            c.requestMethod = "GET"
                            if (c.responseCode == 200) {
                                val body = c.inputStream.bufferedReader().readText()
                                org.json.JSONObject(body).optJSONObject("data")?.optString("auth_provider") ?: "email"
                            } else "email"
                        } catch(e: Exception) { "email" }
                    }
                    authProvider = ap
                }
            }
            Card(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp),
                shape = RoundedCornerShape(16.dp),
                colors = CardDefaults.cardColors(containerColor = colors.backgroundCard),
                elevation = CardDefaults.cardElevation(2.dp)
            ) {
                Column(Modifier.fillMaxWidth().padding(16.dp)) {
                    Text(com.example.onboardingui.network.LocaleManager.t("login_security"), fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold, color = colors.textPrimary)
                    Spacer(Modifier.height(12.dp))
                    if (authProvider == "google") {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            Icon(Icons.Default.Lock, null, tint = Color(0xFF4285F4), modifier = Modifier.size(20.dp))
                            Column {
                                Text(com.example.onboardingui.network.LocaleManager.t("google_sign_in"), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
                                Text(com.example.onboardingui.network.LocaleManager.t("password_managed_google"), fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = colors.textSecondary)
                            }
                        }
                    } else {
                        var showChangePass by remember { mutableStateOf(false) }
                        var currentPass by remember { mutableStateOf("") }
                        var newPass by remember { mutableStateOf("") }
                        var confirmPass by remember { mutableStateOf("") }
                        var passError by remember { mutableStateOf<String?>(null) }
                        var passSuccess by remember { mutableStateOf(false) }
                        var passLoading by remember { mutableStateOf(false) }
                        var currentVisible by remember { mutableStateOf(false) }
                        var newVisible by remember { mutableStateOf(false) }
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Default.Lock, null, tint = colors.accentColor, modifier = Modifier.size(20.dp))
                            Spacer(Modifier.width(12.dp))
                            Column(Modifier.weight(1f)) {
                                Text(com.example.onboardingui.network.LocaleManager.t("password"), fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
                                Text(com.example.onboardingui.network.LocaleManager.t("change_password_desc"), fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp, color = colors.textSecondary)
                            }
                            TextButton(onClick = { showChangePass = !showChangePass; passError = null; passSuccess = false }) {
                                Text(if (showChangePass) com.example.onboardingui.network.LocaleManager.t("cancel") else com.example.onboardingui.network.LocaleManager.t("change"), color = colors.accentColor, fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold)
                            }
                        }
                        if (showChangePass) {
                            Spacer(Modifier.height(12.dp))
                            if (passSuccess) {
                                Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(Color(0xFFE8F5E9)).padding(12.dp),
                                    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Icon(Icons.Default.CheckCircle, null, tint = Color(0xFF2E7D32), modifier = Modifier.size(16.dp))
                                    Text(com.example.onboardingui.network.LocaleManager.t("password_changed"), color = Color(0xFF2E7D32), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp)
                                }
                            } else {
                                if (passError != null) {
                                    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(Color(0xFFFFDAD6)).padding(10.dp),
                                        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Icon(Icons.Default.Warning, null, tint = Color(0xFF93000A), modifier = Modifier.size(14.dp))
                                        Text(passError ?: "", color = Color(0xFF93000A), fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp)
                                    }
                                    Spacer(Modifier.height(8.dp))
                                }
                                OutlinedTextField(
                                    value = currentPass, onValueChange = { currentPass = it; passError = null },
                                    modifier = Modifier.fillMaxWidth(), singleLine = true,
                                    label = { Text(com.example.onboardingui.network.LocaleManager.t("current_password"), fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp) },
                                    visualTransformation = if (currentVisible) androidx.compose.ui.text.input.VisualTransformation.None else androidx.compose.ui.text.input.PasswordVisualTransformation(),
                                    trailingIcon = { IconButton(onClick = { currentVisible = !currentVisible }) { Icon(if (currentVisible) Icons.Default.VisibilityOff else Icons.Default.Visibility, null, tint = colors.textSecondary, modifier = Modifier.size(18.dp)) } },
                                    shape = RoundedCornerShape(12.dp),
                                    colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = colors.accentColor, unfocusedBorderColor = colors.controlTrackInactive, focusedContainerColor = colors.backgroundCard, unfocusedContainerColor = colors.backgroundCard, cursorColor = colors.accentColor, focusedTextColor = colors.textPrimary, unfocusedTextColor = colors.textPrimary)
                                )
                                Spacer(Modifier.height(8.dp))
                                OutlinedTextField(
                                    value = newPass, onValueChange = { newPass = it; passError = null },
                                    modifier = Modifier.fillMaxWidth(), singleLine = true,
                                    label = { Text(com.example.onboardingui.network.LocaleManager.t("new_password"), fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp) },
                                    visualTransformation = if (newVisible) androidx.compose.ui.text.input.VisualTransformation.None else androidx.compose.ui.text.input.PasswordVisualTransformation(),
                                    trailingIcon = { IconButton(onClick = { newVisible = !newVisible }) { Icon(if (newVisible) Icons.Default.VisibilityOff else Icons.Default.Visibility, null, tint = colors.textSecondary, modifier = Modifier.size(18.dp)) } },
                                    shape = RoundedCornerShape(12.dp),
                                    colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = colors.accentColor, unfocusedBorderColor = colors.controlTrackInactive, focusedContainerColor = colors.backgroundCard, unfocusedContainerColor = colors.backgroundCard, cursorColor = colors.accentColor, focusedTextColor = colors.textPrimary, unfocusedTextColor = colors.textPrimary)
                                )
                                Spacer(Modifier.height(8.dp))
                                OutlinedTextField(
                                    value = confirmPass, onValueChange = { confirmPass = it; passError = null },
                                    modifier = Modifier.fillMaxWidth(), singleLine = true,
                                    label = { Text(com.example.onboardingui.network.LocaleManager.t("confirm_new_password"), fontSize = (12f * AccessibilityManager.fontSizeMultiplier).sp) },
                                    visualTransformation = if (newVisible) androidx.compose.ui.text.input.VisualTransformation.None else androidx.compose.ui.text.input.PasswordVisualTransformation(),
                                    trailingIcon = { IconButton(onClick = { newVisible = !newVisible }) { Icon(if (newVisible) Icons.Default.VisibilityOff else Icons.Default.Visibility, null, tint = colors.textSecondary, modifier = Modifier.size(18.dp)) } },
                                    shape = RoundedCornerShape(12.dp),
                                    colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = if (confirmPass.isNotEmpty() && confirmPass != newPass) Color(0xFFB00020) else colors.accentColor, unfocusedBorderColor = if (confirmPass.isNotEmpty() && confirmPass != newPass) Color(0xFFB00020) else colors.controlTrackInactive, focusedContainerColor = colors.backgroundCard, unfocusedContainerColor = colors.backgroundCard, cursorColor = colors.accentColor, focusedTextColor = colors.textPrimary, unfocusedTextColor = colors.textPrimary)
                                )
                                Spacer(Modifier.height(12.dp))
                                Button(
                                    onClick = {
                                        when {
                                            currentPass.isBlank() -> passError = com.example.onboardingui.network.LocaleManager.t("enter_current_password")
                                            newPass.length < 8 -> passError = "Password must be 8+ characters."
                                            newPass == currentPass -> passError = com.example.onboardingui.network.LocaleManager.t("new_password_same")
                                            newPass != confirmPass -> passError = "Passwords don't match."
                                            else -> scope.launch {
                                                passLoading = true
                                                try {
                                                    val result = withContext(Dispatchers.IO) {
                                                        val url = URL("https://rinsing-corsage-astonish.ngrok-free.dev/api/v1/auth/password/change/")
                                                        val conn = url.openConnection() as HttpURLConnection
                                                        conn.requestMethod = "POST"
                                                        conn.setRequestProperty("Authorization", "Bearer $token")
                                                        conn.setRequestProperty("Content-Type", "application/json")
                                                        conn.doOutput = true
                                                        conn.outputStream.write("""{"current_password":"$currentPass","new_password":"$newPass","confirm_password":"$confirmPass"}""".toByteArray())
                                                        val code = conn.responseCode
                                                        if (code == 200) "ok"
                                                        else conn.errorStream?.bufferedReader()?.readText()?.let { try { org.json.JSONObject(it).optString("error", com.example.onboardingui.network.LocaleManager.t("failed")) } catch(e: Exception) { com.example.onboardingui.network.LocaleManager.t("failed") } } ?: com.example.onboardingui.network.LocaleManager.t("failed")
                                                    }
                                                    if (result == "ok") { passSuccess = true; kotlinx.coroutines.delay(1500); onLogout() }
                                                    else passError = result
                                                } catch(e: Exception) { passError = com.example.onboardingui.network.LocaleManager.t("connection_failed") }
                                                finally { passLoading = false }
                                            }
                                        }
                                    },
                                    enabled = !passLoading && currentPass.isNotBlank() && newPass.isNotBlank() && confirmPass.isNotBlank(),
                                    modifier = Modifier.fillMaxWidth().height(46.dp),
                                    shape = RoundedCornerShape(12.dp),
                                    colors = ButtonDefaults.buttonColors(containerColor = colors.accentColor)
                                ) {
                                    if (passLoading) CircularProgressIndicator(color = Color.White, modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                                    else Text(com.example.onboardingui.network.LocaleManager.t("update_password"), color = Color.White, fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, fontWeight = FontWeight.Bold)
                                }
                            }
                        }
                    }
                }
            }
            Spacer(Modifier.height(16.dp))
            // ── Logout ────────────────────────────────────────
            Button(
                onClick = onLogout,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp).height(52.dp),
                shape = RoundedCornerShape(12.dp),
                colors = ButtonDefaults.buttonColors(containerColor = colors.accentColor)
            ) {
                Icon(Icons.Filled.Logout, null, tint = colors.backgroundCard, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(8.dp))
                Text(com.example.onboardingui.network.LocaleManager.t("logout"), fontSize = 15.sp, fontWeight = FontWeight.SemiBold, color = colors.backgroundCard)
            }

            Spacer(Modifier.height(32.dp))
        }
    }
}
