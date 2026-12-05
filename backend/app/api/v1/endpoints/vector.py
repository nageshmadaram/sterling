"""Authenticated VECTOR status. Research evidence is not actionable signals."""
import asyncio
import sqlite3
from datetime import datetime,timezone
from fastapi import APIRouter,Depends,Response,Query
from app.core.auth import UserContext,get_current_user
from app.services.exchanges.kite import accounts,ticker_manager
from app.engines.vector.journal import scope_key
from app.engines.vector.history_view import project
from app.services import vector_runtime

router=APIRouter(prefix="/vector",tags=["vector"])


@router.get("/signals/status")
async def status(response: Response,user: UserContext=Depends(get_current_user),
                 account_id: str|None=Query(None,max_length=128)):
    response.headers["Cache-Control"]="no-store, private"
    result={"mode":"RESEARCH","live_execution":False,"publication_ready":False,
            "account_scope":None,"account_id":None,"capture_connected":False,"signals":[],
            "research_references":[],"history_state":"UNAVAILABLE","phase":"NOT_PROVISIONED",
            "server_now_ms":int(datetime.now(timezone.utc).timestamp()*1000),
            "reason":"VALIDATION_REQUIRED"}
    # Simulation and foreign scopes cannot inspect a real account's feed.
    if user.view=="simulation" or not user.user_id:
        return {**result,"reason":"REAL_WORKSPACE_REQUIRED"}
    acct=accounts.get_active(user.user_id)
    if (acct is None or acct.user_id!=user.user_id or acct.is_paper
            or accounts.is_sim_account(acct)):
        return {**result,"reason":"MARKET_DATA_ACCOUNT_REQUIRED"}
    account=str(acct.id)
    if account_id is not None and account_id!=account:
        return {**result,"reason":"ACCOUNT_CHANGED"}
    result["account_id"]=account
    result["account_scope"]=scope_key(user.user_id,account)
    stamp=acct.last_login_at_ms
    if (not acct.connected or getattr(acct,"token_is_live",None) is not True
            or type(stamp) is not int or stamp<=0):
        return {**result,"reason":"MARKET_DATA_LOGIN_REQUIRED"}
    capture=ticker_manager.vector_capture_status(user.user_id,account)
    result["capture_connected"]=capture.get("started") is True and capture.get("connected") is True
    runtime=vector_runtime.status(user.user_id,account)
    result["phase"]=runtime["phase"]
    result["reason"]=runtime.get("reason") or "VALIDATION_REQUIRED"
    result["diagnostics"]=runtime.get("counts",{})
    result["universe_missing_count"]=runtime.get("universe_missing_count")
    result["approval_configured"]=runtime.get("approval_configured",False)
    result["cleanup_required"]=runtime.get("cleanup_required",False)
    result["supervision_configured"]=runtime.get("supervision_configured",False)
    result["supervision_reason"]=runtime.get("supervision_reason")
    ledger=vector_runtime.journal()
    rows=None
    try:
        if ledger.path.exists():
            rows=await asyncio.to_thread(ledger.recent,user.user_id,account,limit=100)
            result["research_references"]=project(user.user_id,account,rows,
                int(datetime.now(timezone.utc).timestamp()*1000))
            result["history_state"]="RECORDED"
        else:
            result["history_state"]="NOT_INITIALIZED"
            rows=[]
    except (OSError,sqlite3.Error,ValueError,TypeError,KeyError):
        rows=None
        result["history_state"]="UNAVAILABLE"
        result["research_references"]=[]
    # Scope can change during the database read. Never return the old account.
    current=accounts.get_active(user.user_id)
    if (current is None or current.user_id!=user.user_id or str(current.id)!=account
            or current.is_paper or accounts.is_sim_account(current) or not current.connected
            or current.token_is_live is not True or current.last_login_at_ms!=stamp):
        return {"mode":"RESEARCH","publication_ready":False,"live_execution":False,
                "account_scope":None,"account_id":None,"capture_connected":False,
                "signals":[],"research_references":[],"history_state":"UNAVAILABLE",
                "phase":"BLOCKED","reason":"ACCOUNT_CHANGED",
                "server_now_ms":int(datetime.now(timezone.utc).timestamp()*1000)}
    if rows is not None:
        try:
            published=vector_runtime.published(user.user_id,account,rows,datetime.now(timezone.utc))
            if published is not None:
                result.update(published)
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):
            result["reason"]="PUBLICATION_EVIDENCE_UNAVAILABLE"
    return result
