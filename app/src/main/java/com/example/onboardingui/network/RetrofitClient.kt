package com.example.onboardingui.network
import com.example.onboardingui.AppConfig

import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import java.util.concurrent.TimeUnit

object RetrofitClient {
    private val BASE_URL = "${AppConfig.BASE_URL}/api/v1/"

    private val logging = HttpLoggingInterceptor().apply {
        level = HttpLoggingInterceptor.Level.BODY
    }

    private val client = OkHttpClient.Builder()
            .authenticator { _, response ->
                if (response.priorResponse?.priorResponse != null) return@authenticator null
                val refresh = TokenManager.getRefreshToken() ?: return@authenticator null
                try {
                    val conn = java.net.URL("${AppConfig.BASE_URL}/api/v1/auth/token/refresh/").openConnection() as java.net.HttpURLConnection
                    conn.requestMethod = "POST"
                    conn.setRequestProperty("Content-Type", "application/json")
                    conn.doOutput = true
                    conn.outputStream.write("""{"refresh":"$refresh"}""".toByteArray())
                    if (conn.responseCode == 200) {
                        val json = org.json.JSONObject(conn.inputStream.bufferedReader().readText())
                        val newAccess  = json.optString("access")
                        val newRefresh = json.optString("refresh")
                        if (newAccess.isNotEmpty()) {
                            TokenManager.saveToken(newAccess)
                            if (newRefresh.isNotEmpty()) TokenManager.saveRefreshToken(newRefresh)
                            return@authenticator response.request.newBuilder()
                                .header("Authorization", "Bearer $newAccess")
                                .build()
                        }
                    }
                } catch (e: Exception) { }
                TokenManager.clear()
                null
            }
        .addInterceptor(logging)
        .addInterceptor { chain ->
            val request = chain.request()
            val publicPaths = listOf("auth/register", "auth/login", "auth/verify", "auth/forgot", "auth/reset", "products/", "admin/banners")
            val isPublic = publicPaths.any { request.url.toString().contains(it) }
            val token = TokenManager.getToken()
            val req = if (token != null && !isPublic) {
                request.newBuilder()
                    .addHeader("Authorization", "Bearer $token")
                    .addHeader("ngrok-skip-browser-warning", "true")
                    .build()
            } else request
            chain.proceed(req)
        }
        .connectTimeout(30, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()

    val api: ApiService by lazy {
        Retrofit.Builder()
            .baseUrl(BASE_URL)
            .client(client)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(ApiService::class.java)
    }
}
