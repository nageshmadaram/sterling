"""GitHub push webhook and manual trigger for stack deployment.

When GitHub pushes a commit to main (or an authorized operator triggers a deploy),
this endpoint signals the stack manager to immediately fetch and compile the release
without waiting for the background polling interval.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import time
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response

from app.core.auth import UserContext, get_current_user

router = APIRouter(prefix="/deployment", tags=["deployment"])
log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[5]
STATE = ROOT / ".runtime" / "stack"
TRIGGER_FILE = STATE / "trigger-fetch"


def _signal_stack_fetch() -> bool:
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        TRIGGER_FILE.touch(exist_ok=True)
        return True
    except OSError as exc:
        log.warning("Could not create stack trigger file: %s", exc)
        return False


@router.post("/webhook")
async def github_push_webhook(
    request: Request,
    x_github_event: Optional[str] = Header(None, alias="X-GitHub-Event"),
    x_hub_signature_256: Optional[str] = Header(None, alias="X-Hub-Signature-256"),
):
    """GitHub push webhook to trigger immediate stack release fetch.

    Verifies HMAC sha256 if GITHUB_WEBHOOK_SECRET is configured.
    Touches .runtime/stack/trigger-fetch to wake up sterling_stack immediately.
    """
    body = await request.body()
    secret = os.getenv("GITHUB_WEBHOOK_SECRET", "").strip()

    if not secret:
        raise HTTPException(status_code=503, detail='GitHub webhook is not configured.')
    if secret:
        if not x_hub_signature_256:
            raise HTTPException(status_code=401, detail="Missing signature header")
        mac = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
        expected = f"sha256={mac}"
        if not hmac.compare_digest(expected, x_hub_signature_256):
            raise HTTPException(status_code=403, detail="Invalid webhook signature")

    if x_github_event == "ping":
        return {"ok": True, "pong": True, "repo": "sterling"}

    payload = {}
    try:
        payload = json.loads(body.decode("utf-8")) if body else {}
    except Exception:
        pass

    ref = payload.get("ref", "")
    triggered = False
    if x_github_event == 'push' and ref == 'refs/heads/main':
        triggered = _signal_stack_fetch()

    head_commit = (payload.get("head_commit") or {}).get("id", "")
    return {
        "ok": True,
        "triggered": triggered,
        "ref": ref,
        "head_commit": head_commit,
        "event": x_github_event,
    }


@router.post("/trigger")
async def deploy_trigger(response: Response, user: UserContext = Depends(get_current_user)):
    """Compatibility alias; no legacy permission bypass or direct deployment."""
    from app.api.v1.endpoints.release_control import request_release_refresh
    return await request_release_refresh(response, user)
