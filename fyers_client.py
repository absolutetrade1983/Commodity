import hashlib
import re
from datetime import datetime, timedelta
from io import StringIO

import pandas as pd
import requests

from config import (
    FYERS_APP_ID, FYERS_SECRET_KEY, FYERS_AUTH_CODE,
    FYERS_CRUDEOIL_SYMBOL, FYERS_CRUDEOILM_SYMBOL,
)

AUTH_URL = "https://api-t1.fyers.in/api/v3/validate-authcode"
DATA_BASE = "https://api-t1.fyers.in/data"
MCX_MASTER = "https://public.fyers.in/sym_details/MCX_COM.csv"


class FyersClient:
    """Read-only FYERS market data client. No order endpoints are used."""

    def __init__(self):
        if not all((FYERS_APP_ID, FYERS_SECRET_KEY, FYERS_AUTH_CODE)):
            raise RuntimeError("Set FYERS_APP_ID, FYERS_SECRET_KEY and FYERS_AUTH_CODE in Streamlit Secrets.")
        app_hash = hashlib.sha256(f"{FYERS_APP_ID}:{FYERS_SECRET_KEY}".encode()).hexdigest()
        response = requests.post(
            AUTH_URL,
            json={"grant_type": "authorization_code", "appIdHash": app_hash, "code": FYERS_AUTH_CODE},
            headers={"Content-Type": "application/json"},
            timeout=25,
        )
        response.raise_for_status()
        payload = response.json()
        token = payload.get("access_token")
        if payload.get("s") != "ok" or not token:
            raise RuntimeError(f"FYERS token generation failed: {payload.get('message') or payload}")
        self.headers = {"Authorization": f"{FYERS_APP_ID}:{token}"}
        self._symbols = {}

    def _get(self, endpoint, params):
        response = requests.get(f"{DATA_BASE}/{endpoint}", headers=self.headers, params=params, timeout=25)
        response.raise_for_status()
        payload = response.json()
        if payload.get("s") != "ok":
            raise RuntimeError(payload.get("message") or payload.get("code") or str(payload))
        return payload

    def find_active_contract(self, instrument):
        if instrument in self._symbols:
            return self._symbols[instrument]
        override = FYERS_CRUDEOIL_SYMBOL if instrument == "CRUDEOIL" else FYERS_CRUDEOILM_SYMBOL
        if override:
            self._symbols[instrument] = override
            return override
        response = requests.get(MCX_MASTER, timeout=25)
        response.raise_for_status()
        frame = pd.read_csv(StringIO(response.text), header=None, dtype=str).fillna("")
        now = datetime.now()
        candidates = []
        months = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
        for row in frame.itertuples(index=False, name=None):
            cells = [str(x).strip() for x in row]
            ticker = next((x for x in cells if re.fullmatch(
                rf"MCX:{re.escape(instrument)}\d{{2}}(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)FUT",
                x.upper()
            )), None)
            if not ticker:
                continue
            match = re.search(r"(\d{2})(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)FUT$", ticker.upper())
            if match:
                year, month = 2000 + int(match.group(1)), months.index(match.group(2)) + 1
                expiry_month = datetime(year, month, 1)
                if expiry_month >= datetime(now.year, now.month, 1):
                    candidates.append((expiry_month, ticker))
        if not candidates:
            raise RuntimeError(f"No active FYERS MCX futures symbol found for {instrument}. Add exact symbol override in Secrets.")
        selected = sorted(candidates, key=lambda item: item[0])[0][1]
        self._symbols[instrument] = selected
        return selected

    def get_ltp(self, symbol):
        payload = self._get("quotes", {"symbols": symbol})
        items = payload.get("d", [])
        if not items:
            raise RuntimeError(f"Empty FYERS quote for {symbol}")
        return float(items[0].get("v", {}).get("lp", 0))

    def get_historical(self, symbol, interval="15", days=10):
        end = datetime.now()
        start = end - timedelta(days=min(int(days), 90))
        payload = self._get("history", {
            "symbol": symbol, "resolution": str(interval), "date_format": "0",
            "range_from": str(int(start.timestamp())), "range_to": str(int(end.timestamp())),
            "cont_flag": "1", "oi_flag": "1",
        })
        return [
            {"timestamp": c[0], "open": c[1], "high": c[2], "low": c[3],
             "close": c[4], "volume": c[5] if len(c) > 5 else 0,
             "oi": c[6] if len(c) > 6 else None}
            for c in payload.get("candles", [])
        ]

    def get_option_chain(self, symbol, strikecount=10):
        """Fetch live MCX option-chain OI and per-strike IV/Greeks."""
        return self._get("options-chain-v3", {
            "symbol": symbol, "strikecount": str(strikecount), "greeks": "1"
        })

    def get_commodity_option_chain(self, instrument, futures_symbol, strikecount=10):
        # FYERS option-chain endpoint accepts an underlying symbol. Try the root
        # commodity symbol first, then the active futures symbol for compatibility.
        candidates = [f"MCX:{instrument}", futures_symbol]
        errors = []
        for underlying in dict.fromkeys(candidates):
            try:
                payload = self.get_option_chain(underlying, strikecount)
                if payload.get("optionsChain"):
                    payload["_requested_underlying"] = underlying
                    return payload
            except Exception as exc:
                errors.append(f"{underlying}: {exc}")
        raise RuntimeError("FYERS option chain unavailable. " + " | ".join(errors))

