"""Send Telegram notification when a new release is deployed."""
import asyncio
import html
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.runtime' / 'stack'
sys.path.insert(0, str(ROOT / 'backend'))

def _runtime():
    from app.services import db
    from app.services.notifications import telegram, telegram_bot
    return db, telegram, telegram_bot


def _record(path: Path) -> dict:
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size>32_768:return {}
        value=json.loads(path.read_text())
        return value if isinstance(value,dict) else {}
    except (OSError,ValueError):return {}


def _save_receipt(value: dict) -> None:
    STATE.mkdir(parents=True,exist_ok=True)
    target=STATE/'deployment-notification-receipt.json'
    import tempfile
    fd,name=tempfile.mkstemp(prefix='.deployment-receipt-',dir=STATE)
    try:
        with os.fdopen(fd,'w') as output:
            json.dump(value,output);output.flush();os.fsync(output.fileno())
        os.replace(name,target)
    finally:
        if os.path.exists(name):os.unlink(name)



def get_git_info(sha: str) -> dict:
    try:
        res = subprocess.run(
            ['git', '-C', str(ROOT), 'log', '-1', '--pretty=format:%h%x1f%an%x1f%s%x1f%ad%x1f%B', sha],
            capture_output=True, text=True, check=True, timeout=5
        )
        parts = res.stdout.strip().split('\x1f')
        if len(parts) >= 3:
            return {
                'short_sha': parts[0],
                'author': parts[1],
                'subject': next((line.partition(':')[2].strip()[:280] for line in (parts[4] if len(parts)>4 else '').splitlines() if line.lower().startswith('user summary:')),parts[2]),
                'date': parts[3] if len(parts) > 3 else '',
            }
    except Exception:
        pass
    return {'short_sha': sha[:12], 'author': 'Sterling Operator', 'subject': 'Production release deployed', 'date': ''}


def get_stack_urls() -> dict:
    data = _record(STATE/'status.json')
    urls = data.get('urls') if isinstance(data.get('urls'),dict) else {}
    cf_url = urls.get('cloudflare','') if (data.get('public_ready') or {}).get('cloudflare') is True else ''
    from urllib.parse import urlsplit
    parsed = urlsplit(cf_url)
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('','/'):
        cf_url=''
    return {'cloudflare':cf_url,'local':'','tma':''}  # no legacy trading mini-app or private LAN URL



async def send_deployment_notification(sha: str, force: bool = False) -> dict:
    import re
    db, telegram, telegram_bot = _runtime()
    if not isinstance(sha,str) or not re.fullmatch('[a-f0-9]{40,64}',sha) or _record(STATE/'published.json').get('sha')!=sha:
        return {'sent':False,'reason':'SHA_NOT_PUBLISHED','sha':sha}
    if not telegram.TELEGRAM_TOKEN or not telegram.TELEGRAM_CHAT_ID:
        return {'sent': False, 'reason': 'TELEGRAM_NOT_CONFIGURED', 'sha':sha}

    receipt = _record(STATE/'deployment-notification-receipt.json')
    if not force and receipt.get('sha')==sha and receipt.get('sent') is True:
        return {'sent':False,'reason':'ALREADY_NOTIFIED','sha':sha}
    try:last_notified = db.get_config_strict('sterling_last_deployment_notified', '')
    except Exception:return {'sent':False,'error_code':'STORAGE_UNAVAILABLE','sha':sha}
    if not force and last_notified == sha:
        return {'sent': False, 'reason': 'ALREADY_NOTIFIED', 'sha': sha}

    git_info = get_git_info(sha)
    urls = get_stack_urls()

    short_sha = git_info['short_sha']
    subject = html.escape(git_info['subject'])
    author = html.escape(git_info['author'])
    cf_url = urls['cloudflare']
    tma_url = urls['tma']
    local_url = urls['local']

    lines = [
        "🚀 <b>Sterling frontend updated</b>\n",
        f"<b>Commit:</b> <code>{short_sha}</code>",
        f"<b>Summary:</b> {subject}",
        f"<b>Author:</b> {author}\n",
        'Running backend: <code>' + html.escape(str(_record(STATE/'status.json').get('backend_runtime_sha') or 'Not verified')[:40]) + '</code>. Publication does not authorize trading.',
    ]
    if cf_url:
        lines.append(f"🌐 <b>Cloudflare:</b> {html.escape(cf_url)}")
    if tma_url:
        lines.append(f"📱 <b>Telegram Desk:</b> {html.escape(tma_url)}")
    if local_url:
        lines.append(f"💻 <b>Local Gateway:</b> <code>{html.escape(local_url)}</code>")

    buttons = []
    first_row = []
    if cf_url:
        first_row.append({'text': '🌐 Open Web', 'url': cf_url})
    if tma_url:
        first_row.append({'text': '📱 Open TMA Desk', 'web_app': {'url': tma_url}})
    if first_row:
        buttons.append(first_row)

    payload = {
        'chat_id': telegram.TELEGRAM_CHAT_ID,
        'parse_mode': 'HTML',
        'text': '\n'.join(lines),
    }
    if buttons:
        payload['reply_markup'] = {'inline_keyboard': buttons}

    resp = await telegram_bot._api('sendMessage', payload, timeout=12)
    ok = resp.get('ok') is True
    if ok:
        result = {'sent':True,'sha':sha,'message_id':resp.get('result',{}).get('message_id'),
                  'at_ms':int(time.time()*1000)}
        _save_receipt(result)  # provider receipt survives a later DB failure/restart
        try:db.set_config_strict('sterling_last_deployment_notified',sha)
        except Exception:result['dedup_storage']='receipt_only'
        return result
    status = resp.get('status') or resp.get('status_code') or resp.get('error_code')
    code = {401:'INVALID_TOKEN',403:'ACCESS_DENIED',409:'CONFLICT',429:'RATE_LIMITED'}.get(status,'DELIVERY_FAILED')
    return {'sent':False,'sha':sha,'error_code':code}


def main():
    from app.core.runtime_env import load_sterling_env
    load_sterling_env()
    os.chdir(ROOT/'backend')
    db,telegram,_ = _runtime()
    db.init()
    telegram.restore_legacy_config_from_store()
    sha = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('-') else ''
    force = '--force' in sys.argv
    if not sha:
        pointer = STATE / 'published.json'
        if pointer.is_file():
            try:
                data = json.loads(pointer.read_text())
                sha = data.get('sha', '')
            except Exception:
                pass
    import fcntl
    STATE.mkdir(parents=True,exist_ok=True)
    lock=STATE/'deployment-notification.lock'
    fd=os.open(lock,os.O_CREAT|os.O_RDWR|getattr(os,'O_NOFOLLOW',0),0o600)
    try:
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            res={'sent':False,'sha':sha,'reason':'DELIVERY_IN_PROGRESS'}
        else:
            try:res=asyncio.run(send_deployment_notification(sha,force=force))
            except Exception:res={'sent':False,'sha':sha,'error_code':'NOTIFICATION_UNAVAILABLE'}
    finally:os.close(fd)
    print(json.dumps(res))
    if not res.get('sent') and res.get('reason') not in ('ALREADY_NOTIFIED', 'TELEGRAM_NOT_CONFIGURED'):
        sys.exit(1)


if __name__ == '__main__':
    main()
