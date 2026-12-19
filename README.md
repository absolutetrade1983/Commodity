# COMMODEX

Streamlit dashboard for read-only MCX Crude Oil and Crude Oil Mini market analysis.

## Streamlit Cloud

- Repository: `absolutetrade1983/Commodity`
- Branch: `main`
- Main file path: `app.py`

Add these values under **App settings → Secrets** (do not commit them to GitHub):

```toml
FYERS_APP_ID = "your_fyers_app_id"
FYERS_SECRET_KEY = "your_fyers_secret_key"
FYERS_AUTH_CODE = "your_current_fyers_auth_code"
NVIDIA_API_KEY = "your_nvidia_api_key"
NVIDIA_MODEL = "meta/llama-3.3-70b-instruct"
```

Optional exact FYERS symbol overrides:

```toml
FYERS_CRUDEOIL_SYMBOL = "MCX:YOUR_EXACT_CRUDEOIL_FUT_SYMBOL"
FYERS_CRUDEOILM_SYMBOL = "MCX:YOUR_EXACT_CRUDEOILM_FUT_SYMBOL"
```

The FYERS auth code is exchanged by the app for a short-lived access token. Auth codes expire and may need to be regenerated according to FYERS' authentication rules.

## Important market-data note

FYERS MCX symbols used here are futures contracts. The app labels the quote as the latest traded futures price; it does **not** claim this is a physical spot-market quote. Entry/SL/targets are technical reference levels, not guaranteed trade calls.

This app does not place orders.
