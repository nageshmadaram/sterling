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
    return datetime.now(_IST).strftime('%d %b %Y, %H:%M:%S IST')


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
        # The mapped client silently drops malformed rows. Use raw positions
        # so an invalid broker response cannot become a false flatness claim.
        response = await client.get_positions_raw(strict=True)
        records = response.get('net') if isinstance(response, dict) else None
        if not isinstance(records, list):
            raise ValueError('Unexpected position response')
        opened = []
        for item in records:
            if not isinstance(item, dict) or type(item.get('quantity')) is not int:
                raise ValueError('Invalid position quantity')
            if item['quantity'] != 0:
                if not item.get('tradingsymbol'):
                    raise ValueError('Missing position instrument')
                opened.append(item)
    except Exception:
        return '📊 Open positions\nKite position data unavailable; no flatness claim can be made.'
    lines = [f'📊 Open positions: {len(opened)}', 'Source: live Kite read', 'Fetched: ' + _as_of()]
    for item in opened[:6]:
        symbol = _text(_field(item, 'tradingsymbol'), 28) or 'Unknown instrument'
        size = item['quantity']
        pnl = _money(_field(item, 'unrealised'))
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
        records = await client.get_orders(strict=True)
        if (not isinstance(records, list) or any(
                not isinstance(row, dict) or not row.get('tradingsymbol')
                or not row.get('status') for row in records)):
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


def _stored_signal_rows(uid: str, *, strict: bool = False) -> list[tuple[int, str, str, str]]:
    """Read bounded owner-scoped evidence without initializing strategy runtimes.

    Do not call telegram_kite._all_strategy_signals(), scanner.snapshot(),
    gamma_move_runner.session_for() or any signal-admission/execution path.
    Those functions may hydrate or mutate strategy state as a side effect.
    """
    import json
    import sqlite3
    from app.services import db

    found: list[tuple[int, str, str, str]] = []
    read_config = db.get_config_strict if strict else db.get_config

    def append(label: str, record: dict, at_key: str, symbol_key: str,
               direction_key: str = 'direction') -> None:
        if not isinstance(record, dict):
            return
        try:
            at_ms = int(record.get(at_key) or 0)
        except (TypeError, ValueError, OverflowError):
            return
        if at_ms <= 0:
            return
        symbol = _text(record.get(symbol_key), 35)
        direction = _text(record.get(direction_key) or 'SIGNAL', 20)
        if symbol:
            found.append((at_ms, label, symbol, direction))

    # Scoped stored records only. Never initialize, run or hydrate a strategy.
    try:
        raw = read_config('kite_engine_signals_' + uid, '')
        payload = json.loads(raw) if raw else {}
        for row in payload.get('rows', [])[:250]:
            if (isinstance(row, dict) and row.get('is_active', True)
                    and not row.get('is_replay')):
                append('SuperTrend', row, 'timestamp_ms', 'underlying')
    except (ValueError, TypeError, AttributeError):
        pass
    try:
        raw = read_config('snapback.last_rows.v1:' + uid, '')
        payload = json.loads(raw) if raw else {}
        for row in payload.get('rows', [])[:250]:
            if isinstance(row, dict) and row.get('state') in ('armed','watching'):
                append('Snapback', row, 'timestamp_ms', 'symbol')
    except (ValueError, TypeError, AttributeError):
        pass
    try:
        raw = read_config('gamma_move_signals:' + uid, '')
        payload = json.loads(raw) if raw else []
        for row in payload[:250]:
            if isinstance(row, dict):
                instrument = row.get('instrument')
                if not isinstance(instrument, dict):
                    continue
                option = instrument.get('option_type')
                append('Gamma Unwind', {**row,
                    'direction': 'BULLISH' if option=='CE' else
                                 'BEARISH' if option=='PE' else 'SIGNAL'},
                    'at_ms', 'underlying')
    except (ValueError, TypeError, AttributeError):
        pass
    # Indexed EMA owner column; do not create optional tables during a read.
    try:
        with db._conn() as conn:
            rows = conn.execute("SELECT data_json FROM ema_trend_documents "
                                "WHERE owner_uid=? AND kind='signal' "
                                "ORDER BY updated_ms DESC LIMIT 250", (uid,)).fetchall()
        for record in rows:
            row = json.loads(record[0])
            if isinstance(row,dict):
                append('EMA Trend', row, 'close_ms', 'symbol')
    except (sqlite3.Error, ValueError, TypeError, AttributeError):
        pass
    return found


async def signals(uid: str) -> str:
    """Stored owner-scoped signals, no strategy initialization or trade effects."""
    import asyncio
    try:
        # SQLite reads may encounter a busy writer. Never block Telegram's
        # event loop or poll-lease heartbeats while checking saved signals.
        rows = await asyncio.wait_for(asyncio.to_thread(_stored_signal_rows, uid), 5)
    except Exception:
        return '📡 Sterling signals\nStored evidence unavailable. Check Sterling.'
    now = int(datetime.now(timezone.utc).timestamp()*1000)
    recent = [r for r in rows if 0 < r[0] <= now+60_000
              and now-r[0] <= 24*60*60_000]
    recent.sort(key=lambda r:r[0],reverse=True)
    lines = [f'📡 Sterling signals: {len(recent)} in last 24h',
             'Source: stored per-user records (may be incomplete)',
             'Viewed: ' + _as_of()]
    for at_ms,label,symbol,direction in recent[:6]:
        when = datetime.fromtimestamp(at_ms/1000,_IST).strftime('%H:%M')
        lines.append(f'{_text(label,20)} | {_text(symbol,35)} | '
                     f'{_text(direction,20)} | {when} IST')
    if not recent:
        lines.append('No recent stored signals. This is not a fresh scan.')
    if len(recent)>6:
        lines.append(f'Showing 6 of {len(recent)}; open Sterling for the full board.')
    if recent:
        age = max(0, (now-recent[0][0])//1000)
        lines.append(f'Newest stored signal: {age//60}m {age%60}s old. Viewed time is not signal time.')
    lines.append('Information only. No strategy execution or scan is triggered.')
    return '\n'.join(lines)
