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
os.chdir(ROOT / 'backend')

from app.core.runtime_env import load_sterling_env
load_sterling_env()
from app.services import db
db.init()
from app.services.notifications import telegram, telegram_bot
telegram.restore_legacy_config_from_store()


def get_git_info(sha: str) -> dict:
    try:
        res = subprocess.run(
            ['git', '-C', str(ROOT), 'log', '-1', '--pretty=format:%h%x1f%an%x1f%s%x1f%ad', sha],
            capture_output=True, text=True, check=True, timeout=5
        )
        parts = res.stdout.strip().split('\x1f')
        if len(parts) >= 3:
            return {
                'short_sha': parts[0],
                'author': parts[1],
                'subject': parts[2],
                'date': parts[3] if len(parts) > 3 else '',
            }
    except Exception:
        pass
    return {'short_sha': sha[:12], 'author': 'Sterling Operator', 'subject': 'Production release deployed', 'date': ''}


def get_stack_urls() -> dict:
    for filename in ('status.json', 'state.json'):
        state_file = STATE / filename
        if state_file.is_file():
            try:
                data = json.loads(state_file.read_text())
                urls = data.get('urls', {})
                cf_url = urls.get('cloudflare') or data.get('cloudflare_url') or data.get('app_url', '')
                local_url = data.get('local_url') or 'http://127.0.0.1:5180'
                tma_url = data.get('mini_app_url') or (f"{cf_url}/tma" if cf_url else '')
                return {'cloudflare': cf_url, 'local': local_url, 'tma': tma_url}
            except Exception:
                pass
    return {'cloudflare': '', 'local': 'http://127.0.0.1:5180', 'tma': ''}


async def send_deployment_notification(sha: str, force: bool = False) -> dict:
    if not telegram.TELEGRAM_TOKEN or not telegram.TELEGRAM_CHAT_ID:
        return {'sent': False, 'reason': 'TELEGRAM_NOT_CONFIGURED'}

    last_notified = db.get_config_strict('sterling_last_deployment_notified', '')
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
        "🚀 <b>Sterling Release Deployed</b>\n",
        f"<b>Commit:</b> <code>{short_sha}</code>",
        f"<b>Summary:</b> {subject}",
        f"<b>Author:</b> {author}\n",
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
        db.set_config_strict('sterling_last_deployment_notified', sha)
        return {'sent': True, 'sha': sha, 'message_id': resp.get('result', {}).get('message_id')}
    else:
        return {'sent': False, 'error': resp.get('description', 'telegram API error')}


def main():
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
        if not sha:
            try:
                sha = subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip()
            except Exception:
                sha = 'unknown'

    res = asyncio.run(send_deployment_notification(sha, force=force))
    print(json.dumps(res))
    if not res.get('sent') and res.get('reason') not in ('ALREADY_NOTIFIED', 'TELEGRAM_NOT_CONFIGURED'):
        sys.exit(1)


if __name__ == '__main__':
    main()
