package com.example.onboardingui.network
import com.example.onboardingui.AppConfig

import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

object LocaleManager {
    private val BASE_URL get() = AppConfig.BASE_URL

    var translations by mutableStateOf<Map<String, String>>(emptyMap())
        private set

    fun t(key: String): String = translations[key] ?: key

    suspend fun load(lang: String) {
        withContext(Dispatchers.IO) {
            try {
                val c = URL("$BASE_URL/api/v1/auth/locale/$lang/").openConnection() as HttpURLConnection
                c.connectTimeout = 8000; c.readTimeout = 8000
                if (c.responseCode == 200) {
                    val json = JSONObject(c.inputStream.bufferedReader().readText())
                    val data = json.optJSONObject("data")?.optJSONObject("translations")
                    if (data != null) {
                        val map = mutableMapOf<String, String>()
                        data.keys().forEach { k -> map[k] = data.getString(k) }
                        translations = map
                    }
                }
            } catch (e: Exception) { e.printStackTrace() }
        }
    }
}
