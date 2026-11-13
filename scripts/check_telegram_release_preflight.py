#!/usr/bin/env python3
"""READ-ONLY candidate compatibility and stale-worker preflight for Telegram.

This cannot prove an old remote worker is stopped or that the real broker is
flat; it only verifies immutable source ancestry/contract and a selected
canonical SQLite file. It must be paired with independent deployment evidence.

Usage:
    python3 scripts/check_telegram_release_preflight.py --db /absolute/path/to/sterling_paper.db --candidate SHA

No service stops/restarts, GIT checkout, provider calls, database migrations,
clearing abandoned leases, token display or broker mutations.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
PR639_HEAD = '764a14ab0b916e4b246c24971859c1cbc78afa6e'
_SHA = re.compile(r'^[0-9a-f]{40}$')
SOURCE_CONTRACT = {
    'backend/app/services/notifications/telegram_legacy_delivery_guard.py':
        ('def reserve(', 'def release(', 'async def legacy_send('),
    'backend/app/services/notifications/telegram_user_alert_route.py':
        ('def effective_targets(', "route['mode'] != 'user_bot'"),
    'backend/app/services/auth/telegram_user_policy.py':
        ('telegram_user_alert_routes', 'telegram_alert_legacy_leases',
         'telegram_poll_owners', 'activate_alert_delivery'),
    'backend/app/services/notifications/telegram_poll_ownership.py':
        ('def claim(', 'def renew(', 'async def run_owned(',
         'async def require_current(', 'def checkpoint('),
    'backend/app/services/notifications/telegram_user_bot.py':
        ("'offset':-1", 'await _ownership.current_offset()',
         'await _ownership.save_offset(', 'if token != config()[0]'),
    'backend/app/services/notifications/telegram_bot.py':
        ('await _ownership.require_current()', 'Admin bot token rotated during polling'),
    'backend/main.py': ('_tg_owner.run_owned(', "'sterling_user'"),
}


def _git(*args: str, timeout: int = 6) -> subprocess.CompletedProcess[str]:
    return subprocess.run(['git','-C',str(ROOT),*args],text=True,
                          stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          timeout=timeout,check=False)


def _candidate_contract(commit: str) -> list[str]:
    failures=[]
    if not _SHA.fullmatch(commit):
        return ['Candidate must be an immutable 40-character Git commit SHA']
    if _git('cat-file','-e',commit+'^{commit}').returncode != 0:
        return ['Candidate SHA is unavailable in this repository']
    # The existing conservative cutover lease must be present. Cherry-picked
    # copies or source code from an unrelated branch require separate review.
    if _git('merge-base','--is-ancestor',PR639_HEAD,commit).returncode!=0:
        failures.append('Candidate is not a descendant of the reviewed legacy delivery barrier')
    for path,needles in SOURCE_CONTRACT.items():
        result=_git('show',f'{commit}:{path}')
        if result.returncode != 0:
            failures.append(f'Candidate missing required Telegram contract: {path}')
            continue
        if any(needle not in result.stdout for needle in needles):
            failures.append(f'Candidate has an incomplete Telegram contract: {path}')
    return failures


def _read_storage(db_path: Path) -> tuple[dict, list[str]]:
    info={'exists':False, 'schema_verified':False, 'active_cutovers':None,
          'legacy_sends_in_flight':None, 'active_poll_owners':None}
    problems=[]
    if not db_path.is_absolute() or not db_path.is_file() or db_path.is_symlink():
        return info, ['Canonical database path missing, relative or symlinked; preflight refused']
    info['exists']=True
    uri='file:'+quote(str(db_path),safe='/')+'?mode=ro'
    try:
        with sqlite3.connect(uri,uri=True,timeout=2) as c:
            names={row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            required={'telegram_user_alert_routes','telegram_alert_legacy_leases',
                      'telegram_poll_owners','telegram_poll_offsets'}
            missing=sorted(required-names)
            if missing:
                problems.append('Missing Telegram route/lease schema: '+', '.join(missing))
                return info, problems
            cutovers=c.execute("SELECT COUNT(*) FROM telegram_user_alert_routes WHERE mode='user_bot'").fetchone()[0]
            legacy=c.execute('SELECT COUNT(*) FROM telegram_alert_legacy_leases').fetchone()[0]
            # A read-only preflight never clears an old owner, even if lease TTL
            # has already elapsed. A stopped remote worker requires separate proof.
            pollers=c.execute('SELECT COUNT(*) FROM telegram_poll_owners WHERE expires_ms>0').fetchone()[0]
            info.update(schema_verified=True,active_cutovers=int(cutovers),
                        legacy_sends_in_flight=int(legacy),active_poll_owners=int(pollers))
            if legacy:
                problems.append('Legacy Telegram sends have unfinished durable leases; verify shutdown and recover independently')
            if pollers:
                problems.append('Telegram polling owner rows remain; stop and verify all old poll workers before promotion')
    except (sqlite3.Error,OSError,ValueError) as exc:
        problems.append('Read-only Telegram database inspection failed: '+type(exc).__name__)
    return info,problems


def check(candidate: str, db_path: Path) -> dict:
    storage,problems=_read_storage(db_path)
    source_failures=_candidate_contract(candidate)
    # Even without an activated migration, unsupported source must not be
    # promoted as a Telegram-rollout release. The gate is deliberately strict.
    problems.extend(source_failures)
    return {
        'candidate_sha':candidate,
        'database':str(db_path),
        'storage':storage,
        'source_contract_verified':not source_failures,
        'static_preflight_passed':not problems,
        'production_approved':False, # never inferred from a script
        'blockers':problems,
        'additional_verification_required':[
            'Every actual Telegram sender and long poller shares this canonical database',
            'No incompatible old binary, webhook or remote worker can send during migration',
            'Real BotFather identity, private Telegram ACK and live notification receipt',
            'Broker-safe restore/rollback, independent security approval and release owner signoff',
        ],
    }


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',required=True,help='Absolute canonical SQLite file (read-only)')
    parser.add_argument('--candidate',required=True,help='Exact immutable 40-digit Git SHA')
    args=parser.parse_args()
    report=check(args.candidate,Path(args.db))
    print(json.dumps(report,indent=2,sort_keys=True))
    return 0 if report['static_preflight_passed'] else 2


if __name__=='__main__':
    sys.exit(main())
