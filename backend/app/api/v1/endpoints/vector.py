"""Authenticated VECTOR status. Research evidence is not actionable signals."""
from datetime import datetime,timezone
from fastapi import APIRouter,Depends,Response
from app.core.auth import UserContext,get_current_user
from app.services.exchanges.kite import accounts,ticker_manager
from app.engines.vector.journal import scope_key

router=APIRouter(prefix="/vector",tags=["vector"])


@router.get("/signals/status")
async def status(response: Response,user: UserContext=Depends(get_current_user)):
    response.headers["Cache-Control"]="no-store, private"
    result={"mode":"RESEARCH","live_execution":False,"publication_ready":False,
            "account_scope":None,"capture_connected":False,"signals":[],
            "server_now_ms":int(datetime.now(timezone.utc).timestamp()*1000),
            "reason":"VALIDATION_REQUIRED"}
    # Simulation and foreign scopes cannot inspect a real account's feed.
    if user.view=="simulation" or not user.user_id:
        return {**result,"reason":"REAL_WORKSPACE_REQUIRED"}
    acct=accounts.get_active(user.user_id)
    if acct is None or acct.is_paper or accounts.is_sim_account(acct):
        return {**result,"reason":"MARKET_DATA_ACCOUNT_REQUIRED"}
    account=str(acct.id)
    result["account_scope"]=scope_key(user.user_id,account)
    if not acct.connected or getattr(acct,"token_is_live",None) is not True:
        return {**result,"reason":"MARKET_DATA_LOGIN_REQUIRED"}
    capture=ticker_manager.vector_capture_status(user.user_id,account)
    result["capture_connected"]=capture.get("started") is True and capture.get("connected") is True
    # Do not read or reinterpret research journal entries as live signals.
    # No runtime admission policy or authenticated signal publication is
    # established yet. No start or order endpoint is exposed.
    return result
