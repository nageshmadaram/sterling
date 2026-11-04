"""Protected opaque-origin player documents, with media-only finite cookies.

These credentials never authenticate trading, session-refresh or admin APIs.
The browser bearer token stays in the parent and is never sent to the player.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import secrets
import sqlite3
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from app.core.auth import UserContext, get_current_user
from app.core.csp import csp_nonce
from app.core.feature_access import require_feature
from app.core import runtime_env
from app.services import db
from app.services.auth import account_policy

router = APIRouter(prefix='/media', tags=['media'])
TEMPLATE_ROOT = Path(__file__).resolve().parents[3] / 'media_templates'
TTL_SECONDS = 10 * 60


def _feature(feature: str) -> str:
    if feature not in ('tv', 'radio'):
        raise HTTPException(404, 'Unknown media workspace.')
    return feature


def _cookie(feature: str) -> str:
    return ('__Secure-' if runtime_env.is_production() else '') + 'sterling_media_' + feature



@router.post('/{feature}/access')
async def issue_access(feature: str, response: Response, user: UserContext = Depends(get_current_user)):
    _feature(feature)
    if user.view:
        raise HTTPException(403, 'Open media from the feature launcher.')
    require_feature(user, feature)
    credential = secrets.token_urlsafe(32)
    digest = hashlib.sha256(credential.encode()).hexdigest()
    now = int(time.time())
    try:
        with db._conn() as c:
            c.execute('BEGIN IMMEDIATE')
            stored = c.execute('SELECT is_active,token_version FROM users WHERE id=?', (user.user_id,)).fetchone()
            enabled = c.execute('SELECT enabled FROM user_feature_grants WHERE user_id=? AND feature=?', (user.user_id, feature)).fetchone()
            if not stored or stored['is_active'] != 1 or not enabled or enabled['enabled'] != 1:
                raise HTTPException(403, 'Media access is not enabled.')
            c.execute('DELETE FROM media_document_sessions WHERE expires_at<=?', (now,))
            # Bound credentials per user/feature without invalidating another current tab.
            c.execute('''DELETE FROM media_document_sessions WHERE credential_hash IN (
                SELECT credential_hash FROM media_document_sessions WHERE user_id=? AND feature=?
                ORDER BY created_at DESC,credential_hash LIMIT -1 OFFSET 7)''', (user.user_id, feature))
            c.execute('INSERT INTO media_document_sessions VALUES(?,?,?,?,?,?)',
                      (digest, user.user_id, feature, stored['token_version'], now + TTL_SECONDS, now))
    except sqlite3.Error as exc:
        raise HTTPException(503, 'Media access storage unavailable.') from exc
    response.set_cookie(_cookie(feature), credential, max_age=TTL_SECONDS,
        path=f'/api/v1/media/{feature}/document', httponly=True,
        secure=runtime_env.is_production(), samesite='lax')
    response.headers['Cache-Control'] = 'no-store, private'
    return {'document_url': f'/api/v1/media/{feature}/document', 'expires_in': TTL_SECONDS}


def media_csp(feature: str, nonce: str) -> str:
    sandbox = 'allow-scripts allow-forms allow-downloads allow-presentation'
    if feature == 'radio':
        sandbox += ' allow-popups allow-popups-to-escape-sandbox'
    return '; '.join((f'sandbox {sandbox}', "default-src 'none'",
        f"script-src 'self' 'nonce-{nonce}'", "script-src-attr 'unsafe-inline'",
        "style-src 'self' 'unsafe-inline'", 'font-src data:', 'img-src https: data: blob:',
        'media-src https: http: data: blob:', 'connect-src https: http:', 'worker-src blob:',
        'frame-src https:', "object-src 'none'", "base-uri 'none'", "form-action 'none'", "frame-ancestors 'self'"))


_RELEASE_SHA = re.compile(r'[0-9a-f]{40,64}')
_RELEASE_ASSET = re.compile(r'((?:src|href)=")(/media/[^"?#]+|/(?:tv|radio)/[^"?#/]+\.css)(")')


def stamp_release_assets(html: str, ui: str) -> str:
    """Tag the player's static assets with the UI release that launched it.

    The gateway marks a tagged asset immutable only while that exact release is
    the one it serves, so repeat opens skip ~25 revalidation round trips
    through the tunnel without ever pairing this template with stale scripts.
    """
    if not _RELEASE_SHA.fullmatch(ui or ''):
        return html
    return _RELEASE_ASSET.sub(lambda m: f'{m.group(1)}{m.group(2)}?v={ui}{m.group(3)}', html)


@router.api_route('/{feature}/document', methods=['GET', 'HEAD'])
async def document(feature: str, request: Request):
    _feature(feature)
    credential = request.cookies.get(_cookie(feature), '')
    if not credential or len(credential) > 128:
        raise HTTPException(401, 'Open this player from the Sterling launcher.')
    if not db.is_available():
        raise HTTPException(503, 'Media access storage unavailable.')
    try:
        with db._conn() as c:
            row = c.execute('''SELECT s.user_id FROM media_document_sessions s JOIN users u ON u.id=s.user_id
                JOIN user_feature_grants g ON g.user_id=u.id AND g.feature=s.feature
                WHERE s.credential_hash=? AND s.feature=? AND s.expires_at>?
                AND u.is_active=1 AND u.token_version=s.token_version AND g.enabled=1''',
                (hashlib.sha256(credential.encode()).hexdigest(), feature, int(time.time()))).fetchone()
    except sqlite3.Error as exc:
        raise HTTPException(503, 'Media access storage unavailable.') from exc
    if not row:
        raise HTTPException(403, 'Media access expired or was revoked. Reopen this workspace.')
    try:
        html = (TEMPLATE_ROOT / (feature + '.html')).read_text()
    except OSError as exc:
        raise HTTPException(503, 'Player template unavailable.') from exc
    html = stamp_release_assets(html, request.query_params.get('ui', ''))
    nonce = csp_nonce()
    html = re.sub(r'<script\b', f'<script nonce="{nonce}"', html)
    response = HTMLResponse('' if request.method == 'HEAD' else html)
    response.headers.update({'Cache-Control': 'no-store, private', 'Pragma': 'no-cache',
        'Content-Security-Policy': media_csp(feature, nonce), 'Referrer-Policy': 'no-referrer',
        'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=(), usb=()'})
    return response

# Stream transport checks are owner-scoped; the player frame never receives a bearer.
import asyncio
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.services import media_health
from app.api.v1.endpoints.ui_preferences import _storage_unavailable


class HealthStation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    key: str = Field(min_length=1,max_length=2048)
    name: str = Field(min_length=1,max_length=240)
    sources: list[str] = Field(min_length=1,max_length=64)
    @field_validator('sources')
    @classmethod
    def public_sources(cls, values):
        for value in values:
            if len(value)>4096: raise ValueError('Stream address too long')
            media_health.public_url(value)
        return values

class HealthCatalogue(BaseModel):
    model_config = ConfigDict(extra='forbid')
    stations: list[HealthStation] = Field(max_length=100)
    digest: str | None = Field(default=None,max_length=80,pattern=r'^[a-zA-Z0-9:._-]+$')
    complete: bool = False

class HealthAction(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['refresh','failed','playing','review','restore','interval']
    interval_days: Literal[15,30,60,90] | None = None
    key: str | None = Field(default=None,min_length=1,max_length=2048)
    station: HealthStation | None = None
    compact: bool = False

def _health_user(feature,user):
    _feature(feature)
    if user.view: raise HTTPException(403,'Open media from the feature launcher.')
    require_feature(user,feature)

@router.get('/{feature}/health')
async def health_list(feature:str,response:Response,user:UserContext=Depends(get_current_user)):
    _health_user(feature,user)
    response.headers['Cache-Control']='no-store, private'
    try:
        result=await asyncio.to_thread(media_health.listing,user.user_id,feature)
    except sqlite3.Error as error:
        raise _storage_unavailable(error, 'media') from error
    media_health.ensure_worker()
    return result

@router.post('/{feature}/health/catalogue')
async def health_catalogue(feature:str,body:HealthCatalogue,user:UserContext=Depends(get_current_user)):
    _health_user(feature,user)
    if len(body.model_dump_json().encode())>512000: raise HTTPException(413,'Catalogue batch too large.')
    try: result=await asyncio.to_thread(media_health.sync,user.user_id,feature,[row.model_dump() for row in body.stations],body.digest,body.complete)
    except ValueError as error: raise HTTPException(422,str(error)) from error
    except sqlite3.Error as error: raise _storage_unavailable(error, 'media') from error
    media_health.ensure_worker()
    return result

@router.post('/{feature}/health')
async def health_action(feature:str,body:HealthAction,user:UserContext=Depends(get_current_user)):
    _health_user(feature,user)
    try: result=await asyncio.to_thread(media_health.update,user.user_id,feature,body.key,body.action,body.interval_days,body.station.model_dump() if body.station else None,body.compact)
    except ValueError as error: raise HTTPException(422,str(error)) from error
    except sqlite3.Error as error: raise _storage_unavailable(error, 'media') from error
    media_health.ensure_worker()
    return result

@router.get('/tv/epg')
async def tv_programme_guide(
    response: Response,
    channel_id: str = '',
    name: str = '',
    user: UserContext = Depends(get_current_user),
):
    _health_user('tv', user)
    if len(channel_id) > 160 or len(name) > 160 or not (channel_id.strip() or name.strip()):
        raise HTTPException(422, 'Supply a bounded channel ID or name.')
    from app.services import tv_epg
    response.headers['Cache-Control'] = 'private, no-store'
    return await tv_epg.guide_for(channel_id, name)


@router.on_event('shutdown')
async def shutdown_health_worker():
    await media_health.stop_worker()
