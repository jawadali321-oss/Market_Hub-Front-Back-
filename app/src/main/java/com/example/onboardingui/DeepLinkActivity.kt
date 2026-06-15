package com.example.onboardingui

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import com.example.onboardingui.network.TokenManager

class DeepLinkActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val data = intent?.data
        if (data != null && data.scheme == "onboardingui" && data.host == "login") {
            val accessToken = data.getQueryParameter("access_token") ?: ""
            val role = data.getQueryParameter("role") ?: "buyer"
            if (accessToken.isNotEmpty()) {
                TokenManager.saveToken(accessToken)
                val i = Intent(this, MainActivity::class.java)
                i.flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK
                i.putExtra("role", role)
                startActivity(i)
            }
        }
        finish()
    }
}
