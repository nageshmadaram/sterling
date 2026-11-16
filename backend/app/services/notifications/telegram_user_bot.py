"""Separate private Sterling-user Telegram bot; never executes broker orders.

The administrator control bot and this worker MUST use distinct BotFather bots.
Only verified Telegram sender IDs in approved, unexpired per-user grants can
request account-scoped read-only data. The controller token is never reused.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import re

import httpx

from app.services.auth import telegram_user_policy as policy

log = logging.getLogger(__name__)
_KEY = 'telegram_user_bot_token'
_USER = 'telegram_user_bot_username'
_FINGERPRINT = 'telegram_user_bot_token_sha256'
_TOKEN = re.compile(r'^\d{5,}:[A-Za-z0-9_-]{30,}$')
_USERNAME = re.compile(r'^[A-Za-z][A-Za-z0-9_]{4,31}$')
_status = 'unconfigured'


def config() -> tuple[str, str, str]:
    """Return (token, verified bot username, source); never log or return token to HTTP clients."""
    from app.services import db
    from app.core.security import decrypt
    env = (os.getenv('STERLING_USER_TELEGRAM_BOT_TOKEN') or '').strip()
    token = env or db.get_config(_KEY, '')
    if not env and token:
        try:
            token = decrypt(token)
        except Exception:
            return '', '', 'unreadable'
    if not _TOKEN.fullmatch(token):
        return '', '', 'unconfigured'
    # The username is bound to the exact token; a rotated env secret must be
    # independently verified by the administrator, never reuse stale metadata.
    expected = db.get_config(_FINGERPRINT, '')
    digest = hashlib.sha256(token.encode()).hexdigest()
    username = db.get_config(_USER, '') if expected == digest else ''
    return token, username if _USERNAME.fullmatch(username) else '', 'environment' if env else 'database'


def public_status() -> dict:
    token, username, source = config()
    return {'configured': bool(token and username), 'token_set': bool(token),
            'username': username, 'bot_link': 'https://t.me/' + username if username else '',
            'source': source, 'worker_state': _status}


async def _call(token: str, method: str, payload: dict, *, timeout: int = 10) -> dict:
    """Remote API without URL/token or freeform exception logging."""
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout + 5), trust_env=False,
                                     follow_redirects=False) as client:
            response = await client.post('https://api.telegram.org/bot' + token + '/' + method,
                                         json=payload)
        if response.status_code != 200:
            return {'ok': False, 'status_code': response.status_code}
        body = response.json()
        return body if isinstance(body, dict) else {'ok': False}
    except Exception:
        return {'ok': False}


async def verify_bot_token(token: str) -> str:
    """Check distinct identity before accepting a user bot from an administrator."""
    from app.services.notifications import telegram as admin
    if not _TOKEN.fullmatch(token) or token == str(admin.TELEGRAM_TOKEN or ''):
        raise ValueError('The Sterling-user bot must have its own BotFather token.')
    result = await _call(token, 'getMe', {}, timeout=8)
    info = result.get('result') if result.get('ok') else None
    if not isinstance(info, dict) or not info.get('is_bot'):
        raise ValueError('Telegram could not verify this bot. No changes saved.')
    username = str(info.get('username') or '')
    if not _USERNAME.fullmatch(username):
        raise ValueError('Telegram bot username is invalid.')
    # If both tokens point to the same bot identity after token rotation,
    # reject rather than silently turning the admin bot into the user bot.
    if admin.TELEGRAM_TOKEN:
        other = await _call(str(admin.TELEGRAM_TOKEN), 'getMe', {}, timeout=8)
        admin_info = other.get('result') if other.get('ok') else None
        if not isinstance(admin_info, dict):
            raise ValueError('Admin bot identity cannot be verified; refuse ambiguous setup.')
        if str(admin_info.get('id')) == str(info.get('id')):
            raise ValueError('Admin and user bots must be different Telegram bots.')
    return username


async def send_private(user_id: str, content: str, feature: str,
                       *, html: bool = False, require_cutover: bool = False) -> bool:
    """Outbound message only to a verified, approved chat with that feature."""
    if feature not in policy.FEATURES:
        return False
    access = policy.for_user(user_id)
    if access is None or access.status != 'approved' or feature not in access.features:
        return False
    token, username, _ = config()
    if not token or not username:
        return False
    if require_cutover:
        if feature != 'alerts':
            return False
        from app.services.notifications.telegram_user_alert_route import effective_targets
        target, active, _ = effective_targets(user_id, _NoLegacyStore())
        if not active or len(target) != 1 or target[0].chat_id != access.telegram_id:
            return False
        if token != target[0].bot_token:
            return False  # bot rotated since routing selection
    payload = {'chat_id': access.telegram_id,
               'text': content, 'disable_web_page_preview': True}
    if html:
        payload['parse_mode'] = 'HTML'
    result = await _call(token, 'sendMessage', payload, timeout=8)
    return bool(result.get('ok'))


class _NoLegacyStore:
    def enabled_targets(self, user_id: str) -> list:
        return []  # only used for verified user-bot cutover


async def _message(token: str, chat_id: str, text: str, buttons: list[tuple[str,str]] | None = None) -> None:
    payload: dict = {'chat_id': chat_id, 'text': text,
                     'disable_web_page_preview': True}
    if buttons:
        payload['reply_markup'] = {'inline_keyboard': [[{'text':label,'callback_data':data}]
                                                      for label, data in buttons]}
    await _call(token, 'sendMessage', payload, timeout=8)


def _still_authorized(original: policy.Access, chat_id: str, feature: str, token: str) -> bool:
    """Do not send financial data if permissions changed during an awaited broker read."""
    selected, username, _ = config()
    if selected != token or not username:
        return False
    current = policy.for_chat(original.telegram_id,chat_id)
    return bool(current is not None and current.user_id == original.user_id
                and current.revision == original.revision and feature in current.features)


def _menu(access: policy.Access) -> list[tuple[str,str]]:
    """Only display the commands explicitly granted to this Telegram sender."""
    actions: list[tuple[str,str]] = [('🏠 My dashboard', 'user:home')]
    if not {'account_health','broker_read','signals_read'}.issubset(access.features):
        request = policy.dashboard_request_status(access.user_id)
        actions.append(('⏳ Dashboard approval pending' if request['status']=='pending'
                        else '🔓 Request read-only dashboard', 'user:requestdashboard'))
    if 'account_health' in access.features:
        actions.append(('🔌 Kite connection', 'user:accounts'))
    if 'broker_read' in access.features:
        actions.extend([('💰 Funds & margins', 'user:funds'),
                        ('📊 Positions', 'user:positions'),
                        ('📋 Orders', 'user:orders')])
    if 'signals_read' in access.features:
        actions.append(('📡 Sterling signals', 'user:signals'))
    if 'alerts' in access.features:
        actions.append(('🔔 My alerts', 'user:alerts'))
        actions.append(('✅ Confirm alert delivery', 'user:confirmalerts'))
    if 'mfa_help' in access.features:
        actions.append(('🔐 Security assistance', 'user:recovery'))
    return actions


async def _dispatch(token: str, user: policy.Access, chat_id: str, action: str) -> None:
    if action in ('user:menu', 'user:home'):
        enabled = set(user.features)
        intro = '🏠 My Sterling dashboard\\nPrivate, read-only account workspace.\\n'
        intro += ('Kite, funds, positions and orders require explicit administrator permission.\\n'
                  if 'broker_read' not in enabled else 'Kite data: request a fresh broker read using the buttons below.\\n')
        intro += ('Signals: available below.\\n' if 'signals_read' in enabled
                  else 'Signals: ask your Sterling administrator to enable read access.\\n')
        status = policy.dashboard_request_status(user.user_id)
        if status['status']=='pending':
            intro += 'Dashboard access request pending administrator approval.\\n'
        intro += 'Telegram never signs in to Kite or executes orders.'
        await _message(token,chat_id,intro.replace('\\n','\n'),_menu(user))
    elif action == 'user:accounts' and 'account_health' in user.features:
        from app.services.notifications import telegram_user_desk as desk
        value = desk.connection_summary(user.user_id)
        if _still_authorized(user,chat_id,'account_health',token):
            await _message(token,chat_id,value,_menu(user))
    elif action in ('user:funds','user:positions','user:orders') and 'broker_read' in user.features:
        from app.services.notifications import telegram_user_desk as desk
        view = {'user:funds':desk.funds,'user:positions':desk.positions,
                'user:orders':desk.orders}[action]
        value = await view(user.user_id)
        if _still_authorized(user,chat_id,'broker_read',token):
            await _message(token,chat_id,value,_menu(user))
    elif action == 'user:signals' and 'signals_read' in user.features:
        from app.services.notifications import telegram_user_desk as desk
        value = await desk.signals(user.user_id)
        if _still_authorized(user,chat_id,'signals_read',token):
            await _message(token,chat_id,value,_menu(user))
    elif action == 'user:requestdashboard':
        # Only an already-approved private Telegram sender can get here.
        # A request never authorizes a broker or strategy read by itself.
        try:
            result = policy.request_dashboard_access(user.user_id)
            label = ('Already approved. Use /menu to see your available commands.'
                     if result['status']=='enabled' else
                     'Your read-only dashboard request is awaiting Sterling administrator approval. No brokerage information is shared until then.')
        except (policy.InvalidBinding, PermissionError):
            label = 'Telegram access has changed. Sign in to Sterling and check your connection.'
        await _message(token,chat_id,label)
    elif action == 'user:alerts' and 'alerts' in user.features:
        route = policy.alert_route_status(user.user_id)
        if route['mode'] == 'user_bot':
            await _message(token, chat_id, 'Sterling user-bot alert delivery is active for this Telegram account. Each alert is scoped to your Sterling account.')
        else:
            await _message(token, chat_id, 'Your alert feature is approved. Tap Confirm private alert delivery; the administrator can then activate your user-bot route when the existing alert queue is clear.')
    elif action == 'user:confirmalerts' and 'alerts' in user.features:
        # Explicit sender initiated this and Telegram confirms the outbound
        # reply. Only after successful round-trip is route confirmation durable.
        result = await _call(token, 'sendMessage', {'chat_id': chat_id,
            'text': 'Sterling private alert destination confirmed. If already activated, the current verified bot may receive alerts; otherwise your administrator must activate delivery.'},timeout=8)
        if result.get('ok'):
            try:
                policy.confirm_alert_delivery(user.user_id, user.telegram_id,
                                              hashlib.sha256(token.encode()).hexdigest())
            except (policy.InvalidBinding, PermissionError):
                pass

    elif action == 'user:recovery' and 'mfa_help' in user.features:
        await _message(token, chat_id, 'Authenticator unavailable? Open Sterling in your trusted browser and use an unused recovery code. If you have none, request a verified administrator MFA reset. Sterling never sends your authenticator QR, seed or recovery code in Telegram. For Kite MFA, use Zerodha account recovery.')
    else:
        await _message(token, chat_id, 'This action is unavailable or has been revoked. Use /menu to refresh your access.')


async def handle_update(token: str, update: dict) -> None:
    """Untrusted Telegram data; every message/callback reauthorizes by private sender."""
    if not isinstance(update, dict):
        return
    msg = update.get('message')
    cb = update.get('callback_query')
    if cb:
        msg = cb.get('message') if isinstance(cb,dict) else None
        sender = cb.get('from') if isinstance(cb,dict) else None
    else:
        sender = msg.get('from') if isinstance(msg,dict) else None
    if not isinstance(msg,dict) or not isinstance(sender,dict):
        return
    chat = msg.get('chat')
    if not isinstance(chat,dict) or chat.get('type') != 'private':
        return
    chat_id, sender_id = str(chat.get('id') or ''), str(sender.get('id') or '')
    if not chat_id or chat_id != sender_id:
        return
    if cb:
        ident = str(cb.get('id') or '')
        if ident:
            await _call(token,'answerCallbackQuery',{'callback_query_id':ident}, timeout=6)
        user = policy.for_chat(sender_id,chat_id)
        if user is None:
            await _message(token,chat_id,'Telegram access is pending approval or has been revoked.')
            return
        await _dispatch(token,user,chat_id,str(cb.get('data') or ''))
        return
    text = str(msg.get('text') or '').strip()
    if text.startswith('/start '):
        nonce = text[7:].split(' ',1)[0]
        try:
            # New one-tap links bind the real Telegram sender automatically;
            # old manually entered ID links remain backwards compatible.
            try:
                policy.verify_quick_start(sender_id,nonce,hashlib.sha256(token.encode()).hexdigest())
            except policy.InvalidBinding:
                policy.verify_start(sender_id,nonce)
        except (policy.InvalidBinding, PermissionError):
            await _message(token,chat_id,'This link is invalid or expired. Connect again from Sterling → Notifications → Telegram workspace.')
        else:
            await _message(token,chat_id,'✅ Your Telegram account is verified. Your read-only dashboard request has been sent to your Sterling administrator for approval. No trading permission is granted.')
        return
    user = policy.for_chat(sender_id,chat_id)
    if user is None:
        await _message(token,chat_id,
            'Welcome to the Sterling user bot. Open Sterling → Notifications → Telegram workspace, tap Connect with Telegram, then press Start on your private link. No numeric ID is required. Your Telegram ID is ' + sender_id + ' if you need the advanced/manual path.')
        return
    command = text.split(' ',1)[0].split('@',1)[0].lower()
    commands = {
        '/start':'user:menu','/menu':'user:menu','/help':'user:menu',
        '/home':'user:home','/kite':'user:accounts',
        '/funds':'user:funds','/positions':'user:positions',
        '/orders':'user:orders','/signals':'user:signals',
        '/alerts':'user:alerts','/confirmalerts':'user:confirmalerts',
        '/requestdashboard':'user:requestdashboard',
    }
    await _dispatch(token, user, chat_id, commands.get(command,''))


async def poll_loop() -> None:
    """Dedicated long-poll queue. Never poll the @myalgo147bot token."""
    global _status
    offset = 0
    selected = ''
    from app.services.notifications import telegram_poll_ownership as _ownership
    while True:
        token, username, _ = config()
        from app.services.notifications import telegram as admin
        if not token or not username or token == str(admin.TELEGRAM_TOKEN or ''):
            _status = 'unconfigured'
            await asyncio.sleep(15)
            continue
        if token != selected:
            selected = token
            offset = await _ownership.current_offset()  # monotonic across restarts
            await _ownership.require_current()
            # Telegram poll mode and webhook delivery must not compete.
            webhook = await _call(token, 'getWebhookInfo', {}, timeout=8)
            await _ownership.require_current()
            if not webhook.get('ok') or str((webhook.get('result') or {}).get('url') or ''):
                _status = 'webhook_conflict_or_unknown'
                await asyncio.sleep(20)
                selected = ''  # recheck without deleting any provider webhook
                continue
            if offset is None:
                # First boot or rotated token: old /confirmalerts and /start
                # messages are NOT fresh proof for the new bot identity.
                await _ownership.require_current()
                backlog = await _call(token,'getUpdates',
                    {'offset':-1,'timeout':0,'allowed_updates':['message','callback_query']},timeout=10)
                await _ownership.require_current()
                if not backlog.get('ok'):
                    _status = 'backlog_fence_unavailable'
                    selected = ''
                    await asyncio.sleep(15)
                    continue
                latest = backlog.get('result') or []
                if not isinstance(latest,list):
                    _status = 'backlog_fence_unavailable'
                    selected = ''
                    await asyncio.sleep(15)
                    continue
                newest = max((u.get('update_id',-1) for u in latest
                              if isinstance(u,dict) and type(u.get('update_id')) is int),default=-1)
                offset = newest + 1
                await _ownership.save_offset(offset)
        await _ownership.require_current()
        if token != config()[0]:
            raise _ownership.PollOwnershipLost('User bot token changed before polling')
        _status = 'polling'
        batch = await _call(token,'getUpdates',{'offset':offset,'timeout':20,'allowed_updates':['message','callback_query']},timeout=25)
        await _ownership.require_current()
        if token != config()[0]:
            raise _ownership.PollOwnershipLost('User bot token changed during polling')
        if not batch.get('ok'):
            _status = 'connection_error'
            await asyncio.sleep(10)
            continue
        updates = batch.get('result') or []
        if not isinstance(updates,list):
            await asyncio.sleep(5)
            continue
        for update in updates[:100]:
            await _ownership.require_current()
            if token != config()[0]:
                raise _ownership.PollOwnershipLost('User bot token changed before dispatch')
            if not isinstance(update,dict):
                continue
            ident = update.get('update_id')
            if not isinstance(ident,int) or ident < 0:
                continue
            if ident < offset:
                continue
            try:
                await handle_update(token,update)
            except Exception:
                log.warning('Sterling user Telegram update handler failed; retaining cursor for replay')
                raise  # retry: never confirm an update we did not handle
            await _ownership.require_current()
            await _ownership.save_offset(ident+1)
            offset = max(offset,ident+1)
