"""Central management adapters over the existing assignment-safe provider stores.

These routes keep the real actor separate from the selected Sterling tenant.
They do not reinterpret management authority as trading or broker-login authority.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from app.core.auth import UserContext, get_current_user
from app.core.configuration_access import require_configuration
from app.core.logging import get_logger
from app.services.auth import user_store
from app.services.exchanges.kite import accounts
from app.services.exchanges.kite.models import KiteAccountCreate, KiteAccountUpdate
from app.services.execution_identity_lock import account_lock

router = APIRouter(prefix='/admin', tags=['administration'])
log = get_logger(__name__)


def _admin(user):
    require_configuration(user, 'brokers', administrator_only=True)


def _target(user_id):
    target = user_store.get_by_id(user_id)
    if not target or not target.is_active:
        raise HTTPException(422, 'Choose an active Sterling account.')
    return target


def _broker_target(user_id):
    target=_target(user_id)
    if getattr(target,'role',None) != 'user':
        raise HTTPException(422, 'Assign broker connections to regular Sterling users, not the administrator.')
    return target


def _broker(account_id):
    account = next((a for a in accounts.live_accounts() if a.id == account_id), None)
    if not account:
        raise HTTPException(404, 'Broker account not found.')
    return account


class BrokerCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    user_id: str
    label: str = Field(min_length=1, max_length=100)
    api_key: str = Field(min_length=1, max_length=512)
    api_secret: str = Field(min_length=1, max_length=512)


class BrokerEdit(BaseModel):
    expected_updated_at_ms: int = Field(ge=0, strict=True)
    model_config = ConfigDict(extra='forbid')
    label: str | None = Field(default=None, min_length=1, max_length=100)
    api_key: str | None = Field(default=None, min_length=1, max_length=512)
    api_secret: str | None = Field(default=None, min_length=1, max_length=512)


@router.get('/brokers')
async def list_brokers(response: Response, user: UserContext = Depends(get_current_user)):
    _admin(user)
    response.headers['Cache-Control'] = 'no-store, private'
    from app.services.exchanges.kite import login_preference
    brokers=accounts.live_accounts()
    preferences={uid:login_preference.read(uid).public()
                 for uid in {a.user_id for a in brokers}}
    return {'brokers': [accounts.to_response(a) for a in brokers],
            'preferred_login_by_user':preferences}


class BrokerDefaultLoginRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    expected_user_id: str = Field(min_length=1,max_length=128)
    expected_updated_at_ms: int = Field(ge=0,strict=True)
    expected_revision: int = Field(ge=0,strict=True)


@router.post('/brokers/{account_id}/preferred-login')
async def admin_set_preferred_login(account_id: str,body:BrokerDefaultLoginRequest,
                                    user:UserContext=Depends(get_current_user)):
    """Change only the owner's login picker, never the active trading identity."""
    _admin(user)
    from app.services.exchanges.kite import login_preference
    async with account_lock(body.expected_user_id):
        _admin(user)
        account=_broker(account_id)
        if (account.user_id != body.expected_user_id or
                account.updated_at_ms != body.expected_updated_at_ms):
            raise HTTPException(409,'Broker assignment changed; reload accounts.')
        try:
            preferred=login_preference.set_for_owner(
                account.user_id,account.id,actor_id=user.user_id,
                expected_revision=body.expected_revision)
        except login_preference.PreferenceConflict as exc:
            raise HTTPException(409,str(exc)) from None
        except (ValueError,PermissionError) as exc:
            raise HTTPException(403,str(exc)) from None
        except RuntimeError:
            raise HTTPException(503,'Broker login preference storage unavailable') from None
    return preferred.public()


@router.post('/brokers')
async def create_broker(body: BrokerCreate, user: UserContext = Depends(get_current_user)):
    _admin(user)
    _broker_target(body.user_id)
    async with account_lock(body.user_id):
        _admin(user)
        _broker_target(body.user_id)
        try:
            account = accounts.add(body.user_id, KiteAccountCreate(label=body.label, api_key=body.api_key, api_secret=body.api_secret), audit_actor=user.user_id)
        except RuntimeError as exc:
            raise HTTPException(503, "Broker account storage unavailable") from None
    return accounts.to_response(account)


@router.patch('/brokers/{account_id}')
async def update_broker(account_id: str, body: BrokerEdit, user: UserContext = Depends(get_current_user)):
    _admin(user)
    account = _broker(account_id)
    from app.api.v1.endpoints.kite import _require_account_detachable
    async with account_lock(account.user_id):
        if account.updated_at_ms != body.expected_updated_at_ms:
            raise HTTPException(409, 'Connection changed; reload before saving.')
        if body.api_key is not None or body.api_secret is not None:
            await _require_account_detachable(account.user_id, account, 'Central credential replacement', allow_initial_credentials=True)
        _admin(user)
        if account.updated_at_ms != body.expected_updated_at_ms:
            raise HTTPException(409, 'Connection changed during verification; reload before saving.')
        try:
            changed = accounts.update(account.user_id, account.id, KiteAccountUpdate(**body.model_dump(exclude_none=True, exclude={'expected_updated_at_ms'})), audit_actor=user.user_id)
        except RuntimeError as exc:
            raise HTTPException(503, "Broker account storage unavailable") from None
        if not changed:
            raise HTTPException(404, 'Broker account no longer exists.')
    return accounts.to_response(changed)


@router.delete('/brokers/{account_id}', status_code=204)
async def remove_broker(account_id: str, user: UserContext = Depends(get_current_user)):
    _admin(user)
    account = _broker(account_id)
    from app.api.v1.endpoints.kite import _require_account_detachable
    async with account_lock(account.user_id):
        await _require_account_detachable(account.user_id, account, 'Central broker removal')
        _admin(user)
        if not accounts.delete(account.user_id, account.id, audit_actor=user.user_id):
            raise HTTPException(404, 'Broker account no longer exists.')
        await accounts.release_client(account.id)
        from app.services.exchanges.kite import ticker_manager
        await ticker_manager.stop(account.user_id)


class TelegramCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    label: str = Field(min_length=1, max_length=100)
    #: Blank: deliver through the shared Sterling bot; only the chat ID is stored.
    bot_token: str = Field(default='', max_length=512)
    chat_id: str = Field(min_length=1, max_length=128)


@router.get('/users/{user_id}/telegram')
async def list_telegram(user_id: str, response: Response, user: UserContext = Depends(get_current_user)):
    _admin(user)
    _target(user_id)
    from app.services.notifications import kite_telegram_store as store
    from app.api.v1.endpoints.kite_telegram import _to_out
    response.headers['Cache-Control'] = 'no-store, private'
    return {'targets': [_to_out(t) for t in store.list_targets(user_id)]}


@router.post('/users/{user_id}/telegram')
async def create_telegram(user_id: str, body: TelegramCreate, user: UserContext = Depends(get_current_user)):
    _admin(user)
    _target(user_id)
    from app.services.notifications import kite_telegram_store as store
    from app.api.v1.endpoints.kite_telegram import _CHAT_SHAPE, _to_out, mask_chat, reject_migrated_legacy_target
    reject_migrated_legacy_target(user_id)
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    async with guard.legacy_send(user_id) as permitted:
        if not permitted:
            raise HTTPException(409, 'Telegram migration activated; legacy recipient is read-only.')
        if body.bot_token.strip():
            return _to_out(store.add(user_id,label=body.label,bot_token=body.bot_token,
                                     chat_id=body.chat_id,enabled=True))
        from app.services.notifications import telegram as transport
        chat=body.chat_id.strip()
        if not _CHAT_SHAPE.match(chat):
            raise HTTPException(400, 'A Telegram chat ID is a number, like 123456789.')
        if not transport.TELEGRAM_TOKEN:
            raise HTTPException(409, 'Set up the system bot first, or enter a bot token for this destination.')
        # No automatic expiry/drop of durable lifecycle evidence on linking.
        t=store.set_own_chat(user_id,chat,reachable=False,label=body.label)
        log.warning('Telegram: %s linked chat %s for %s',user.user_id,mask_chat(chat),user_id)
        ok=await store.send_via(t.bot_token,chat,
            '✅ Your Sterling administrator linked this chat for Sterling alerts.')
        return _to_out(store.set_reachable(user_id,t.id,ok) or t)



class TelegramUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    label: Optional[str] = Field(default=None, max_length=100)
    #: Blank or omitted keeps the stored token.
    bot_token: Optional[str] = Field(default=None, max_length=512)
    chat_id: Optional[str] = Field(default=None, max_length=128)
    enabled: Optional[bool] = None


@router.patch('/users/{user_id}/telegram/{target_id}')
async def update_telegram(user_id: str, target_id: str, body: TelegramUpdate, user: UserContext = Depends(get_current_user)):
    """Replace a user's bot token or chat in place, e.g. after a BotFather /revoke."""
    _admin(user)
    _target(user_id)
    from app.services.notifications import kite_telegram_store as store
    from app.api.v1.endpoints.kite_telegram import _CHAT_SHAPE, _to_out, mask_chat, reject_migrated_legacy_target
    reject_migrated_legacy_target(user_id)
    current = store.get(user_id, target_id)
    if current is None:
        raise HTTPException(404, 'Telegram destination not found.')
    # Own-bot destinations may also use @channel names; Sterling-bot chats are numeric.
    if body.chat_id and current.system_bot and not body.bot_token and not _CHAT_SHAPE.match(body.chat_id.strip()):
        raise HTTPException(400, 'A Telegram chat ID is a number, like 123456789.')
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    async with guard.legacy_send(user_id) as permitted:
        if not permitted:
            raise HTTPException(409, 'Telegram migration activated; legacy recipient is read-only.')
        updated = store.update(user_id,target_id,label=body.label,bot_token=body.bot_token,
                               chat_id=body.chat_id or None,enabled=body.enabled)
    if updated is None:
        raise HTTPException(404, 'Telegram destination not found.')
    change = ('resumed' if body.enabled else 'paused') if body.enabled is not None else 'updated'
    log.warning('Telegram: %s %s chat %s for %s', user.user_id, change, mask_chat(updated.chat_id), user_id)
    return _to_out(updated)


@router.post('/users/{user_id}/telegram/{target_id}/test')
async def test_telegram(user_id: str, target_id: str, user: UserContext = Depends(get_current_user)):
    _admin(user)
    _target(user_id)
    from app.services.notifications import kite_telegram_store as store
    from app.api.v1.endpoints.kite_telegram import _to_out, reject_migrated_legacy_target
    reject_migrated_legacy_target(user_id)
    t = store.get(user_id, target_id)
    if t is None:
        raise HTTPException(404, 'Telegram destination not found.')
    if getattr(t, 'credential_error', ''):
        raise HTTPException(409, t.credential_error)
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    async with guard.legacy_send(user_id) as permitted:
        if not permitted:
            raise HTTPException(409, 'Legacy Telegram route changed during setup; message not sent.')
        ok = await store.send_via(t.bot_token, t.chat_id, '✅ Sterling alerts connected for this user.')
    return _to_out(store.set_reachable(user_id, target_id, ok) or t)


@router.delete('/users/{user_id}/telegram/{target_id}', status_code=204)
async def remove_telegram(user_id: str, target_id: str, user: UserContext = Depends(get_current_user)):
    _admin(user)
    _target(user_id)
    from app.services.notifications import kite_telegram_store as store
    from app.api.v1.endpoints.kite_telegram import reject_migrated_legacy_target
    reject_migrated_legacy_target(user_id)
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    async with guard.legacy_send(user_id) as permitted:
        if not permitted:
            raise HTTPException(409, 'Telegram migration activated; legacy recipient is read-only.')
        deleted = store.delete(user_id,target_id)
    if not deleted:
        raise HTTPException(404, 'Telegram destination not found.')
    log.warning('Telegram: %s removed destination %s for %s', user.user_id, target_id, user_id)


@router.post('/users/{user_id}/telegram/mfa/setup-invite')
async def invite_user_mfa_setup(user_id: str, response: Response,
                                user: UserContext = Depends(get_current_user)):
    """Send an invitation, NEVER a TOTP QR, seed, backup code or bypass token.

    The recipient must independently authenticate with their Sterling password.
    Existing active authenticators require the separately MFA-gated admin reset.
    This is only available to a separately configured, reachable user bot.
    """
    from app.services.notifications import telegram_user_bot as user_bot
    from app.services.auth import account_policy, telegram_user_policy
    from app.services.auth import mfa
    from app.services import db, public_access

    _admin(user)
    _target(user_id)
    response.headers['Cache-Control'] = 'no-store, private'
    if account_policy.read(user_id).administrator:
        raise HTTPException(403, 'Admin MFA is not delegated to a user bot.')
    if mfa.status(user_id)['enrolled']:
        raise HTTPException(409, 'Authenticator already active. A verified administrator must first reset MFA using their own authenticator.')
    origin = public_access.status().get('app_url')
    from urllib.parse import urlsplit
    parsed = urlsplit(str(origin or ''))
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username
            or parsed.password or parsed.fragment):
        raise HTTPException(503, 'Verified Sterling HTTPS origin unavailable')

    # Never accept manually configured chat IDs or a successful sendMessage as
    # identity proof. The user must have verified /start with the actual sender,
    # and the administrator must have approved the MFA-help capability.
    enrolled = telegram_user_policy.for_user(user_id)
    if not enrolled or enrolled.status != 'approved' or 'mfa_help' not in enrolled.features:
        raise HTTPException(409, 'User must verify their Telegram identity and receive administrator approval for authentication guidance.')
    if not user_bot.public_status()['configured']:
        raise HTTPException(503, 'Dedicated Sterling-user bot is unavailable.')

    # Reserve a durable 5-minute send window BEFORE network delivery, rejecting
    # concurrent duplicate requests and preventing Telegram invitation spam.
    import time
    now = int(time.time() * 1000)
    try:
        with db._conn() as connection:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute('''CREATE TABLE IF NOT EXISTS user_mfa_setup_invites(
                user_id TEXT PRIMARY KEY REFERENCES users(id),
                last_sent_ms INTEGER NOT NULL,
                last_actor_id TEXT NOT NULL
            )''')
            row = connection.execute('SELECT last_sent_ms FROM user_mfa_setup_invites WHERE user_id=?', (user_id,)).fetchone()
            if row and int(row['last_sent_ms']) + 300000 > now:
                raise HTTPException(429, 'An invitation was recently sent. Try again after five minutes.')
            connection.execute('''INSERT INTO user_mfa_setup_invites(user_id,last_sent_ms,last_actor_id)
                VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET
                last_sent_ms=excluded.last_sent_ms,last_actor_id=excluded.last_actor_id''', (user_id, now, user.user_id))
            account_policy.audit(connection, user.user_id, user_id, 'mfa.setup_invitation_requested',
                                 {}, {'channel':'sterling_user_bot'}, now)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, 'MFA invitation audit unavailable; nothing sent') from None

    text = (
        'Sterling authenticator setup invitation\n\n'
        'Your administrator invited you to configure your Sterling authenticator. '
        'Open Sterling, sign in with your own Sterling credentials and follow '
        'the protected MFA enrollment process. Only Sterling will display your QR code and setup key.\n\n'
        f'Open Sterling: {origin}\n\n'
        'This is not a login token. If unexpected, contact your administrator.'
    )
    try:
        accepted = await user_bot.send_private(user_id, text, 'mfa_help')
    except Exception:
        accepted = False
    if not accepted:
        raise HTTPException(503, 'The verified user bot did not deliver the invitation. Check its configuration and try after the rate limit.')
    return {'sent': True, 'user_id': user_id, 'destination': 'verified_user_bot',
            'includes_authenticator_secret': False,
            'message': 'Invitation delivered. User signs in to view their own QR and setup key.'}


class BrokerAssignment(BaseModel):
    model_config = ConfigDict(extra='forbid')
    user_id: str
    expected_user_id: str
    expected_updated_at_ms: int = Field(ge=0,strict=True)


@router.post('/brokers/{account_id}/assignment')
async def assign_broker(account_id: str, body: BrokerAssignment, user: UserContext = Depends(get_current_user)):
    from contextlib import AsyncExitStack
    from app.services.auth.account_policy import PolicyConflict
    from app.api.v1.endpoints.kite import _require_account_detachable
    _admin(user);_broker_target(body.user_id)
    if body.user_id==body.expected_user_id: raise HTTPException(422,'Choose another Sterling user.')
    async with AsyncExitStack() as stack:
        for uid in sorted({body.user_id,body.expected_user_id}):
            await stack.enter_async_context(account_lock(uid))
        account=_broker(account_id)
        if account.user_id!=body.expected_user_id or account.updated_at_ms!=body.expected_updated_at_ms:
            raise HTTPException(409,'Broker assignment changed; reload connections.')
        await _require_account_detachable(account.user_id,account,'Broker reassignment',allow_initial_credentials=True)
        _admin(user);_broker_target(body.user_id)
        try:
            changed=accounts.reassign(account_id,actor_id=user.user_id,source_user_id=body.expected_user_id,
                target_user_id=body.user_id,expected_updated_at_ms=body.expected_updated_at_ms)
        except PolicyConflict as exc: raise HTTPException(409,str(exc)) from None
        except PermissionError as exc: raise HTTPException(403,str(exc)) from None
        except ValueError as exc: raise HTTPException(422,str(exc)) from None
        except RuntimeError: raise HTTPException(503,"Broker account storage unavailable") from None
        await accounts.release_client(account_id)
        from app.services.exchanges.kite import ticker_manager
        await ticker_manager.stop(body.expected_user_id)
        return accounts.to_response(changed)


@router.get('/directory')
def directory(response: Response,user: UserContext=Depends(get_current_user)):
    from app.services import db
    from app.services.auth import account_policy,configuration_policy,login_activity
    from app.services.notifications import kite_telegram_store
    _admin(user);response.headers['Cache-Control']='no-store, private'
    from app.api.v1.endpoints.sterling_users import public
    from app.api.v1.endpoints.kite_telegram import _to_out
    raw_live = accounts.live_accounts()
    live_brokers = [accounts.to_response(a) for a in raw_live]
    brokers_by_user: dict[str, list] = {}
    for raw_account, serialized in zip(raw_live, live_brokers):
        brokers_by_user.setdefault(raw_account.user_id, []).append(serialized)
    result=[]
    with db._conn() as c:
        for target in user_store.all_users():
            policy=account_policy.read(target.id)
            activity=login_activity.for_user(c,target.id)
            config = configuration_policy.read(target.id)
            result.append({**public(target),'features':policy.features,'revision':policy.revision,
                'account_type':account_policy.account_type(policy, config),
                'configuration':config,'activity':activity,
                'online':any(bool(row['online']) for row in activity),
                'last_login_ms':max((row['last_login_ms'] or 0 for row in activity),default=0) or None,
                'brokers':brokers_by_user.get(target.id, []),
                'telegram':[_to_out(t) for t in kite_telegram_store.list_targets(target.id)]})
    return {'users':result,'current_user_id':user.user_id,'brokers':live_brokers}


class BulkUser(BaseModel):
    model_config=ConfigDict(extra='forbid')
    user_id: str
    expected_revision: int=Field(ge=0,strict=True)

class BulkAccess(BaseModel):
    model_config=ConfigDict(extra='forbid')
    users: list[BulkUser]=Field(min_length=1,max_length=100)
    features: dict[str,StrictBool]


@router.patch('/directory/access')
async def bulk_access(body:BulkAccess,user:UserContext=Depends(get_current_user)):
    from app.services import db
    from app.services.auth import account_policy
    from app.services.auth.user_store import _now_ms
    from app.services.auth.access_requests import _admin as transaction_admin
    _admin(user)
    if not body.features or not set(body.features)<=set(account_policy.FEATURES): raise HTTPException(422,'Choose workspaces.')
    if len({item.user_id for item in body.users})!=len(body.users): raise HTTPException(422,'Choose each user once.')
    try:
        with db._conn() as c:
            c.execute('BEGIN IMMEDIATE');transaction_admin(c,user.user_id)
            for item in body.users:
                if not c.execute('SELECT 1 FROM users WHERE id=? AND is_active=1',(item.user_id,)).fetchone(): raise ValueError('Choose active users.')
                row=c.execute('SELECT revision FROM account_policy_revisions WHERE user_id=?',(item.user_id,)).fetchone()
                if (int(row['revision']) if row else 0)!=item.expected_revision: raise account_policy.PolicyConflict('Access changed; refresh the user list.')
            now=_now_ms()
            for item in body.users:
                old={r['feature']:bool(r['enabled']) for r in c.execute('SELECT feature,enabled FROM user_feature_grants WHERE user_id=?',(item.user_id,))}
                for feature,enabled in body.features.items():
                    c.execute('''INSERT INTO user_feature_grants VALUES(?,?,?,?,?) ON CONFLICT(user_id,feature)
                        DO UPDATE SET enabled=excluded.enabled,actor_id=excluded.actor_id,updated_at_ms=excluded.updated_at_ms''',(item.user_id,feature,int(enabled),user.user_id,now))
                revision=item.expected_revision+1
                c.execute('INSERT INTO account_policy_revisions VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET revision=excluded.revision',(item.user_id,revision))
                event=account_policy.audit(c,user.user_id,item.user_id,'features.bulk_updated',old,{**old,**body.features},now)
                c.execute('INSERT INTO auth_event_outbox(event_id,user_id,revision) VALUES(?,?,?)',(event,item.user_id,revision))
        return {'updated':len(body.users)}
    except account_policy.PolicyConflict as exc: raise HTTPException(409,str(exc)) from None
    except ValueError as exc: raise HTTPException(422,str(exc)) from None
    except Exception as exc: raise HTTPException(503,'Access update failed; no changes saved.') from exc


class BrokerLogin(BaseModel):
    model_config=ConfigDict(extra='forbid')
    username:str=Field(min_length=1,max_length=64)
    password:str=Field(min_length=1,max_length=512)
    expected_user_id:str
    expected_updated_at_ms:int


@router.put('/brokers/{account_id}/login-credentials')
async def broker_login(account_id:str,body:BrokerLogin,response:Response,user:UserContext=Depends(get_current_user)):
    import json
    from app.core.security import encrypt
    from app.services import db
    from app.services.auth.account_policy import audit
    from app.services.auth.user_store import _now_ms
    _admin(user)
    async with account_lock(body.expected_user_id):
        _admin(user);account=_broker(account_id)
        if account.user_id!=body.expected_user_id or account.updated_at_ms!=body.expected_updated_at_ms:
            raise HTTPException(409,'Broker assignment changed; reload connections.')
        username=body.username.strip().upper()
        if not username.isascii() or not username.isalnum(): raise HTTPException(422,'Enter a valid Kite user ID.')
        if account.kite_user_id and account.kite_user_id.upper()!=username:
            raise HTTPException(409,'Kite user ID does not match this broker profile.')
        encrypted=encrypt(json.dumps({'username':username,'password':body.password}))
        if not encrypted.startswith('fernet:'): raise HTTPException(503,'Encrypted credential storage unavailable.')
        with db._conn() as c:
            c.execute('BEGIN IMMEDIATE')
            from app.services.auth.access_requests import _admin as transaction_admin
            transaction_admin(c,user.user_id)
            current=c.execute('SELECT user_id,updated_at_ms FROM kite_accounts WHERE id=?',(account_id,)).fetchone()
            if not current or current['user_id']!=body.expected_user_id or current['updated_at_ms']!=body.expected_updated_at_ms:
                raise HTTPException(409,'Broker assignment changed; reload connections.')
            c.execute('INSERT INTO system_config(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                      (f'kite_login_credentials:{account.user_id}:{account_id}',encrypted))
            audit(c,user.user_id,account.user_id,'broker.login_credentials_updated',{}, {'broker_id':account_id,'password_saved':True},_now_ms())
        response.headers['Cache-Control']='no-store, private'
        return {'username':username,'password_saved':True,'automatic_login_available':True}


@router.get('/brokers/{account_id}/login-credentials')
async def broker_login_status(account_id:str,response:Response,user:UserContext=Depends(get_current_user)):
    from types import SimpleNamespace
    from app.api.v1.endpoints.kite_login_credentials import read,public
    _admin(user);account=_broker(account_id)
    value=read(SimpleNamespace(user_id=account.user_id),account_id)
    if not value['username']:value['username']=account.kite_user_id or ''
    response.headers['Cache-Control']='no-store, private'
    return public(value)
