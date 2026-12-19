import os

def get_secret(name, default=""):
    try:
        import streamlit as st
        value = st.secrets.get(name, None)
        if value not in (None, ""):
            return str(value).strip()
    except Exception:
        pass
    return os.getenv(name, default).strip() if isinstance(os.getenv(name, default), str) else default

FYERS_APP_ID = get_secret("FYERS_APP_ID")
FYERS_SECRET_KEY = get_secret("FYERS_SECRET_KEY")
FYERS_AUTH_CODE = get_secret("FYERS_AUTH_CODE")
FYERS_CRUDEOIL_SYMBOL = get_secret("FYERS_CRUDEOIL_SYMBOL")
FYERS_CRUDEOILM_SYMBOL = get_secret("FYERS_CRUDEOILM_SYMBOL")
NVIDIA_API_KEY = get_secret("NVIDIA_API_KEY")
NVIDIA_MODEL = get_secret("NVIDIA_MODEL", "meta/llama-3.3-70b-instruct")
