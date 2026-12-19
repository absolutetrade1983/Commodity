import os
import streamlit as st


def get_secret(name, default=""):
    try:
        value = st.secrets.get(name, None)
        if value not in (None, ""):
            return str(value).strip()
    except Exception:
        pass

    return os.getenv(name, default).strip()


# FYERS API
FYERS_APP_ID = get_secret("FYERS_APP_ID")
FYERS_SECRET_KEY = get_secret("FYERS_SECRET_KEY")
FYERS_AUTH_CODE = get_secret("FYERS_AUTH_CODE")

# FYERS MCX symbols (optional overrides)
FYERS_CRUDEOIL_SYMBOL = get_secret("FYERS_CRUDEOIL_SYMBOL")
FYERS_CRUDEOILM_SYMBOL = get_secret("FYERS_CRUDEOILM_SYMBOL")

# NVIDIA API
NVIDIA_API_KEY = get_secret("NVIDIA_API_KEY")

# Current NVIDIA NIM model
NVIDIA_MODEL = get_secret(
    "NVIDIA_MODEL",
    "nvidia/nemotron-3.5-super-vl-120b-a12b"
)
