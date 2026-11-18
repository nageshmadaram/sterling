"""Opt-in read-only signal boards and notifications; no scans or trading writes."""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from dataclasses import dataclass

from app.services import db
from app.services.auth import telegram_user_policy as policy
from app.services.notifications import telegram_user_desk as desk

_PREFIX = 'telegram.user.signal-updates:'
_INTERVAL = 10.0
_BOARDS: dict[str, 'Board'] = {}
_last_tick = 0.0
_subscription_cursor = ''
_board_cursor = 0


@dataclass
class Board:
    chat_id: str
    message_id: int
    revision: int
    bot_fingerprint: str
    expires_at: float
    next_attempt: float = 0


def _key(uid: str) -> str:
    return _PREFIX + uid


def _load(uid: str) -> dict:
    try:
        value = json.loads(db.get_config_strict(_key(uid), '{}'))
        return value if isinstance(value, dict) else {}
    except (ValueError, TypeError):
        return {}


def requested(access: policy.Access) -> bool:
    value = _load(access.user_id)
    return bool(value.get('enabled') is True and value.get('revision') == access.revision
                and value.get('chat_id') == access.telegram_id)


def subscribe(access: policy.Access, token: str) -> str:
    if not {'signals_read','alerts'}.issubset(access.features):
        raise PermissionError('Ask your administrator to approve both signal reads and notifications.')
    previous = _load(access.user_id)
    if (previous.get('enabled') is True and previous.get('revision')==access.revision
            and previous.get('chat_id')==access.telegram_id
            and previous.get('bot_fingerprint')==hashlib.sha256(token.encode()).hexdigest()):
        return 'New-signal notifications are already requested. Check My notifications for approved delivery status.'
    value = {'enabled': True, 'revision': access.revision,
             'chat_id': access.telegram_id, 'bot_fingerprint': hashlib.sha256(token.encode()).hexdigest(),
             'requested_ms': int(time.time()*1000), 'started_ms': None, 'seen': [], 'retry_after_ms':0}
    db.set_config_strict(_key(access.user_id), json.dumps(value))
    return ('New-signal notifications requested. Delivery starts only after your private alert '
            'destination is confirmed and your administrator activates the user-bot route. '
            'Existing routing is unchanged. Use Stop new-signal alerts to opt out.')


def unsubscribe(access: policy.Access) -> None:
    # A user can always stop their own subscription; never touch alert routing.
    db.set_config_strict(_key(access.user_id), json.dumps({'enabled':False}))


def start_board(access: policy.Access, token: str, message_id: int) -> None:
    if 'signals_read' not in access.features or type(message_id) is not int or message_id <= 0:
        return
    _BOARDS[access.user_id] = Board(access.telegram_id, message_id, access.revision,
        hashlib.sha256(token.encode()).hexdigest(), time.monotonic()+600)


def stop_board(uid: str) -> None:
    _BOARDS.pop(uid, None)


def live(access: policy.Access) -> bool:
    board = _BOARDS.get(access.user_id)
    return bool(board and board.expires_at > time.monotonic() and board.revision == access.revision
                and board.chat_id == access.telegram_id)


def _valid(uid: str, record: dict | Board, token: str) -> policy.Access | None:
    def field(name):
        return getattr(record, name) if isinstance(record, Board) else record.get(name)
    from app.services.notifications import telegram_user_bot as bot, telegram as admin
    selected,username,_ = bot.config()
    if selected!=token or not username or token==str(admin.TELEGRAM_TOKEN or ''):return None
    access = policy.for_chat(str(field('chat_id') or ''), str(field('chat_id') or ''))
    if (access is None or access.user_id != uid or 'signals_read' not in access.features
            or access.revision != field('revision')
            or hashlib.sha256(token.encode()).hexdigest() != field('bot_fingerprint')):
        return None
    return access


def _event_key(row: tuple) -> str:
    return hashlib.sha256(json.dumps(row, ensure_ascii=True).encode()).hexdigest()


def _subscriptions() -> list:
    global _subscription_cursor
    with db._conn() as conn:
        rows=conn.execute('SELECT key,value FROM system_config WHERE key LIKE ? AND key>? ORDER BY key LIMIT 20',(_PREFIX+'%',_subscription_cursor)).fetchall()
        if not rows and _subscription_cursor:
            rows=conn.execute('SELECT key,value FROM system_config WHERE key LIKE ? ORDER BY key LIMIT 20',(_PREFIX+'%',)).fetchall()
    _subscription_cursor=rows[-1][0] if rows else ''
    return rows


def _update_if_current(key: str, raw: str, record: dict) -> None:
    with db._conn() as conn:
        conn.execute('UPDATE system_config SET value=? WHERE key=? AND value=?',(json.dumps(record),key,raw))


async def tick(token: str) -> None:
    """Called only by the fenced user poll owner. Bounded, opt-in, fail closed."""
    global _last_tick, _board_cursor
    now = time.monotonic()
    if now-_last_tick < _INTERVAL:
        return
    _last_tick = now
    from app.services.notifications import telegram_user_bot as bot
    from app.services.notifications import telegram_poll_ownership as ownership
    from app.services.notifications.telegram_user_alert_route import effective_targets

    boards=list(_BOARDS.items())
    start=_board_cursor%len(boards) if boards else 0
    batch=(boards[start:]+boards[:start])[:20]
    _board_cursor=start+len(batch)
    for uid, board in batch:
        if board.expires_at <= now or not _valid(uid, board, token):
            _BOARDS.pop(uid, None)
            continue
        if board.next_attempt > now:
            continue
        await ownership.require_current()
        value = await desk.signals(uid)
        if _BOARDS.get(uid) is not board or not _valid(uid, board, token) or bot.config()[0] != token:
            _BOARDS.pop(uid, None)
            continue
        async with bot._chat_lock(board.chat_id):
            if _BOARDS.get(uid) is not board or not _valid(uid,board,token):continue
            await ownership.require_current()
            result = await bot._call(token, 'editMessageText', {
                'chat_id':board.chat_id, 'message_id':board.message_id,
                'text':value+'\n\nLive board · pauses after 10 minutes. New data depends on Sterling’s signal source.',
                'reply_markup':{'inline_keyboard':[
                    [{'text':'⏸ Stop live board','callback_data':'user:signalstop'}],
                    [{'text':'↻ Refresh','callback_data':'user:signals'}, {'text':'🏠 Home','callback_data':'user:home'}]]}}, timeout=8)
        if not result.get('ok'):
            board.next_attempt = now + 60  # bounded retry, including provider rate limits

    subscriptions = await asyncio.wait_for(asyncio.to_thread(_subscriptions),5)
    for key, raw in subscriptions:
        try:
            record = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if not isinstance(record,dict) or record.get('enabled') is not True:
            continue
        if (record.get('started_ms') is not None and type(record['started_ms']) is not int) or not isinstance(record.get('seen'),list):
            continue
        if type(record.get('retry_after_ms',0)) is not int or record.get('retry_after_ms',0)>int(time.time()*1000):continue
        uid = key[len(_PREFIX):]
        access = _valid(uid,record,token)
        if access is None or 'alerts' not in access.features:
            continue
        targets, active, _ = effective_targets(uid,bot._NoLegacyStore())
        if not active or len(targets)!=1 or targets[0].chat_id!=access.telegram_id or targets[0].bot_token!=token:
            continue  # no legacy fallback, no implicit cutover or new permission
        await ownership.require_current()
        try:
            rows = await asyncio.wait_for(asyncio.to_thread(desk._stored_signal_rows,uid,strict=True),5)
        except Exception:
            continue
        current_ms = int(time.time()*1000)
        rows = sorted(set(r for r in rows if 0 < r[0] <= current_ms and current_ms-r[0] <= 24*60*60_000))
        if record.get('started_ms') is None:
            record.update(started_ms=current_ms,delivered_ms=current_ms,
                          seen=[_event_key(r) for r in rows if r[0]==current_ms])
        else:
            seen = set(record.get('seen') or [])
            threshold=max(record['started_ms'],record.get('delivered_ms',record['started_ms']))
            fresh = [r for r in rows if r[0]>=threshold and _event_key(r) not in seen]
            if not fresh:
                continue
            if db.get_config_strict(key,'')!=raw or not _valid(uid,record,token) or bot.config()[0]!=token:
                continue
            await ownership.require_current()
            body = ['📡 New Sterling signals', 'Read-only · stored account-specific evidence']
            for at,label,symbol,direction in fresh[-6:]:
                from datetime import datetime
                when = datetime.fromtimestamp(at/1000,desk._IST).strftime('%d %b %H:%M:%S IST')
                body.append(f'{desk._text(label,20)} | {desk._text(symbol,35)} | {desk._text(direction,20)} | {when}')
            if len(fresh)>6:
                body.append(f'{len(fresh)} new records; open your signal board for more.')
            body.append('No scan or order is triggered. /signals opens your board.')
            if not await bot.send_private(uid,'\n'.join(body),'signals_read',require_cutover=True):
                if db.get_config_strict(key,'')==raw:
                    record['retry_after_ms']=current_ms+60_000
                    await asyncio.wait_for(asyncio.to_thread(_update_if_current,key,raw,record),5)
                continue  # only acknowledge provider-confirmed delivery
            latest=max(r[0] for r in fresh)
            boundary_seen=record.get('seen',[]) if latest==record.get('delivered_ms') else []
            record['seen']=list(dict.fromkeys([*boundary_seen,*(_event_key(r) for r in fresh if r[0]==latest)]))
            record['delivered_ms']=latest
        # Do not overwrite an opt-out or a changed binding while delivery awaited.
        if db.get_config_strict(key,'') == raw and _valid(uid,record,token):
            await asyncio.wait_for(asyncio.to_thread(_update_if_current,key,raw,record),5)
