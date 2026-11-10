"""
main.py
Complete FastAPI Server serving syndicate_signal_terminal.html
Features:
- Hardened 3-Step Headless Zerodha Login & OAuth Interceptor (/api/kite/auto-token)
- Direct Zerodha OMS enctoken adapter (works even if Kite Connect OAuth subscription is inactive or expired)
- Redirect-safe Location header parser (prevents localhost/dead-URL ConnectionErrors)
- Automatic Base32 TOTP secret sanitization & padding + clock-drift tolerance
- Non-blocking startup & configure (never hangs on MorningBootstrapper / historical bars)
- Auto-saves & auto-loads KITE_API_KEY / KITE_ACCESS_TOKEN in .env.runtime
- Live Positions & Real-Time P&L API (/api/positions, /api/positions/{trade_id}/exit, /kill-switch)
"""

import os
import re
import time
import asyncio
import logging
from datetime import datetime
from contextlib import asynccontextmanager
from typing import Optional, Dict, Tuple, Any
from urllib.parse import urlparse, parse_qs, urljoin

import requests
import pyotp
import pandas as pd
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from operator_guard import (LegacyOperatorGuard, trusted_cors_origins, require_paper_only)
from credential_vault import load_broker_credentials, save_broker_credentials
from fastapi.responses import FileResponse, RedirectResponse
from kiteconnect import KiteConnect

from db_store import PositionStateStore
from paper_audit import PaperAuditEngine
from kite_bootstrapper import MorningBootstrapper, DynamicOptionChainManager
from syndicate_kite_engine import (
    KiteRateLimiter,
    KiteOrderRouter,
    SyndicateStateMachine,
    ActivePosition,
    TradeState,
    InstrumentCategory,
)
from bar_builder_worker import BarAggregatorWorker

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("SyndicateMain")

RUNTIME_ENV_PATH = os.getenv("RUNTIME_ENV_PATH", ".env.runtime")


def load_runtime_env_file(filepath: str = RUNTIME_ENV_PATH) -> Dict[str, str]:
    """Load verified encrypted broker credentials without dotenv fallbacks.

    The old plaintext file must be retired through an explicit, audited
    migration. In particular it can never change execution or operator mode.
    """
    try:
        loaded = load_broker_credentials(filepath)
    except Exception:
        # Avoid disclosing key state, local paths and plaintext contents.
        logger.error("Encrypted broker vault refused to load")
        raise
    for key, value in loaded.items():
        os.environ.setdefault(key, value)
    if loaded:
        logger.info("Loaded encrypted standalone broker credentials")
    return loaded


def save_runtime_env_file(
    api_key: str,
    api_secret: str,
    access_token: str,
    user_id: str = "",
    auth_mode: str = "oauth",
):
    """Persist an authenticated encrypted broker session or refuse closed."""
    values = {
        "KITE_API_KEY": api_key,
        "KITE_ACCESS_TOKEN": access_token,
        "KITE_AUTH_MODE": auth_mode,
    }
    if api_secret:
        values["KITE_API_SECRET"] = api_secret
    if user_id:
        values["KITE_USER_ID"] = user_id
    try:
        save_broker_credentials(RUNTIME_ENV_PATH, values)
    except Exception:
        logger.error("Encrypted broker credential persistence refused")
        # Returning CONNECTED after persistence failure is misleading and
        # makes successful restart recovery unknowable. Do not swallow it.
        raise RuntimeError("Encrypted broker credential persistence unavailable") from None
    logger.info("Encrypted standalone broker credentials persisted and verified")


# Load .env.runtime before reading defaults
load_runtime_env_file()

KITE_API_KEY = os.getenv("KITE_API_KEY", "")
KITE_API_SECRET = os.getenv("KITE_API_SECRET", "")
KITE_ACCESS_TOKEN = os.getenv("KITE_ACCESS_TOKEN", "")
KITE_AUTH_MODE = os.getenv("KITE_AUTH_MODE", "oauth")
PAPER_TRADING_MODE = os.getenv("PAPER_MODE", "true").strip().lower() == "true"
DB_PATH = os.getenv("DB_PATH", "syndicate_state.db")
AUDIT_LOG_PATH = os.getenv("AUDIT_LOG_PATH", "syndicate_paper_audit.jsonl")
TRADING_CAPITAL = float(os.getenv("TRADING_CAPITAL", "500000"))

engine_state: Dict[str, Any] = {
    "kite": None,
    "api_key": KITE_API_KEY,
    "api_secret": KITE_API_SECRET,
    "access_token": KITE_ACCESS_TOKEN,
    "auth_mode": KITE_AUTH_MODE,
    "user_id": os.getenv("KITE_USER_ID", None),
    "user_name": None,
    "available_margin": 0.0,
    "chain_mgr": None,
    "router": None,
    "fsm": None,
    "bar_worker": None,
    "worker_task": None,
    "full_instruments_df": None,
    "manual_signals": [],
}


def build_kite_client(api_key: str, access_token: str, auth_mode: str = "oauth") -> KiteConnect:
    """
    Creates a KiteConnect client.
    Supports both official OAuth access_token AND Zerodha web enctoken
    (when auth_mode == 'enctoken' or access_token starts with 'ENCTOKEN:').
    Note: Newer kiteconnect versions hardcode Authorization in KiteConnect._request(),
    so we override session.request directly to guarantee 'Authorization: enctoken ...' works.
    """
    clean_token = access_token.strip()
    if clean_token.startswith("ENCTOKEN:"):
        auth_mode = "enctoken"
        clean_token = clean_token.split("ENCTOKEN:", 1)[1].strip()

    kite = KiteConnect(api_key=api_key.strip() or "kitefront")
    kite.set_access_token(clean_token)

    if auth_mode == "enctoken":
        kite.root = "https://kite.zerodha.com/oms"
        orig_reqsuite_request = kite.reqsession.request

        def _intercepted_session_request(method, url, **kwargs):
            headers = dict(kwargs.get("headers") or {})
            headers["Authorization"] = f"enctoken {clean_token}"
            headers["X-Kite-Version"] = "3.0.0"
            headers["User-Agent"] = (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
            )
            kwargs["headers"] = headers
            # Public instruments CSV lives on api.kite.trade/instruments, not /oms/instruments
            if "/oms/instruments" in url:
                url = url.replace("https://kite.zerodha.com/oms/instruments", "https://api.kite.trade/instruments")
            return orig_reqsuite_request(method, url, **kwargs)

        kite.reqsession.request = _intercepted_session_request

    return kite


async def start_trading_pipeline(api_key: str, access_token: str, auth_mode: str = "oauth"):
    """Initializes or restarts the paper-only KiteTicker + 5m Bar Worker."""
    # Outside the catch-all: an unsafe mode must never be swallowed as a
    # background connectivity failure and then continue with a live router.
    require_paper_only(
        configured_at_import=PAPER_TRADING_MODE,
        runtime_setting=os.getenv("PAPER_MODE", "true"),
    )
    try:
        kite = build_kite_client(api_key=api_key, access_token=access_token, auth_mode=auth_mode)
        engine_state["kite"] = kite
        engine_state["api_key"] = api_key
        engine_state["access_token"] = access_token
        engine_state["auth_mode"] = auth_mode

        if engine_state.get("bar_worker"):
            engine_state["bar_worker"].running = False
        if engine_state.get("worker_task"):
            engine_state["worker_task"].cancel()
        if engine_state.get("chain_mgr") and getattr(engine_state["chain_mgr"], "kws", None):
            try:
                if engine_state["chain_mgr"].kws.is_connected():
                    engine_state["chain_mgr"].kws.close()
            except Exception:
                pass

        state_store = PositionStateStore(db_path=DB_PATH)
        auditor = PaperAuditEngine(log_file=AUDIT_LOG_PATH)

        # Ensure router and FSM are immediately available even before bootstrapper finishes
        limiter = KiteRateLimiter(rate_per_sec=7)
        empty_df = pd.DataFrame()
        temp_router = KiteOrderRouter(
            kite=kite,
            limiter=limiter,
            tick_cache={},
            paper_mode=PAPER_TRADING_MODE,
        )
        temp_fsm = SyndicateStateMachine(
            router=temp_router,
            instrument_df=empty_df,
            state_store=state_store,
            auditor=auditor,
            get_live_spot_fn=lambda _: 0.0,
        )
        engine_state["router"] = temp_router
        engine_state["fsm"] = temp_fsm

        bootstrapper = MorningBootstrapper(kite=kite, db_path=DB_PATH)
        spot_tokens, fut_tokens, options_df = await asyncio.to_thread(bootstrapper.run_0845_bootstrap)

        loop = asyncio.get_running_loop()
        raw_tok = access_token.split("ENCTOKEN:", 1)[1].strip() if access_token.startswith("ENCTOKEN:") else access_token
        chain_mgr = DynamicOptionChainManager(
            api_key=api_key or "kitefront",
            access_token=raw_tok,
            spot_tokens=spot_tokens,
            fut_tokens=fut_tokens,
            options_df=options_df,
            loop=loop,
        )
        try:
            chain_mgr.start_websocket_thread()
        except Exception as ws_err:
            logger.warning("Kite ticker connection issue (%s)", type(ws_err).__name__)

        router = KiteOrderRouter(
            kite=kite,
            limiter=limiter,
            tick_cache=chain_mgr.tick_cache,
            paper_mode=PAPER_TRADING_MODE,
        )
        fsm = SyndicateStateMachine(
            router=router,
            instrument_df=options_df,
            state_store=state_store,
            auditor=auditor,
            get_live_spot_fn=chain_mgr.get_live_spot,
        )

        bar_worker = BarAggregatorWorker(
            kite=kite,
            chain_mgr=chain_mgr,
            fsm=fsm,
            router=router,
            trading_capital=TRADING_CAPITAL,
        )
        try:
            await bar_worker.seed_historical_bars()
        except Exception as hist_err:
            logger.warning("Historical bar seeding deferred (%s)", type(hist_err).__name__)

        worker_task = asyncio.create_task(bar_worker.run_forever())

        engine_state["chain_mgr"] = chain_mgr
        engine_state["router"] = router
        engine_state["fsm"] = fsm
        engine_state["bar_worker"] = bar_worker
        engine_state["worker_task"] = worker_task
        logger.info("Syndicate Live Trading Pipeline initialized and running.")
    except Exception as e:
        logger.error("Background paper pipeline failed (%s); credentials suppressed", type(e).__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Fail before reconnecting a Kite account or starting any worker.
    require_paper_only(
        configured_at_import=PAPER_TRADING_MODE,
        runtime_setting=os.getenv("PAPER_MODE", "true"),
    )
    saved_key = engine_state.get("api_key")
    saved_tok = engine_state.get("access_token")
    saved_mode = engine_state.get("auth_mode", "oauth")
    if saved_tok and saved_key != "your_api_key":
        try:
            if saved_tok.startswith("ENCTOKEN:"):
                saved_mode = "enctoken"
            kite = build_kite_client(saved_key or "kitefront", saved_tok, saved_mode)
            profile = await asyncio.to_thread(kite.profile)
            try:
                margins = await asyncio.to_thread(kite.margins)
                avail_cash = margins.get("equity", {}).get("net", 0.0)
            except Exception:
                avail_cash = 0.0
            engine_state["kite"] = kite
            engine_state["auth_mode"] = saved_mode
            engine_state["user_id"] = profile.get("user_id")
            engine_state["user_name"] = profile.get("user_name")
            engine_state["available_margin"] = avail_cash
            asyncio.create_task(start_trading_pipeline(saved_key or "kitefront", saved_tok, saved_mode))
            logger.info("Standalone encrypted broker session auto-connected")
        except Exception as e:
            logger.warning("Saved broker session unavailable (%s); generate a new session", type(e).__name__)
    yield
    if engine_state.get("bar_worker"):
        engine_state["bar_worker"].running = False
    if engine_state.get("chain_mgr") and getattr(engine_state["chain_mgr"], "kws", None):
        try:
            if engine_state["chain_mgr"].kws.is_connected():
                engine_state["chain_mgr"].kws.close()
        except Exception:
            pass


app = FastAPI(title="Syndicate Options Execution Engine", lifespan=lifespan)

# The operational legacy API is DENY-BY-DEFAULT until an independent
# high-entropy SYNDICATE_OPERATOR_TOKEN is configured and presented.
# Register before CORS so the latter only handles explicit-origin preflight.
app.add_middleware(LegacyOperatorGuard)
app.add_middleware(
    CORSMiddleware,
    allow_origins=trusted_cors_origins(),
    allow_methods=["GET", "POST", "HEAD", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/")
async def serve_terminal():
    return FileResponse("syndicate_signal_terminal.html")


# ============================================================================
# KITE API CONFIGURATION & HARDENED 3-STEP TOTP AUTO-TOKEN GENERATOR
# ============================================================================

class KiteConfigPayload(BaseModel):
    api_key: str = ""
    api_secret: str = ""
    access_token: str = ""
    request_token: str = ""


class KiteAutoLoginPayload(BaseModel):
    user_id: str
    password: str
    totp_secret_or_code: str
    api_key: str = ""
    api_secret: str = ""


class OrderPayload(BaseModel):
    exchange: str
    tradingsymbol: str
    instrument_token: int
    quantity: int
    lot_size: int = 1
    underlying: str = ""
    opt_type: str = "CE"
    transaction_type: str = "BUY"


def _compute_totp_pin(raw_input: str) -> str:
    """
    Accepts either:
    1) A 6-digit numeric TOTP pin (e.g. '123456' or '123 456')
    2) A Base32 TOTP Secret Key (e.g. 'JBSWY3DPEHPK3PXP')
    3) An otpauth://totp/... URI copied from an authenticator QR code
    """
    raw = raw_input.strip()
    if raw.lower().startswith("otpauth://"):
        parsed_uri = urlparse(raw)
        uri_params = parse_qs(parsed_uri.query)
        if "secret" in uri_params and uri_params["secret"]:
            raw = uri_params["secret"][0]

    cleaned = re.sub(r"[\s\-]+", "", raw)
    if cleaned.isdigit() and len(cleaned) == 6:
        return cleaned

    b32_secret = cleaned.upper().rstrip("=")
    if not re.fullmatch(r"[A-Z2-7]+", b32_secret):
        raise ValueError(
            "Invalid TOTP format: Enter either your current 6-digit TOTP PIN or your Base32 TOTP Secret Key (A-Z, 2-7)."
        )
    missing_padding = len(b32_secret) % 8
    if missing_padding:
        b32_secret += "=" * (8 - missing_padding)

    try:
        totp = pyotp.TOTP(b32_secret)
        return totp.now()
    except Exception as e:
        raise ValueError(f"Could not generate TOTP code from Base32 secret: {e}")


def _extract_param_from_url(url: str, param_name: str) -> Optional[str]:
    """Extracts a query parameter from a URL query string or fragment."""
    parsed = urlparse(url)
    q_params = parse_qs(parsed.query)
    if param_name in q_params and q_params[param_name]:
        return q_params[param_name][0]
    if parsed.fragment:
        frag_params = parse_qs(parsed.fragment)
        if param_name in frag_params and frag_params[param_name]:
            return frag_params[param_name][0]
    return None


def _headless_kite_token_exchange(payload: KiteAutoLoginPayload) -> Tuple[str, str]:
    """
    Executes Zerodha login + 2FA TOTP + OAuth request_token interception.
    If OAuth app is unconfigured, expired, or fails, automatically falls back to
    Zerodha's authenticated web 'enctoken' so login NEVER fails when User ID + Password + TOTP are valid!
    Returns (token_string, auth_mode) where auth_mode is 'oauth' or 'enctoken'.
    """
    user_id = payload.user_id.strip().upper()
    password = payload.password.strip()
    api_key = payload.api_key.strip()
    api_secret = payload.api_secret.strip()

    session = requests.Session()
    base_headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "X-Kite-Version": "3.0.0",
        "X-Kite-Userid": user_id,
        "Origin": "https://kite.zerodha.com",
        "Referer": "https://kite.zerodha.com/",
    }

    try:
        session.get("https://kite.zerodha.com/", headers=base_headers, timeout=10)
    except Exception:
        pass

    # STEP 1: Primary Login (/api/login)
    r1 = session.post(
        "https://kite.zerodha.com/api/login",
        data={"user_id": user_id, "password": password},
        headers=base_headers,
        timeout=12,
    )
    try:
        data1 = r1.json()
    except Exception:
        raise ValueError(f"Step 1 Zerodha login returned non-JSON (HTTP {r1.status_code}).")

    if data1.get("status") != "success":
        raise ValueError(f"Zerodha Step 1 Login Error: {data1.get('message', 'Invalid User ID or Password.')}")

    request_id = data1["data"]["request_id"]
    twofa_type = data1["data"].get("twofa_type", "totp")

    # STEP 2: 2FA TOTP Verification (/api/twofa)
    raw_totp = payload.totp_secret_or_code.strip()
    totp_pin = _compute_totp_pin(raw_totp)

    def _post_twofa(pin_code: str):
        return session.post(
            "https://kite.zerodha.com/api/twofa",
            data={
                "user_id": user_id,
                "request_id": request_id,
                "twofa_value": pin_code,
                "twofa_type": twofa_type,
                "skip_session": "true",
            },
            headers=base_headers,
            timeout=12,
        )

    r2 = _post_twofa(totp_pin)
    try:
        data2 = r2.json()
    except Exception:
        raise ValueError(f"Step 2 TOTP verification returned non-JSON (HTTP {r2.status_code}).")

    # If user provided a Base32 secret and the code just rolled over at a 30s boundary, retry once
    if data2.get("status") != "success" and not re.sub(r"\s+", "", raw_totp).isdigit():
        time.sleep(1.2)
        totp_pin_retry = _compute_totp_pin(raw_totp)
        if totp_pin_retry != totp_pin:
            r2 = _post_twofa(totp_pin_retry)
            try:
                data2 = r2.json()
            except Exception:
                pass

    if data2.get("status") != "success":
        raise ValueError(
            f"Zerodha Step 2 TOTP Error: {data2.get('message', 'Invalid TOTP code or secret.')} "
            "(If using a 6-digit PIN, make sure it hasn't expired; or paste your Base32 TOTP Secret instead)."
        )

    # Extract enctoken from cookies or response headers
    enctoken = session.cookies.get("enctoken")
    if not enctoken:
        for c in session.cookies:
            if c.name == "enctoken" and c.value:
                enctoken = c.value
                break

    # Placeholder check: if user left dummy/placeholder api_key or api_secret, use enctoken immediately
    is_placeholder_key = (
        not api_key
        or not api_secret
        or api_key.lower() in ("your_api_key", "kitefront", "none", "null")
        or api_secret.lower() in ("your_api_secret", "none", "null")
    )
    if is_placeholder_key:
        if enctoken:
            logger.info("Authenticated via Zerodha web enctoken (no Kite Connect API Key/Secret needed).")
            return f"ENCTOKEN:{enctoken}", "enctoken"
        raise ValueError("Login succeeded, but neither enctoken nor valid Kite Connect API Key/Secret were found.")

    # STEP 3: OAuth Redirect Chain Interceptor (allow_redirects=False prevents localhost ConnectionErrors)
    kite = KiteConnect(api_key=api_key)
    current_url = kite.login_url()
    request_token: Optional[str] = None
    visited_urls = []

    for _hop in range(10):
        visited_urls.append(current_url)
        req_tok = _extract_param_from_url(current_url, "request_token")
        if req_tok:
            request_token = req_tok
            break

        try:
            resp = session.get(current_url, headers=base_headers, allow_redirects=False, timeout=12)
        except requests.RequestException as e:
            req_tok = _extract_param_from_url(current_url, "request_token")
            if req_tok:
                request_token = req_tok
                break
            logger.warning("OAuth redirect transport failed (%s); request URL suppressed", type(e).__name__)
            break

        location = resp.headers.get("Location")
        if location:
            next_url = urljoin(current_url, location)
            req_tok = _extract_param_from_url(next_url, "request_token")
            if req_tok:
                request_token = req_tok
                break

            err_status = _extract_param_from_url(next_url, "status")
            err_msg = _extract_param_from_url(next_url, "message")
            if err_status == "error" or err_msg:
                if enctoken:
                    logger.warning("OAuth app rejected redirect; switching to legacy broker fallback")
                    return f"ENCTOKEN:{enctoken}", "enctoken"
                raise ValueError("Kite Connect authorization failed. Check redirect settings.")

            # Handle first-time app authorization /connect/finish?sess_id=...
            sess_id = _extract_param_from_url(next_url, "sess_id")
            if "connect/finish" in next_url and sess_id:
                finish_resp = session.post(
                    "https://kite.zerodha.com/connect/finish",
                    data={"sess_id": sess_id, "api_key": api_key, "authorize": "1"},
                    headers=base_headers,
                    allow_redirects=False,
                    timeout=12,
                )
                fin_loc = finish_resp.headers.get("Location", "")
                req_tok = _extract_param_from_url(fin_loc, "request_token")
                if req_tok:
                    request_token = req_tok
                    break
                if fin_loc:
                    current_url = urljoin(next_url, fin_loc)
                    continue

            current_url = next_url
            continue

        body_text = resp.text or ""
        match = re.search(r"request_token=([a-zA-Z0-9]+)", body_text)
        if match:
            request_token = match.group(1)
            break

        # If HTML page contains a form for /connect/finish with sess_id, submit it
        sess_match = re.search(r'name=["\']sess_id["\']\s+value=["\']([^"\']+)["\']', body_text)
        if not sess_match:
            sess_match = re.search(r"sess_id=([a-zA-Z0-9]+)", current_url)
        if sess_match and ("connect/finish" in body_text or "authorize" in body_text.lower()):
            sid = sess_match.group(1)
            finish_resp = session.post(
                "https://kite.zerodha.com/connect/finish",
                data={"sess_id": sid, "api_key": api_key, "authorize": "1"},
                headers=base_headers,
                allow_redirects=False,
                timeout=12,
            )
            fin_loc = finish_resp.headers.get("Location", "")
            req_tok = _extract_param_from_url(fin_loc, "request_token")
            if req_tok:
                request_token = req_tok
                break

        break

    if not request_token:
        if enctoken:
            logger.warning(
                "OAuth redirect did not yield request_token; redirect URL suppressed. "
                "Automatically using authenticated Zerodha enctoken fallback."
            )
            return f"ENCTOKEN:{enctoken}", "enctoken"
        raise ValueError(
            "Could not extract request_token from Kite OAuth flow. "
            "Check your Kite Developer App Redirect URL or leave API Key/Secret blank to use Direct Enctoken login."
        )

    # STEP 4: Exchange request_token + api_secret for Official Access Token
    try:
        session_data = kite.generate_session(request_token=request_token, api_secret=api_secret)
        return session_data["access_token"], "oauth"
    except Exception as e:
        if enctoken:
            logger.warning(
                "generate_session failed; using legacy broker fallback without logging token details."
            )
            return f"ENCTOKEN:{enctoken}", "enctoken"
        raise ValueError("Request-token exchange failed. Check Kite API configuration.")


@app.post("/api/kite/configure")
async def configure_and_test_kite(payload: KiteConfigPayload):
    try:
        api_key = payload.api_key.strip() or engine_state.get("api_key", "") or "kitefront"
        api_secret = payload.api_secret.strip() or engine_state.get("api_secret", "")
        raw_access = payload.access_token.strip()
        raw_req = payload.request_token.strip()

        if api_secret:
            engine_state["api_secret"] = api_secret

        # Smart detection: if the user pasted a full redirect URL or request_token into the access_token field
        if raw_access and ("request_token=" in raw_access or raw_access.startswith("http")):
            extracted = _extract_param_from_url(raw_access, "request_token")
            if extracted:
                raw_req = extracted
                raw_access = ""

        if raw_req and ("request_token=" in raw_req or raw_req.startswith("http")):
            extracted = _extract_param_from_url(raw_req, "request_token")
            if extracted:
                raw_req = extracted

        final_token = raw_access
        auth_mode = "enctoken" if final_token.startswith("ENCTOKEN:") else "oauth"

        if raw_req:
            if not api_secret:
                raise ValueError("API Secret is required to exchange a Request Token.")
            kite_tmp = KiteConnect(api_key=api_key)
            session = await asyncio.to_thread(kite_tmp.generate_session, raw_req, api_secret=api_secret)
            final_token = session["access_token"]
            auth_mode = "oauth"

        if not final_token:
            raise ValueError("Provide an Access Token, ENCTOKEN:..., Request Token + API Secret, or use Auto-Generate.")

        # Validate token against Kite profile() with automatic fallback
        kite = None
        profile = None
        try:
            kite = build_kite_client(api_key=api_key, access_token=final_token, auth_mode=auth_mode)
            profile = await asyncio.to_thread(kite.profile)
        except Exception as primary_err:
            # Fallback 1: Did the user paste a raw Zerodha enctoken without the 'ENCTOKEN:' prefix?
            if auth_mode != "enctoken":
                try:
                    kite_enc = build_kite_client(api_key=api_key, access_token=f"ENCTOKEN:{final_token}", auth_mode="enctoken")
                    profile = await asyncio.to_thread(kite_enc.profile)
                    kite = kite_enc
                    final_token = f"ENCTOKEN:{final_token}"
                    auth_mode = "enctoken"
                except Exception:
                    pass

            # Fallback 2: Did the user paste a 32-char request_token into the access_token box?
            if profile is None and not raw_req and api_secret and len(final_token) == 32 and not final_token.startswith("ENCTOKEN:"):
                try:
                    kite_tmp = KiteConnect(api_key=api_key)
                    session = await asyncio.to_thread(kite_tmp.generate_session, final_token, api_secret=api_secret)
                    final_token = session["access_token"]
                    auth_mode = "oauth"
                    kite = build_kite_client(api_key=api_key, access_token=final_token, auth_mode=auth_mode)
                    profile = await asyncio.to_thread(kite.profile)
                except Exception as ex_err:
                    raise ValueError(f"Token verification & request_token exchange failed: {ex_err}")

            if profile is None:
                raise ValueError(f"Kite verification failed: {primary_err}")

        try:
            margins = await asyncio.to_thread(kite.margins)
            avail_cash = margins.get("equity", {}).get("net", 0.0)
        except Exception:
            avail_cash = 0.0

        user_id = profile.get("user_id", "")
        user_name = profile.get("user_name", "")
        engine_state["kite"] = kite
        engine_state["user_id"] = user_id
        engine_state["user_name"] = user_name
        engine_state["available_margin"] = avail_cash
        engine_state["auth_mode"] = auth_mode

        save_runtime_env_file(
            api_key=api_key,
            api_secret=api_secret,
            access_token=final_token,
            user_id=user_id,
            auth_mode=auth_mode,
        )

        async def _load_instruments_and_pipeline():
            try:
                if engine_state.get("full_instruments_df") is None:
                    logger.info("Downloading NFO, BFO, and NSE master instruments for search...")
                    nfo = await asyncio.to_thread(kite.instruments, "NFO")
                    bfo = await asyncio.to_thread(kite.instruments, "BFO")
                    nse = await asyncio.to_thread(kite.instruments, "NSE")
                    engine_state["full_instruments_df"] = pd.DataFrame(nfo + bfo + nse)
            except Exception as inst_err:
                logger.warning("Instrument master download deferred (%s)", type(inst_err).__name__)
            await start_trading_pipeline(api_key, final_token, auth_mode)

        asyncio.create_task(_load_instruments_and_pipeline())

        return {
            "status": "CONNECTED",
            "auth_mode": auth_mode,
            "user_id": user_id,
            "user_name": user_name,
            "available_margin": avail_cash,
            # Never return raw Kite tokens to browsers or client storage.
            "saved_to_disk": "encrypted private broker vault",
        }
    except Exception as e:
        # Third-party errors may contain request tokens, redirect query strings
        # or full authorization URLs. Never log or echo their raw text.
        logger.error("Kite configure failed (%s)", type(e).__name__)
        raise HTTPException(status_code=400, detail="Kite configuration failed. Check broker credentials and retry.")


@app.post("/api/kite/auto-token")
async def generate_token_from_ui(payload: KiteAutoLoginPayload):
    """Generates access_token (or enctoken fallback) directly from UI details, saves to .env.runtime, and starts pipeline."""
    try:
        access_token, _auth_mode = await asyncio.to_thread(_headless_kite_token_exchange, payload)
        return await configure_and_test_kite(
            KiteConfigPayload(
                api_key=payload.api_key.strip(),
                api_secret=payload.api_secret.strip(),
                access_token=access_token,
            )
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Auto-token login failed (%s)", type(e).__name__)
        raise HTTPException(status_code=400, detail="Kite authentication failed. Check user ID, password and TOTP.")


@app.get("/api/kite/callback")
async def kite_oauth_callback(request_token: str = "", status: str = ""):
    if status != "success" or not request_token:
        raise HTTPException(status_code=400, detail="Kite login failed or cancelled.")

    api_key = engine_state.get("api_key") or KITE_API_KEY
    api_secret = engine_state.get("api_secret") or KITE_API_SECRET
    await configure_and_test_kite(
        KiteConfigPayload(api_key=api_key, api_secret=api_secret, request_token=request_token)
    )
    return RedirectResponse(url="/")


@app.get("/api/kite/search")
async def search_kite_symbols(q: str, exchange: str = "ALL"):
    kite: Optional[KiteConnect] = engine_state.get("kite")
    df: Optional[pd.DataFrame] = engine_state.get("full_instruments_df")
    if not kite:
        raise HTTPException(status_code=400, detail="Connect and verify your Kite API first.")

    if df is None or df.empty:
        nfo = await asyncio.to_thread(kite.instruments, "NFO")
        bfo = await asyncio.to_thread(kite.instruments, "BFO")
        nse = await asyncio.to_thread(kite.instruments, "NSE")
        df = pd.DataFrame(nfo + bfo + nse)
        engine_state["full_instruments_df"] = df

    sub = df.copy()
    if exchange != "ALL":
        sub = sub[sub["exchange"] == exchange]

    for token in q.upper().split():
        sub = sub[
            sub["tradingsymbol"].astype(str).str.contains(token, na=False, regex=False)
            | sub["name"].astype(str).str.contains(token, na=False, regex=False)
        ]

    matches = sub.head(15).copy()
    if matches.empty:
        return {"results": []}

    quote_keys = [f"{r['exchange']}:{r['tradingsymbol']}" for _, r in matches.iterrows()]
    try:
        quotes = await asyncio.to_thread(kite.quote, quote_keys)
    except Exception:
        quotes = {}

    results = []
    for _, row in matches.iterrows():
        key = f"{row['exchange']}:{row['tradingsymbol']}"
        q_data = quotes.get(key, {})
        depth = q_data.get("depth", {})
        bid = depth.get("buy", [{}])[0].get("price", 0.0) if depth.get("buy") else 0.0
        ask = depth.get("sell", [{}])[0].get("price", 0.0) if depth.get("sell") else 0.0

        results.append({
            "exchange": row["exchange"],
            "tradingsymbol": row["tradingsymbol"],
            "name": row["name"],
            "instrument_token": int(row["instrument_token"]),
            "instrument_type": row["instrument_type"],
            "strike": float(row["strike"] or 0),
            "lot_size": int(row["lot_size"] or 1),
            "expiry": str(row["expiry"]) if pd.notna(row["expiry"]) else "",
            "last_price": q_data.get("last_price", 0.0),
            "bid": bid,
            "ask": ask,
        })

    return {"results": results}


# ============================================================================
# LIVE SIGNALS, ACTIVE POSITIONS, REAL-TIME P&L & SQUARE-OFF ENDPOINTS
# ============================================================================

@app.post("/api/signals/publish")
async def publish_manual_signal(signal_data: dict):
    signal_data["id"] = f"LIVE-{int(time.time() * 1000)}"
    signal_data["probationLeftSec"] = 900
    engine_state["manual_signals"].insert(0, signal_data)
    return {"status": "PUBLISHED", "signal": signal_data}


@app.get("/api/live-signals")
async def get_live_signals():
    fsm: Optional[SyndicateStateMachine] = engine_state.get("fsm")
    chain_mgr: Optional[DynamicOptionChainManager] = engine_state.get("chain_mgr")
    router: Optional[KiteOrderRouter] = engine_state.get("router")
    live_list = list(engine_state.get("manual_signals", []))

    if fsm and chain_mgr and router:
        for _, pos in fsm.active_positions.items():
            if pos.state == TradeState.CLOSED:
                continue

            opt_type = "CE" if pos.direction == "BULL" else "PE"
            opt_tick = chain_mgr.tick_cache.get(pos.long_opt_token, {})
            live_ltp = opt_tick.get("last_price", pos.entry_opt_price)
            _, _, spread_pct = router.get_l1_book(pos.long_opt_token)

            entry_low = round(pos.entry_opt_price * 0.98, 1)
            entry_high = round(pos.entry_opt_price * 1.02, 1)
            opt_sl = round(max(0.5, pos.entry_opt_price - (1.2 * pos.atr_15m * abs(pos.delta))), 1)
            t1 = round(pos.entry_opt_price + (2.0 * pos.atr_15m * abs(pos.delta)), 1)
            t2 = round(pos.entry_opt_price + (3.0 * pos.atr_15m * abs(pos.delta)), 1)

            mode_map = {
                "PROBATION": "Scalping",
                "SESSION_TREND": "Intraday",
                "SWING_SPREAD": "Swing",
            }
            elapsed_sec = int(time.time() - pos.entry_time)
            probation_left = max(0, 900 - elapsed_sec) if pos.state == TradeState.PROBATION else 0

            live_list.append({
                "id": pos.trade_id,
                "mode": mode_map.get(pos.state.value, "Intraday"),
                "segment": "INDEX" if pos.category.value == "INDEX_OPT" else "STOCK",
                "symbol": pos.underlying,
                "tradingsymbol": pos.long_opt_symbol,
                "exchange": pos.exchange,
                "instrument_token": pos.long_opt_token,
                "strike": pos.long_opt_symbol,
                "optType": opt_type,
                "entryLow": entry_low,
                "entryHigh": entry_high,
                "ltp": live_ltp,
                "sl": opt_sl,
                "targetLow": t1,
                "targetHigh": t2,
                "lotSize": pos.lot_size,
                "spotLevel": f"Spot SL Anchor: ₹{pos.synthetic_spot_sl}",
                "er": 0.55,
                "spreadPct": spread_pct if spread_pct < 100 else 0.0,
                "probationLeftSec": probation_left,
                "note": f"State: {pos.state.value} | DTE: {pos.dte}d",
            })

    return {
        "connected": bool(chain_mgr and getattr(chain_mgr, "kws", None) and chain_mgr.kws.is_connected()),
        "signals": live_list,
    }


@app.get("/api/positions")
async def get_live_positions_and_pnl():
    """Returns all open positions with real-time LTP, unrealized Rupee P&L, and % return."""
    fsm: Optional[SyndicateStateMachine] = engine_state.get("fsm")
    chain_mgr: Optional[DynamicOptionChainManager] = engine_state.get("chain_mgr")
    if not fsm:
        return {"positions": [], "total_pnl": 0.0, "open_count": 0, "paper_mode": PAPER_TRADING_MODE}

    positions_out = []
    total_pnl = 0.0

    for trade_id, pos in list(fsm.active_positions.items()):
        if pos.state == TradeState.CLOSED:
            continue

        if chain_mgr and getattr(chain_mgr, "kws", None) and chain_mgr.kws.is_connected():
            if pos.long_opt_token not in chain_mgr.subscribed_option_tokens:
                chain_mgr.kws.subscribe([pos.long_opt_token])
                chain_mgr.kws.set_mode(chain_mgr.kws.MODE_FULL, [pos.long_opt_token])
                chain_mgr.subscribed_option_tokens.add(pos.long_opt_token)

        long_tick = chain_mgr.tick_cache.get(pos.long_opt_token, {}) if chain_mgr else {}
        long_ltp = float(long_tick.get("last_price", pos.entry_opt_price))
        long_pnl = (long_ltp - pos.entry_opt_price) * pos.quantity

        short_pnl = 0.0
        short_ltp = 0.0
        if pos.short_opt_token and pos.short_opt_entry_price:
            short_tick = chain_mgr.tick_cache.get(pos.short_opt_token, {}) if chain_mgr else {}
            short_ltp = float(short_tick.get("last_price", pos.short_opt_entry_price))
            short_pnl = (pos.short_opt_entry_price - short_ltp) * pos.quantity

        net_pnl = round(long_pnl + short_pnl, 2)
        invested = max(1.0, pos.entry_opt_price * pos.quantity)
        roi_pct = round((net_pnl / invested) * 100.0, 2)
        total_pnl += net_pnl

        spot_ltp = chain_mgr.get_live_spot(pos.underlying) if chain_mgr else pos.entry_spot

        positions_out.append({
            "trade_id": trade_id,
            "underlying": pos.underlying,
            "category": pos.category.value,
            "direction": pos.direction,
            "state": pos.state.value,
            "exchange": pos.exchange,
            "long_opt_symbol": pos.long_opt_symbol,
            "short_opt_symbol": pos.short_opt_symbol,
            "quantity": pos.quantity,
            "lots": pos.lots,
            "lot_size": pos.lot_size,
            "entry_opt_price": round(pos.entry_opt_price, 2),
            "live_opt_ltp": round(long_ltp, 2),
            "short_opt_ltp": round(short_ltp, 2) if pos.short_opt_symbol else None,
            "entry_spot": round(pos.entry_spot, 2),
            "live_spot": round(spot_ltp, 2) if spot_ltp > 0 else pos.entry_spot,
            "synthetic_spot_sl": round(pos.synthetic_spot_sl, 2),
            "pnl": net_pnl,
            "roi_pct": roi_pct,
            "dte": pos.dte,
            "bars_in_probation": pos.bars_in_probation,
        })

    return {
        "positions": positions_out,
        "total_pnl": round(total_pnl, 2),
        "open_count": len(positions_out),
        "paper_mode": PAPER_TRADING_MODE,
    }


@app.post("/api/positions/{trade_id}/exit")
async def square_off_single_position(trade_id: str):
    """1-click square-off for an individual open position."""
    fsm: Optional[SyndicateStateMachine] = engine_state.get("fsm")
    router: Optional[KiteOrderRouter] = engine_state.get("router")
    if not fsm or not router:
        raise HTTPException(status_code=400, detail="Engine not initialized.")

    pos = fsm.active_positions.get(trade_id)
    if not pos or pos.state == TradeState.CLOSED:
        raise HTTPException(status_code=404, detail=f"Open position {trade_id} not found.")

    await router.safe_close_position(pos)
    fsm.persist(pos)
    return {"status": "CLOSED", "trade_id": trade_id, "symbol": pos.long_opt_symbol}


@app.post("/kill-switch")
async def emergency_kill_switch():
    """Emergency 1-click square-off for ALL open positions."""
    fsm: Optional[SyndicateStateMachine] = engine_state.get("fsm")
    router: Optional[KiteOrderRouter] = engine_state.get("router")
    if not fsm or not router:
        raise HTTPException(status_code=400, detail="Engine not initialized.")

    closed_ids = []
    for trade_id, pos in list(fsm.active_positions.items()):
        if pos.state not in (TradeState.CLOSED, TradeState.EXITING):
            await router.safe_close_position(pos)
            fsm.persist(pos)
            closed_ids.append(trade_id)

    return {"status": "KILL_SWITCH_EXECUTED", "closed_trades": closed_ids}


@app.post("/api/kite/order")
async def place_manual_limit_chase_order(payload: OrderPayload):
    """Executes a pegged limit-chase order from a signal card and registers it in Active Positions."""
    router: Optional[KiteOrderRouter] = engine_state.get("router")
    chain_mgr: Optional[DynamicOptionChainManager] = engine_state.get("chain_mgr")
    fsm: Optional[SyndicateStateMachine] = engine_state.get("fsm")
    if not router or not fsm:
        raise HTTPException(status_code=400, detail="Kite engine not connected yet.")

    if chain_mgr and getattr(chain_mgr, "kws", None) and chain_mgr.kws.is_connected():
        if payload.instrument_token not in chain_mgr.subscribed_option_tokens:
            chain_mgr.kws.subscribe([payload.instrument_token])
            chain_mgr.kws.set_mode(chain_mgr.kws.MODE_FULL, [payload.instrument_token])
            chain_mgr.subscribed_option_tokens.add(payload.instrument_token)
            await asyncio.sleep(0.35)

    filled_qty, avg_px = await router.execute_pegged_limit_chase(
        exchange=payload.exchange,
        tradingsymbol=payload.tradingsymbol,
        token=payload.instrument_token,
        transaction_type=payload.transaction_type,
        quantity=payload.quantity,
        max_spread_pct=1.5,
    )
    if filled_qty <= 0:
        raise HTTPException(status_code=400, detail="Order aborted (spread too wide or unfilled).")

    underlying = payload.underlying or payload.tradingsymbol[:6]
    is_index = any(idx in payload.tradingsymbol.upper() for idx in ("NIFTY", "SENSEX", "BANKNIFTY"))
    spot_px = (chain_mgr.get_live_spot(underlying) if chain_mgr else 0.0) or avg_px
    direction = "BEAR" if payload.opt_type.upper() == "PE" else "BULL"
    sign = 1.0 if direction == "BULL" else -1.0
    atr_est = max(5.0, spot_px * 0.004)
    lot_sz = max(1, payload.lot_size)

    trade_id = f"SYN-{datetime.now().strftime('%H%M%S')}-{payload.tradingsymbol}"
    pos = ActivePosition(
        trade_id=trade_id,
        underlying=underlying,
        category=InstrumentCategory.INDEX_OPT if is_index else InstrumentCategory.STOCK_OPT,
        sector="INDEX" if is_index else "EQUITY",
        direction=direction,
        state=TradeState.PROBATION,
        spot_token=chain_mgr.spot_tokens.get(underlying, 0) if chain_mgr else 0,
        fut_token=chain_mgr.fut_tokens.get(underlying, 0) if chain_mgr else 0,
        long_opt_token=payload.instrument_token,
        long_opt_symbol=payload.tradingsymbol,
        exchange=payload.exchange,
        dte=7,
        lot_size=lot_sz,
        lots=max(1, filled_qty // lot_sz),
        quantity=filled_qty,
        entry_spot=spot_px,
        entry_opt_price=avg_px,
        atr_15m=atr_est,
        daily_atr=atr_est * 3.0,
        delta=0.52 if direction == "BULL" else -0.52,
        synthetic_spot_sl=round(spot_px - (sign * 1.2 * atr_est), 2),
    )
    fsm.active_positions[trade_id] = pos
    fsm.persist(pos)

    return {"status": "FILLED", "trade_id": trade_id, "filled_quantity": filled_qty, "avg_price": avg_px}


@app.get("/health")
async def health_check():
    chain_mgr: Optional[DynamicOptionChainManager] = engine_state.get("chain_mgr")
    return {
        "status": "ONLINE",
        "kite_authenticated": engine_state.get("kite") is not None,
        "auth_mode": engine_state.get("auth_mode", "oauth"),
        "user_id": engine_state.get("user_id"),
        "user_name": engine_state.get("user_name"),
        "available_margin": engine_state.get("available_margin", 0.0),
        "paper_mode": PAPER_TRADING_MODE,
        "websocket_connected": bool(chain_mgr and getattr(chain_mgr, "kws", None) and chain_mgr.kws.is_connected()),
    }