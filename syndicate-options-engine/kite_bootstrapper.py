import math
import sqlite3
import logging
import asyncio
import urllib.request
from datetime import datetime, date, time as dtime
from typing import Dict, List, Set, Optional, Tuple
import pandas as pd
from kiteconnect import KiteConnect, KiteTicker

logger = logging.getLogger("SyndicateBootstrapper")

LIQUID_FO_UNIVERSE: Dict[str, str] = {
    "HDFCBANK": "BANKING", "ICICIBANK": "BANKING", "SBIN": "BANKING", "AXISBANK": "BANKING", "KOTAKBANK": "BANKING",
    "INFY": "IT", "TCS": "IT", "HCLTECH": "IT", "RELIANCE": "ENERGY", "ONGC": "ENERGY",
    "TATAMOTORS": "AUTO", "M&M": "AUTO", "MARUTI": "AUTO", "BAJFINANCE": "FINANCE", "CHOLAFIN": "FINANCE",
    "TATASTEEL": "METALS", "HINDALCO": "METALS", "LT": "INFRA", "BHARTIARTL": "TELECOM", "SUNPHARMA": "PHARMA",
}

INDEX_SPOT_TOKENS = {"NIFTY": 256265, "SENSEX": 265}

class BlackScholesGreeks:
    RISK_FREE_RATE = 0.068

    @staticmethod
    def _norm_cdf(x: float) -> float:
        return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

    @staticmethod
    def _norm_pdf(x: float) -> float:
        return (1.0 / math.sqrt(2.0 * math.pi)) * math.exp(-0.5 * x * x)

    @classmethod
    def bs_price_and_vega(cls, spot: float, strike: float, t_years: float, iv: float, opt_type: str) -> Tuple[float, float, float]:
        if t_years <= 0 or iv <= 0 or spot <= 0 or strike <= 0:
            intrinsic = max(0.0, spot - strike) if opt_type == "CE" else max(0.0, strike - spot)
            delta = 1.0 if (opt_type == "CE" and spot > strike) else (-1.0 if (opt_type == "PE" and spot < strike) else 0.0)
            return intrinsic, delta, 0.0
        r = cls.RISK_FREE_RATE
        sqrt_t = math.sqrt(t_years)
        d1 = (math.log(spot / strike) + (r + 0.5 * iv * iv) * t_years) / (iv * sqrt_t)
        d2 = d1 - iv * sqrt_t
        if opt_type == "CE":
            price = spot * cls._norm_cdf(d1) - strike * math.exp(-r * t_years) * cls._norm_cdf(d2)
            delta = cls._norm_cdf(d1)
        else:
            price = strike * math.exp(-r * t_years) * cls._norm_cdf(-d2) - spot * cls._norm_cdf(-d1)
            delta = cls._norm_cdf(d1) - 1.0
        return price, round(delta, 4), spot * cls._norm_pdf(d1) * sqrt_t

    @classmethod
    def compute_iv_and_delta(cls, opt_market_price: float, spot: float, strike: float, expiry_date: date, opt_type: str) -> Tuple[float, float]:
        now = datetime.now()
        expiry_dt = datetime.combine(expiry_date, dtime(15, 30))
        t_years = max(60.0, (expiry_dt - now).total_seconds()) / (365.25 * 24 * 3600)
        iv = 0.20
        for _ in range(6):
            theo_price, _, vega = cls.bs_price_and_vega(spot, strike, t_years, iv, opt_type)
            diff = theo_price - opt_market_price
            if abs(diff) < 0.05 or vega < 1e-5:
                break
            iv = max(0.05, min(2.50, iv - (diff / vega)))
        _, final_delta, _ = cls.bs_price_and_vega(spot, strike, t_years, iv, opt_type)
        return round(iv * 100.0, 2), final_delta

class MorningBootstrapper:
    def __init__(self, kite: KiteConnect, db_path: str = "syndicate_state.db"):
        self.kite = kite
        self.db_path = db_path
        self.banned_symbols: Set[str] = set()
        self.spot_tokens: Dict[str, int] = dict(INDEX_SPOT_TOKENS)
        self.fut_tokens: Dict[str, int] = {}
        self.options_df: pd.DataFrame = pd.DataFrame()

    def run_0845_bootstrap(self) -> Tuple[Dict[str, int], Dict[str, int], pd.DataFrame]:
        self._fetch_nse_ban_list()
        self._load_and_filter_instruments()
        return self.spot_tokens, self.fut_tokens, self.options_df

    def _fetch_nse_ban_list(self):
        try:
            req = urllib.request.Request("https://nsearchives.nseindia.com/content/fo/fo_secban.csv", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                for line in resp.read().decode("utf-8").splitlines()[1:]:
                    parts = line.split(",")
                    if len(parts) >= 2 and parts[1].strip():
                        self.banned_symbols.add(parts[1].strip().upper())
        except Exception:
            pass

    def _load_and_filter_instruments(self):
        today = date.today()
        active_stocks = [s for s in LIQUID_FO_UNIVERSE.keys() if s not in self.banned_symbols]
        nse_df = pd.DataFrame(self.kite.instruments("NSE"))
        for _, row in nse_df[nse_df["tradingsymbol"].isin(active_stocks)].iterrows():
            self.spot_tokens[str(row["tradingsymbol"])] = int(row["instrument_token"])

        fo_df = pd.concat([pd.DataFrame(self.kite.instruments("NFO")), pd.DataFrame(self.kite.instruments("BFO"))], ignore_index=True)
        fo_df["expiry"] = pd.to_datetime(fo_df["expiry"]).dt.date
        fo_df["dte"] = (fo_df["expiry"] - today).apply(lambda d: d.days)
        valid_names = ["NIFTY", "SENSEX"] + active_stocks
        fo_df = fo_df[(fo_df["name"].isin(valid_names)) & (fo_df["dte"] >= 0)].copy()

        futs = fo_df[fo_df["instrument_type"] == "FUT"].sort_values("dte")
        for name in valid_names:
            sub_f = futs[futs["name"] == name]
            if not sub_f.empty:
                self.fut_tokens[name] = int(sub_f.iloc[0]["instrument_token"])

        opts = fo_df[fo_df["instrument_type"].isin(["CE", "PE"])].copy()
        frames = []
        for name in valid_names:
            min_dte = 3 if name in ("NIFTY", "SENSEX") else 8
            sub_o = opts[(opts["name"] == name) & (opts["dte"] >= min_dte)]
            if not sub_o.empty:
                frames.append(sub_o[sub_o["expiry"] == sub_o["expiry"].min()])
        self.options_df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

class DynamicOptionChainManager:
    def __init__(self, api_key: str, access_token: str, spot_tokens: Dict[str, int], fut_tokens: Dict[str, int], options_df: pd.DataFrame, loop: asyncio.AbstractEventLoop):
        self.kws = KiteTicker(api_key, access_token)
        self.spot_tokens = spot_tokens
        self.fut_tokens = fut_tokens
        self.options_df = options_df
        self.loop = loop
        self.tick_cache: Dict[int, dict] = {}
        self.subscribed_option_tokens: Set[int] = set()
        self.kws.on_ticks = self._on_ticks
        self.kws.on_connect = self._on_connect

    def start_websocket_thread(self):
        self.kws.connect(threaded=True)

    def get_live_spot(self, underlying: str) -> float:
        tok = self.spot_tokens.get(underlying)
        tick = self.tick_cache.get(tok) if tok else None
        return float(tick["last_price"]) if (tick and "last_price" in tick) else 0.0

    def _on_connect(self, ws, response):
        s_list, f_list = list(self.spot_tokens.values()), list(self.fut_tokens.values())
        ws.subscribe(s_list)
        ws.set_mode(ws.MODE_LTP, s_list)
        ws.subscribe(f_list)
        ws.set_mode(ws.MODE_FULL, f_list)

    def _on_ticks(self, ws, ticks: List[dict]):
        for t in ticks:
            self.tick_cache[t["instrument_token"]] = t

    def subscribe_atm_window(self, underlying: str, current_spot: float, count_each_side: int = 2) -> List[int]:
        df = self.options_df[self.options_df["name"] == underlying].copy()
        if df.empty:
            return []
        strikes = sorted(df["strike"].unique())
        idx = min(range(len(strikes)), key=lambda i: abs(strikes[i] - current_spot))
        sel = strikes[max(0, idx - count_each_side):min(len(strikes), idx + count_each_side + 1)]
        sub_df = df[df["strike"].isin(sel)]
        to_sub = [int(t) for t in sub_df["instrument_token"].tolist() if int(t) not in self.subscribed_option_tokens]
        if to_sub and self.kws.is_connected():
            self.kws.subscribe(to_sub)
            self.kws.set_mode(self.kws.MODE_FULL, to_sub)
            self.subscribed_option_tokens.update(to_sub)
        return [int(t) for t in sub_df["instrument_token"].tolist()]

    def select_optimal_contract(self, underlying: str, direction: str, current_spot: float) -> Optional[dict]:
        opt_type = "CE" if direction == "BULL" else "PE"
        target_delta = 0.56 if underlying in ("NIFTY", "SENSEX") else 0.50
        df = self.options_df[(self.options_df["name"] == underlying) & (self.options_df["instrument_type"] == opt_type)]
        best, min_err = None, 999.0
        for _, row in df.iterrows():
            tok = int(row["instrument_token"])
            tick = self.tick_cache.get(tok)
            if not tick or "depth" not in tick:
                continue
            try:
                bid, ask = tick["depth"]["buy"][0]["price"], tick["depth"]["sell"][0]["price"]
                if bid <= 0 or ask <= 0:
                    continue
                mid_px = (bid + ask) / 2.0
            except (KeyError, IndexError):
                continue
            iv, delta = BlackScholesGreeks.compute_iv_and_delta(mid_px, current_spot, float(row["strike"]), row["expiry"], opt_type)
            if abs(abs(delta) - target_delta) < min_err:
                min_err = abs(abs(delta) - target_delta)
                best = {
                    "instrument_token": tok, "tradingsymbol": str(row["tradingsymbol"]), "exchange": str(row["exchange"]),
                    "strike": float(row["strike"]), "lot_size": int(row["lot_size"]), "dte": int(row["dte"]),
                    "iv": iv, "delta": delta, "mid_price": mid_px
                }
        return best
