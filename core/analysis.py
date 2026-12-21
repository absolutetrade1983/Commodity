import pandas as pd

def build_technical_snapshot(df):
    if len(df) < 25:
        raise ValueError("At least 25 candles are required for technical analysis.")
    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, float("nan"))
    rsi = (100 - 100 / (1 + rs)).fillna(50)
    tr = pd.concat([high-low, (high-close.shift()).abs(), (low-close.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/14, adjust=False).mean()
    ema20 = close.ewm(span=20, adjust=False).mean()

    # Wilder's Directional Movement / ADX(14)
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    atr_wilder = tr.ewm(alpha=1/14, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1/14, adjust=False).mean() / atr_wilder.replace(0, float("nan"))
    minus_di = 100 * minus_dm.ewm(alpha=1/14, adjust=False).mean() / atr_wilder.replace(0, float("nan"))
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, float("nan"))
    adx = dx.ewm(alpha=1/14, adjust=False).mean().fillna(0)
    adx_last = float(adx.iloc[-1])
    plus_di_last = float(plus_di.iloc[-1]) if pd.notna(plus_di.iloc[-1]) else 0.0
    minus_di_last = float(minus_di.iloc[-1]) if pd.notna(minus_di.iloc[-1]) else 0.0
    adx_strength = "Strong trend" if adx_last >= 25 else "Weak / ranging"
    adx_direction = "Bullish (+DI > -DI)" if plus_di_last > minus_di_last else "Bearish (-DI > +DI)" if minus_di_last > plus_di_last else "Neutral"

    last, e20 = float(close.iloc[-1]), float(ema20.iloc[-1])
    e20_prev, rsi_last = float(ema20.iloc[-4]), float(rsi.iloc[-1])
    trend = "Bullish" if last > e20 and e20 > e20_prev else "Bearish" if last < e20 and e20 < e20_prev else "Sideways"
    bias = "BUY" if trend == "Bullish" and rsi_last >= 52 else "SELL" if trend == "Bearish" and rsi_last <= 48 else "WAIT"
    oi_value = float(df["oi"].iloc[-1]) if "oi" in df and pd.notna(df["oi"].iloc[-1]) else None
    oi_change = float(df["oi"].iloc[-1] - df["oi"].iloc[-2]) if "oi" in df and len(df) > 1 and pd.notna(df["oi"].iloc[-1]) and pd.notna(df["oi"].iloc[-2]) else None
    return {
        "trend": trend, "bias": bias, "rsi": rsi_last, "ema20": e20,
        "atr": float(atr.iloc[-1]), "adx14": adx_last,
        "plus_di14": plus_di_last, "minus_di14": minus_di_last,
        "adx_strength": adx_strength, "adx_direction": adx_direction,
        "last": last,
        "recent_high": float(high.tail(20).max()), "recent_low": float(low.tail(20).min()),
        "volume": float(df["volume"].iloc[-1]) if "volume" in df else 0.0,
        "oi": oi_value, "oi_change": oi_change
    }

def calculate_levels(df, ltp):
    snap = build_technical_snapshot(df)
    atr = max(snap["atr"], 0.01)
    if snap["bias"] == "BUY":
        entry, stop, direction = float(ltp), float(ltp) - 1.2 * atr, 1
    elif snap["bias"] == "SELL":
        entry, stop, direction = float(ltp), float(ltp) + 1.2 * atr, -1
    else:
        entry, stop, direction = float(ltp), float(ltp), 0
    risk = abs(entry-stop)
    return {"entry": entry, "stop": stop,
            "target1": entry + direction * risk,
            "target2": entry + direction * risk * 1.5,
            "target3": entry + direction * risk * 2.0}

def build_price_action(df, lookback=5):
    """Rule-based swing structure and candle read; levels are descriptive, not predictive."""
    if len(df) < max(12, lookback * 2 + 2):
        return {"structure": "Insufficient candles", "bos": "Not available",
                "choch": "Not available", "candle": "Not available",
                "support": None, "resistance": None, "liquidity": "Not assessed"}
    d = df.copy()
    h, l, o, c = [d[k].astype(float) for k in ("high", "low", "open", "close")]
    # Confirmed swing points: local extrema with bars on both sides.
    swing_highs, swing_lows = [], []
    for i in range(lookback, len(d)-lookback):
        if h.iloc[i] == h.iloc[i-lookback:i+lookback+1].max():
            swing_highs.append((i, float(h.iloc[i])))
        if l.iloc[i] == l.iloc[i-lookback:i+lookback+1].min():
            swing_lows.append((i, float(l.iloc[i])))
    sh = [x[1] for x in swing_highs[-2:]]
    sl = [x[1] for x in swing_lows[-2:]]
    if len(sh) >= 2 and len(sl) >= 2:
        structure = "HH / HL (bullish)" if sh[-1] > sh[-2] and sl[-1] > sl[-2] else "LH / LL (bearish)" if sh[-1] < sh[-2] and sl[-1] < sl[-2] else "Mixed / range"
    else:
        structure = "Developing — more swings needed"
    last_close, prev_close = float(c.iloc[-1]), float(c.iloc[-2])
    prior_high = float(h.iloc[-21:-1].max()) if len(d) >= 21 else float(h.iloc[:-1].max())
    prior_low = float(l.iloc[-21:-1].min()) if len(d) >= 21 else float(l.iloc[:-1].min())
    bos = "Bullish BOS" if last_close > prior_high else "Bearish BOS" if last_close < prior_low else "No confirmed BOS"
    # CHoCH is a potential first close through the opposite recent swing boundary.
    choch = "Potential bullish CHoCH" if prev_close < prior_low and last_close > prior_low else "Potential bearish CHoCH" if prev_close > prior_high and last_close < prior_high else "No confirmed CHoCH"
    body = abs(float(c.iloc[-1])-float(o.iloc[-1]))
    candle_range = max(float(h.iloc[-1]-l.iloc[-1]), 1e-9)
    upper_wick = float(h.iloc[-1]-max(o.iloc[-1],c.iloc[-1]))
    lower_wick = float(min(o.iloc[-1],c.iloc[-1])-l.iloc[-1])
    if body/candle_range < 0.1:
        candle = "Doji / indecision"
    elif lower_wick > body*1.8 and lower_wick > upper_wick:
        candle = "Bullish rejection candidate"
    elif upper_wick > body*1.8 and upper_wick > lower_wick:
        candle = "Bearish rejection candidate"
    elif c.iloc[-1] > o.iloc[-1] and body/candle_range > 0.65:
        candle = "Strong bullish candle"
    elif c.iloc[-1] < o.iloc[-1] and body/candle_range > 0.65:
        candle = "Strong bearish candle"
    else:
        candle = "No strong single-candle pattern"
    # A sweep is flagged only when price pierces a recent range and closes back inside.
    liquidity = "No clear sweep"
    if float(h.iloc[-1]) > prior_high and last_close < prior_high:
        liquidity = "Possible buy-side liquidity sweep"
    elif float(l.iloc[-1]) < prior_low and last_close > prior_low:
        liquidity = "Possible sell-side liquidity sweep"
    return {"structure": structure, "bos": bos, "choch": choch, "candle": candle,
            "support": min(sl) if sl else prior_low, "resistance": max(sh) if sh else prior_high,
            "liquidity": liquidity}

def interpret_oi(price_change, oi_change):
    if price_change is None or oi_change is None:
        return "OI unavailable"
    if oi_change > 0 and price_change > 0: return "Long buildup (price ↑, OI ↑)"
    if oi_change > 0 and price_change < 0: return "Short buildup (price ↓, OI ↑)"
    if oi_change < 0 and price_change > 0: return "Short covering (price ↑, OI ↓)"
    if oi_change < 0 and price_change < 0: return "Long unwinding (price ↓, OI ↓)"
    return "Mixed / unchanged"


def build_five_indicator_consensus(snapshot, price_action, oi_state, option_summary, orderflow=None):
    """Five core votes: technical, price action, ADX/DI, delta pressure, volume profile.
    Futures OI and Options PCR are supplementary context and never block a signal.
    """
    orderflow = orderflow or {}
    votes = {}

    tech = snapshot.get("bias", "WAIT")
    votes["Technical (EMA + RSI)"] = tech if tech in ("BUY", "SELL") else "WAIT"

    structure = str(price_action.get("structure", "")).lower()
    bos = str(price_action.get("bos", "")).lower()
    if "bullish" in structure or "bullish bos" in bos:
        votes["Price action"] = "BUY"
    elif "bearish" in structure or "bearish bos" in bos:
        votes["Price action"] = "SELL"
    else:
        votes["Price action"] = "WAIT"

    plus_di = float(snapshot.get("plus_di14", 0) or 0)
    minus_di = float(snapshot.get("minus_di14", 0) or 0)
    adx = float(snapshot.get("adx14", 0) or 0)
    if adx >= 20 and plus_di > minus_di:
        votes["ADX / DI"] = "BUY"
    elif adx >= 20 and minus_di > plus_di:
        votes["ADX / DI"] = "SELL"
    else:
        votes["ADX / DI"] = "WAIT"

    delta = float(orderflow.get("delta_proxy", 0) or 0)
    buy_pct = float(orderflow.get("buy_pct", 50) or 50)
    sell_pct = float(orderflow.get("sell_pct", 50) or 50)
    if delta > 0 and buy_pct >= 52:
        votes["Delta / Pressure"] = "BUY"
    elif delta < 0 and sell_pct >= 52:
        votes["Delta / Pressure"] = "SELL"
    else:
        votes["Delta / Pressure"] = "WAIT"

    last_price = float(snapshot.get("last", 0) or 0)
    vah, val = orderflow.get("vah"), orderflow.get("val")
    if vah is not None and val is not None and last_price > float(vah):
        votes["Volume Profile"] = "BUY"
    elif vah is not None and val is not None and last_price < float(val):
        votes["Volume Profile"] = "SELL"
    else:
        votes["Volume Profile"] = "WAIT"

    buy_count = sum(v == "BUY" for v in votes.values())
    sell_count = sum(v == "SELL" for v in votes.values())
    final = "BUY" if buy_count == 5 else "SELL" if sell_count == 5 else "WAIT"

    oi_text = str(oi_state).lower()
    oi_context = ("BUY" if "long buildup" in oi_text else
                  "SELL" if "short buildup" in oi_text else "Unavailable / neutral")
    pcr = option_summary.get("pcr") if option_summary else None
    pcr_context = ("Unavailable" if pcr is None else
                   "BUY bias" if pcr >= 1.15 else
                   "SELL bias" if pcr <= 0.85 else "Neutral")

    return {
        "votes": votes, "buy_count": buy_count, "sell_count": sell_count,
        "final_signal": final,
        "agreement": 5 if final in ("BUY", "SELL") else max(buy_count, sell_count),
        "oi_context": oi_context, "pcr_context": pcr_context,
    }


def build_orderflow_proxy(df, bins=24, value_area_pct=0.70):
    """
    OHLCV-based order-flow proxy. True bid/ask delta requires trade/footprint data.
    Signed volume is estimated from candle direction; it is not exchange aggressor data.
    """
    if df is None or len(df) < 2:
        raise ValueError("At least two candles are required for order-flow analysis.")
    work = df.copy()
    for col in ("open", "high", "low", "close", "volume"):
        if col not in work.columns:
            raise ValueError(f"Missing required column: {col}")
        work[col] = pd.to_numeric(work[col], errors="coerce")
    work = work.dropna(subset=["open", "high", "low", "close", "volume"])
    work = work[work["volume"] >= 0]
    if work.empty:
        raise ValueError("No valid OHLCV candles for order-flow analysis.")

    # Candle-direction signed volume is only a proxy for buyer/seller pressure.
    signed = work["volume"].where(work["close"] > work["open"], 0.0)
    signed = signed - work["volume"].where(work["close"] < work["open"], 0.0)
    total_volume = float(work["volume"].sum())
    delta = float(signed.sum())
    buy_proxy = float(work.loc[work["close"] > work["open"], "volume"].sum())
    sell_proxy = float(work.loc[work["close"] < work["open"], "volume"].sum())
    neutral_proxy = max(total_volume - buy_proxy - sell_proxy, 0.0)
    denom = buy_proxy + sell_proxy
    buy_pct = 50.0 if denom <= 0 else buy_proxy / denom * 100.0
    sell_pct = 50.0 if denom <= 0 else sell_proxy / denom * 100.0
    if buy_pct >= 55:
        pressure = "BUYERS STRONGER"
    elif sell_pct >= 55:
        pressure = "SELLERS STRONGER"
    else:
        pressure = "BALANCED"

    # Approximate volume profile using typical price per candle, binned by price.
    typical = (work["high"] + work["low"] + work["close"]) / 3.0
    pmin, pmax = float(typical.min()), float(typical.max())
    if pmax <= pmin:
        profile = pd.DataFrame({"price": [pmin], "volume": [total_volume]})
    else:
        edges = pd.Series(pd.cut(typical, bins=max(6, int(bins)), include_lowest=True))
        grouped = work.assign(_bin=edges, _vol=work["volume"]).groupby("_bin", observed=False)["_vol"].sum()
        profile = pd.DataFrame({"volume": grouped.values})
        profile["price"] = [float((b.left + b.right) / 2) for b in grouped.index]
        profile = profile.sort_values("price").reset_index(drop=True)
    if profile.empty or float(profile["volume"].sum()) <= 0:
        poc = float(work["close"].iloc[-1])
        vah = val = poc
    else:
        poc_idx = int(profile["volume"].idxmax())
        poc = float(profile.loc[poc_idx, "price"])
        target = float(profile["volume"].sum()) * float(value_area_pct)
        chosen = {poc_idx}
        accumulated = float(profile.loc[poc_idx, "volume"])
        lo = hi = poc_idx
        while accumulated < target and (lo > 0 or hi < len(profile)-1):
            lower_vol = float(profile.loc[lo-1, "volume"]) if lo > 0 else -1
            upper_vol = float(profile.loc[hi+1, "volume"]) if hi < len(profile)-1 else -1
            if upper_vol >= lower_vol and hi < len(profile)-1:
                hi += 1
                chosen.add(hi)
                accumulated += float(profile.loc[hi, "volume"])
            elif lo > 0:
                lo -= 1
                chosen.add(lo)
                accumulated += float(profile.loc[lo, "volume"])
            else:
                break
        val = float(profile.loc[min(chosen), "price"])
        vah = float(profile.loc[max(chosen), "price"])

    return {
        "delta_proxy": delta,
        "buy_volume_proxy": buy_proxy,
        "sell_volume_proxy": sell_proxy,
        "neutral_volume_proxy": neutral_proxy,
        "buy_pct": buy_pct,
        "sell_pct": sell_pct,
        "pressure": pressure,
        "profile": profile,
        "poc": poc,
        "vah": vah,
        "val": val,
        "total_volume": total_volume,
        "method": "OHLCV candle-direction estimate; not true bid/ask delta",
    }
