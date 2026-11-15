"""Authenticated Telegram-user onboarding and designated-admin bot administration.

An enrolled Telegram ID is *not* a Sterling login credential. The bot can only
show read-only, administrator-approved features after /start sender proof.
"""
from __future__ import annotations

import hashlib
import os

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.core.auth import UserContext, get_current_user
from app.services.auth import account_policy, telegram_user_policy as policy
from app.services.notifications import telegram_user_bot as bot

user_router = APIRouter(prefix='/telegram-user', tags=['telegram-user'])
admin_router = APIRouter(prefix='/admin/telegram-user', tags=['telegram-administration'])


class EnrollmentRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    telegram_id: str = Field(min_length=5, max_length=20)


class BotCredentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    bot_token: str = Field(min_length=40, max_length=256)


class GrantRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    alerts: StrictBool = False
    account_health: StrictBool = False
    mfa_help: StrictBool = False
    broker_read: StrictBool = False
    signals_read: StrictBool = False
    expires_ms: int | None = Field(default=None, strict=True, ge=1)
    expected_revision: int = Field(strict=True, ge=1)


class RevokeRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_revision: int = Field(strict=True,ge=1)


class AlertCutoverRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_binding_revision: int = Field(strict=True, ge=1)
    expected_route_revision: int = Field(strict=True, ge=1)

def _admin(user: UserContext) -> None:
    try:
        if not account_policy.read(user.user_id).administrator:
            raise HTTPException(403, 'Designated Sterling administrator required.')
    except account_policy.PolicyUnavailable:
        raise HTTPException(503, 'Administration policy unavailable.') from None


def _public(binding: policy.Access | None, *, admin: bool) -> dict:
    if binding is None:
        return {'status':'unlinked','telegram_id':'','features': [],'verified':False}
    telegram_id = binding.telegram_id if admin else ('••••' + binding.telegram_id[-4:])
    return {'status':binding.status,'telegram_id':telegram_id,
            'features':list(binding.features), 'verified':binding.verified_ms is not None,
            'requested_ms':binding.requested_ms, 'approved_ms':binding.approved_ms,
            'revision':binding.revision, 'expires_ms':binding.expires_ms}


@user_router.get('/me')
async def my_telegram(response: Response, user: UserContext=Depends(get_current_user)):
    response.headers['Cache-Control'] = 'no-store, private'
    if user.view or user.owner_uid:
        raise HTTPException(403, 'Telegram linking is unavailable in simulation.')
    return {'binding':_public(policy.for_user(user.user_id),admin=False),
            'dashboard_request':policy.dashboard_request_status(user.user_id),
            'delivery':policy.alert_route_status(user.user_id),
            'bot': {key: value for key, value in bot.public_status().items()
                    if key in ('configured','username','bot_link')}}


@user_router.post('/enrollment')
async def request_enrollment(body: EnrollmentRequest, response: Response,
                             user: UserContext=Depends(get_current_user)):
    response.headers['Cache-Control'] = 'no-store, private'
    response.headers['Referrer-Policy'] = 'no-referrer'
    if user.view or user.owner_uid:
        raise HTTPException(403, 'Telegram linking is unavailable in simulation.')
    state = bot.public_status()
    if not state['configured']:
        raise HTTPException(503, 'Your administrator must configure the Sterling-user bot first.')
    try:
        nonce = policy.request(user.user_id, body.telegram_id)
    except policy.InvalidBinding as exc:
        raise HTTPException(409, str(exc)) from None
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    # No nonce is ever sent to a chat chosen by an unverified user.
    return {'status':'pending', 'expires_in_seconds':policy.LINK_TTL_MS//1000,
            'bot_link':state['bot_link'] + '?start=' + nonce,
            'instructions':'Open this private link with the Telegram account you submitted, press Start, and await administrator approval.'}


@user_router.post('/dashboard-request')
async def request_my_dashboard(response: Response,
                               user: UserContext=Depends(get_current_user)):
    """Idempotent self-service request: never auto-approves financial data."""
    response.headers['Cache-Control']='no-store, private'
    if user.view or user.owner_uid:
        raise HTTPException(403,'Telegram account access is unavailable in simulation.')
    try:
        return policy.request_dashboard_access(user.user_id)
    except policy.InvalidBinding as exc:
        raise HTTPException(409,str(exc)) from None
    except PermissionError as exc:
        raise HTTPException(403,str(exc)) from None


@user_router.post('/enrollment/quick')
async def quick_enrollment(response: Response,
                           user: UserContext=Depends(get_current_user)):
    """A signed-in Sterling user opens one private bot link; no numeric ID input."""
    response.headers['Cache-Control']='no-store, private'
    response.headers['Referrer-Policy']='no-referrer'
    if user.view or user.owner_uid:
        raise HTTPException(403,'Telegram linking is unavailable in simulation.')
    state = bot.public_status()
    if not state['configured']:
        raise HTTPException(503,'The administrator must configure the Sterling-user bot.')
    try:
        token, username, _ = bot.config()
        if not token or not username:
            raise HTTPException(503,'The dedicated Telegram user bot is not verified.')
        nonce = policy.request_quick_link(user.user_id,hashlib.sha256(token.encode()).hexdigest())
    except policy.InvalidBinding as exc:
        raise HTTPException(409,str(exc)) from None
    except PermissionError as exc:
        raise HTTPException(403,str(exc)) from None
    return {'status':'pending','expires_in_seconds':policy.LINK_TTL_MS//1000,
            'bot_link':state['bot_link']+'?start='+nonce,
            'instructions':'Open Telegram with your own account and tap Start. No Telegram ID or bot token is needed.'}


@admin_router.get('/settings')
async def bot_settings(response: Response, user: UserContext=Depends(get_current_user)):
    _admin(user)
    response.headers['Cache-Control']='no-store, private'
    return bot.public_status()


@admin_router.put('/settings')
async def save_bot(body: BotCredentials,response: Response,
                   user: UserContext=Depends(get_current_user)):
    _admin(user)
    response.headers['Cache-Control']='no-store, private'
    if (os.getenv('STERLING_USER_TELEGRAM_BOT_TOKEN') or '').strip():
        raise HTTPException(409, 'Bot token is configured in the server environment. Update it there and restart the worker.')
    try:
        username = await bot.verify_bot_token(body.bot_token.strip())
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    # A different BotFather bot cannot silently inherit links established for
    # the old bot. Revoke/migrate enrollments first, preserving the audit trail.
    from app.services import db
    current_identity = db.get_config(bot._USER, '')
    if current_identity and current_identity != username:
        with db._conn() as c:
            row = c.execute("SELECT 1 FROM telegram_user_bindings WHERE status IN ('pending','verified','approved') LIMIT 1").fetchone()
        if row:
            raise HTTPException(409, 'Another user bot owns existing enrollments. Revoke or migrate them before changing bot identity.')
    from app.core.security import encrypt
    from app.services.auth.user_store import _now_ms
    token=body.bot_token.strip()
    try:
        encrypted = encrypt(token)
        if not encrypted.startswith('fernet:'):
            raise RuntimeError('Encrypted credential vault required')
        with db._conn() as c:
            c.execute('BEGIN IMMEDIATE')
            current = bot.public_status()
            for key,value in ((bot._KEY,encrypted),
                              (bot._USER,username),
                              (bot._FINGERPRINT,hashlib.sha256(token.encode()).hexdigest())):
                c.execute('''INSERT INTO system_config(key,value) VALUES(?,?)
                    ON CONFLICT(key) DO UPDATE SET value=excluded.value''',(key,value))
            account_policy.audit(c,user.user_id,user.user_id,'telegram.user_bot_config_updated',
                                 {'username':current.get('username')}, {'username':username}, _now_ms())
    except Exception:
        raise HTTPException(503,'Bot configuration could not be saved securely.') from None
    return bot.public_status()


@admin_router.post('/settings/verify')
async def verify_server_bot(response: Response, user: UserContext=Depends(get_current_user)):
    # Verify environment-owned token without returning it to the browser.
    _admin(user)
    response.headers['Cache-Control']='no-store, private'
    token, _, source = bot.config()
    if source != 'environment' or not token:
        raise HTTPException(409, 'A server-managed user bot token is not configured.')
    try:
        username = await bot.verify_bot_token(token)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    from app.services import db
    from app.services.auth.user_store import _now_ms
    current = db.get_config(bot._USER, '')
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        if current and current != username and c.execute(
            "SELECT 1 FROM telegram_user_bindings WHERE status IN ('pending','verified','approved') LIMIT 1"
        ).fetchone():
            raise HTTPException(409, 'Revoke or migrate existing enrollments before switching bot identity.')
        for key,value in ((bot._USER,username),
                          (bot._FINGERPRINT,hashlib.sha256(token.encode()).hexdigest())):
            c.execute("INSERT INTO system_config(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,value))
        account_policy.audit(c,user.user_id,user.user_id,'telegram.user_bot_env_verified',
                             {'username':current},{'username':username},_now_ms())
    return bot.public_status()


@admin_router.get('/users')
async def admin_enrollments(response: Response, user: UserContext=Depends(get_current_user)):
    _admin(user)
    response.headers['Cache-Control']='no-store, private'
    try:
        rows=policy.list_for_admin(user.user_id)
    except PermissionError as exc:
        raise HTTPException(403,str(exc)) from None
    return {'users':[{'user_id':row['user_id'],'username':row['username'],
                      'active':row['active'],'binding':_public(row['binding'],admin=True),
                      'delivery':policy.alert_route_status(row['user_id']),
                      'dashboard_requested_ms':row['dashboard_requested_ms']} for row in rows],
            'features':[{'id':'alerts','label':'Telegram alerts'},
                        {'id':'account_health','label':'Linked account summary'},
                        {'id':'mfa_help','label':'Authenticator recovery guidance'},
                        {'id':'broker_read','label':'Read-only Kite funds, positions and orders'},
                        {'id':'signals_read','label':'Read-only Sterling signals'}]}


@admin_router.put('/users/{user_id}/approval')
async def approve_enrollment(user_id: str, body: GrantRequest,response: Response,
                             user: UserContext=Depends(get_current_user)):
    _admin(user)
    response.headers['Cache-Control']='no-store, private'
    try:
        grant=policy.approve(user.user_id,user_id,
            {'alerts':body.alerts,'account_health':body.account_health,'mfa_help':body.mfa_help,
             'broker_read':body.broker_read,'signals_read':body.signals_read},
            body.expires_ms, expected_revision=body.expected_revision)
    except policy.InvalidBinding as exc:
        raise HTTPException(409,str(exc)) from None
    except PermissionError as exc:
        raise HTTPException(403,str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    return {'binding':_public(grant,admin=True)}


@admin_router.post('/users/{user_id}/revoke')
async def revoke_enrollment(user_id: str, body: RevokeRequest, response: Response,
                            user: UserContext=Depends(get_current_user)):
    _admin(user)
    response.headers['Cache-Control']='no-store, private'
    try:
        policy.revoke(user.user_id,user_id,expected_revision=body.expected_revision)
    except policy.InvalidBinding as exc:
        raise HTTPException(409,str(exc)) from None
    except PermissionError as exc:
        raise HTTPException(403,str(exc)) from None
    return {'binding':_public(policy.for_user(user_id),admin=True)}


@admin_router.post('/users/{user_id}/alerts/cutover')
async def activate_user_bot_alert_delivery(user_id: str, body: AlertCutoverRequest,
                                           response: Response,
                                           user: UserContext=Depends(get_current_user)):
    """Admin-approved cutover only after private round-trip and zero backlog."""
    _admin(user)
    response.headers['Cache-Control']='no-store, private'
    token, username, _ = bot.config()
    if not token or not username:
        raise HTTPException(409, 'Verify the separate Sterling-user bot before activation.')
    digest=hashlib.sha256(token.encode()).hexdigest()
    try:
        route=policy.activate_alert_delivery(
            user.user_id,user_id,
            expected_binding_revision=body.expected_binding_revision,
            expected_route_revision=body.expected_route_revision,
            bot_fingerprint=digest)
    except policy.InvalidBinding as exc:
        raise HTTPException(409,str(exc)) from None
    except PermissionError as exc:
        raise HTTPException(403,str(exc)) from None
    except Exception:
        raise HTTPException(503,'Alert route verification unavailable; no cutover performed.') from None
    return {'delivery':route,'message':'User-bot routing activated. Legacy destinations preserved but no longer selected.'}
