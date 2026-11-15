"""User-scoped, read-only Telegram desk.

No order mutations, broker login or token reveal. Every call is entered only
after the user-bot has re-read its verified private sender and explicit grant.
Do not reuse the administrator Telegram/Kite desk's implicit owner functions.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

_IST = ZoneInfo('Asia/Kolkata')


def _as_of() -> str:
    return datetime.now(_IST).strftime('%d %b %Y, %H:%M IST')


def _field(item: Any, key: str, default: Any = None) -> Any:
    return item.get(key, default) if isinstance(item, dict) else getattr(item, key, default)


def _text(value: Any, limit: int = 35) -> str:
    """Untrusted broker/signal fields are rendered as plain Telegram text."""
    raw = '' if value is None else str(value)
    return ''.join(c for c in raw if c.isprintable() and c not in '\r\n')[:limit]


def _money(value: Any) -> str:
    try:
        from math import isfinite
        num = float(value)
        return ('₹' + format(num, ',.2f')) if isfinite(num) else 'Unavailable'
    except (TypeError, ValueError, OverflowError):
        return 'Unavailable'


def _owner_account(uid: str):
    from app.services.exchanges.kite import accounts
    account = accounts.get_active(uid)
    if account is None or account.user_id != uid or account.is_paper:
        return None
    return account


def connection_summary(uid: str) -> str:
    """Stored account inventory is not evidence of a current Kite session."""
    from app.services.exchanges.kite import accounts
    own = [a for a in accounts.list_accounts(uid) if a.user_id == uid and not a.is_paper]
    active = _owner_account(uid)
    if active is None:
        return ('🔌 Kite connection\n'
                f'Linked Kite accounts: {len(own)}\n'
                'Active account: none. Open Sterling → Connect to select and sign in.')
    from app.services.exchanges.kite import auth
    age = accounts.validated_age_ms(active.id)
    if not active.token_is_live:
        state = 'Offline or token expiry unknown; sign in inside Sterling'
    elif age is not None and age < auth.VALIDATION_TTL_MS:
        state = 'Recently validated; confirm in Sterling for current status'
    else:
        state = 'Token stored; current broker validation unknown'
    return ('🔌 Kite connection\n'
            f'Linked Kite accounts: {len(own)}\n'
            f'Active: {_text(active.label, 40)}\n'
            f'Status: {state}\n'
            'No login credentials or session token are available through Telegram.')


async def _read_client(uid: str):
    """Never query a default tenant or let a missing token become an empty result."""
    from app.services.exchanges.kite import accounts
    account = _owner_account(uid)
    if account is None:
        return None, 'No active Kite account. Open Sterling → Connect.'
    if not account.token_is_live:
        return None, 'Broker session is offline or unverified. Sign in to Kite inside Sterling.'
    try:
        client = await accounts.acquire_client(account)
        return client, ''
    except Exception:
        return None, 'Broker connection unavailable. Check Kite in Sterling.'


async def funds(uid: str) -> str:
    client, error = await _read_client(uid)
    if error:
        return '💰 Funds & margins\n' + error
    try:
        from app.services.exchanges.kite.margin_summary import margin_segments
        segments = margin_segments(await client.get_margins())
    except Exception:
        return '💰 Funds & margins\nKite did not confirm current balances. Check Sterling.'
    lines = ['💰 Kite funds & margins', 'Source: live Kite read', 'Fetched: ' + _as_of()]
    for name, item in segments.items():
        if all(item.get(k) is None for k in ('available','used','opening_balance')):
            continue
        lines.extend([name.title(),
            '  Available: ' + _money(item['available']),
            '  Used: ' + _money(item['used']),
            '  Opening balance: ' + _money(item['opening_balance'])])
    if len(lines) == 3:
        return '💰 Funds & margins\nKite returned no usable margin figures.'
    return '\n'.join(lines)


async def positions(uid: str) -> str:
    client, error = await _read_client(uid)
    if error:
        return '📊 Open positions\n' + error
    try:
        records = await client.get_positions()
        if not isinstance(records, list):
            raise ValueError('Unexpected position response')
        opened = [p for p in records if int(_field(p, 'size', 0) or 0) != 0]
    except Exception:
        return '📊 Open positions\nKite position data unavailable; no flatness claim can be made.'
    lines = [f'📊 Open positions: {len(opened)}', 'Source: live Kite read', 'Fetched: ' + _as_of()]
    for item in opened[:6]:
        symbol = _text(_field(item, 'symbol'), 28) or 'Unknown instrument'
        size = int(_field(item, 'size', 0) or 0)
        pnl = _money(_field(item, 'unrealized_pnl'))
        lines.append(f'{symbol} | Qty {size:+d} | Unrealized P&L {pnl}')
    if not opened:
        lines.append('No open positions reported by this Kite response.')
    if len(opened)>6:
        lines.append(f'Showing 6 of {len(opened)}. Open Sterling for the full list.')
    return '\n'.join(lines)


async def orders(uid: str) -> str:
    client, error = await _read_client(uid)
    if error:
        return '📋 Orders today\n' + error
    try:
        records = await client.get_orders()
        if not isinstance(records, list):
            raise ValueError('Unexpected order response')
    except Exception:
        return '📋 Orders today\nKite order data unavailable; no order-state claim can be made.'
    rows = sorted(records, key=lambda o: str(_field(o,'order_timestamp','') or ''), reverse=True)
    lines = [f'📋 Kite orders today: {len(rows)}',
             'Source: live Kite read', 'Fetched: ' + _as_of()]
    for item in rows[:6]:
        side = _text(_field(item,'transaction_type','UNKNOWN'),10)
        symbol = _text(_field(item,'tradingsymbol',''),28)
        status = _text(_field(item,'status','UNKNOWN'),24)
        qty = _field(item,'quantity','?')
        lines.append(f'{side} {symbol} ×{_text(qty,10)} — {status}')
    if not rows:
        lines.append('No orders returned by Kite for today.')
    if len(rows)>6:
        lines.append(f'Showing 6 of {len(rows)}. Open Sterling for the full list.')
    return '\n'.join(lines)


async def signals(uid: str) -> str:
    """Per-user strategy snapshots only. No scanning, signal admission or orders."""
    try:
        from app.services.notifications import telegram_kite
        rows = await telegram_kite._all_strategy_signals(uid)
    except Exception:
        return '📡 Sterling signals\nSnapshot unavailable. Check the signal board in Sterling.'
    now = int(datetime.now(timezone.utc).timestamp()*1000)
    def timestamp_ms(row):
        try:
            return int(_field(row,'timestamp_ms',0) or 0)
        except (TypeError,ValueError,OverflowError):
            return 0
    recent = [r for r in rows if
              0 < timestamp_ms(r) <= now+60_000
              and now-timestamp_ms(r) <= 24*60*60_000]
    recent.sort(key=timestamp_ms,reverse=True)
    lines = [f'📡 Sterling signals: {len(recent)} in last 24h',
             'Source: saved user-scoped strategy snapshots', 'Viewed: ' + _as_of()]
    for row in recent[:6]:
        when = datetime.fromtimestamp(timestamp_ms(row)/1000,_IST).strftime('%H:%M')
        lines.append(f'{_text(_field(row,"strategy_label"),20)} | {_text(_field(row,"underlying"),24)} | '
                     f'{_text(_field(row,"direction"),12)} | {when} IST')
    if not recent:
        lines.append('No timestamped recent signals. This does not initiate a scan.')
    if len(recent)>6:
        lines.append(f'Showing 6 of {len(recent)}; open Sterling for the full board.')
    lines.append('Information only. No order action is available here.')
    return '\n'.join(lines)
