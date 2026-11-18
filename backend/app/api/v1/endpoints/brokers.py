"""Native multi-broker login and research. Never mounts an order endpoint."""
from contextlib import contextmanager
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from fastapi.routing import APIRoute
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from app.core.auth import UserContext, get_current_user
from app.core.configuration_access import require_configuration
from app.services.auth import account_policy
from app.services.brokers import store, providers
from app.services import research_workspace as research_archive

class BrokerRoute(APIRoute):
    def get_route_handler(self):
        original = super().get_route_handler()

        async def sanitized(request):
            try:
                return await original(request)
            except RequestValidationError:
                # FastAPI's default validation errors include rejected input.
                # Broker keys, authorization codes and tokens must never echo.
                raise HTTPException(422, 'Invalid broker request. Check required fields and supported lengths.') from None
        return sanitized


router = APIRouter(prefix='/brokers', tags=['broker-connections'], route_class=BrokerRoute)


@contextmanager
def errors():
    try:
        yield
    except store.Denied as e:
        raise HTTPException(403, str(e)) from None
    except store.Conflict as e:
        raise HTTPException(409, str(e)) from None
    except store.BrokerError as e:
        raise HTTPException(422, str(e)) from None
    except (store.Unavailable, account_policy.PolicyUnavailable, research_archive.ResearchUnavailable) as e:
        raise HTTPException(503, str(e)) from None
    except PermissionError:
        raise HTTPException(403, 'This Sterling account cannot access broker research.') from None
    except research_archive.ResearchError as e:
        raise HTTPException(422, str(e)) from None


def live(user):
    if user.view or user.owner_uid or user.user_id.startswith('sim:'):
        raise HTTPException(403, 'Native broker connections are unavailable in Simulation.')
    policy = account_policy.read(user.user_id)
    if not policy.active:
        raise HTTPException(403, 'An active Sterling user is required.')


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class ConnectionCreate(Input):
    broker: str = Field(pattern=r'^(upstox|fyers|dhan)$')
    label: str = Field(min_length=1, max_length=80)
    expected_client: str = Field(min_length=1, max_length=100, pattern=r'^[A-Za-z0-9_.@-]+$')
    api_key: SecretStr = Field(default=SecretStr(''), max_length=512)
    api_secret: SecretStr = Field(default=SecretStr(''), max_length=512)


class Revision(Input):
    revision: int = Field(ge=1)


class TokenConnect(Revision):
    access_token: SecretStr = Field(min_length=8, max_length=8192)


class ConnectionEdit(Revision):
    label: str | None = Field(default=None, min_length=1, max_length=80)
    api_key: SecretStr | None = Field(default=None, min_length=1, max_length=512)
    api_secret: SecretStr | None = Field(default=None, min_length=1, max_length=512)


class GrantEdit(Input):
    enabled: bool
    expires_at_ms: int | None = Field(default=None, ge=1)
    revision: int = Field(ge=0)


@router.get('')
def connections(response: Response, user: UserContext = Depends(get_current_user)):
    with errors():
        live(user)
        response.headers['Cache-Control'] = 'no-store, private'
        catalog = []
        for key, meta in providers.CATALOG.items():
            item = {'id': key, **meta, 'reference': providers.REFERENCE, 'research_only': True}
            if meta['login'] == 'oauth':
                try:
                    item['redirect_uri'] = providers.redirect_uri(key)
                except store.Unavailable:
                    item['redirect_uri'] = None
            catalog.append(item)
        return {'owner_id': user.user_id, 'permission': store.permission(user.user_id),
                'providers': catalog, 'connections': store.list_owned(user.user_id)}


@router.get('/access/users')
def grant_users(response: Response, user: UserContext = Depends(get_current_user)):
    require_configuration(user, 'brokers', administrator_only=True)
    with errors():
        response.headers['Cache-Control'] = 'no-store, private'
        # User creation in another worker must be visible here; a process-local
        # user cache cannot establish the current permission-management roster.
        with store.transaction() as c:
            users = [dict(r) for r in c.execute("SELECT id,username FROM users WHERE is_active=1 AND role='user' ORDER BY username,id")]
        return {'users': [{**u, **store.permission(u['id'])} for u in users]}


@router.put('/access/{owner}')
def save_grant(owner: str, body: GrantEdit, user: UserContext = Depends(get_current_user)):
    require_configuration(user, 'brokers', administrator_only=True)
    with errors():
        return store.grant(user.user_id, owner, body.enabled, body.expires_at_ms, body.revision)


@router.post('')
def create(body: ConnectionCreate, user: UserContext = Depends(get_current_user)):
    with errors():
        live(user)
        credentials = {'api_key': body.api_key.get_secret_value(), 'api_secret': body.api_secret.get_secret_value()}
        if not body.label.strip():
            raise store.BrokerError('Give this broker connection a name.')
        if body.broker != 'dhan' and not all(credentials.values()):
            raise store.BrokerError('Enter the broker app key and secret before saving.')
        if any(any(c.isspace() for c in v) for v in credentials.values()):
            raise store.BrokerError('Broker app credentials must not contain whitespace.')
        return store.create(user.user_id, body.broker, body.label.strip(), body.expected_client, credentials)


@router.post('/{identity}/login')
def login(identity: str, body: Revision, response: Response, user: UserContext = Depends(get_current_user)):
    with errors():
        live(user)
        account = store.owned(user.user_id, identity, credentials=True)
        if providers.CATALOG[account['broker']]['login'] != 'oauth':
            raise store.BrokerError('Connect this broker using its access-token form.')
        # Validate configuration before creating an attempt or modifying status.
        providers.redirect_uri(account['broker'])
        state, cookie, revision = store.begin(user.user_id, identity, body.revision)
        response.set_cookie('sterling_broker_' + state[:16], cookie, max_age=600,
                            path='/api/v1/brokers/oauth', httponly=True,
                            secure=providers.public_origin().startswith('https://'), samesite='lax')
        response.headers['Cache-Control'] = 'no-store, private'
        return {'login_url': providers.authorization_url(account['broker'], account['credentials'], state),
                'connection_id': identity, 'revision': revision, 'expires_in_seconds': 600}


@router.patch('/{identity}')
def edit(identity: str, body: ConnectionEdit, user: UserContext = Depends(get_current_user)):
    with errors():
        live(user)
        if body.label is None and body.api_key is None and body.api_secret is None:
            raise store.BrokerError('Enter a name or changed app credentials before saving.')
        return store.update(user.user_id, identity, body.revision, body.label,
                            body.api_key.get_secret_value() if body.api_key is not None else None,
                            body.api_secret.get_secret_value() if body.api_secret is not None else None)


@router.get('/oauth/{broker}/callback')
async def callback(broker: str, request: Request, state: str = Query(default='', max_length=100),
                   code: str = Query(default='', max_length=4096), auth_code: str = Query(default='', max_length=4096)):
    # Provider redirect carries no Sterling bearer token. A one-time state AND
    # HttpOnly browser cookie bind it to an authenticated begin-login operation.
    if broker not in ('upstox', 'fyers') or not re.fullmatch(r'[A-Za-z0-9_-]{40,100}', state):
        raise HTTPException(403, 'Start broker login from your Sterling account.')
    attempt = None
    try:
        attempt = store.consume(state, request.cookies.get('sterling_broker_' + state[:16], ''), broker)
        account = store.owned(attempt['owner'], attempt['account'], credentials=True)
        value = code if broker == 'upstox' else auth_code
        if not value or any(c.isspace() for c in value):
            raise store.BrokerError('Broker login was canceled or did not return a code.')
        token = await providers.exchange(broker, account['credentials'], value)
        broker_user = await providers.profile(broker, account['credentials'], token)
        store.save_session(attempt['owner'], attempt['account'], attempt['revision'], token, broker_user)
        result = 'connected'
    except (store.BrokerError, store.Unavailable):
        if attempt:
            store.fail_session(attempt['owner'], attempt['account'], attempt['revision'])
        result = 'failed'
    destination = ('/kite?broker_connection=' + attempt['account'] + '&broker_result=' + result
                   if attempt else '/?broker_result=' + result)
    try:
        origin = providers.public_origin()
    except Exception:  # noqa: BLE001 - a misconfigured origin must not 500 the provider redirect
        origin = ''  # same-origin relative redirect; the session outcome above is already recorded
    response = RedirectResponse(origin + destination, status_code=303)
    response.delete_cookie('sterling_broker_' + state[:16], path='/api/v1/brokers/oauth')
    response.headers['Cache-Control'] = 'no-store, private'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


@router.post('/{identity}/token')
async def connect_token(identity: str, body: TokenConnect, user: UserContext = Depends(get_current_user)):
    with errors():
        live(user)
        account = store.owned(user.user_id, identity, credentials=True)
        if account['broker'] != 'dhan':
            raise store.BrokerError('Use this broker’s browser login instead of supplying an access token.')
        token = body.access_token.get_secret_value()
        if any(c.isspace() for c in token):
            raise store.BrokerError('Access tokens must not contain whitespace.')
        revision = store.reserve_verification(user.user_id, identity, body.revision)
        try:
            broker_user = await providers.profile(account['broker'], account['credentials'], token)
            return store.save_session(user.user_id, identity, revision, token, broker_user)
        except (store.BrokerError, store.Unavailable):
            store.fail_session(user.user_id, identity, revision)
            raise


@router.post('/{identity}/verify')
async def verify(identity: str, body: Revision, user: UserContext = Depends(get_current_user)):
    with errors():
        live(user)
        account = store.owned(user.user_id, identity, credentials=True)
        if not account['token'] or not account['valid_until'] or account['valid_until'] <= store.now_ms():
            raise store.BrokerError('This session needs a new broker login.')
        revision = store.reserve_verification(user.user_id, identity, body.revision)
        try:
            token = account['token']['access_token']
            broker_user = await providers.profile(account['broker'], account['credentials'], token)
            return store.save_session(user.user_id, identity, revision, token, broker_user)
        except (store.BrokerError, store.Unavailable):
            store.fail_session(user.user_id, identity, revision)
            raise


@router.post('/{identity}/disconnect')
def disconnect(identity: str, body: Revision, user: UserContext = Depends(get_current_user)):
    with errors():
        live(user)
        return store.disconnect(user.user_id, identity, body.revision)


@router.delete('/{identity}')
def remove(identity: str, revision: int = Query(ge=1), user: UserContext = Depends(get_current_user)):
    with errors():
        live(user)
        return store.disconnect(user.user_id, identity, revision, remove=True)


from .broker_research import router as research_router
router.include_router(research_router)
