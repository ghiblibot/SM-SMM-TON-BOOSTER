# SM Team Deposit Gateway (Android prototype)

This is a native Android notification-monitoring prototype. It requests Android Notification Access through the system settings screen and locally filters notifications from the configured payment-app package IDs.

## Important current limitation

This prototype does **not** send notification contents to a server, does not verify payments, and does not auto-credit balances. Production auto-deposit requires a secure authenticated backend endpoint plus authoritative transaction verification. Notification text alone is not proof of payment and can be spoofed or duplicated.

## Build

Open this `android/` folder in Android Studio and build the `app` debug variant. Package: `com.smteam.depositgateway`.

The notification listener has an explicit allow-list only: bKash (`com.bKash.customerapp`), Nagad (`com.konasl.nagad`), Rocket (`com.dbbl.mbs.apps.main`), Upay (`bd.com.upay.customer`), Binance (`com.binance.dev`), and Bybit (`com.bybit.app`). All other package notifications are ignored. These IDs should still be checked against the user's installed app versions before release.
