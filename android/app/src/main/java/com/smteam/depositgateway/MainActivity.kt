package com.smteam.depositgateway

import android.content.Intent
import android.os.Bundle
import android.provider.Settings
import android.text.TextUtils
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

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { GatewayHome(
            hasAccess = { isNotificationAccessEnabled() },
            openAccess = { startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) }
        ) }
    }

    private fun isNotificationAccessEnabled(): Boolean {
        val enabled = Settings.Secure.getString(contentResolver, "enabled_notification_listeners") ?: return false
        return TextUtils.SimpleStringSplitter(':').run {
            setString(enabled)
            any { it.equals(componentName.flattenToString(), true) }
        }
    }
}

@Composable
private fun GatewayHome(hasAccess: () -> Boolean, openAccess: () -> Unit) {
    val apps = listOf(
        "bKash" to "com.bKash.customerapp",
        "Nagad" to "com.konasl.nagad",
        "Rocket" to "com.dbbl.mbs.apps.main",
        "Upay" to "bd.com.upay.customer",
        "Binance" to "com.binance.dev",
        "Bybit" to "com.bybit.app"
    )
    var access by remember { mutableStateOf(hasAccess()) }
    val context = androidx.compose.ui.platform.LocalContext.current
    val prefs = remember { context.getSharedPreferences("gateway", 0) }
    val enabled = remember { mutableStateMapOf<String, Boolean>().apply {
        apps.forEach { (name, _) -> put(name, prefs.getBoolean(name, true)) }
    } }
    val events = remember { mutableStateListOf<String>() }
    LaunchedEffect(Unit) {
        while (true) {
            access = hasAccess()
            val stored = prefs.getString("last_event", null)
            if (stored != null && events.firstOrNull() != stored) {
                events.add(0, stored)
                while (events.size > 8) events.removeAt(events.lastIndex)
            }
            kotlinx.coroutines.delay(1500)
        }
    }

    MaterialTheme {
        Surface(color = Color(0xFFF7F8FC), modifier = Modifier.fillMaxSize()) {
            LazyColumn(contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                item {
                    Text("SM Team Deposit Gateway", style = MaterialTheme.typography.h5, color = Color(0xFF18233A))
                    Text("Notification monitor • Android", color = Color(0xFF64748B))
                }
                item {
                    Card(elevation = 3.dp, modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(16.dp)) {
                            Text(if (access) "Notification access: ON" else "Notification access: OFF",
                                color = if (access) Color(0xFF16834A) else Color(0xFFB45309))
                            Spacer(Modifier.height(8.dp))
                            Text("শুধু নিচে চালু করা পেমেন্ট অ্যাপগুলোর নোটিফিকেশন বাছাই করা হবে।")
                            Spacer(Modifier.height(12.dp))
                            Button(onClick = openAccess, modifier = Modifier.fillMaxWidth()) {
                                Text("Notification Permission দিন")
                            }
                        }
                    }
                }
                item { Text("মনিটর করার অ্যাপ", style = MaterialTheme.typography.h6) }
                items(apps) { (name, _) ->
                    Card(elevation = 1.dp, modifier = Modifier.fillMaxWidth()) {
                        Row(Modifier.padding(horizontal = 14.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text(name, modifier = Modifier.weight(1f), color = Color(0xFF18233A))
                            Switch(checked = enabled[name] == true, onCheckedChange = {
                                enabled[name] = it
                                prefs.edit().putBoolean(name, it).apply()
                            })
                        }
                    }
                }
                item {
                    Card(elevation = 1.dp, modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(16.dp)) {
                            Text("সর্বশেষ শনাক্ত নোটিফিকেশন", style = MaterialTheme.typography.h6)
                            Spacer(Modifier.height(8.dp))
                            if (events.isEmpty()) Text("এখনো কোনো নির্বাচিত পেমেন্ট নোটিফিকেশন আসেনি।", color = Color.Gray)
                            events.forEach { Text(it, color = Color(0xFF334155), modifier = Modifier.padding(vertical = 4.dp)) }
                        }
                    }
                }
                item {
                    Text("সতর্কতা: এই সংস্করণটি নোটিফিকেশন মনিটরিং প্রোটোটাইপ। এটি এখনো সার্ভারে পেমেন্ট যাচাই বা ব্যালেন্স অটো-অ্যাড করে না। ভুল নোটিফিকেশনের ভিত্তিতে টাকা যোগ করা হবে না।",
                        color = Color(0xFF9A3412), style = MaterialTheme.typography.caption)
                }
            }
        }
    }
}
