import streamlit as st
import pandas as pd
import html
from datetime import datetime
from zoneinfo import ZoneInfo

from config import get_secret
from core.fyers_client import FyersClient
from core.analysis import build_technical_snapshot, calculate_levels, build_price_action, interpret_oi, build_five_indicator_consensus, build_orderflow_proxy
from core.llm_client import explain_market
from core.news import fetch_crude_news

st.set_page_config(page_title="COMMODEX", page_icon="⬡", layout="wide")
st.title("⬡ COMMODEX")
st.caption("MCX Crude Oil • Crude Oil Mini | FYERS market data | NVIDIA AI")
st.info("Read-only market analysis. This app does not place broker orders.")

st.markdown("""
<style>
.trade-summary {
    display: grid;
    grid-template-columns: repeat(7, minmax(0, 1fr));
    gap: 8px;
    margin: 4px 0 10px 0;
}
.trade-cell {
    min-width: 0;
    padding: 10px 9px;
    border: 1px solid rgba(128,128,128,.28);
    border-radius: 10px;
    background: rgba(128,128,128,.06);
}
.trade-label {
    font-size: 10px;
    line-height: 1.25;
    opacity: .72;
    margin-bottom: 6px;
    white-space: nowrap;
}
.trade-value {
    font-size: 14px;
    line-height: 1.3;
    font-weight: 650;
    overflow-wrap: anywhere;
}
@media (max-width: 850px) {
    .trade-summary { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}
@media (max-width: 520px) {
    .trade-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
    .trade-cell { padding: 9px 8px; }
    .trade-value { font-size: 13px; }
}
</style>
""", unsafe_allow_html=True)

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
    instrument = st.selectbox(
        "Commodity",
        ["CRUDEOIL", "CRUDEOILM"],
        format_func=lambda x: "Crude Oil" if x == "CRUDEOIL" else "Crude Oil Mini"
    )
with c2:
    timeframe = st.selectbox("Timeframe", ["5", "15"], format_func=lambda x: x + " minutes")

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

@st.cache_data(ttl=60, show_spinner=False)
def load_options(symbol, futures_symbol):
    return get_fyers_client().get_commodity_option_chain(symbol, futures_symbol, strikecount=10)

@st.cache_data(ttl=300, show_spinner=False)
def load_news():
    return fetch_crude_news()

def unpack_option_analysis(payload):
    chain = payload.get("optionsChain", []) or []
    legs = [x for x in chain if float(x.get("strike_price", -1) or -1) > 0]
    calls = [x for x in legs if str(x.get("option_type", "")).upper() in ("CE", "CALL")]
    puts = [x for x in legs if str(x.get("option_type", "")).upper() in ("PE", "PUT")]
    call_oi = float(payload.get("callOi", sum(float(x.get("oi", 0) or 0) for x in calls)) or 0)
    put_oi = float(payload.get("putOi", sum(float(x.get("oi", 0) or 0) for x in puts)) or 0)
    pcr = put_oi / call_oi if call_oi > 0 else None

    iv_values = []
    for leg in legs:
        greeks = leg.get("greeks") or {}
        iv = greeks.get("iv", greeks.get("implied_volatility"))
        try:
            if iv is not None and float(iv) > 0:
                iv_values.append(float(iv))
        except (TypeError, ValueError):
            pass

    atm = min(
        legs,
        key=lambda x: abs(
            float(x.get("strike_price", 0) or 0) -
            float((chain[0] or {}).get("fp", 0) or 0)
        )
    ) if legs and chain else None

    atm_iv = None
    if atm:
        g = atm.get("greeks") or {}
        vals = [g.get("iv"), g.get("implied_volatility")]
        for v in vals:
            try:
                if v is not None and float(v) > 0:
                    atm_iv = float(v)
                    break
            except (TypeError, ValueError):
                pass

    summary = {
        "underlying": payload.get("_requested_underlying", "FYERS option-chain underlying"),
        "expiry": payload.get("expiryData", [{}])[0].get("date") if payload.get("expiryData") else payload.get("date"),
        "call_oi": call_oi,
        "put_oi": put_oi,
        "pcr": pcr,
        "atm_iv": atm_iv,
        "mean_iv": sum(iv_values)/len(iv_values) if iv_values else None,
        "iv_min": min(iv_values) if iv_values else None,
        "iv_max": max(iv_values) if iv_values else None,
        "legs": legs
    }
    return summary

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
    pa = build_price_action(df)

    st.subheader("Technical snapshot")
    a, b, c, d = st.columns(4)
    a.metric("Trend", snapshot["trend"])
    b.metric("RSI (14)", f'{snapshot["rsi"]:.1f}')
    c.metric("EMA 20", f'₹{snapshot["ema20"]:,.2f}')
    d.metric("ATR (14)", f'₹{snapshot["atr"]:,.2f}')

    ad1, ad2, ad3 = st.columns(3)
    ad1.metric("ADX (14)", f'{snapshot["adx14"]:.1f}')
    ad2.metric("+DI / -DI", f'{snapshot["plus_di14"]:.1f} / {snapshot["minus_di14"]:.1f}')
    ad3.metric("ADX strength", snapshot["adx_strength"])
    st.caption(f'Directional movement: {snapshot["adx_direction"]}. ADX measures trend strength, not direction; +DI/-DI provide directional context.')

    st.subheader("Buyer vs Seller Pressure")
    orderflow = build_orderflow_proxy(df)
    bp1, bp2, bp3, bp4 = st.columns(4)
    bp1.metric("Pressure", orderflow["pressure"])
    bp2.metric("Buy volume (proxy)", f'{orderflow["buy_volume_proxy"]:,.0f}')
    bp3.metric("Sell volume (proxy)", f'{orderflow["sell_volume_proxy"]:,.0f}')
    bp4.metric("Delta (proxy)", f'{orderflow["delta_proxy"]:+,.0f}')

    st.progress(
        min(max(orderflow["buy_pct"] / 100.0, 0.0), 1.0),
        text=f'Buy-side candle volume {orderflow["buy_pct"]:.1f}% • Sell-side {orderflow["sell_pct"]:.1f}%'
    )
    st.caption("Important: FYERS OHLCV candles do not identify actual aggressive buyer/seller trades. This is a candle-direction volume estimate, not true bid/ask order-flow delta.")

    st.subheader("Volume Profile")
    vp1, vp2, vp3 = st.columns(3)
    vp1.metric("POC", f'₹{orderflow["poc"]:,.2f}')
    vp2.metric("Value Area High", f'₹{orderflow["vah"]:,.2f}')
    vp3.metric("Value Area Low", f'₹{orderflow["val"]:,.2f}')

    profile_view = orderflow["profile"].copy()
    profile_view["Price level"] = profile_view["price"].map(lambda x: f"₹{x:,.2f}")
    st.bar_chart(profile_view.set_index("Price level")[["volume"]], horizontal=True, use_container_width=True)
    st.caption("Volume profile is an approximation: each candle's volume is assigned to its typical price (H+L+C)/3. POC/VAH/VAL are estimates, not tick-level traded-at-price data.")

    st.subheader("Price action")
    p1, p2, p3 = st.columns(3)
    p1.metric("Market structure", pa["structure"])
    p2.metric("Break of structure", pa["bos"])
    p3.metric("CHoCH", pa["choch"])

    p4, p5, p6 = st.columns(3)
    p4.metric("Candle read", pa["candle"])
    p5.metric("Liquidity read", pa["liquidity"])
    p6.metric("Support / Resistance", "—" if pa["support"] is None else f'{pa["support"]:,.2f} / {pa["resistance"]:,.2f}')
    st.caption("Swing structure uses confirmed local highs/lows; BOS, CHoCH and liquidity sweep are rule-based heuristics, not institutional order-flow detection.")

    st.subheader("Open Interest")
    oi_change = snapshot.get("oi_change")
    oi_state = interpret_oi(
        float(df["close"].iloc[-1]-df["close"].iloc[-2]),
        oi_change
    ) if oi_change is not None else "OI unavailable from FYERS candles"

    o1, o2, o3 = st.columns(3)
    o1.metric("Latest futures OI", "Unavailable" if snapshot.get("oi") is None else f'{snapshot["oi"]:,.0f}')
    o2.metric("OI change vs previous candle", "Unavailable" if oi_change is None else f'{oi_change:+,.0f}')
    o3.metric("Futures positioning read", oi_state)
    st.caption("Buildup labels compare price change and OI change between the latest two candles; they are positioning heuristics.")

    st.subheader("Options OI & IV")
    option_summary = None

    try:
        with st.spinner("Fetching MCX option chain and Greeks from FYERS..."):
            option_payload = load_options(instrument, fyers_symbol)
            option_summary = unpack_option_analysis(option_payload)

        v1, v2, v3, v4 = st.columns(4)
        v1.metric("Call OI", f'{option_summary["call_oi"]:,.0f}')
        v2.metric("Put OI", f'{option_summary["put_oi"]:,.0f}')
        v3.metric("PCR (Put OI / Call OI)", "Unavailable" if option_summary["pcr"] is None else f'{option_summary["pcr"]:.2f}')
        v4.metric("ATM IV", "Unavailable" if option_summary["atm_iv"] is None else f'{option_summary["atm_iv"]:.2f}%')

        if option_summary["mean_iv"] is not None:
            st.caption(
                f'Nearby-strike IV range: {option_summary["iv_min"]:.2f}%–{option_summary["iv_max"]:.2f}% • '
                f'Average: {option_summary["mean_iv"]:.2f}% • Expiry: {option_summary["expiry"] or "not returned"}'
            )
        else:
            st.warning("Option chain returned but per-strike IV was not present. Check FYERS API permissions/response.")

        if option_summary["legs"]:
            table = []
            for leg in option_summary["legs"]:
                g = leg.get("greeks") or {}
                table.append({
                    "Strike": leg.get("strike_price"),
                    "Type": leg.get("option_type"),
                    "LTP": leg.get("ltp", leg.get("last_price")),
                    "OI": leg.get("oi"),
                    "OI change": leg.get("oich"),
                    "IV %": g.get("iv", g.get("implied_volatility")),
                    "Delta": g.get("delta"),
                    "Theta": g.get("theta")
                })
            st.dataframe(pd.DataFrame(table), use_container_width=True, hide_index=True)

        st.caption(f'Option-chain source: {option_summary["underlying"]}. IV is FYERS-provided option Greek data, not inferred from futures.')

    except Exception as option_error:
        st.warning(f"MCX option-chain / IV data unavailable: {option_error}")
        st.caption("The dashboard will not fabricate IV. Verify that FYERS exposes the selected MCX underlying and option contracts for your API account.")

    consensus = build_five_indicator_consensus(snapshot, pa, oi_state, option_summary, orderflow)

    st.subheader("5-indicator trade confirmation")
    st.caption("A trade is generated only when all five core confirmations agree. OI and PCR are supplementary; missing data does not block the signal.")

    vote_cols = st.columns(5)
    for col, (vote_name, vote) in zip(vote_cols, consensus["votes"].items()):
        col.metric(vote_name, vote)

    if consensus["final_signal"] == "BUY":
        st.success("CONFIRMED BUY — all 5 core confirmations agree.")
    elif consensus["final_signal"] == "SELL":
        st.error("CONFIRMED SELL — all 5 core confirmations agree.")
    else:
        st.warning(
            f"NO TRADE / WAIT — BUY votes: {consensus['buy_count']}/5, "
            f"SELL votes: {consensus['sell_count']}/5. All five core confirmations must agree."
        )

    if consensus["final_signal"] == "WAIT":
        levels = {
            "entry": float(ltp),
            "stop": float(ltp),
            "target1": float(ltp),
            "target2": float(ltp),
            "target3": float(ltp)
        }
    else:
        # Original trade-level calculation kept unchanged.
        atr_value = max(float(snapshot["atr"]), 0.01)
        direction = 1 if consensus["final_signal"] == "BUY" else -1
        risk_value = 1.2 * atr_value
        entry_value = float(ltp)
        stop_value = entry_value - direction * risk_value

        levels = {
            "entry": entry_value,
            "stop": stop_value,
            "target1": entry_value + direction * risk_value,
            "target2": entry_value + direction * risk_value * 1.5,
            "target3": entry_value + direction * risk_value * 2.0
        }

    # UPDATED TRADE DISPLAY
    st.subheader("Trade levels (reference only)")
    now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
    signal = consensus["final_signal"]

    if signal in ("BUY", "SELL"):
        signal_key = f"{instrument}|{timeframe}|{signal}"

        if st.session_state.get("trade_signal_key") != signal_key:
            st.session_state["trade_signal_key"] = signal_key
            st.session_state["trade_created_at"] = now_ist

        created_at = st.session_state["trade_created_at"]

        elapsed = max(0, int((now_ist - created_at).total_seconds()))
        hours, remainder = divmod(elapsed, 3600)
        minutes, seconds = divmod(remainder, 60)

        hold_time = f"{hours}h {minutes}m" if hours else f"{minutes}m {seconds}s"

        trade_values = [
            ("Signal", signal),
            ("Entry", f'₹{levels["entry"]:,.2f}'),
            ("Stop Loss", f'₹{levels["stop"]:,.2f}'),
            ("Target 1", f'₹{levels["target1"]:,.2f}'),
            ("Target 2", f'₹{levels["target2"]:,.2f}'),
            ("Entry Time", created_at.strftime("%I:%M:%S %p")),
            ("Hold Time", hold_time),
        ]

    else:
        st.session_state.pop("trade_signal_key", None)
        st.session_state.pop("trade_created_at", None)

        trade_values = [
            ("Signal", "WAIT"),
            ("Entry", "—"),
            ("Stop Loss", "—"),
            ("Target 1", "—"),
            ("Target 2", "—"),
            ("Entry Time", "—"),
            ("Hold Time", "—"),
        ]

    cells = "".join(
        '<div class="trade-cell">'
        f'<div class="trade-label">{html.escape(label)}</div>'
        f'<div class="trade-value">{html.escape(str(value))}</div>'
        '</div>'
        for label, value in trade_values
    )

    st.markdown(
        f'<div class="trade-summary">{cells}</div>',
        unsafe_allow_html=True
    )

    st.caption(
        "Entry Time is when this dashboard first detected the confirmed signal in the current session, "
        "not the actual broker execution time. Hold Time is session-based and resets if the session "
        "restarts or the signal changes."
    )

    st.subheader("Crude Oil live news & sentiment")
    news_items = load_news()

    bullish_count = sum(1 for item in news_items if item.get("impact") == "Bullish")
    bearish_count = sum(1 for item in news_items if item.get("impact") == "Bearish")
    mixed_count = sum(1 for item in news_items if item.get("impact") not in ("Bullish", "Bearish"))

    n1, n2, n3 = st.columns(3)
    n1.metric("Bullish for crude", bullish_count)
    n2.metric("Bearish for crude", bearish_count)
    n3.metric("Neutral / mixed", mixed_count)

    if st.button("Run NVIDIA AI analysis", type="primary", use_container_width=True):
        with st.spinner("NVIDIA is reviewing technicals, price action, OI, IV and news..."):
            try:
                oi_payload = {
                    "futures_oi_state": oi_state,
                    "futures_oi": snapshot.get("oi"),
                    "futures_oi_change": oi_change
                }

                iv_payload = {
                    k: option_summary.get(k)
                    for k in ("expiry", "call_oi", "put_oi", "pcr", "atm_iv", "mean_iv", "iv_min", "iv_max")
                } if option_summary else "Unavailable"

                st.session_state["ai_answer"] = explain_market(
                    snapshot,
                    levels,
                    instrument,
                    timeframe,
                    {**pa, "five_indicator_consensus": consensus},
                    oi_payload,
                    iv_payload,
                    news_items
                )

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
