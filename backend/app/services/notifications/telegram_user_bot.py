"""Separate private SterlingHQ-user Telegram bot; never executes broker orders.

The administrator control bot and this worker MUST use distinct BotFather bots.
Only verified Telegram sender IDs in approved, unexpired per-user grants can
request account-scoped read-only data. The controller token is never reused.
"""
from __future__ import annotations

import asyncio
from contextvars import ContextVar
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
_reply_target: ContextVar[tuple[str,int] | None] = ContextVar('telegram_user_reply',default=None)
_registered_commands: dict[str,tuple] = {}
_chat_locks: dict[str,asyncio.Lock] = {}

def _chat_lock(chat_id: str) -> asyncio.Lock:
    return _chat_locks.setdefault(chat_id,asyncio.Lock())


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
        raise ValueError('The SterlingHQ-user bot must have its own BotFather token.')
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
        if feature not in {'alerts','signals_read'} or 'alerts' not in access.features:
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


async def _message(token: str, chat_id: str, text: str, buttons: list[tuple[str,str]] | None = None) -> dict:
    payload: dict = {'chat_id': chat_id, 'text': text, 'disable_web_page_preview': True}
    if buttons:
        rows=[]
        for label,data in buttons:
            if data=='web:user':
                from app.services.notifications.telegram_navigation import web_url
                url=web_url('user')
                rows.append([{'text':label,'url':url}] if url else [{'text':'Connection help','callback_data':'user:help'}])
            else:rows.append([{'text':label,'callback_data':data}])
        payload['reply_markup']={'inline_keyboard':rows}
    target = _reply_target.get()
    if target and target[0] == chat_id:
        payload['message_id'] = target[1]
    async with _chat_lock(chat_id):
        return await _call(token,'editMessageText' if target and target[0]==chat_id else 'sendMessage',payload,timeout=8)


async def _register_commands(token: str, access: policy.Access) -> None:
    fingerprint = (hashlib.sha256(token.encode()).hexdigest(),access.revision,tuple(sorted(access.features)))
    if _registered_commands.get(access.telegram_id)==fingerprint:
        return
    commands = [('menu','My private SterlingHQ dashboard'),('help','Connection, permissions and help')]
    if 'account_health' in access.features:commands.append(('kite','My Kite connection'))
    if 'broker_read' in access.features:commands.extend([('funds','My funds and margins'),('positions','My positions'),('orders','My orders')])
    if 'signals_read' in access.features:commands.append(('signals','Signal board and live updates'))
    if 'alerts' in access.features:commands.append(('alerts','My notification delivery'))
    if 'mfa_help' in access.features:commands.append(('security','Recovery guidance, never secrets'))
    if not {'account_health','broker_read','signals_read'}.issubset(access.features):commands.append(('requestdashboard','Ask for read-only dashboard access'))
    result = await _call(token,'setMyCommands',{'scope':{'type':'chat','chat_id':access.telegram_id},
        'commands':[{'command':key,'description':label} for key,label in commands]},timeout=8)
    if result.get('ok'):_registered_commands[access.telegram_id]=fingerprint


def _still_authorized(original: policy.Access, chat_id: str, feature: str, token: str) -> bool:
    """Do not send financial data if permissions changed during an awaited broker read."""
    selected, username, _ = config()
    if selected != token or not username:
        return False
    current = policy.for_chat(original.telegram_id,chat_id)
    return bool(current is not None and current.user_id == original.user_id
                and current.revision == original.revision and feature in current.features)


def _menu(access: policy.Access) -> list[tuple[str,str]]:
    """Permission-scoped sections; old callbacks still reauthorize individually."""
    actions: list[tuple[str,str]] = [('🏠 My dashboard', 'user:home')]
    if not {'account_health','broker_read','signals_read'}.issubset(access.features):
        request = policy.dashboard_request_status(access.user_id)
        actions.append(('⏳ Dashboard approval pending' if request['status']=='pending'
                        else '🔓 Request read-only dashboard', 'user:requestdashboard'))
    if {'account_health','broker_read'}.intersection(access.features):
        actions.append(('💼 My Kite account','user:kite'))
    if 'signals_read' in access.features:actions.append(('📡 Signals & live updates','user:signals'))
    if 'alerts' in access.features:actions.append(('🔔 My notifications','user:alerts'))
    if 'mfa_help' in access.features:actions.append(('🔐 Security assistance','user:recovery'))
    from app.services.notifications.telegram_navigation import web_url
    if web_url('user'):actions.append(('🌐 Open SterlingHQ','web:user'))
    actions.append(('❓ Access & help','user:help'))
    return actions


def _kite_menu(access: policy.Access) -> list[tuple[str,str]]:
    actions = []
    if 'account_health' in access.features:actions.append(('🔌 Connection','user:accounts'))
    if 'broker_read' in access.features:actions.extend([('💰 Funds & margins','user:funds'),('📊 Positions','user:positions'),('📋 Orders','user:orders')])
    return [*actions,('🏠 Home','user:home')]


def _view_buttons(access: policy.Access, action: str) -> list[tuple[str,str]]:
    actions = [('↻ Refresh', action)]
    if action in {'user:accounts','user:funds','user:positions','user:orders'}:
        actions.append(('← My Kite account','user:kite'))
    if action=='user:signals':
        from app.services.notifications import telegram_user_signals as updates
        actions.append(('⏸ Stop live board','user:signalstop') if updates.live(access) else ('▶ Live board · 10 minutes','user:signallive'))
        if 'alerts' in access.features:
            actions.append(('🔕 Stop new-signal alerts','user:signalunfollow') if updates.requested(access) else ('🔔 New-signal alerts','user:signalfollow'))
    actions.append(('🏠 Home','user:home'))
    return actions


async def _dispatch(token: str, user: policy.Access, chat_id: str, action: str) -> None:
    from app.services.notifications import telegram_user_signals as updates
    if action not in {'user:signals','user:signallive','user:signalstop','user:signalfollow','user:signalunfollow'} or (action=='user:signals' and _reply_target.get() is None):
        updates.stop_board(user.user_id)
    if action in ('user:menu', 'user:home'):
        await _register_commands(token,user)
        enabled = set(user.features)
        intro = '🏠 My SterlingHQ dashboard\\nPrivate, read-only account workspace.\\n'
        intro += ('Kite, funds, positions and orders require explicit administrator permission.\\n'
                  if 'broker_read' not in enabled else 'Kite data: request a fresh broker read using the buttons below.\\n')
        intro += ('Signals: available below.\\n' if 'signals_read' in enabled
                  else 'Signals: ask your SterlingHQ administrator to enable read access.\\n')
        status = policy.dashboard_request_status(user.user_id)
        if status['status']=='pending':
            intro += 'Dashboard access request pending administrator approval.\\n'
        intro += 'Telegram never signs in to Kite or executes orders.'
        await _message(token,chat_id,intro.replace('\\n','\n'),_menu(user))
    elif action == 'user:kite' and {'account_health','broker_read'}.intersection(user.features):
        await _message(token,chat_id,'💼 My Kite account\nChoose a read-only view. Each refresh checks your current permission and account ownership. No broker login or order changes are available.',_kite_menu(user))
    elif action == 'user:help':
        await _message(token,chat_id,'❓ Access & help\nYour administrator controls each Telegram feature. Connect from SterlingHQ → Notifications → Telegram workspace.\nUse Refresh for a current read; live signal boards update stored evidence and pause after 10 minutes or a service restart. New-signal notifications are opt-in and require approved private delivery.\nNever share a password, token, authenticator secret or recovery code here.', [('🏠 Home','user:home')])
    elif action == 'user:accounts' and 'account_health' in user.features:
        from app.services.notifications import telegram_user_desk as desk
        value = desk.connection_summary(user.user_id)
        if _still_authorized(user,chat_id,'account_health',token):
            await _message(token,chat_id,value,_view_buttons(user,action))
    elif action in ('user:funds','user:positions','user:orders') and 'broker_read' in user.features:
        from app.services.notifications import telegram_user_desk as desk
        view = {'user:funds':desk.funds,'user:positions':desk.positions,
                'user:orders':desk.orders}[action]
        value = await view(user.user_id)
        if _still_authorized(user,chat_id,'broker_read',token):
            await _message(token,chat_id,value,_view_buttons(user,action))
    elif action == 'user:signals' and 'signals_read' in user.features:
        from app.services.notifications import telegram_user_desk as desk
        value = await desk.signals(user.user_id)
        if _still_authorized(user,chat_id,'signals_read',token):
            await _message(token,chat_id,value,_view_buttons(user,action))
    elif action in ('user:signallive','user:signalstop','user:signalfollow','user:signalunfollow') and 'signals_read' in user.features:
        from app.services.notifications import telegram_user_signals as updates
        if action == 'user:signalstop':
            updates.stop_board(user.user_id)
            text = 'Live board stopped. /signals still provides a read-only snapshot.'
        elif action == 'user:signalfollow':
            try:text = updates.subscribe(user,token)
            except PermissionError as error:text = str(error)
        elif action == 'user:signalunfollow':
            updates.unsubscribe(user)
            text = 'New-signal notifications stopped. Your other alerts and routing are unchanged.'
        else:
            from app.services.notifications import telegram_user_desk as desk
            value = await desk.signals(user.user_id)
            if not _still_authorized(user,chat_id,'signals_read',token):return
            buttons=[('⏸ Stop live board','user:signalstop') if data=='user:signallive' else (label,data) for label,data in _view_buttons(user,'user:signals')]
            result = await _message(token,chat_id,value+'\n\nLive board · pauses after 10 minutes. Refreshes saved evidence; no scan is started.',buttons)
            info = (result or {}).get('result') or {}
            if (result or {}).get('ok') and isinstance(info,dict) and _still_authorized(user,chat_id,'signals_read',token):
                updates.start_board(user,token,info.get('message_id'))
            return
        await _message(token,chat_id,text,_view_buttons(user,'user:signals'))
    elif action == 'user:requestdashboard':
        # Only an already-approved private Telegram sender can get here.
        # A request never authorizes a broker or strategy read by itself.
        try:
            result = policy.request_dashboard_access(user.user_id)
            label = ('Already approved. Use /menu to see your available commands.'
                     if result['status']=='enabled' else
                     'Your read-only dashboard request is awaiting SterlingHQ administrator approval. No brokerage information is shared until then.')
        except (policy.InvalidBinding, PermissionError):
            label = 'Telegram access has changed. Sign in to SterlingHQ and check your connection.'
        await _message(token,chat_id,label,[('🏠 Home','user:home')])
    elif action == 'user:alerts' and 'alerts' in user.features:
        route = policy.alert_route_status(user.user_id)
        if route['mode'] == 'user_bot':
            await _message(token, chat_id, 'SterlingHQ user-bot alert delivery is active for this Telegram account. New-signal notifications are a separate opt-in under Signals & live updates.', [('📡 Signal options','user:signals'),('🏠 Home','user:home')])
        else:
            await _message(token, chat_id, 'Your alert feature is approved. Confirm private alert delivery below; your administrator must then activate the user-bot route. New-signal notifications stay paused until that approval.', [('✅ Confirm private delivery','user:confirmalerts'),('🏠 Home','user:home')])
    elif action == 'user:confirmalerts' and 'alerts' in user.features:
        # Explicit sender initiated this and Telegram confirms the outbound
        # reply. Only after successful round-trip is route confirmation durable.
        result = await _call(token, 'sendMessage', {'chat_id': chat_id,
            'text': 'SterlingHQ private alert destination confirmed. If already activated, the current verified bot may receive alerts; otherwise your administrator must activate delivery.', 'reply_markup':{'inline_keyboard':[[{'text':'🔔 Notification status','callback_data':'user:alerts'},{'text':'🏠 Home','callback_data':'user:home'}]]}},timeout=8)
        if result.get('ok'):
            try:
                policy.confirm_alert_delivery(user.user_id, user.telegram_id,
                                              hashlib.sha256(token.encode()).hexdigest())
            except (policy.InvalidBinding, PermissionError):
                pass

    elif action == 'user:recovery' and 'mfa_help' in user.features:
        await _message(token, chat_id, 'Authenticator unavailable? Open SterlingHQ in your trusted browser and use an unused recovery code. If you have none, request a verified administrator MFA reset. SterlingHQ never sends your authenticator QR, seed or recovery code in Telegram. For Kite MFA, use Zerodha account recovery.', [('🏠 Home','user:home')])
    else:
        await _message(token, chat_id, 'This action is unavailable or has been revoked. Ask your SterlingHQ administrator to review your access.', [('🏠 Home','user:home')])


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
        message_id = msg.get('message_id')
        context = _reply_target.set((chat_id,message_id) if type(message_id) is int and message_id>0 else None)
        try:
            await _dispatch(token,user,chat_id,str(cb.get('data') or ''))
        finally:
            _reply_target.reset(context)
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
            await _message(token,chat_id,'This link is invalid or expired. Connect again from SterlingHQ → Notifications → Telegram workspace.')
        else:
            await _message(token,chat_id,'✅ Your Telegram account is verified. Your read-only dashboard request has been sent to your SterlingHQ administrator for approval. No trading permission is granted.')
        return
    user = policy.for_chat(sender_id,chat_id)
    if user is None:
        await _message(token,chat_id,
            'Welcome to the SterlingHQ user bot. Open SterlingHQ → Notifications → Telegram workspace, tap Connect with Telegram, then press Start on your private link. No numeric ID is required. Your Telegram ID is ' + sender_id + ' if you need the advanced/manual path.')
        return
    command = text.split(' ',1)[0].split('@',1)[0].lower()
    commands = {
        '/start':'user:menu','/menu':'user:menu','/help':'user:help',
        '/home':'user:home','/kite':'user:accounts',
        '/funds':'user:funds','/positions':'user:positions',
        '/orders':'user:orders','/signals':'user:signals',
        '/alerts':'user:alerts','/confirmalerts':'user:confirmalerts','/security':'user:recovery',
        '/requestdashboard':'user:requestdashboard',
    }
    await _dispatch(token, user, chat_id, commands.get(command,''))


async def _poll_updates() -> None:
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
            _status = 'checking_connection'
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
        await _ownership.require_current()
        batch = await _call(token,'getUpdates',{'offset':offset,'timeout':10,'allowed_updates':['message','callback_query']},timeout=25)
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
                log.warning('SterlingHQ user Telegram update handler failed; retaining cursor for replay')
                raise  # retry: never confirm an update we did not handle
            await _ownership.require_current()
            await _ownership.save_offset(ident+1)
            offset = max(offset,ident+1)


async def _signal_updates_loop() -> None:
    from app.services.notifications import telegram_user_signals as updates
    from app.services.notifications import telegram_poll_ownership as ownership
    while True:
        if _status == 'polling':
            token,username,_ = config()
            from app.services.notifications import telegram as admin
            if token and username and token!=str(admin.TELEGRAM_TOKEN or ''):
                try:
                    await ownership.require_current()
                    await updates.tick(token)
                except ownership.PollOwnershipLost:
                    raise
                except Exception:
                    log.warning('User signal updates unavailable; no permission or route fallback')
        await asyncio.sleep(10)


async def poll_loop() -> None:
    """Keep callbacks responsive while fenced read-only updates await I/O."""
    tasks = [asyncio.create_task(_signal_updates_loop()),asyncio.create_task(_poll_updates())]
    try:
        done, _ = await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            await task
    finally:
        for task in tasks:task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
