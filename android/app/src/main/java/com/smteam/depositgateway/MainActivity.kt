package com.smteam.depositgateway

import android.app.NotificationManager
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

private data class PaymentApp(val name: String, val packageName: String)

private val supportedPaymentApps = listOf(
    PaymentApp("bKash", "com.bKash.customerapp"),
    PaymentApp("Nagad", "com.konasl.nagad"),
    PaymentApp("Rocket", "com.dbbl.mbs.apps.main"),
    PaymentApp("Upay", "bd.com.upay.customer"),
    PaymentApp("Binance", "com.binance.dev"),
    PaymentApp("Bybit", "com.bybit.app")
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val installedApps = supportedPaymentApps.filter { app ->
            try {
                packageManager.getApplicationInfo(app.packageName, 0)
                true
            } catch (_: PackageManager.NameNotFoundException) {
                false
            }
        }

        setContent {
            GatewayHome(
                installedApps = installedApps,
                hasAccess = { isNotificationAccessEnabled() },
                isListenerConnected = {
                    getSharedPreferences("gateway", MODE_PRIVATE)
                        .getBoolean("listener_connected", false)
                },
                openAccess = {
                    startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
                }
            )
        }
    }

    private fun isNotificationAccessEnabled(): Boolean {
        val listener = ComponentName(this, PaymentNotificationListener::class.java)

        // This is the authoritative Android API on API 27 and newer.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            val notificationManager = getSystemService(NotificationManager::class.java)
            return notificationManager.isNotificationListenerAccessGranted(listener)
        }

        // Compatibility fallback for Android 6.0–8.0.
        val enabledListeners = Settings.Secure.getString(
            contentResolver,
            "enabled_notification_listeners"
        ).orEmpty()

        return enabledListeners.split(':').any { flattened ->
            ComponentName.unflattenFromString(flattened) == listener
        }
    }
}

@Composable
private fun GatewayHome(
    installedApps: List<PaymentApp>,
    hasAccess: () -> Boolean,
    isListenerConnected: () -> Boolean,
    openAccess: () -> Unit
) {
    var access by remember { mutableStateOf(hasAccess()) }
    var listenerConnected by remember { mutableStateOf(isListenerConnected()) }
    val context = androidx.compose.ui.platform.LocalContext.current
    val prefs = remember { context.getSharedPreferences("gateway", 0) }
    val enabled = remember(installedApps) {
        mutableStateMapOf<String, Boolean>().apply {
            installedApps.forEach { app ->
                put(app.name, prefs.getBoolean(app.name, true))
            }
        }
    }
    val events = remember { mutableStateListOf<String>() }

    LaunchedEffect(Unit) {
        while (true) {
            access = hasAccess()
            listenerConnected = isListenerConnected()
            val stored = prefs.getString("last_event", null)
            if (stored != null && events.firstOrNull() != stored) {
                events.add(0, stored)
                while (events.size > 8) events.removeAt(events.lastIndex)
            }
            kotlinx.coroutines.delay(1000)
        }
    }

    MaterialTheme {
        Surface(color = Color(0xFFF7F8FC), modifier = Modifier.fillMaxSize()) {
            LazyColumn(
                contentPadding = PaddingValues(20.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                item {
                    Text(
                        "SM Team Deposit Gateway",
                        style = MaterialTheme.typography.h5,
                        color = Color(0xFF18233A)
                    )
                    Text("Notification monitor • Android", color = Color(0xFF64748B))
                }
                item {
                    Card(elevation = 3.dp, modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(16.dp)) {
                            Text(
                                if (access) "Notification Access: ON" else "Notification Access: OFF",
                                color = if (access) Color(0xFF16834A) else Color(0xFFB45309)
                            )
                            if (access) {
                                Spacer(Modifier.height(4.dp))
                                Text(
                                    if (listenerConnected) "Listener connected and ready"
                                    else "Access enabled; Android listener is connecting…",
                                    color = Color(0xFF64748B),
                                    style = MaterialTheme.typography.caption
                                )
                            }
                            Spacer(Modifier.height(8.dp))
                            Text(
                                "Android Settings থেকে Notification Access চালু করুন। " +
                                    "এই অ্যাপ শুধু নিচে দেখানো পেমেন্ট অ্যাপগুলোর নোটিফিকেশন বাছাই করবে।"
                            )
                            Spacer(Modifier.height(12.dp))
                            Button(onClick = openAccess, modifier = Modifier.fillMaxWidth()) {
                                Text("Android Notification Access Settings")
                            }
                        }
                    }
                }
                item { Text("ইনস্টল করা পেমেন্ট অ্যাপ", style = MaterialTheme.typography.h6) }
                if (installedApps.isEmpty()) {
                    item {
                        Text(
                            "সমর্থিত ছয়টি পেমেন্ট অ্যাপের কোনোটিই এই ফোনে ইনস্টল করা নেই।",
                            color = Color.Gray
                        )
                    }
                }
                items(installedApps, key = { it.packageName }) { app ->
                    Card(elevation = 1.dp, modifier = Modifier.fillMaxWidth()) {
                        Row(
                            Modifier.padding(horizontal = 14.dp, vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                app.name,
                                modifier = Modifier.weight(1f),
                                color = Color(0xFF18233A)
                            )
                            Switch(
                                checked = enabled[app.name] == true,
                                onCheckedChange = { checked ->
                                    enabled[app.name] = checked
                                    prefs.edit().putBoolean(app.name, checked).apply()
                                }
                            )
                        }
                    }
                }
                item {
                    Card(elevation = 1.dp, modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(16.dp)) {
                            Text("সর্বশেষ শনাক্ত নোটিফিকেশন", style = MaterialTheme.typography.h6)
                            Spacer(Modifier.height(8.dp))
                            if (events.isEmpty()) {
                                Text(
                                    "এখনো কোনো নির্বাচিত পেমেন্ট নোটিফিকেশন আসেনি।",
                                    color = Color.Gray
                                )
                            }
                            events.forEach { event ->
                                Text(
                                    event,
                                    color = Color(0xFF334155),
                                    modifier = Modifier.padding(vertical = 4.dp)
                                )
                            }
                        }
                    }
                }
                item {
                    Text(
                        "নিরাপত্তা: অন্য কোনো অ্যাপের নোটিফিকেশন নেওয়া হয় না। " +
                            "এই প্রোটোটাইপ নোটিফিকেশন দেখে নিজে থেকে পেমেন্ট নিশ্চিত বা ব্যালেন্স যোগ করে না।",
                        color = Color(0xFF9A3412),
                        style = MaterialTheme.typography.caption
                    )
                }
            }
        }
    }
}
