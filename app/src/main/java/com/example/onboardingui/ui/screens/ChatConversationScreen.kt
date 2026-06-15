package com.example.onboardingui.ui.screens

import com.example.onboardingui.AppConfig
import com.example.onboardingui.network.TokenManager
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.filled.Reply
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.DeleteForever
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import coil.compose.AsyncImage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.*

// ── Colors ──────────────────────────────────────────────────────────────────
private val CC_ORANGE   = Color(0xFFE65100)
private val CC_ORANGE_D = Color(0xFFBF360C)
private val CC_ORANGE_M = Color(0xFFFF8F00)
private val CC_ORANGE_L = Color(0xFFFFF3E0)
private val CC_BG       = Color(0xFFF0EDE8)
private val CC_WHITE    = Color(0xFFFFFFFF)
private val CC_SEC      = Color(0xFF757575)
private val CC_GREEN    = Color(0xFF4CAF50)
private val CC_ERR      = Color(0xFFD32F2F)
private val CC_BUBBLE_IN  = Color(0xFFFFFFFF)
private val CC_DIVIDER  = Color(0xFFEEEEEE)

// ── Data Models ──────────────────────────────────────────────────────────────
data class ChatMessage(
    val id: String,
    val senderId: String,
    val content: String,
    val messageType: String = "text",
    val imageUrl: String? = null,
    val isRead: Boolean = false,
    val createdAt: String,
    val isMine: Boolean,
    val productTitle: String? = null,
    val productPrice: String? = null,
    val productImageUrl: String? = null,
    val orderRefId: String? = null,
    val orderRefStatus: String? = null,
    val replyToId: String? = null,
    val replyToContent: String? = null,
    val replyToSender: String? = null
)

// ── Network helpers ──────────────────────────────────────────────────────────
private suspend fun getOrCreateConversation(sellerId: String, token: String): Pair<String, String>? =
    withContext(Dispatchers.IO) {
        try {
            val conn = (URL("${AppConfig.BASE_URL}/api/v1/chat/conversations/").openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                setRequestProperty("Authorization", "Bearer $token")
                setRequestProperty("Content-Type", "application/json")
                doOutput = true; connectTimeout = 10000; readTimeout = 10000
                OutputStreamWriter(outputStream).use { it.write(JSONObject().put("seller_id", sellerId).toString()) }
            }
            val body = if (conn.responseCode in 200..201) conn.inputStream.bufferedReader().readText() else ""
            conn.disconnect()
            val d = JSONObject(body).optJSONObject("data")
            val id = d?.optString("id") ?: ""
            val name = d?.optJSONObject("seller")?.optString("name") ?: ""
            if (id.isNotEmpty()) Pair(id, name) else null
        } catch (_: Exception) { null }
    }

private suspend fun fetchMessages(convId: String, token: String, myId: String): List<ChatMessage> =
    withContext(Dispatchers.IO) {
        try {
            val conn = (URL("${AppConfig.BASE_URL}/api/v1/chat/conversations/$convId/messages/").openConnection() as HttpURLConnection).apply {
                setRequestProperty("Authorization", "Bearer $token")
                connectTimeout = 10000; readTimeout = 10000
            }
            val body = if (conn.responseCode == 200) conn.inputStream.bufferedReader().readText() else ""
            conn.disconnect()
            val arr = JSONObject(body).optJSONArray("data") ?: JSONArray()
            (0 until arr.length()).map { i ->
                val m = arr.getJSONObject(i)
                ChatMessage(
                    id          = m.optString("id"),
                    senderId    = m.optString("sender_id"),
                    content     = m.optString("content"),
                    messageType = m.optString("message_type", "text"),
                    imageUrl    = m.optString("image_url").takeIf { it.isNotEmpty() && it != "null" },
                    isRead      = m.optBoolean("is_read"),
                    createdAt   = m.optString("created_at"),
                    isMine      = m.optString("sender_id") == myId,
                    productTitle    = m.optJSONObject("product_snapshot")?.optString("title"),
                    productPrice    = m.optJSONObject("product_snapshot")?.optString("price"),
                    productImageUrl = m.optJSONObject("product_snapshot")?.optString("image_url"),
                    orderRefId      = m.optJSONObject("product_snapshot")?.optString("order_id"),
                    orderRefStatus  = m.optJSONObject("product_snapshot")?.optString("order_status"),
                    replyToId       = m.optJSONObject("reply_to")?.optString("id"),
                    replyToContent  = m.optJSONObject("reply_to")?.optString("content"),
                    replyToSender   = m.optJSONObject("reply_to")?.optString("sender_name")
                )
            }
        } catch (_: Exception) { emptyList() }
    }

private fun ccMsgTime(iso: String): String {
    return try {
        val sdf = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSSSSS'Z'", Locale.getDefault())
        sdf.timeZone = TimeZone.getTimeZone("UTC")
        SimpleDateFormat("h:mm a", Locale.getDefault()).format(sdf.parse(iso) ?: return "")
    } catch (_: Exception) { "" }
}

private fun ccDayLabel(iso: String): String {
    return try {
        val sdf = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSSSSS'Z'", Locale.getDefault())
        sdf.timeZone = TimeZone.getTimeZone("UTC")
        val d = sdf.parse(iso) ?: return ""
        val diff = (Date().time - d.time) / 86400000
        when {
            diff == 0L -> com.example.onboardingui.network.LocaleManager.t("today")
            diff == 1L -> com.example.onboardingui.network.LocaleManager.t("yesterday")
            diff < 7   -> SimpleDateFormat("EEEE", Locale.getDefault()).format(d)
            else       -> SimpleDateFormat("MMM d, yyyy", Locale.getDefault()).format(d)
        }
    } catch (_: Exception) { "" }
}

private fun isSameDay(a: String, b: String): Boolean {
    return try {
        val sdf = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSSSSS'Z'", Locale.getDefault())
        sdf.timeZone = TimeZone.getTimeZone("UTC")
        val cal = Calendar.getInstance()
        fun dayOf(s: String): String {
            cal.time = sdf.parse(s) ?: return ""
            return "${cal.get(Calendar.YEAR)}-${cal.get(Calendar.DAY_OF_YEAR)}"
        }
        dayOf(a) == dayOf(b)
    } catch (_: Exception) { false }
}

// ── Main Screen ──────────────────────────────────────────────────────────────
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChatConversationScreen(
    conversationId: String = "",
    otherUserName: String = com.example.onboardingui.network.LocaleManager.t("seller"),
    sellerId: String = "",
    autoMessage: String = "",
    productTitle: String = "",
    productImage: String = "",
    orderId: String = "",
    orderStatus: String = "",
    isArchivedInit: Boolean = false,
    onBack: () -> Unit = {}
) {
    val token = TokenManager.getToken() ?: ""
    val myId  = remember { TokenManager.getUserId() ?: "" }
    val isSeller = remember { (TokenManager.getRole() ?: "buyer") == "seller" }
    val context = LocalContext.current
    val scope   = rememberCoroutineScope()

    var realConvId   by remember { mutableStateOf(if (conversationId.startsWith("pending_")) "" else conversationId) }
    var resolvedName by remember { mutableStateOf(otherUserName) }
    var isResolving  by remember { mutableStateOf(conversationId.startsWith("pending_")) }

    var messages    by remember { mutableStateOf<List<ChatMessage>>(emptyList()) }
    var isLoading   by remember { mutableStateOf(true) }
    var messageText by remember { mutableStateOf("") }
    var isSending   by remember { mutableStateOf(false) }
    var sendError   by remember { mutableStateOf<String?>(null) }
    var isOnline    by remember { mutableStateOf(false) }
    var isArchived  by remember(isArchivedInit) { mutableStateOf(isArchivedInit) }


    var showMenu    by remember { mutableStateOf(false) }
    var showBlockDlg by remember { mutableStateOf(false) }
    var replyToMsg  by remember { mutableStateOf<ChatMessage?>(null) }
    var deleteMsg   by remember { mutableStateOf<ChatMessage?>(null) }

    var selectedImageUri   by remember { mutableStateOf<Uri?>(null) }
    var fullscreenImageUrl by remember { mutableStateOf<String?>(null) }
    var fullscreenCaption  by remember { mutableStateOf<String?>(null) }

    var productMsgSent       by remember { mutableStateOf(false) }
    var orderMsgSent         by remember { mutableStateOf(false) }
    var productCardDismissed by remember { mutableStateOf(false) }
    var orderCardDismissed   by remember { mutableStateOf(false) }

    val listState = rememberLazyListState()

    val imagePicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        selectedImageUri = uri
    }

    // Resolve pending conversation
    LaunchedEffect(sellerId) {
        if (conversationId.startsWith("pending_") && sellerId.isNotEmpty()) {
            isResolving = true
            val result = getOrCreateConversation(sellerId, token)
            result?.let {
                realConvId = it.first
                if (it.second.isNotEmpty()) resolvedName = it.second
                if (autoMessage.isNotEmpty()) messageText = autoMessage
            }
            isResolving = false
        }
    }

    // Load & poll messages
    suspend fun doFetchMessages() {
        if (realConvId.isEmpty()) return
        val result = fetchMessages(realConvId, token, myId)
        messages = result
        isLoading = false
    }

    LaunchedEffect(realConvId) {
        if (realConvId.isNotEmpty()) {
            doFetchMessages()
            while (true) { delay(5000); doFetchMessages() }
        }
    }

    // Online presence — use conversations list API
    LaunchedEffect(realConvId) {
        if (realConvId.isEmpty()) return@LaunchedEffect
        while (true) {
            try {
                isOnline = withContext(Dispatchers.IO) {
                    val conn = (URL("${AppConfig.BASE_URL}/api/v1/chat/conversations/").openConnection() as HttpURLConnection).apply {
                        setRequestProperty("Authorization", "Bearer $token")
                        connectTimeout = 5000; readTimeout = 5000
                    }
                    val body = if (conn.responseCode == 200) conn.inputStream.bufferedReader().readText() else ""
                    conn.disconnect()
                    val arr = JSONObject(body).optJSONArray("data") ?: JSONArray()
                    var found = false
                    for (i in 0 until arr.length()) {
                        val o = arr.getJSONObject(i)
                        if (o.optString("id") == realConvId) {
                            found = o.optJSONObject("other_user")?.optBoolean("is_online", false) ?: false
                            break
                        }
                    }
                    found
                }
            } catch (_: Exception) {}
            delay(15000)
        }
    }

    // Heartbeat
    LaunchedEffect(Unit) {
        while (true) {
            try {
                withContext(Dispatchers.IO) {
                    val conn = (URL("${AppConfig.BASE_URL}/api/v1/auth/heartbeat/").openConnection() as HttpURLConnection).apply {
                        requestMethod = "POST"; setRequestProperty("Authorization", "Bearer $token")
                        connectTimeout = 5000; readTimeout = 5000
                    }
                    conn.responseCode; conn.disconnect()
                }
            } catch (_: Exception) {}
            delay(30000)
        }
    }

    // Auto scroll on new messages
    LaunchedEffect(messages.size) {
        if (messages.isNotEmpty()) listState.scrollToItem(messages.size - 1)
        if (messages.isNotEmpty()) listState.scrollToItem(messages.size - 1)
    }

    // Send message
    suspend fun doSend() {
        val text = messageText.trim()
        if ((text.isEmpty() && selectedImageUri == null) || isSending || realConvId.isEmpty()) return
        isSending = true; sendError = null

        try {
            if (selectedImageUri != null) {
                val uri = selectedImageUri!!
                val result = withContext(Dispatchers.IO) {
                    try {
                        val boundary = "Boundary_${System.currentTimeMillis()}"
                        val conn = (URL("${AppConfig.BASE_URL}/api/v1/chat/conversations/$realConvId/messages/").openConnection() as HttpURLConnection).apply {
                            requestMethod = "POST"
                            setRequestProperty("Authorization", "Bearer $token")
                            setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
                            doOutput = true; connectTimeout = 15000; readTimeout = 15000
                        }
                        val imageBytes = context.contentResolver.openInputStream(uri)?.readBytes() ?: byteArrayOf()
                        val mimeType = context.contentResolver.getType(uri) ?: "image/jpeg"
                        val ext = if (mimeType.contains("png")) "png" else "jpg"
                        conn.outputStream.use { os ->
                            val w = os.bufferedWriter()
                            w.write("--$boundary\r\n")
                            w.write("Content-Disposition: form-data; name=\"message_type\"\r\n\r\nimage\r\n")
                            if (text.isNotEmpty()) {
                                w.write("--$boundary\r\n")
                                w.write("Content-Disposition: form-data; name=\"content\"\r\n\r\n$text\r\n")
                            }
                            w.flush()
                            os.write("--$boundary\r\nContent-Disposition: form-data; name=\"image\"; filename=\"photo.$ext\"\r\nContent-Type: $mimeType\r\n\r\n".toByteArray())
                            os.write(imageBytes)
                            os.write("\r\n--$boundary--\r\n".toByteArray())
                        }
                        conn.responseCode in 200..201
                    } catch (_: Exception) { false }
                }
                if (result) { selectedImageUri = null; messageText = ""; doFetchMessages() }
                else sendError = com.example.onboardingui.network.LocaleManager.t("failed_to_send_image")
            } else {
                val isFirstProduct = productTitle.isNotEmpty() && orderId.isEmpty() && !productMsgSent && !productCardDismissed
                val isFirstOrder = orderId.isNotEmpty() && !orderMsgSent && !orderCardDismissed
                val (code, body) = withContext(Dispatchers.IO) {
                    val conn = (URL("${AppConfig.BASE_URL}/api/v1/chat/conversations/$realConvId/messages/").openConnection() as HttpURLConnection).apply {
                        requestMethod = "POST"
                        setRequestProperty("Authorization", "Bearer $token")
                        setRequestProperty("Content-Type", "application/json")
                        doOutput = true; connectTimeout = 10000; readTimeout = 10000
                    }
                    val bodyObj = when {
                        isFirstOrder -> JSONObject().apply {
                            put("message_type", "order_ref"); put("content", text)
                            put("product_snapshot", JSONObject().apply {
                                put("order_id", orderId); put("order_status", orderStatus)
                                put("title", productTitle); put("image_url", productImage)
                            })
                        }
                        isFirstProduct -> JSONObject().apply {
                            put("message_type", "product"); put("content", text)
                            put("product_snapshot", JSONObject().apply {
                                put("title", productTitle); put("price", ""); put("image_url", productImage)
                            })
                        }
                        else -> JSONObject().apply {
                            put("content", text)
                            replyToMsg?.let { put("reply_to_id", it.id) }
                        }
                    }
                    OutputStreamWriter(conn.outputStream).use { it.write(bodyObj.toString()) }
                    val c = conn.responseCode
                    val b = if (c == 201) conn.inputStream.bufferedReader().readText()
                            else conn.errorStream?.bufferedReader()?.readText() ?: ""
                    conn.disconnect(); Pair(c, b)
                }
                if (code == 201) {
                    val d = JSONObject(body).optJSONObject("data")
                    if (d != null) {
                        val snap = d.optJSONObject("product_snapshot")
                        messages = messages + ChatMessage(
                            id = d.optString("id"), senderId = myId,
                            content = d.optString("content"),
                            messageType = d.optString("message_type", "text"),
                            imageUrl = null, isRead = false,
                            createdAt = d.optString("created_at"), isMine = true,
                            productTitle    = snap?.optString("title"),
                            productPrice    = snap?.optString("price"),
                            productImageUrl = snap?.optString("image_url")
                        )
                        messageText = ""; replyToMsg = null
                        if (isFirstProduct) productMsgSent = true
                        if (isFirstOrder)   orderMsgSent   = true
                    }
                } else {
                    sendError = try { JSONObject(body).optString("error", com.example.onboardingui.network.LocaleManager.t("failed")) } catch (_: Exception) { com.example.onboardingui.network.LocaleManager.t("failed_to_send") }
                }
            }
        } catch (_: Exception) { sendError = com.example.onboardingui.network.LocaleManager.t("network_error") }
        isSending = false
    }

    // ── Fullscreen image viewer ──────────────────────────────────────────────
    if (fullscreenImageUrl != null) {
        Dialog(
            onDismissRequest = { fullscreenImageUrl = null; fullscreenCaption = null },
            properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)
        ) {
            Box(Modifier.fillMaxSize().background(Color.Black)) {
                var scale   by remember { mutableStateOf(1f) }
                var offsetX by remember { mutableStateOf(0f) }
                var offsetY by remember { mutableStateOf(0f) }
                AsyncImage(
                    model = fullscreenImageUrl, contentDescription = null,
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.fillMaxSize()
                        .graphicsLayer(scaleX = scale, scaleY = scale, translationX = offsetX, translationY = offsetY)
                        .pointerInput(Unit) {
                            detectTransformGestures { _: Offset, pan, zoom, _ ->
                                scale = (scale * zoom).coerceIn(1f, 6f)
                                if (scale > 1f) { offsetX += pan.x; offsetY += pan.y }
                                else { offsetX = 0f; offsetY = 0f }
                            }
                        }
                )
                // Top bar
                Row(
                    Modifier.fillMaxWidth()
                        .background(Brush.verticalGradient(listOf(Color.Black.copy(0.8f), Color.Transparent)))
                        .statusBarsPadding().padding(4.dp).align(Alignment.TopStart),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    IconButton(onClick = { fullscreenImageUrl = null; fullscreenCaption = null }) {
                        Icon(Icons.Filled.ArrowBack, null, tint = Color.White)
                    }
                    Text(resolvedName, color = Color.White, fontWeight = FontWeight.SemiBold,
                        fontSize = 15.sp, modifier = Modifier.weight(1f), maxLines = 1)
                }
                if (!fullscreenCaption.isNullOrEmpty()) {
                    Box(
                        Modifier.fillMaxWidth()
                            .background(Brush.verticalGradient(listOf(Color.Transparent, Color.Black.copy(0.8f))))
                            .padding(16.dp).align(Alignment.BottomStart)
                    ) { Text(fullscreenCaption!!, color = Color.White, fontSize = 14.sp) }
                }
            }
        }
    }

    // Block dialog
    // Delete dialog
    // Delete feature disabled - backend available but UI hidden
    // To enable: restore delete dialog here

    if (showBlockDlg) {
        AlertDialog(
            onDismissRequest = { showBlockDlg = false },
            title = { Text(com.example.onboardingui.network.LocaleManager.t("block_buyer"), fontWeight = FontWeight.Bold) },
            text = { Text("This buyer won't be able to message you anymore.") },
            confirmButton = {
                TextButton(onClick = {
                    showBlockDlg = false
                    scope.launch {
                        withContext(Dispatchers.IO) {
                            try {
                                val conn = (URL("${AppConfig.BASE_URL}/api/v1/chat/conversations/$realConvId/block/").openConnection() as HttpURLConnection).apply {
                                    requestMethod = "PATCH"; setRequestProperty("Authorization", "Bearer $token")
                                    connectTimeout = 5000; readTimeout = 5000
                                }
                                conn.responseCode; conn.disconnect()
                            } catch (_: Exception) {}
                        }
                    }
                }) { Text(com.example.onboardingui.network.LocaleManager.t("block"), color = CC_ERR, fontWeight = FontWeight.Bold) }
            },
            dismissButton = { TextButton(onClick = { showBlockDlg = false }) { Text("Cancel") } }
        )
    }

    // ── UI ────────────────────────────────────────────────────────────────────
    Column(Modifier.fillMaxSize().background(CC_BG)) {

        // ── Header ─────────────────────────────────────────────────────────
        Box(
            Modifier.fillMaxWidth()
                .background(Brush.horizontalGradient(listOf(CC_ORANGE_D, CC_ORANGE, CC_ORANGE_M)))
                .statusBarsPadding()
        ) {
            Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onBack) {
                    Icon(Icons.Filled.ArrowBack, null, tint = Color.White)
                }
                // Avatar
                Box(Modifier.size(40.dp).clip(CircleShape).background(Color.White.copy(0.25f)), Alignment.Center) {
                    Text(resolvedName.take(1).uppercase(), color = Color.White, fontWeight = FontWeight.ExtraBold, fontSize = 16.sp)
                }
                // Online dot over avatar
                Spacer(Modifier.width(2.dp))
                Column(Modifier.weight(1f).padding(start = 8.dp)) {
                    Text(resolvedName, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 16.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        if (isOnline) {
                            Box(Modifier.size(7.dp).clip(CircleShape).background(Color(0xFF80FF80)))
                        }
                        Text(
                            if (isResolving) com.example.onboardingui.network.LocaleManager.t("connecting") else if (isOnline) com.example.onboardingui.network.LocaleManager.t("online") else com.example.onboardingui.network.LocaleManager.t("offline"),
                            color = if (isOnline) Color(0xFF80FF80).copy(0.9f) else Color.White.copy(0.6f),
                            fontSize = 11.sp
                        )
                    }
                }
                IconButton(onClick = { showMenu = true }) {
                    Icon(Icons.Filled.MoreVert, null, tint = Color.White)
                }
                DropdownMenu(expanded = showMenu, onDismissRequest = { showMenu = false }, offset = androidx.compose.ui.unit.DpOffset(x = (-8).dp, y = 0.dp), modifier = Modifier.background(Color.White)) {
                    DropdownMenuItem(
                        text = { Text(if (isArchived) com.example.onboardingui.network.LocaleManager.t("unarchive") else com.example.onboardingui.network.LocaleManager.t("archive"), color = if (isArchived) CC_ORANGE else Color(0xFF212121)) },
                        leadingIcon = { Icon(if (isArchived) Icons.Filled.Unarchive else Icons.Filled.Archive, null, tint = if (isArchived) CC_ORANGE else CC_SEC) },
                        onClick = {
                            showMenu = false
                            scope.launch {
                                val success = withContext(Dispatchers.IO) {
                                    try {
                                        val conn = (URL("${AppConfig.BASE_URL}/api/v1/chat/conversations/$realConvId/archive/").openConnection() as HttpURLConnection).apply {
                                            requestMethod = "PATCH"; setRequestProperty("Authorization", "Bearer $token")
                                            connectTimeout = 5000; readTimeout = 5000
                                        }
                                        val code = conn.responseCode
                                        conn.disconnect()
                                        code in 200..299
                                    } catch (_: Exception) { false }
                                }
                                if (success) {
                                    isArchived = !isArchived
                                    onBack()
                                } else {
                                    sendError = "Failed to ${if (isArchived) "unarchive" else "archive"} conversation"
                                }
                            }
                        }
                    )
                    if (isSeller) {
                        DropdownMenuItem(
                            text = { Text(com.example.onboardingui.network.LocaleManager.t("block_buyer"), color = CC_ERR) },
                            leadingIcon = { Icon(Icons.Filled.Block, null, tint = CC_ERR) },
                            onClick = { showMenu = false; showBlockDlg = true }
                        )
                    }
                }
            }
        }

        // ── Messages ────────────────────────────────────────────────────────
        Box(Modifier.weight(1f).fillMaxWidth()) {
            when {
                isResolving -> Box(Modifier.fillMaxSize(), Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        CircularProgressIndicator(color = CC_ORANGE)
                        Text(com.example.onboardingui.network.LocaleManager.t("connecting_seller"), color = CC_SEC, fontSize = 14.sp)
                    }
                }
                isLoading -> Box(Modifier.fillMaxSize(), Alignment.Center) {
                    CircularProgressIndicator(color = CC_ORANGE)
                }
                messages.isEmpty() -> Box(Modifier.fillMaxSize(), Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Box(Modifier.size(80.dp).clip(CircleShape).background(CC_ORANGE_L), Alignment.Center) {
                            Icon(Icons.Filled.Chat, null, tint = CC_ORANGE, modifier = Modifier.size(40.dp))
                        }
                        Text(com.example.onboardingui.network.LocaleManager.t("no_messages"), fontWeight = FontWeight.SemiBold, color = Color(0xFF212121), fontSize = 16.sp)
                        Text("Say hello! 👋", color = CC_SEC, fontSize = 13.sp)
                    }
                }
                else -> {
                    Box(Modifier.fillMaxSize()) {
                    LazyColumn(
                        state = listState,
                        modifier = Modifier.fillMaxSize().padding(horizontal = 10.dp),
                        contentPadding = PaddingValues(vertical = 12.dp),
                        verticalArrangement = Arrangement.spacedBy(2.dp)
                    ) {
                        messages.forEachIndexed { idx, msg ->
                            val showDayLabel = idx == 0 || !isSameDay(messages[idx - 1].createdAt, msg.createdAt)
                            if (showDayLabel) {
                                item(key = "day_${msg.id}") {
                                    Box(Modifier.fillMaxWidth().padding(vertical = 8.dp), Alignment.Center) {
                                        Surface(shape = RoundedCornerShape(20.dp), color = Color.Black.copy(0.12f)) {
                                            Text(ccDayLabel(msg.createdAt), color = Color.White, fontSize = 11.sp,
                                                fontWeight = FontWeight.Medium,
                                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 4.dp))
                                        }
                                    }
                                }
                            }
                            item(key = msg.id) {
                                CCBubble(
                                    msg = msg,
                                    isOnline = isOnline,
                                    onReply = { replyToMsg = it },
                                    onDelete = { /* delete disabled */ },
                                    onImageClick = { url, cap -> fullscreenImageUrl = url; fullscreenCaption = cap }
                                )
                            }
                        }
                    }
                    val showFab by remember { derivedStateOf { listState.firstVisibleItemIndex + listState.layoutInfo.visibleItemsInfo.size < messages.size - 1 } }
                    androidx.compose.animation.AnimatedVisibility(
                        visible = showFab,
                        modifier = Modifier.align(Alignment.BottomEnd).padding(end = 12.dp, bottom = 8.dp),
                        enter = fadeIn() + scaleIn(),
                        exit = fadeOut() + scaleOut()
                    ) {
                        FloatingActionButton(
                            onClick = { scope.launch { listState.animateScrollToItem(messages.size - 1) } },
                            modifier = Modifier.size(40.dp),
                            containerColor = CC_ORANGE,
                            contentColor = Color.White,
                            elevation = FloatingActionButtonDefaults.elevation(4.dp)
                        ) {
                            Icon(Icons.Filled.KeyboardArrowDown, null, modifier = Modifier.size(24.dp))
                        }
                    }
                    } // end Box
                }
            }
        }
        // ── Context Cards ────────────────────────────────────────────────────
        // Order reference card
        AnimatedVisibility(
            visible = orderId.isNotEmpty() && !orderMsgSent && !orderCardDismissed,
            enter = slideInVertically { it } + fadeIn(),
            exit = slideOutVertically { it } + fadeOut()
        ) {
            Surface(color = CC_ORANGE_L, border = androidx.compose.foundation.BorderStroke(1.dp, CC_ORANGE.copy(0.3f))) {
                Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    if (productImage.isNotEmpty())
                        AsyncImage(model = productImage, contentDescription = null, modifier = Modifier.size(44.dp).clip(RoundedCornerShape(8.dp)))
                    else
                        Box(Modifier.size(44.dp).clip(RoundedCornerShape(8.dp)).background(CC_ORANGE_L), Alignment.Center) {
                            Icon(Icons.Filled.ShoppingCart, null, tint = CC_ORANGE, modifier = Modifier.size(22.dp))
                        }
                    Column(Modifier.weight(1f)) {
                        Text(com.example.onboardingui.network.LocaleManager.t("order_reference"), fontSize = 10.sp, color = CC_ORANGE, fontWeight = FontWeight.SemiBold)
                        Text("#${orderId.take(8).uppercase()}", fontSize = 13.sp, color = Color(0xFF212121), fontWeight = FontWeight.Bold)
                        if (orderStatus.isNotEmpty())
                            Text(orderStatus.replaceFirstChar { it.uppercase() }, fontSize = 11.sp, color = CC_GREEN, fontWeight = FontWeight.SemiBold)
                    }
                    IconButton(onClick = { orderCardDismissed = true }, modifier = Modifier.size(32.dp)) {
                        Icon(Icons.Filled.Close, null, tint = CC_SEC, modifier = Modifier.size(18.dp))
                    }
                }
            }
        }

        // Product inquiry card
        AnimatedVisibility(
            visible = productTitle.isNotEmpty() && orderId.isEmpty() && !productMsgSent && !productCardDismissed,
            enter = slideInVertically { it } + fadeIn(),
            exit = slideOutVertically { it } + fadeOut()
        ) {
            Surface(color = CC_ORANGE_L, border = androidx.compose.foundation.BorderStroke(1.dp, CC_ORANGE.copy(0.3f))) {
                Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    if (productImage.isNotEmpty())
                        AsyncImage(model = productImage, contentDescription = null, modifier = Modifier.size(44.dp).clip(RoundedCornerShape(8.dp)))
                    else
                        Box(Modifier.size(44.dp).clip(RoundedCornerShape(8.dp)).background(CC_ORANGE_L), Alignment.Center) {
                            Icon(Icons.Filled.ShoppingBag, null, tint = CC_ORANGE, modifier = Modifier.size(20.dp))
                        }
                    Column(Modifier.weight(1f)) {
                        Text(com.example.onboardingui.network.LocaleManager.t("product_inquiry"), fontSize = 10.sp, color = CC_ORANGE, fontWeight = FontWeight.SemiBold)
                        Text(productTitle, fontSize = 13.sp, color = Color(0xFF212121), fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                    IconButton(onClick = { productCardDismissed = true }, modifier = Modifier.size(28.dp)) {
                        Icon(Icons.Filled.Close, null, tint = CC_SEC, modifier = Modifier.size(16.dp))
                    }
                }
            }
        }

        // ── Reply preview ────────────────────────────────────────────────────
        AnimatedVisibility(
            visible = replyToMsg != null,
            enter = slideInVertically { it } + fadeIn(),
            exit = slideOutVertically { it } + fadeOut()
        ) {
            replyToMsg?.let { rMsg ->
                Surface(color = Color(0xFFFFF3E0), border = androidx.compose.foundation.BorderStroke(0.5.dp, CC_ORANGE.copy(0.3f))) {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.width(3.dp).height(36.dp).background(CC_ORANGE, RoundedCornerShape(2.dp)))
                        Spacer(Modifier.width(10.dp))
                        Column(Modifier.weight(1f)) {
                            Text(rMsg.replyToSender ?: if (rMsg.isMine) com.example.onboardingui.network.LocaleManager.t("you") else resolvedName, fontSize = 11.sp, color = CC_ORANGE, fontWeight = FontWeight.SemiBold)
                            Text(
                                if (rMsg.messageType == "image") "📷 Image" else rMsg.content,
                                fontSize = 12.sp, color = CC_SEC, maxLines = 1, overflow = TextOverflow.Ellipsis
                            )
                        }
                        IconButton(onClick = { replyToMsg = null }, modifier = Modifier.size(28.dp)) {
                            Icon(Icons.Filled.Close, null, tint = CC_SEC, modifier = Modifier.size(16.dp))
                        }
                    }
                }
            }
        }

        // ── Selected image preview ───────────────────────────────────────────
        AnimatedVisibility(visible = selectedImageUri != null) {
            Surface(color = CC_ORANGE_L) {
                Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    AsyncImage(model = selectedImageUri, contentDescription = null, modifier = Modifier.size(52.dp).clip(RoundedCornerShape(8.dp)))
                    Text(com.example.onboardingui.network.LocaleManager.t("image_selected"), fontSize = 13.sp, color = CC_ORANGE, modifier = Modifier.weight(1f))
                    IconButton(onClick = { selectedImageUri = null }) {
                        Icon(Icons.Filled.Close, null, tint = CC_SEC)
                    }
                }
            }
        }

        // ── Error bar ────────────────────────────────────────────────────────
        AnimatedVisibility(visible = sendError != null) {
            Surface(color = Color(0xFFFFEBEE)) {
                Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.ErrorOutline, null, tint = CC_ERR, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(sendError ?: "", color = CC_ERR, fontSize = 12.sp, modifier = Modifier.weight(1f))
                    IconButton(onClick = { sendError = null }, modifier = Modifier.size(24.dp)) {
                        Icon(Icons.Filled.Close, null, tint = CC_ERR, modifier = Modifier.size(14.dp))
                    }
                }
            }
        }

        // ── Input bar ────────────────────────────────────────────────────────
        Surface(shadowElevation = 8.dp, color = CC_WHITE) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 8.dp).navigationBarsPadding(),
                verticalAlignment = Alignment.Bottom
            ) {
                // Image attach
                IconButton(onClick = { imagePicker.launch("image/*") }, modifier = Modifier.size(44.dp)) {
                    Icon(Icons.Filled.Image, null, tint = CC_ORANGE, modifier = Modifier.size(24.dp))
                }
                // Text field
                OutlinedTextField(
                    value = messageText,
                    onValueChange = { messageText = it; sendError = null },
                    placeholder = { Text(com.example.onboardingui.network.LocaleManager.t("message_placeholder"), color = Color(0xFF9E9E9E), fontSize = 14.sp) },
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(24.dp),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = CC_ORANGE, unfocusedBorderColor = CC_DIVIDER,
                        focusedContainerColor = Color(0xFFFAFAFA), unfocusedContainerColor = Color(0xFFFAFAFA)
                    ),
                    maxLines = 5
                )
                Spacer(Modifier.width(8.dp))
                // Send button
                val canSend = (messageText.isNotBlank() || selectedImageUri != null) && !isSending && !isResolving
                Box(
                    Modifier.size(44.dp).shadow(if (canSend) 4.dp else 0.dp, CircleShape)
                        .clip(CircleShape)
                        .background(if (canSend) Brush.horizontalGradient(listOf(CC_ORANGE, CC_ORANGE_D)) else Brush.horizontalGradient(listOf(Color(0xFFBDBDBD), Color(0xFF9E9E9E)))),
                    contentAlignment = Alignment.Center
                ) {
                    IconButton(onClick = { if (canSend) scope.launch { doSend() } }, enabled = canSend) {
                        if (isSending)
                            CircularProgressIndicator(Modifier.size(20.dp), color = Color.White, strokeWidth = 2.dp)
                        else
                            Icon(Icons.Filled.Send, null, tint = Color.White, modifier = Modifier.size(20.dp))
                    }
                }
            }
        }
    }
}

// ── Message Bubble ────────────────────────────────────────────────────────────
@Composable
@OptIn(ExperimentalFoundationApi::class)
private fun CCBubble(
    msg: ChatMessage,
    isOnline: Boolean = false,
    onReply: (ChatMessage) -> Unit = {},
    onDelete: (ChatMessage) -> Unit = {},
    onImageClick: (String, String?) -> Unit = { _, _ -> }
) {
    val sentBg = Brush.linearGradient(listOf(Color(0xFFE65100), Color(0xFFBF360C)))
    if (msg.messageType == "deleted") {
        Text("🚫 This message was deleted", fontSize = 13.sp, color = if (msg.isMine) Color.White.copy(0.6f) else Color(0xFF9E9E9E), fontStyle = androidx.compose.ui.text.font.FontStyle.Italic)
        return
    }
    val textClr = if (msg.isMine) Color.White else Color(0xFF1A1A1A)
    val timeClr = if (msg.isMine) Color.White.copy(0.65f) else Color(0xFF9E9E9E)
    val shape = if (msg.isMine)
        RoundedCornerShape(topStart = 18.dp, topEnd = 4.dp, bottomEnd = 18.dp, bottomStart = 18.dp)
    else
        RoundedCornerShape(topStart = 4.dp, topEnd = 18.dp, bottomEnd = 18.dp, bottomStart = 18.dp)

    var offsetX by remember { mutableFloatStateOf(0f) }
    val animOffset by animateFloatAsState(
        targetValue = offsetX,
        animationSpec = spring(dampingRatio = 0.6f, stiffness = 400f),
        label = "swipe"
    )

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(
                start = if (msg.isMine) 56.dp else 0.dp,
                end = if (msg.isMine) 0.dp else 56.dp
            )
            .offset { IntOffset(animOffset.toInt(), 0) }
            .pointerInput(Unit) {
                detectHorizontalDragGestures(
                    onDragEnd = {
                        if (offsetX > 80f || offsetX < -80f) onReply(msg)
                        offsetX = 0f
                    },
                    onDragCancel = { offsetX = 0f }
                ) { _, dragAmount ->
                    offsetX = (offsetX + dragAmount).coerceIn(-120f, 120f)
                }
            },
        horizontalArrangement = if (msg.isMine) Arrangement.End else Arrangement.Start
    ) {
        if (msg.isMine) {
            Box(
                Modifier.shadow(2.dp, shape).clip(shape).background(sentBg)
                    .combinedClickable(onLongClick = { onDelete(msg) }, onClick = {})
                    .padding(horizontal = 12.dp, vertical = 8.dp).widthIn(min = 60.dp, max = 270.dp)
            ) {
                CCBubbleContent(msg, textClr, timeClr, showTick = true, isOnline = isOnline, onImageClick = onImageClick)
            }
        } else {
            Surface(
                shape = shape, color = CC_WHITE, shadowElevation = 1.dp,
                border = androidx.compose.foundation.BorderStroke(0.5.dp, Color(0xFFEEEEEE)),
                modifier = Modifier.widthIn(min = 60.dp, max = 270.dp)
                    .combinedClickable(onLongClick = { onDelete(msg) }, onClick = {})
            ) {
                Box(Modifier.padding(horizontal = 12.dp, vertical = 8.dp)) {
                    CCBubbleContent(msg, textClr, timeClr, showTick = false, isOnline = isOnline, onImageClick = onImageClick)
                }
            }
        }
    }
}

// ── Bubble Content ─────────────────────────────────────────────────────────────
@Composable
private fun CCBubbleContent(
    msg: ChatMessage,
    textColor: Color,
    timeColor: Color,
    showTick: Boolean,
    isOnline: Boolean = false,
    onImageClick: (String, String?) -> Unit = { _, _ -> }
) {
    Column {
        // Deleted message
        if (msg.messageType == "deleted" || msg.content == com.example.onboardingui.network.LocaleManager.t("this_message_deleted")) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Icon(Icons.Filled.Block, null, tint = if (msg.isMine) Color.White.copy(0.6f) else Color(0xFF9E9E9E), modifier = Modifier.size(14.dp))
                Text(
                    com.example.onboardingui.network.LocaleManager.t("this_message_deleted"),
                    color = if (msg.isMine) Color.White.copy(0.7f) else Color(0xFF9E9E9E),
                    fontSize = 13.sp,
                    fontStyle = androidx.compose.ui.text.font.FontStyle.Italic
                )
            }
            Spacer(Modifier.height(3.dp))
            Text(ccMsgTime(msg.createdAt), fontSize = 10.sp, color = if (msg.isMine) Color.White.copy(0.6f) else Color(0xFF9E9E9E), modifier = Modifier.align(Alignment.End))
            return
        }

        // Reply quote
        if (!msg.replyToContent.isNullOrEmpty()) {
            Row(
                Modifier.widthIn(max = 240.dp).clip(RoundedCornerShape(8.dp))
                    .background(if (msg.isMine) Color.White.copy(0.18f) else Color(0xFFF5F5F5))
                    .padding(horizontal = 8.dp, vertical = 5.dp).padding(bottom = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Box(Modifier.width(3.dp).height(32.dp).background(if (msg.isMine) Color.White else CC_ORANGE, RoundedCornerShape(2.dp)))
                Column {
                    Text(msg.replyToSender ?: "", fontSize = 10.sp,
                        color = if (msg.isMine) Color.White.copy(0.85f) else CC_ORANGE, fontWeight = FontWeight.SemiBold)
                    Text(
                        if (msg.replyToContent == "[Image]") "📷 Image" else msg.replyToContent!!,
                        fontSize = 11.sp, color = if (msg.isMine) Color.White.copy(0.7f) else Color(0xFF757575),
                        maxLines = 1, overflow = TextOverflow.Ellipsis
                    )
                }
            }
            Spacer(Modifier.height(4.dp))
        }

        when (msg.messageType) {
            "order_ref" -> {
                Row(
                    Modifier.widthIn(max = 240.dp).clip(RoundedCornerShape(8.dp))
                        .background(if (msg.isMine) Color.White.copy(0.15f) else CC_ORANGE_L)
                        .padding(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    if (!msg.productImageUrl.isNullOrEmpty())
                        AsyncImage(model = msg.productImageUrl, contentDescription = null, modifier = Modifier.size(44.dp).clip(RoundedCornerShape(6.dp)))
                    else
                        Box(Modifier.size(44.dp).clip(RoundedCornerShape(6.dp)).background(CC_ORANGE_L), Alignment.Center) {
                            Icon(Icons.Filled.ShoppingCart, null, tint = CC_ORANGE, modifier = Modifier.size(22.dp))
                        }
                    Column(Modifier.weight(1f)) {
                        Text(com.example.onboardingui.network.LocaleManager.t("order_reference"), fontSize = 10.sp, color = if (msg.isMine) Color.White.copy(0.7f) else CC_ORANGE, fontWeight = FontWeight.SemiBold)
                        if (!msg.orderRefId.isNullOrEmpty())
                            Text("#${msg.orderRefId.take(8).uppercase()}", fontSize = 13.sp, color = if (msg.isMine) Color.White else Color(0xFF1A1A1A), fontWeight = FontWeight.Bold)
                        if (!msg.orderRefStatus.isNullOrEmpty())
                            Text(msg.orderRefStatus.replaceFirstChar { it.uppercase() }, fontSize = 11.sp, color = if (msg.isMine) Color.White.copy(0.85f) else CC_GREEN, fontWeight = FontWeight.SemiBold)
                    }
                }
                if (msg.content.isNotEmpty()) {
                    Spacer(Modifier.height(6.dp))
                    HorizontalDivider(color = if (msg.isMine) Color.White.copy(0.2f) else Color(0xFFEEEEEE), thickness = 0.5.dp)
                    Spacer(Modifier.height(6.dp))
                    Text(msg.content, color = textColor, fontSize = 14.sp, lineHeight = 20.sp)
                }
            }
            "product" -> if (msg.productTitle != null) {
                Row(
                    Modifier.widthIn(max = 240.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    if (!msg.productImageUrl.isNullOrEmpty())
                        AsyncImage(model = msg.productImageUrl, contentDescription = null, modifier = Modifier.size(52.dp).clip(RoundedCornerShape(8.dp)))
                    else
                        Box(Modifier.size(52.dp).clip(RoundedCornerShape(8.dp)).background(CC_ORANGE_L), Alignment.Center) {
                            Icon(Icons.Filled.ShoppingBag, null, tint = CC_ORANGE, modifier = Modifier.size(24.dp))
                        }
                    Column(Modifier.weight(1f)) {
                        Text(com.example.onboardingui.network.LocaleManager.t("product_inquiry"), fontSize = 10.sp, color = if (msg.isMine) Color.White.copy(0.7f) else CC_ORANGE, fontWeight = FontWeight.SemiBold)
                        Text(msg.productTitle, fontSize = 13.sp, color = textColor, fontWeight = FontWeight.Bold, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        if (!msg.productPrice.isNullOrEmpty() && msg.productPrice.isNotBlank()) {
                            Text("Rs. ${msg.productPrice}", fontSize = 11.sp, color = if (msg.isMine) Color.White.copy(0.85f) else CC_GREEN, fontWeight = FontWeight.SemiBold)
                        }
                    }
                }
                if (msg.content.isNotEmpty()) {
                    Spacer(Modifier.height(6.dp))
                    HorizontalDivider(color = if (msg.isMine) Color.White.copy(0.2f) else Color(0xFFEEEEEE), thickness = 0.5.dp)
                    Spacer(Modifier.height(6.dp))
                    Text(msg.content, color = textColor, fontSize = 14.sp, lineHeight = 20.sp)
                }
            }
            "image" -> if (msg.imageUrl != null) {
                val isFilenameOnly = msg.content.endsWith(".jpg") || msg.content.endsWith(".png") || msg.content.endsWith(".jpeg") || msg.content == "[Image]" || msg.content.isEmpty()
                val caption = if (isFilenameOnly) null else msg.content.ifEmpty { null }
                AsyncImage(
                    model = msg.imageUrl, contentDescription = null, contentScale = ContentScale.Crop,
                    modifier = Modifier.widthIn(max = 220.dp).heightIn(max = 220.dp)
                        .clip(RoundedCornerShape(10.dp)).clickable { onImageClick(msg.imageUrl, caption) }
                )
                if (!caption.isNullOrEmpty()) {
                    Spacer(Modifier.height(4.dp))
                    Text(caption, color = textColor, fontSize = 13.sp)
                }
            }
            else -> Text(msg.content, color = textColor, fontSize = 14.sp, lineHeight = 20.sp)
        }

        // Time + read tick
        Spacer(Modifier.height(3.dp))
        Row(modifier = Modifier.align(Alignment.End), verticalAlignment = Alignment.CenterVertically) {
            Text(ccMsgTime(msg.createdAt), fontSize = 10.sp, color = timeColor)
            if (showTick) {
                Spacer(Modifier.width(3.dp))
                Icon(
                    if (msg.isRead || isOnline) Icons.Filled.DoneAll else Icons.Filled.Done,
                    null,
                    tint = if (msg.isRead) Color(0xFF64B5F6) else Color.White.copy(0.55f),
                    modifier = Modifier.size(13.dp)
                )
            }
        }
    }
}
