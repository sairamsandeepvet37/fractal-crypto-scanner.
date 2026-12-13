# Fractal Crypto Scanner

A local, read-only multi-exchange screener for spot and perpetual markets.

## Implemented C2 rule (assumption)
- Bullish: the last fully closed candle's low is below the preceding candle's low, and it closes back above the preceding low.
- Bearish: the last fully closed candle's high is above the preceding candle's high, and it closes back below the preceding high.

This interprets C2 as a one-candle liquidity sweep/reclaim. It is not a full multi-candle fractal engine. Confirm this matches your exact C1/C2/C3 definition before using it for decisions.

## Exchanges and coverage
- Binance: USDT spot and USDT-margined perpetuals.
- OKX: USDT spot and USDT-margined swaps.
- Bybit: USDT spot and linear contracts.
- Kraken: spot via public OHLC endpoint. Kraken derivatives are not included in this starter.
- Coinbase: Coinbase Exchange USD spot via public candles. Coinbase International derivatives are not included in this starter.

Some venues expose only selected products in a region. API rate limits and CORS are handled server-side. This starter uses public endpoints and no API keys.

## Run locally
Requires Python 3.10+.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```
Open http://127.0.0.1:8000

## Notes
- This is a prototype, not a hosted public website. Deploy the FastAPI app to a server to make it accessible on the internet.
- Public endpoints may change, throttle requests, or reject requests. The scanner reports connection errors in the server console.
- No exchange credentials, trading permissions, order placement, or portfolio access are used.
- Always verify a signal on the exchange chart. This is informational software, not investment advice.


## Android / iPhone installation (PWA)
The project now includes a web app manifest, install icons, and a service worker.
1. Deploy the app to a public HTTPS address (PWA installation requires HTTPS; localhost is allowed for development).
2. Open that HTTPS address in Chrome on Android.
3. Use the browser's **Install app** or **Add to Home screen** option. If the browser exposes the in-page **Install app** button, use it.
4. Launch Fractal Scanner from the new home-screen icon.

The cached interface shell can reopen offline, but live exchange scans require an internet connection and a running backend. The PWA is a website install, not a native APK.
