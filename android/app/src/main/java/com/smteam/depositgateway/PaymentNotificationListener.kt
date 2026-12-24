package com.smteam.depositgateway

import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification

class PaymentNotificationListener : NotificationListenerService() {
    private val allowed = mapOf(
        "com.bKash.customerapp" to "bKash",
        "com.konasl.nagad" to "Nagad",
        "com.dbbl.mbs.apps.main" to "Rocket",
        "bd.com.upay.customer" to "Upay",
        "com.binance.dev" to "Binance",
        "com.bybit.app" to "Bybit"
    )

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        val appName = allowed[sbn.packageName] ?: return
        val prefs = getSharedPreferences("gateway", MODE_PRIVATE)
        if (!prefs.getBoolean(appName, true)) return

        val extras = sbn.notification.extras
        val title = extras.getCharSequence("android.title")?.toString().orEmpty()
        val text = extras.getCharSequence("android.text")?.toString().orEmpty()
        val big = extras.getCharSequence("android.bigText")?.toString().orEmpty()
        val body = listOf(title, text, big).filter { it.isNotBlank() }.distinct().joinToString(" — ")
        if (body.isBlank()) return

        // Store only the latest selected-app notification locally for the prototype UI.
        // No notification content is transmitted to any server in this prototype.
        prefs.edit().putString("last_event", "$appName: $body").apply()
    }
}
