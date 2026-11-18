"""Administrator user management; no passwords or hashes in API responses."""
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, ConfigDict, StrictBool
from app.core.auth import UserContext, get_current_user
from app.services.auth import user_store, operator_credentials, account_policy, mfa
from app.services import db

router=APIRouter(prefix='/users',tags=['Sterling users'])


def admin(user):
    if user.role!='admin':raise HTTPException(403,'Sterling administrator access required.')
    from app.core.configuration_access import require_configuration
    require_configuration(user, 'brokers', administrator_only=True)


def _photo(user_id: str) -> str:
    """Return the saved profile photo (base64 data URL) or empty string."""
    if not db.is_available():
        return ''
    try:
        with db._conn() as c:
            row = c.execute(
                "SELECT photo FROM user_profiles WHERE user_id=?", (user_id,)
            ).fetchone()
        return row['photo'] if row and row['photo'] else ''
    except Exception:
        return ''


def public(user):
    return {'id': user.id, 'username': user.username, 'role': user.role, 'active': user.is_active,
            'password_set': bool(user.password_hash), 'primary': user.id == 'default',
            'photo': _photo(user.id), 'mfa': mfa.status(user.id)}


@router.get('')
async def list_users(response:Response,user:UserContext=Depends(get_current_user)):
    admin(user)
    response.headers['Cache-Control']='no-store, private'
    from app.services.auth import configuration_policy
    members=[]
    try:
        for member in user_store.all_users():
            policy=account_policy.read(member.id)
            configuration=configuration_policy.read(member.id)
            members.append({**public(member),
                'account_type':account_policy.account_type(policy, configuration)})
    except account_policy.PolicyUnavailable as exc:
        raise HTTPException(503, str(exc)) from None
    return {'current_user_id':user.user_id,'users':members}


class FeatureGrants(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kite: StrictBool
    tv: StrictBool
    radio: StrictBool


class InitialSection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visible: StrictBool = False
    grants: list[dict] = Field(default_factory=list, max_length=100)


class UserEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username:str=Field(min_length=3,max_length=64)
    password:str=''
    role:str='user'
    active:bool=True


class UserCreate(UserEdit):
    visibility: FeatureGrants = Field(default_factory=lambda: FeatureGrants(kite=True,tv=True,radio=True))
    features: FeatureGrants = Field(default_factory=lambda: FeatureGrants(kite=False,tv=False,radio=False))
    configuration: dict[str, InitialSection] = Field(default_factory=dict)


def save(user,body,action,target_id=None):
    admin(user)
    try:return public(operator_credentials.manage(user.user_id,action,body.username,body.password,target_id=target_id,role=body.role,active=body.active, **({'features': body.features.model_dump(), 'configuration': {k:v.model_dump() for k,v in body.configuration.items()}, 'visibility': body.visibility.model_dump()} if isinstance(body,UserCreate) else {})))
    except ValueError as exc:raise HTTPException(422,str(exc)) from None
    except PermissionError:raise HTTPException(403,'Sterling administrator access required.') from None
    except RuntimeError as exc:raise HTTPException(503,str(exc)) from None


@router.post('')
async def add_user(body:UserCreate,user:UserContext=Depends(get_current_user)):
    return save(user,body,'add')


@router.put('/{user_id}')
async def update_user(user_id:str,body:UserEdit,user:UserContext=Depends(get_current_user)):
    admin(user)
    if not user_store.get_by_id(user_id):raise HTTPException(404,'User not found.')
    return save(user,body,'update',user_id)


class MFAResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    administrator_totp: str = Field(min_length=6, max_length=6, pattern=r'^[0-9]{6}$')


@router.post('/{user_id}/mfa/reset')
async def reset_user_mfa(user_id: str, body: MFAResetRequest, response: Response,
                         user: UserContext = Depends(get_current_user)):
    """Revoke enrollment and sessions; user's NEXT password login must re-enroll."""
    admin(user)
    response.headers['Cache-Control'] = 'no-store, private'
    if not user_store.get_by_id(user_id):
        raise HTTPException(404, 'Account not found')
    try:
        mfa.reset_by_admin(user.user_id, user_id, body.administrator_totp)
    except mfa.MFAError as exc:
        raise HTTPException(403, str(exc)) from None
    except RuntimeError:
        raise HTTPException(503, 'Authenticator service unavailable') from None
    return {'reset': True, 'user_id': user_id, 'next_login': 'enroll_required'}


@router.get('/{user_id}/mfa/audit')
async def user_mfa_audit(user_id: str, response: Response,
                         user: UserContext = Depends(get_current_user)):
    """Read the latest redacted MFA security events for an account."""
    admin(user)
    response.headers['Cache-Control'] = 'no-store, private'
    if not user_store.get_by_id(user_id):
        raise HTTPException(404, 'Account not found')
    try:
        with db._conn() as c:
            events = c.execute('SELECT actor_id,event,created_ms FROM user_mfa_audit '
                               'WHERE subject_id=? ORDER BY id DESC LIMIT 20', (user_id,)).fetchall()
    except Exception:
        raise HTTPException(503, 'Authenticator audit unavailable') from None
    return {'user_id': user_id,
            'events': [{'actor_id': e['actor_id'], 'event': e['event'],
                        'created_ms': e['created_ms']} for e in events]}


@router.delete('/{user_id}')
async def delete_user(user_id:str,user:UserContext=Depends(get_current_user)):
    """Legacy API contract: DELETE means suspension, never irreversible archive.

    Old mobile/PWA bundles use this endpoint for their 'Suspend login' button.
    Preserve behavior across backend-first upgrades and cached frontends.
    """
    admin(user)
    target=user_store.get_by_id(user_id)
    if not target or target.archived_at_ms is not None:
        raise HTTPException(404,'User not found.')
    result=save(user,UserEdit(username=target.username,role=target.role,active=False),
                'update',user_id)
    return {'ok':True,'user':result,
            'message':'Login suspended. Identity and broker connections retained.'}


class UserArchiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm_username: str = Field(min_length=3,max_length=64)


@router.post('/{user_id}/archive')
async def archive_user(user_id:str,body:UserArchiveRequest,
                       user:UserContext=Depends(get_current_user)):
    """Explicitly retire a user; legacy DELETE continues to suspend."""
    admin(user)
    target=user_store.get_by_id(user_id)
    if not target or target.archived_at_ms is not None:
        raise HTTPException(404,'User not found.')
    if body.confirm_username != target.username:
        raise HTTPException(409,'Account changed; refresh and confirm its current name.')
    try:
        result=operator_credentials.archive(user.user_id,user_id)
    except PermissionError:
        raise HTTPException(403,'Sterling administrator access required.') from None
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(503,str(exc)) from None
    return {'ok':True,'archived':True,'user':public(result),
            'message':'User removed from directory; login, access, MFA and saved '
                      'Telegram destinations revoked. Audit identity retained.'}


class FeatureEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=0, strict=True)
    features: FeatureGrants
    visibility: FeatureGrants | None = None


def policy_public(policy):
    return {'user_id': policy.user_id, 'revision': policy.revision,
            'active': policy.active, 'administrator': policy.administrator,
            'features': policy.features,
            'visibility': policy.visibility}


# Kite-login delegation is not the Kite workspace feature or broker-settings grant.
# This dedicated capability is default-deny, time-bound if desired, revocable and
# auditable without stopping existing protective broker monitoring.
class KiteLoginGrantEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool
    expires_at_ms: int | None = Field(default=None, ge=1, strict=True)
    expected_revision: int = Field(ge=0, strict=True)


def kite_login_public(access):
    return {'user_id': access.user_id, 'revision': access.revision,
            'active': access.active, 'enabled': access.enabled,
            'expires_at_ms': access.expires_at_ms}


@router.get('/{user_id}/kite-login-access')
async def get_kite_login_access(user_id: str, response: Response,
                                user: UserContext = Depends(get_current_user)):
    admin(user)
    response.headers['Cache-Control'] = 'no-store, private'
    try:
        if not account_policy.read(user.user_id).administrator:
            raise HTTPException(403, 'Designated administrator access required.')
        if not user_store.get_by_id(user_id):
            raise HTTPException(404, 'Sterling user not found.')
        return kite_login_public(account_policy.kite_login_access(user_id))
    except account_policy.PolicyUnavailable as exc:
        raise HTTPException(503, str(exc)) from None


@router.put('/{user_id}/kite-login-access')
async def update_kite_login_access(user_id: str, body: KiteLoginGrantEdit, response: Response,
                                   user: UserContext = Depends(get_current_user)):
    admin(user)
    response.headers['Cache-Control'] = 'no-store, private'
    try:
        return kite_login_public(account_policy.set_kite_login_access(
            user.user_id, user_id, enabled=body.enabled,
            expires_at_ms=body.expires_at_ms,
            expected_revision=body.expected_revision))
    except account_policy.PolicyConflict as exc:
        raise HTTPException(409, str(exc)) from None
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except account_policy.PolicyUnavailable as exc:
        raise HTTPException(503, str(exc)) from None


@router.get('/{user_id}/features')
async def get_features(user_id: str, response: Response, user: UserContext = Depends(get_current_user)):
    admin(user)
    response.headers['Cache-Control'] = 'no-store, private'
    try:
        if not account_policy.read(user.user_id).administrator:
            raise HTTPException(403, 'Designated administrator access required.')
        if not user_store.get_by_id(user_id):
            raise HTTPException(404, 'User not found.')
        return policy_public(account_policy.read(user_id))
    except account_policy.PolicyUnavailable as exc:
        raise HTTPException(503, str(exc)) from None


@router.put('/{user_id}/features')
async def update_features(user_id: str, body: FeatureEdit, response: Response,
                          user: UserContext = Depends(get_current_user)):
    admin(user)
    response.headers['Cache-Control'] = 'no-store, private'
    try:
        return policy_public(account_policy.set_features(
            user.user_id, user_id, body.features.model_dump(), body.expected_revision,
            visibility=body.visibility.model_dump() if body.visibility is not None else None))
    except account_policy.PolicyConflict as exc:
        raise HTTPException(409, str(exc)) from None
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except account_policy.PolicyUnavailable as exc:
        raise HTTPException(503, str(exc)) from None


# ── Daily loss: the administrator's limit for each Sterling user ─────────────
# The user may set a stricter limit of their own, never a looser one; the
# stricter of the two is in force. Once the halt engages it holds for the rest
# of the day; only "Resume today" here lifts it. Exits are never blocked.

class DailyLossLimitEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    soft_warn_inr: float
    hard_halt_inr: float
    reason: str = Field(min_length=3, max_length=200)


class DailyLossDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=3, max_length=200)


def _daily_loss_target(user: UserContext, user_id: str) -> None:
    """Designated administrator acting on an existing, regular Sterling user."""
    admin(user)
    try:
        if not account_policy.read(user.user_id).administrator:
            raise HTTPException(403, 'Designated administrator access required.')
        target = user_store.get_by_id(user_id)
        if not target or user_id.startswith('sim:'):
            raise HTTPException(404, 'Sterling user not found.')
        if account_policy.read(user_id).administrator:
            raise HTTPException(422, 'The administrator has no trading account, so no daily loss limit.')
    except account_policy.PolicyUnavailable as exc:
        raise HTTPException(503, str(exc)) from None


def _daily_loss_view(user_id: str) -> dict:
    from app.services import live_safety
    record = live_safety.daily_loss_ceiling_record(user_id) or {}
    ceiling = live_safety.daily_loss_ceiling(user_id)
    own = live_safety.own_daily_loss_config(user_id)
    state = live_safety.daily_loss_state(uid=user_id)
    disabled_until = record.get('disabled_until_ms')
    return {
        'user_id': user_id,
        'administrator_limit': {**ceiling.as_dict(),
                                'is_default': not record.get('hard_halt_inr'),
                                'reason': record.get('reason'),
                                'updated_at_ms': record.get('updated_at_ms'),
                                'disabled_until_ms': disabled_until if not ceiling.enabled else None,
                                'disabled_reason': record.get('disabled_reason') if not ceiling.enabled else None},
        'own_limit': own.as_dict() if own else None,
        'in_force': live_safety.daily_loss_config(user_id).as_dict(),
        'default': live_safety.daily_loss_config().as_dict(),
        'today': {'pnl_inr': state['pnl_inr'], 'level': state['level'],
                  'halted_today': bool(state.get('halted_today'))},
    }


def _daily_loss_write(fn):
    try:
        return fn()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception as exc:  # noqa: BLE001 - nothing half-saved is reported as saved
        raise HTTPException(503, 'Daily loss limit could not be saved; nothing changed.') from exc


@router.get('/{user_id}/daily-loss')
async def get_daily_loss(user_id: str, response: Response, user: UserContext = Depends(get_current_user)):
    _daily_loss_target(user, user_id)
    response.headers['Cache-Control'] = 'no-store, private'
    return _daily_loss_view(user_id)


@router.put('/{user_id}/daily-loss')
async def set_daily_loss(user_id: str, body: DailyLossLimitEdit, response: Response,
                         user: UserContext = Depends(get_current_user)):
    """Set the most this user may lose in a day. Tightening binds at once; a
    loosening does not reopen a halt that already engaged today."""
    from app.services import live_safety
    _daily_loss_target(user, user_id)
    response.headers['Cache-Control'] = 'no-store, private'
    cfg = _daily_loss_write(lambda: live_safety.DailyLossConfig(
        enabled=True, soft_warn_inr=body.soft_warn_inr, hard_halt_inr=body.hard_halt_inr))
    _daily_loss_write(lambda: live_safety.set_daily_loss_ceiling(
        user_id, cfg, actor_id=user.user_id, reason=body.reason.strip()))
    return _daily_loss_view(user_id)


@router.delete('/{user_id}/daily-loss')
async def reset_daily_loss(user_id: str, body: DailyLossDecision, response: Response,
                           user: UserContext = Depends(get_current_user)):
    """Return this user to the shipped default limit."""
    from app.services import live_safety
    _daily_loss_target(user, user_id)
    response.headers['Cache-Control'] = 'no-store, private'
    _daily_loss_write(lambda: live_safety.set_daily_loss_ceiling(
        user_id, None, actor_id=user.user_id, reason=body.reason.strip()))
    return _daily_loss_view(user_id)


@router.post('/{user_id}/daily-loss/off-today')
async def switch_daily_loss_off_today(user_id: str, body: DailyLossDecision, response: Response,
                                      user: UserContext = Depends(get_current_user)):
    """Switch the breaker off for this user until the end of today (IST)."""
    from app.services import live_safety
    _daily_loss_target(user, user_id)
    response.headers['Cache-Control'] = 'no-store, private'
    _daily_loss_write(lambda: live_safety.disable_daily_loss_today(
        user_id, actor_id=user.user_id, reason=body.reason.strip()))
    return _daily_loss_view(user_id)


@router.post('/{user_id}/daily-loss/resume-today')
async def resume_daily_loss_today(user_id: str, body: DailyLossDecision, response: Response,
                                  user: UserContext = Depends(get_current_user)):
    """Lift today's halt for this user. It engages again if the loss reaches the limit."""
    from app.services import live_safety
    _daily_loss_target(user, user_id)
    response.headers['Cache-Control'] = 'no-store, private'
    if not live_safety.daily_loss_halted_today(user_id):
        raise HTTPException(409, 'This user is not halted by the daily loss limit today.')
    _daily_loss_write(lambda: live_safety.resume_daily_loss_today(
        user_id, actor_id=user.user_id, reason=body.reason.strip()))
    return _daily_loss_view(user_id)
