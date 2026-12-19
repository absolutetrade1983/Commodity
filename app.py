import streamlit as st
import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo

from config import get_secret, NVIDIA_MODEL
from core.fyers_client import FyersClient
from core.analysis import build_technical_snapshot, calculate_levels
from core.llm_client import explain_market

st.set_page_config(page_title="COMMODEX", page_icon="⬡", layout="wide")
st.title("⬡ COMMODEX")
st.caption("MCX Crude Oil • Crude Oil Mini | FYERS market data | NVIDIA AI")
st.info("Read-only market analysis. This app does not place broker orders.")

with st.sidebar:
    st.header("Connection")
    st.caption("Credentials are read from Streamlit Cloud → Settings → Secrets.")
    st.write("FYERS app ID:", "Configured" if get_secret("FYERS_APP_ID") else "Missing")
    st.write("FYERS secret:", "Configured" if get_secret("FYERS_SECRET_KEY") else "Missing")
    st.write("FYERS auth code:", "Configured" if get_secret("FYERS_AUTH_CODE") else "Missing")
    st.write("NVIDIA key:", "Configured" if get_secret("NVIDIA_API_KEY") else "Missing")
    st.divider()
    st.caption("Never paste API keys into GitHub files.")

missing = [k for k in ("FYERS_APP_ID", "FYERS_SECRET_KEY", "FYERS_AUTH_CODE") if not get_secret(k)]
if missing:
    st.warning("FYERS Secrets missing: " + ", ".join(missing))
    st.stop()

c1, c2 = st.columns(2)
with c1:
    instrument = st.selectbox("Commodity", ["CRUDEOIL", "CRUDEOILM"],
                              format_func=lambda x: "Crude Oil" if x == "CRUDEOIL" else "Crude Oil Mini")
with c2:
    timeframe = st.selectbox("Timeframe", ["5", "15"],
                             format_func=lambda x: x + " minutes")

auto = st.checkbox("Auto refresh every 60 seconds", value=False)
if auto:
    try:
        from streamlit_autorefresh import st_autorefresh
        st_autorefresh(interval=60_000, key="commodex_refresh")
    except Exception:
        st.caption("Auto-refresh package unavailable. Use Refresh data.")

if st.button("Refresh data", use_container_width=True):
    st.cache_data.clear()

@st.cache_resource(show_spinner=False)
def get_fyers_client():
    # Keep the generated FYERS session token in the running Streamlit process.
    # A fresh auth code may be needed after the app process restarts.
    return FyersClient()

@st.cache_data(ttl=45, show_spinner=False)
def load_market(symbol, tf):
    client = get_fyers_client()
    fyers_symbol = client.find_active_contract(symbol)
    candles = client.get_historical(fyers_symbol, interval=tf, days=10)
    if not candles:
        raise RuntimeError("FYERS returned no candles for " + fyers_symbol)
    frame = pd.DataFrame(candles)
    frame["time"] = pd.to_datetime(frame["timestamp"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata")
    frame = frame.set_index("time").sort_index()
    return fyers_symbol, client.get_ltp(fyers_symbol), frame

try:
    with st.spinner("Fetching MCX market data from FYERS..."):
        fyers_symbol, ltp, df = load_market(instrument, timeframe)
    st.caption(f"FYERS symbol: {fyers_symbol} • Latest traded futures price (not physical spot)")
    m1, m2, m3 = st.columns(3)
    m1.metric("Latest traded price", f"₹{ltp:,.2f}")
    m2.metric("Latest candle", df.index[-1].strftime("%d %b, %H:%M IST"))
    m3.metric("Candles loaded", str(len(df)))
    st.line_chart(df[["close"]].rename(columns={"close": "Close"}), use_container_width=True)

    snapshot = build_technical_snapshot(df)
    levels = calculate_levels(df, ltp)
    st.subheader("Technical snapshot")
    a, b, c, d = st.columns(4)
    a.metric("Trend", snapshot["trend"])
    b.metric("RSI (14)", f'{snapshot["rsi"]:.1f}')
    c.metric("EMA 20", f'₹{snapshot["ema20"]:,.2f}')
    d.metric("ATR (14)", f'₹{snapshot["atr"]:,.2f}')

    st.subheader("Trade levels (reference only)")
    x, y, z, w = st.columns(4)
    x.metric("Bias", snapshot["bias"])
    y.metric("Reference entry", f'₹{levels["entry"]:,.2f}')
    z.metric("Stop loss", f'₹{levels["stop"]:,.2f}')
    w.metric("Target 1", f'₹{levels["target1"]:,.2f}')
    q1, q2 = st.columns(2)
    q1.metric("Target 2", f'₹{levels["target2"]:,.2f}')
    q2.metric("Target 3", f'₹{levels["target3"]:,.2f}')
    st.caption("Levels are calculated from FYERS MCX futures candles, not a physical spot quote. Confirm contract, liquidity, tick size and risk before any trade.")

    if st.button("Run NVIDIA AI analysis", type="primary", use_container_width=True):
        with st.spinner("NVIDIA is reviewing the latest candle data..."):
            try:
                answer = explain_market(snapshot, levels, instrument, timeframe)
                st.session_state["ai_answer"] = answer
            except Exception as e:
                st.error(f"NVIDIA analysis failed: {e}")
    if st.session_state.get("ai_answer"):
        st.subheader("NVIDIA market commentary")
        st.write(st.session_state["ai_answer"])
except Exception as e:
    st.error(f"Market data error: {e}")
    st.info("Check FYERS credentials, auth-code validity, symbol mapping and Streamlit logs.")

st.divider()
st.caption("COMMODEX • " + datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y, %H:%M:%S IST"))
