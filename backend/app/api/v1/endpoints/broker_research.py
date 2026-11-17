"""Provider-specific acquisitions over the common owner-scoped research archive."""
from datetime import date, datetime
from typing import Literal
import hmac

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from app.core.auth import UserContext, get_current_user
from app.services.auth import account_policy
from app.services import research_workspace as archive
from app.services.brokers import store, providers, upstox_research
from .brokers import Input, BrokerRoute, errors, live

router = APIRouter(prefix='/research', route_class=BrokerRoute)


class Scope(Input):
    account_id: str = Field(pattern=r'^BRK-[a-f0-9]{24}$')
    underlying: str = Field(min_length=1, max_length=50, pattern=r'^[A-Z0-9 .&_/-]+$')
    exchange: Literal['NFO', 'BFO']


class Capture(Scope):
    kind: Literal['chain', 'curve']
    expiry: str | None = Field(default=None, pattern=r'^\d{4}-\d{2}-\d{2}$')


class History(Scope):
    contract: str = Field(min_length=1, max_length=100, pattern=r'^[A-Z0-9&._-]+$')
    interval: Literal['day', '5minute', '15minute', '60minute']
    from_date: str = Field(min_length=10, max_length=10)
    to_date: str = Field(min_length=10, max_length=10)


class OptionHistory(Input):
    account_id: str = Field(pattern=r'^BRK-[a-f0-9]{24}$')
    snapshot_id: str = Field(pattern=r'^[a-f0-9]{64}$')
    expiry: str = Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    strike: float = Field(gt=0, allow_inf_nan=False)
    side: Literal['call', 'put']
    interval: Literal['day', '5minute', '15minute', '60minute']
    from_date: str = Field(min_length=10, max_length=10)
    to_date: str = Field(min_length=10, max_length=10)


def read_account(user, identity):
    live(user)
    account_policy.require_feature(user.user_id, 'kite')
    return store.read_owned(user.user_id, identity)


def date_range(start, end):
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if not 0 <= (last - first).days <= 30 or last > datetime.now(archive.IST).date():
            raise ValueError()
        return first, last
    except ValueError:
        raise store.BrokerError('Choose an ordered range of at most31 calendar days ending no later than today.') from None


async def acquisition_account(user, identity, feature):
    read_account(user, identity)
    account = store.owned(user.user_id, identity, credentials=True)
    # Each native provider is admitted explicitly; a successful login alone
    # cannot imply implementation or market-data entitlement.
    if account['broker'] != 'upstox':
        raise store.BrokerError('This broker’s ' + feature + ' acquisition adapter is not yet verified. Saved research remains available.')
    if account['status'] != 'connected' or not account['token'] or not account['valid_until'] or account['valid_until'] <= store.now_ms():
        raise store.BrokerError('Connect and verify this broker session before acquiring research.')
    try:
        actual = await providers.profile(account['broker'], account['credentials'], account['token']['access_token'])
        if not hmac.compare_digest(actual.upper(), account['expected_client'].upper()):
            raise store.Denied('The broker session belongs to a different client. No data was admitted.')
    except store.BrokerError:
        store.fail_session(user.user_id, identity, account['revision'])
        raise
    return account


async def save(user, account, snapshot):
    return await run_in_threadpool(lambda: archive.archive(user.user_id, account['id'], snapshot,
        guard=lambda c: store.archive_guard(c, user.user_id, account['id'], account['revision'])))


@router.get('/capabilities')
def capabilities(account_id: str, user: UserContext = Depends(get_current_user)):
    with errors():
        account = read_account(user, account_id)
        supported = account['broker'] == 'upstox'
        status = store.public(account)['status']
        return {'account_id': account_id, 'owner_id': user.user_id, 'broker': account['broker'], 'status': status,
                'can_acquire': store.permission(user.user_id)['enabled'] and status in ('connected', 'verification_due'),
                'capture_chain': supported, 'capture_curve': supported, 'contract_history': supported,
                'reported_iv': False, 'participants': True,
                'note': ('Chain and futures data use verified broker quotes. Reported IV has no individual source time, so observed IV history is unavailable. Models accept an explicit volatility assumption.'
                         if supported else 'Broker sign-in is available. Chain and futures capture is not available for this broker yet. Saved research and NSE participant reports remain available.')}


@router.get('')
def history(account_id: str, underlying: str, cursor: str = Query(default='', max_length=81), user: UserContext = Depends(get_current_user)):
    with errors():
        account = read_account(user, account_id)
        result = archive.read(user.user_id, account_id, archive.symbol(underlying), cursor)
        return {**result, 'broker': account['broker']}


@router.get('/observation/{identity}')
def observation(identity: str, account_id: str, user: UserContext = Depends(get_current_user)):
    with errors():
        account = read_account(user, account_id)
        snapshot = archive.find(user.user_id, account_id, identity)
        if snapshot.get('provider') != account['broker']:
            raise store.Denied('Selected observation provider was not confirmed.')
        return {'account_id': account_id, 'broker': account['broker'], 'snapshot': {'id': identity, **snapshot}}


@router.post('/capture')
async def capture(body: Capture, user: UserContext = Depends(get_current_user)):
    with errors():
        account = await acquisition_account(user, body.account_id, body.kind)
        token, now = account['token']['access_token'], store.now_ms()
        if body.kind == 'chain':
            snapshot = await upstox_research.chain(body.underlying, body.exchange, token, body.account_id, now, body.expiry)
        else:
            snapshot = await upstox_research.curve(body.underlying, body.exchange, token, now)
        return {'account_id': body.account_id, 'broker': account['broker'], 'snapshot': await save(user, account, snapshot)}


@router.post('/historical')
async def historical(body: History, user: UserContext = Depends(get_current_user)):
    with errors():
        first, last = date_range(body.from_date, body.to_date)
        account = await acquisition_account(user, body.account_id, 'historical OI')
        token, now = account['token']['access_token'], store.now_ms()
        contracts = await upstox_research.futures(body.underlying, body.exchange, token, now)
        selected = next((c for c in contracts if c['contract'] == body.contract), None)
        if not selected:
            raise store.BrokerError('Select a currently listed verified futures contract for this underlying.')
        snapshot = await upstox_research.historical(selected['provider_key'], body.contract, body.underlying,
            body.exchange, body.interval, first, last, token, now)
        return {'account_id': body.account_id, 'broker': account['broker'], 'snapshot': await save(user, account, snapshot)}


@router.post('/option-history')
async def option_history(body: OptionHistory, user: UserContext = Depends(get_current_user)):
    with errors():
        first, last = date_range(body.from_date, body.to_date)
        account = await acquisition_account(user, body.account_id, 'option history')
        source = archive.find(user.user_id, body.account_id, body.snapshot_id)
        if source.get('provider') != account['broker'] or source['kind'] != 'chain':
            raise store.BrokerError('Select an owned chain observation from this broker.')
        expiry = next((e for e in source['expiries'] if e['expiry'] == body.expiry), None)
        row = next((r for r in expiry['rows'] if r['strike'] == body.strike), None) if expiry else None
        if not row or last > date.fromisoformat(body.expiry):
            raise store.BrokerError('Choose a recorded contract and dates no later than its expiry.')
        token, now = account['token']['access_token'], store.now_ms()
        _, contracts = await upstox_research.option_contracts(source['underlying'], source['exchange'], token, body.expiry)
        matches = [c for c in contracts if c['provider_key'] == row.get(body.side + '_provider_key')
                   and c['strike'] == body.strike and c['expiry'] == body.expiry
                   and c['right'] == ('CE' if body.side == 'call' else 'PE')]
        if len(matches) != 1:
            raise store.BrokerError('The archived option token could not be reverified against its broker contract.')
        contract = matches[0]
        snapshot = await upstox_research.historical(contract['provider_key'], contract['contract'], source['underlying'],
            source['exchange'], body.interval, first, last, token, now)
        return {'account_id': body.account_id, 'broker': account['broker'], 'snapshot': await save(user, account, snapshot)}


@router.get('/screen')
def screen(account_id: str, user: UserContext = Depends(get_current_user)):
    with errors():
        read_account(user, account_id)
        return archive.screen(user.user_id, account_id)


class Target(Input):
    underlying: str = Field(min_length=1, max_length=50, pattern=r'^[A-Z0-9 .&_/-]+$')
    exchange: Literal['NFO', 'BFO']


class Batch(Input):
    account_id: str = Field(pattern=r'^BRK-[a-f0-9]{24}$')
    targets: list[Target] = Field(min_length=1, max_length=3)


@router.post('/screen/capture')
async def capture_screen(body: Batch, user: UserContext = Depends(get_current_user)):
    with errors():
        read_account(user, body.account_id)
        if len({(t.underlying, t.exchange) for t in body.targets}) != len(body.targets):
            raise store.BrokerError('Choose distinct underlying and venue pairs.')
    results = []
    for target in body.targets:
        try:
            result = await capture(Capture(account_id=body.account_id, **target.model_dump(), kind='chain'), user)
            results.append({**target.model_dump(), 'status': 'saved', 'snapshot_id': result['snapshot']['id']})
        except Exception as error:
            from fastapi import HTTPException
            if not isinstance(error, HTTPException):
                raise
            results.append({**target.model_dump(), 'status': 'unavailable', 'reason': str(error.detail)})
    return {'account_id': body.account_id, 'results': results, 'coverage': 'requested_batch_only_not_market_wide'}


class ParticipantDate(Input):
    account_id: str = Field(pattern=r'^BRK-[a-f0-9]{24}$')
    report_date: str = Field(min_length=10, max_length=10)


@router.post('/participants')
async def participants(body: ParticipantDate, user: UserContext = Depends(get_current_user)):
    from app.services.research_participants import fetch_report
    with errors():
        account = read_account(user, body.account_id)
        try:
            requested = date.fromisoformat(body.report_date)
            if not date(2013, 1, 1) <= requested <= datetime.now(archive.IST).date():
                raise ValueError()
        except ValueError:
            raise store.BrokerError('Choose an existing report date from2013 through today.') from None
        snapshot = await fetch_report(requested)
        snapshot['provider'] = account['broker']
        stored = await run_in_threadpool(lambda: archive.archive(user.user_id, body.account_id, snapshot))
        return {'account_id': body.account_id, 'broker': account['broker'], 'snapshot': stored}
