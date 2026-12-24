# SM Team Deposit Gateway — implementation notes

## Included in this change
- Separate Android app project under `android/`; the notification listener allow-lists only bKash, Nagad, Rocket, Upay, Binance and Bybit package IDs. All other packages are ignored.
- Existing checkout gains a USDT option only when the admin has configured a BEP20 wallet.
- USDT quote uses the current USD/BDT rate returned by the FX provider at quote time and stores the rate, requested BDT, calculated USDT amount, receiving address and BSC block snapshot.
- Checkout shows USDT amount and BEP20 address with copy controls; user submits TXID and screenshot.
- Admin configures the receiving wallet in the existing Website Administrator Portal.
- Backend checks BNB Smart Chain mainnet, the official BEP20 USDT token contract, successful receipt, recipient and at least 12 confirmations. The transaction must be mined after the quote block.
- Credits the lesser of requested BDT and the verified received USDT converted using the saved quote rate. TX hash uniqueness and row locking prevent duplicate credit.
- Screenshot proof is sent to configured Telegram admins.

## Important limitations before production
- The Android app currently filters and displays the six selected apps' notifications locally. It does not upload notifications or auto-credit bKash/Nagad/Rocket/Upay payments. Those require verified provider/bank integrations or an independently trusted settlement source; notification text alone is not proof.
- USDT automatic verification depends on the public BSC RPC endpoint being reachable. Set `BSC_RPC_URL` in Render to a trusted BSC mainnet RPC provider if needed. The code fails closed if the endpoint reports a chain other than BSC mainnet.
- Live FX is fetched at quote time. If the FX provider is unavailable, a new USDT quote is refused rather than using a stale fallback.
- The website admin portal requires the existing `WEB_ADMIN_USER` and `WEB_ADMIN_PASSWORD` Render environment variables.
- This PR is not deployed to production until reviewed, built and merged. Test with a small controlled transaction before enabling customer deposits.
