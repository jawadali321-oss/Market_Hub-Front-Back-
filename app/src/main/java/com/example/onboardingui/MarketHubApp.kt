package com.example.onboardingui

import android.app.Application
import coil.Coil
import coil.ImageLoader
import okhttp3.OkHttpClient

class MarketHubApp : Application() {
    override fun onCreate() {
        super.onCreate()
        Coil.setImageLoader(
            ImageLoader.Builder(this)
                .okHttpClient(OkHttpClient.Builder().build())
                .crossfade(true)
                .build()
        )
    }
}
