package com.example.onboardingui.ui.screens

import com.example.onboardingui.network.AccessibilityManager
import com.example.onboardingui.AppConfig
import com.example.onboardingui.network.TokenManager
import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Chat
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.*

private val CI_ORANGE   = Color(0xFFE65100)
private val CI_ORANGE_D = Color(0xFFBF360C)
private val CI_ORANGE_M = Color(0xFFFF8F00)
private val CI_ORANGE_L = Color(0xFFFFF3E0)
private val CI_BG       = Color(0xFFF2F2F2)

private data class ConversationItem(
    val id: String, val otherUserName: String, val otherUserId: String = "",
    val lastMessage: String = "", val lastMessageTime: String = "",
    val lastMessageType: String = "text", val unreadCount: Int = 0,
    val isOnline: Boolean = false, val isArchived: Boolean = false,
    val avatarColor: Color = Color(0xFF9E9E9E)
)

private val avatarColors = listOf(
    Color(0xFFE65100), Color(0xFF1565C0), Color(0xFF2E7D32), Color(0xFF6A1B9A),
    Color(0xFF00695C), Color(0xFFAD1457), Color(0xFF4527A0), Color(0xFF00838F)
)
private fun avatarColor(name: String) = avatarColors[(name.hashCode() and 0x7FFFFFFF) % avatarColors.size]

private fun fmtMsgTime(iso: String): String {
    return try {
        val fmts = listOf("yyyy-MM-dd'T'HH:mm:ss.SSSSSS'Z'","yyyy-MM-dd'T'HH:mm:ss'Z'","yyyy-MM-dd'T'HH:mm:ss.SSS'Z'")
        var d: Date? = null
        for (f in fmts) { try { val s = SimpleDateFormat(f, Locale.getDefault()).also { it.timeZone = TimeZone.getTimeZone("UTC") }; d = s.parse(iso); if (d != null) break } catch (_: Exception) {} }
        if (d == null) return ""
        val diff = (Date().time - d.time) / 1000
        when {
            diff < 60      -> com.example.onboardingui.network.LocaleManager.t("just_now")
            diff < 3600    -> "${diff/60}m"
            diff < 86400   -> SimpleDateFormat("h:mm a", Locale.getDefault()).also { it.timeZone = TimeZone.getDefault() }.format(d)
            diff < 172800  -> com.example.onboardingui.network.LocaleManager.t("yesterday")
            diff < 604800  -> SimpleDateFormat("EEE", Locale.getDefault()).format(d)
            else           -> SimpleDateFormat("MMM d", Locale.getDefault()).format(d)
        }
    } catch (_: Exception) { "" }
}

private fun lastMsgPreview(msg: String, type: String): String = when (type) {
    "image" -> "📷 Photo"; "product" -> "🛍️ Product"; "order" -> "📦 Order"; else -> msg
}

private suspend fun fetchConversations(token: String): List<ConversationItem> = withContext(Dispatchers.IO) {
    try {
        val c = URL("${AppConfig.BASE_URL}/api/v1/chat/conversations/").openConnection() as HttpURLConnection
        c.setRequestProperty("Authorization", "Bearer $token"); c.connectTimeout = 8000; c.readTimeout = 8000
        if (c.responseCode == 200) {
            val body = c.inputStream.bufferedReader().readText()
            val arr: JSONArray = run {
                val trimmed = body.trim()
                when {
                    trimmed.startsWith("[") -> JSONArray(trimmed)
                    else -> {
                        val r = JSONObject(trimmed)
                        val d = r.opt("data")
                        when {
                            d is JSONArray -> d
                            d is JSONObject -> d.optJSONArray("results") ?: JSONArray()
                            else -> r.optJSONArray("results") ?: JSONArray()
                        }
                    }
                }
            }
            val list = mutableListOf<ConversationItem>()
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                val other = o.optJSONObject("other_user")
                val name = other?.optString("name")?.takeIf { it.isNotEmpty() }
                    ?: other?.optString("full_name")?.takeIf { it.isNotEmpty() }
                    ?: other?.optString("email") ?: com.example.onboardingui.network.LocaleManager.t("unknown")
                val isOnline = other?.optBoolean("is_online", false) ?: false
                list.add(ConversationItem(
                    id = o.optString("id"),
                    otherUserName = name,
                    otherUserId = other?.optString("id") ?: "",
                    lastMessage = o.optString("last_message", ""),
                    lastMessageTime = o.optString("last_message_at", ""),
                    lastMessageType = "text",
                    unreadCount = o.optInt("unread_count", 0),
                    isOnline = isOnline,
                    isArchived = o.optBoolean("is_archived", false),
                    avatarColor = avatarColor(name)
                ))
            }
            list
        } else emptyList()
    } catch (_: Exception) { emptyList() }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChatInboxScreen(
    onBack: () -> Unit = {},
    onConversationClick: (conversationId: String, otherUserName: String, isArchived: Boolean) -> Unit = { _, _, _ -> }
) {
    val token = remember { TokenManager.getToken() ?: "" }
    val scope = rememberCoroutineScope()
    var conversations by remember { mutableStateOf<List<ConversationItem>>(emptyList()) }
    var loading       by remember { mutableStateOf(true) }
    var refreshing    by remember { mutableStateOf(false) }
    var showArchived  by remember { mutableStateOf(false) }
    var searchQuery   by remember { mutableStateOf("") }
    var showSearch    by remember { mutableStateOf(false) }

    val active   = remember(conversations, searchQuery) { conversations.filter { !it.isArchived }.filter { if (searchQuery.isBlank()) true else it.otherUserName.contains(searchQuery, true) || it.lastMessage.contains(searchQuery, true) } }
    val archived = remember(conversations, searchQuery) { conversations.filter { it.isArchived }.filter { if (searchQuery.isBlank()) true else it.otherUserName.contains(searchQuery, true) || it.lastMessage.contains(searchQuery, true) } }
    val totalUnread   = remember(conversations) { conversations.filter { !it.isArchived }.sumOf { it.unreadCount } }
    val archivedCount = remember(conversations) { conversations.count { it.isArchived } }

    suspend fun load() { conversations = fetchConversations(token); loading = false }
    LaunchedEffect(token) { load() }
    LaunchedEffect(Unit) { while (true) { delay(10000); if (!loading && !refreshing) conversations = fetchConversations(token) } }

    Column(Modifier.fillMaxSize().background(CI_BG)) {
        Box(
            Modifier.fillMaxWidth()
                .background(Brush.horizontalGradient(listOf(CI_ORANGE_D, CI_ORANGE, CI_ORANGE_M)))
                .statusBarsPadding().padding(horizontal = 4.dp, vertical = 8.dp)
        ) {
            AnimatedContent(targetState = showSearch, transitionSpec = { fadeIn(tween(200)) togetherWith fadeOut(tween(200)) }, label = "search") { inSearch ->
                if (inSearch) {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        IconButton(onClick = { showSearch = false; searchQuery = "" }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null, tint = Color.White) }
                        TextField(value = searchQuery, onValueChange = { searchQuery = it },
                            placeholder = { Text(com.example.onboardingui.network.LocaleManager.t("search_conversations"), color = Color.White.copy(0.7f), fontSize = 15.sp) },
                            singleLine = true,
                            colors = TextFieldDefaults.colors(focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent,
                                focusedTextColor = Color.White, unfocusedTextColor = Color.White, cursorColor = Color.White,
                                focusedIndicatorColor = Color.White.copy(0.5f), unfocusedIndicatorColor = Color.Transparent),
                            modifier = Modifier.weight(1f))
                        if (searchQuery.isNotEmpty()) IconButton(onClick = { searchQuery = "" }) { Icon(Icons.Filled.Close, null, tint = Color.White) }
                    }
                } else {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        IconButton(onClick = if (showArchived) {{ showArchived = false }} else onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null, tint = Color.White) }
                        Text(if (showArchived) com.example.onboardingui.network.LocaleManager.t("archived_chats") else "Messages", fontWeight = FontWeight.Bold,
                            fontSize = (20f * AccessibilityManager.fontSizeMultiplier).sp, color = Color.White, modifier = Modifier.weight(1f))
                        if (!showArchived && totalUnread > 0) {
                            Box(Modifier.padding(end = 4.dp).size(22.dp).clip(CircleShape).background(Color.White), contentAlignment = Alignment.Center) {
                                Text("$totalUnread", color = CI_ORANGE, fontSize = 11.sp, fontWeight = FontWeight.ExtraBold)
                            }
                        }
                        IconButton(onClick = { showSearch = true }) { Icon(Icons.Filled.Search, null, tint = Color.White) }
                    }
                }
            }
        }

        if (loading) {
            Box(Modifier.fillMaxSize(), Alignment.Center) { CircularProgressIndicator(color = CI_ORANGE, strokeWidth = 2.dp) }
        } else {
            PullToRefreshBox(isRefreshing = refreshing, onRefresh = { scope.launch { refreshing = true; load(); refreshing = false } }, modifier = Modifier.fillMaxSize()) {
                AnimatedContent(targetState = showArchived, transitionSpec = {
                    if (targetState) slideInHorizontally(tween(300)) { it } + fadeIn(tween(300)) togetherWith slideOutHorizontally(tween(300)) { -it } + fadeOut(tween(300))
                    else slideInHorizontally(tween(300)) { -it } + fadeIn(tween(300)) togetherWith slideOutHorizontally(tween(300)) { it } + fadeOut(tween(300))
                }, label = "inbox_anim") { inArchive ->
                    val list = if (inArchive) archived else active
                    LazyColumn(Modifier.fillMaxSize()) {
                        item {
                            Text(if (list.isEmpty()) "" else "${list.size} conversation${if (list.size != 1) "s" else ""}",
                                color = Color(0xFF9E9E9E), fontSize = 12.sp, fontWeight = FontWeight.Medium,
                                modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp))
                        }
                        if (!inArchive && archivedCount > 0) {
                            item {
                                Card(modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 2.dp).clickable { showArchived = true },
                                    shape = RoundedCornerShape(16.dp), elevation = CardDefaults.cardElevation(2.dp),
                                    colors = CardDefaults.cardColors(containerColor = Color.White)) {
                                    Row(modifier = Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                        Box(Modifier.size(52.dp).clip(RoundedCornerShape(12.dp)).background(CI_ORANGE_L), contentAlignment = Alignment.Center) {
                                            Icon(Icons.Filled.Archive, null, tint = CI_ORANGE, modifier = Modifier.size(28.dp))
                                        }
                                        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                            Text(com.example.onboardingui.network.LocaleManager.t("archived"), fontWeight = FontWeight.SemiBold, fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp, color = Color(0xFF1A1A1A))
                                            Text("$archivedCount archived conversation${if (archivedCount != 1) "s" else ""}", color = Color(0xFF9E9E9E), fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp)
                                        }
                                        Icon(Icons.Filled.ChevronRight, null, tint = Color(0xFFCCCCCC))
                                    }
                                }
                                Spacer(Modifier.height(4.dp))
                            }
                        }
                        if (list.isEmpty()) {
                            item {
                                Box(Modifier.fillMaxWidth().height(300.dp), Alignment.Center) {
                                    Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Icon(if (inArchive) Icons.Filled.Archive else Icons.AutoMirrored.Filled.Chat, null, Modifier.size(72.dp), tint = Color(0xFFCCCCCC))
                                        Text(if (searchQuery.isNotEmpty()) "No results for \"$searchQuery\"" else if (inArchive) com.example.onboardingui.network.LocaleManager.t("no_archived") else com.example.onboardingui.network.LocaleManager.t("no_conversations"),
                                            color = Color(0xFF9E9E9E), fontSize = (15f * AccessibilityManager.fontSizeMultiplier).sp)
                                        Text(if (inArchive) com.example.onboardingui.network.LocaleManager.t("archived_chats_appear") else com.example.onboardingui.network.LocaleManager.t("start_chat"), color = Color(0xFFBBBBBB), fontSize = 13.sp)
                                    }
                                }
                            }
                        } else {
                            itemsIndexed(list, key = { _, c -> c.id }) { index, conv ->
                                ConversationCard(conv = conv, onClick = { onConversationClick(conv.id, conv.otherUserName, conv.isArchived) })
                                Spacer(Modifier.height(4.dp))
                            }
                            item { Spacer(Modifier.height(16.dp)) }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ConversationCard(conv: ConversationItem, onClick: () -> Unit) {
    Card(modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 2.dp)
        .then(if (conv.unreadCount > 0) Modifier.border(BorderStroke(2.dp, CI_ORANGE.copy(alpha = 0.4f)), RoundedCornerShape(16.dp)) else Modifier)
        .clickable { onClick() },
        shape = RoundedCornerShape(16.dp), elevation = CardDefaults.cardElevation(2.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White)) {
        Row(modifier = Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.size(52.dp)) {
                Box(Modifier.size(52.dp).clip(RoundedCornerShape(12.dp)).background(conv.avatarColor), contentAlignment = Alignment.Center) {
                    Text(conv.otherUserName.firstOrNull()?.uppercaseChar()?.toString() ?: "?", color = Color.White, fontWeight = FontWeight.ExtraBold, fontSize = 22.sp)
                }
                if (conv.isOnline) {
                    Box(Modifier.size(14.dp).align(Alignment.BottomEnd).clip(CircleShape).background(Color.White), contentAlignment = Alignment.Center) {
                        Box(Modifier.size(10.dp).clip(CircleShape).background(Color(0xFF4CAF50)))
                    }
                }
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(conv.otherUserName, fontWeight = if (conv.unreadCount > 0) FontWeight.ExtraBold else FontWeight.SemiBold,
                    fontSize = (14f * AccessibilityManager.fontSizeMultiplier).sp,
                    color = if (conv.unreadCount > 0) Color(0xFF1A1A1A) else Color(0xFF3D3D3D), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(lastMsgPreview(conv.lastMessage, conv.lastMessageType),
                    color = if (conv.unreadCount > 0) Color(0xFF212121) else Color(0xFF757575),
                    fontSize = (13f * AccessibilityManager.fontSizeMultiplier).sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    fontWeight = if (conv.unreadCount > 0) FontWeight.Medium else FontWeight.Normal)
                if (conv.isOnline) Text(com.example.onboardingui.network.LocaleManager.t("online"), color = Color(0xFF4CAF50), fontSize = 11.sp, fontWeight = FontWeight.Medium)
            }
            Column(horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(fmtMsgTime(conv.lastMessageTime), color = if (conv.unreadCount > 0) CI_ORANGE else Color(0xFF9E9E9E),
                    fontSize = 12.sp, fontWeight = if (conv.unreadCount > 0) FontWeight.Bold else FontWeight.Normal)
                if (conv.unreadCount > 0) {
                    Box(Modifier.size(20.dp).clip(CircleShape).background(CI_ORANGE), contentAlignment = Alignment.Center) {
                        Text(if (conv.unreadCount > 9) "9+" else "${conv.unreadCount}", color = Color.White, fontSize = 10.sp, fontWeight = FontWeight.ExtraBold)
                    }
                } else Box(Modifier.size(8.dp))
            }
        }
    }
}
