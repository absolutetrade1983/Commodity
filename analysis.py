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
    last = float(close.iloc[-1])
    e20 = float(ema20.iloc[-1])
    e20_prev = float(ema20.iloc[-4])
    rsi_last = float(rsi.iloc[-1])
    trend = "Bullish" if last > e20 and e20 > e20_prev else "Bearish" if last < e20 and e20 < e20_prev else "Sideways"
    bias = "BUY" if trend == "Bullish" and rsi_last >= 52 else "SELL" if trend == "Bearish" and rsi_last <= 48 else "WAIT"
    return {"trend": trend, "bias": bias, "rsi": rsi_last, "ema20": e20,
            "atr": float(atr.iloc[-1]), "last": last,
            "recent_high": float(high.tail(20).max()), "recent_low": float(low.tail(20).min()),
            "volume": float(df["volume"].iloc[-1]) if "volume" in df else 0.0}

def calculate_levels(df, ltp):
    snap = build_technical_snapshot(df)
    atr = max(snap["atr"], 0.01)
    # Reference levels only; direction is determined by the technical filter.
    if snap["bias"] == "BUY":
        entry, stop = float(ltp), float(ltp) - 1.2 * atr
        risk = entry - stop
        direction = 1
    elif snap["bias"] == "SELL":
        entry, stop = float(ltp), float(ltp) + 1.2 * atr
        risk = stop - entry
        direction = -1
    else:
        entry, stop, risk, direction = float(ltp), float(ltp), 0.0, 0
    return {"entry": entry, "stop": stop,
            "target1": entry + direction * risk,
            "target2": entry + direction * risk * 1.5,
            "target3": entry + direction * risk * 2.0}
