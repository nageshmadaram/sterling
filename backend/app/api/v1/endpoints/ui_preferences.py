"""Owner-scoped durable UI preferences; never broker authority or credentials."""
import json
import logging
import re
import sqlite3
import time
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from app.core.auth import UserContext, get_current_user
from app.services import db

log = logging.getLogger(__name__)
router = APIRouter(prefix="/preferences", tags=["preferences"])
EXACT = set('sterling.experience.options.v1 sterling.icons8.options.v1 kite-settings sterling_theme sterling_theme_default_migrated_v1 sterling_appearance_v1 sterling_zoom sterling_density sterling_autofit sterling_mobile_style sterling_activity_rail kite_terminal_theme sterling.kite.tickerPins.v1 sterling.kite.watchlist.v1 sterling.kite.watchlist.manual-empty.v1 sterling:kite-chart-templates:v1 sterling.pcr.desk.v2'.split())
EXACT.update(['sterling.tv.streamos_sources_v14', 'sterling.tv.streamos_source_mode_v14', 'sterling.tv.streamos_favs_v14', 'sterling.tv.streamos_stats_v14', 'sterling.tv.streamos_history_v14', 'sterling.tv.streamos_startup_channel_v14', 'sterling.tv.streamos_theme_v14', 'sterling.tv.streamos_ui_v14', 'sterling.radio.omnicast_v11_config', 'sterling.radio.omnicast_v11_recents', 'sterling.radio.omnicast_v11_counts', 'sterling.radio.omnicast_v11_liked', 'sterling.tv.streamos_extras_v14', 'sterling.tv.streamos_sub_style_v14', 'sterling.radio.omnicast_v11_extras'])
PREFIXES = ('sterling.board.hidden.v2.', 'sterling.board.filters.v1.')

DISALLOWED_SUBSTRINGS = ('.auth', '.token', '.secret', '.credential', 'pending-protection', '.password')

def limit(key: str) -> int:
    return 500_000 if key.startswith('sterling.tv.') else 200_000

STUDIO_KEY_RE = re.compile(
    r'sterling\.ui\.(?:edition|studio\.layout)\.v1:'
    r'(?:[a-zA-Z0-9_.~!-]|%[0-9A-Fa-f]{2})+:'
    r'(?:[a-zA-Z0-9_.~!-]|%[0-9A-Fa-f]{2})+'
)


def permitted(key: str) -> bool:
    if len(key) > 160:
        return False
    # Never allow sensitive credentials, tokens or broker protection state in preferences.
    if any(disallowed in key for disallowed in DISALLOWED_SUBSTRINGS):
        return False
    if key in EXACT:
        return True
    if any(key.startswith(p) and re.fullmatch(r'[a-zA-Z0-9_.:-]+', key) for p in PREFIXES):
        return True
    if STUDIO_KEY_RE.fullmatch(key):
        return True
    # Forward compatibility: accept well-formed sterling.* namespaced UI keys
    # while strictly rejecting credentials or malformed keys.
    if re.fullmatch(r'sterling\.[a-zA-Z0-9_.:-]+', key):
        return True
    return False

class PreferencePatch(BaseModel):
    values: dict[str, str | None] = Field(default_factory=dict)
    initialize_only: bool = False

def _table(c):
    c.execute('CREATE TABLE IF NOT EXISTS ui_preferences (owner_uid TEXT NOT NULL, key TEXT NOT NULL, value TEXT, updated_ms INTEGER NOT NULL, PRIMARY KEY(owner_uid,key))')

def owner(user: UserContext) -> str:
    return user.owner_uid or user.user_id

def _storage_unavailable(error: sqlite3.Error, subject: str = 'preferences') -> HTTPException:
    # No database paths or raw SQLite exceptions in client responses.
    message = str(error).lower()
    label = 'media changes' if subject == 'media' else 'preferences'
    if 'database or disk is full' in message or 'disk full' in message:
        return HTTPException(507, f'Sterling database storage is full. Free disk space and retry; {label} were not saved.')
    return HTTPException(503, f'Sterling database is unavailable or locked; {label} were not saved. Retry when storage recovers.')


@router.get('/release-compat')
def release_compat(frontend_sha: str = '', _user: UserContext = Depends(get_current_user)):
    """Tell the UI when this backend predates it, before writes fail with 422."""
    from app.core.runtime_identity import ui_compatibility
    return ui_compatibility(frontend_sha[:64])

@router.get('')
def read_preferences(user: UserContext = Depends(get_current_user)):
    if not db.is_available():
        raise HTTPException(503, 'Preference database unavailable')
    try:
        with db._conn() as c:
            _table(c)
            rows = c.execute('SELECT key,value FROM ui_preferences WHERE owner_uid=?', (owner(user),)).fetchall()
    except sqlite3.Error as error:
        raise _storage_unavailable(error) from error
    return {'values': {r['key']: r['value'] for r in rows}, 'initialized': bool(rows)}

@router.patch('')
def write_preferences(body: PreferencePatch, user: UserContext = Depends(get_current_user)):
    if not db.is_available():
        raise HTTPException(503, 'Preference database unavailable')
    if len(body.values) > 300 or len(json.dumps(body.values).encode()) > 5_000_000:
        raise HTTPException(413, 'Preference package too large')
    # One unsupported entry must not block every other queued preference
    # (a single bad key previously 422'd each batch indefinitely). Save the
    # valid entries and report the rest; reject only an entirely invalid batch.
    accepted: dict[str, str | None] = {}
    rejected: dict[str, str] = {}
    for key, value in body.values.items():
        if not permitted(key):
            rejected[key] = 'unsupported_key'
        elif value is not None and len(value.encode('utf-8', 'surrogatepass')) > limit(key):
            rejected[key] = 'too_large'
        else:
            # Lone UTF-16 surrogates (truncated emoji) cannot be stored as UTF-8.
            accepted[key] = None if value is None else value.encode('utf-8', 'replace').decode('utf-8')
    if rejected:
        log.warning('Preference entries rejected for %s: %s', owner(user),
                    {k[:160]: (r, len((body.values[k] or '').encode('utf-8', 'surrogatepass'))) for k, r in rejected.items()})
        if not accepted:
            raise HTTPException(422, {'message': 'Unsupported preference key or value size', 'rejected': rejected})
    try:
        with db._conn() as c:
            _table(c)
            c.execute('BEGIN IMMEDIATE')
            existing = c.execute('SELECT 1 FROM ui_preferences WHERE owner_uid=? LIMIT 1', (owner(user),)).fetchone()
            initialize_applied = not (body.initialize_only and existing)
            if initialize_applied:
                for key, value in accepted.items():
                    c.execute('INSERT INTO ui_preferences(owner_uid,key,value,updated_ms) VALUES(?,?,?,?) ON CONFLICT(owner_uid,key) DO UPDATE SET value=excluded.value,updated_ms=excluded.updated_ms', (owner(user), key, value, int(time.time()*1000)))
            rows = c.execute('SELECT key,value FROM ui_preferences WHERE owner_uid=?', (owner(user),)).fetchall()
    except sqlite3.Error as error:
        raise _storage_unavailable(error) from error
    # A 200 can be a deliberate initialize_only no-op when a newer device has
    # already initialized preferences. The UI must not retry stale defaults
    # and overwrite that owner's newer saved values in this case.
    return {'values': {r['key']: r['value'] for r in rows},
            'initialized': bool(rows), 'rejected': rejected,
            'initialize_applied': bool(initialize_applied) if body.initialize_only else None}
