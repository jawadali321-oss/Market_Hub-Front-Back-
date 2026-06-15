package com.example.onboardingui.network

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking

val Context.dataStore by preferencesDataStore(name = "markethub_prefs")

object TokenManager {
    private val ACCESS_TOKEN   = stringPreferencesKey("access_token")
    private val REFRESH_TOKEN  = stringPreferencesKey("refresh_token")
    private val USER_ROLE = stringPreferencesKey("user_role")
    private val USER_ID = stringPreferencesKey("user_id")
    private val LANGUAGE = stringPreferencesKey("language")
    private val FONT_SIZE = stringPreferencesKey("font_size")
    private lateinit var ctx: Context

    fun init(context: Context) { ctx = context.applicationContext }

    fun saveToken(token: String) = runBlocking {
        ctx.dataStore.edit { it[ACCESS_TOKEN] = token }
    }
    fun getToken(): String? = runBlocking {
        ctx.dataStore.data.first()[ACCESS_TOKEN]
    }
    fun saveRole(role: String) = runBlocking {
        ctx.dataStore.edit { it[USER_ROLE] = role }
    }
    fun getRole(): String? = runBlocking {
        ctx.dataStore.data.first()[USER_ROLE]
    }
    fun saveUserId(id: String) = runBlocking {
        ctx.dataStore.edit { it[USER_ID] = id }
    }
    fun getUserId(): String? = runBlocking {
        ctx.dataStore.data.first()[USER_ID]
    }
    fun saveRefreshToken(token: String) = runBlocking {
        ctx.dataStore.edit { it[REFRESH_TOKEN] = token }
    }
    fun getRefreshToken(): String? = runBlocking {
        ctx.dataStore.data.first()[REFRESH_TOKEN]
    }
    fun saveFontSize(size: String) = runBlocking {
        ctx.dataStore.edit { it[FONT_SIZE] = size }
    }
    fun getFontSize(): String = runBlocking {
        ctx.dataStore.data.first()[FONT_SIZE] ?: "normal"
    }
    fun saveLanguage(lang: String) = runBlocking {
        ctx.dataStore.edit { it[LANGUAGE] = lang }
    }
    fun getLanguage(): String = runBlocking {
        ctx.dataStore.data.first()[LANGUAGE] ?: "en"
    }
    fun clear() = runBlocking {
        ctx.dataStore.edit { it.clear() }
    }
}
