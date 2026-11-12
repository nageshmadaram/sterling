"""
Per-user Kite-specific Telegram alert targets — store + transport.

Kite supports dedicated Telegram bot and chat configurations. A
user can register multiple alert *targets*, each a ``{bot_token, chat_id}`` pair.

Persistence is JSON in the app DB config store (``db.set_config``/``get_config``)
under a per-user key (``kite_tg_targets:{user_id}``). Bot tokens are encrypted at
rest with the SAME util the Kite account credentials use
(:mod:`app.core.security`) — never invent encryption, never store a raw token.

Responses expose only ``bot_token_hint`` (last 6 chars) + ``bot_token_set`` — the
raw token never leaves this layer except to :func:`send_via`.
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import List, Optional

import httpx

from app.core.logging import get_logger
from app.core.security import decrypt, encrypt
from app.services import db

log = get_logger(__name__)

_KEY_PREFIX = "kite_tg_targets:"
_TG_API = "https://api.telegram.org/bot{token}/sendMessage"


def _now_ms() -> int:
    return int(time.time() * 1000)


def _key(user_id: str) -> str:
    return f"{_KEY_PREFIX}{user_id}"


@dataclass
class Target:
    """One Kite alert destination. ``bot_token_enc`` is encrypted at rest."""
    id: str
    label: str = ""
    chat_id: str = ""
    bot_token_enc: str = ""
    enabled: bool = True
    reachable: bool = False
    created_at_ms: int = field(default_factory=_now_ms)
    updated_at_ms: int = field(default_factory=_now_ms)
    #: Delivered through the operator's system bot; no token of its own.
    #: The administrator links a user's chat ID this way, so users need no bot.
    system_bot: bool = False

    # ── derived ──
    @property
    def bot_token(self) -> str:
        if self.system_bot:
            from app.services.notifications import telegram as transport
            return str(transport.TELEGRAM_TOKEN or "")
        return decrypt(self.bot_token_enc)

    @property
    def bot_token_set(self) -> bool:
        return bool(self.bot_token) if self.system_bot else bool(self.bot_token_enc)

    def token_hint(self) -> str:
        try:
            tok = self.bot_token
        except Exception:  # A broken target must remain editable/removable.
            return ""
        if not tok:
            return ""
        return tok[-6:]

    @property
    def credential_error(self) -> str:
        if self.system_bot:
            return "" if self.bot_token else "The Sterling bot is not configured yet. Ask your administrator."
        if not self.bot_token_enc:
            return "Bot token is missing."
        try:
            self.bot_token
        except Exception:
            return "Saved bot token cannot be decrypted. Edit this bot and enter its token again."
        return ""


# ─── persistence (JSON in system_config) ──────────────────────────────────────
def _load_raw(user_id: str) -> List[Target]:
    raw = db.get_config(_key(user_id), "")
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        log.warning("kite_tg_targets corrupt JSON for user %s — resetting", user_id)
        return []
    out: List[Target] = []
    for d in data if isinstance(data, list) else []:
        if not isinstance(d, dict) or not d.get("id"):
            continue
        out.append(Target(
            id=str(d.get("id")),
            label=str(d.get("label", "")),
            chat_id=str(d.get("chat_id", "")),
            bot_token_enc=str(d.get("bot_token_enc", "")),
            enabled=bool(d.get("enabled", True)),
            reachable=bool(d.get("reachable", False)),
            created_at_ms=int(d.get("created_at_ms") or _now_ms()),
            updated_at_ms=int(d.get("updated_at_ms") or _now_ms()),
            system_bot=bool(d.get("system_bot", False)),
        ))
    return out


def _save_raw(user_id: str, targets: List[Target]) -> None:
    db.set_config_strict(_key(user_id), json.dumps([asdict(t) for t in targets]))


# ─── CRUD (user-scoped) ───────────────────────────────────────────────────────
def list_targets(user_id: str) -> List[Target]:
    return _load_raw(user_id)


def get(user_id: str, target_id: str) -> Optional[Target]:
    return next((t for t in _load_raw(user_id) if t.id == target_id), None)


def enabled_targets(user_id: str) -> List[Target]:
    """Deliver only to this tenant's destinations, never to the admin desk chat.

    Historic central recipient configuration could bind a customer destination
    to the administrator's controller chat. Independently refuse that mapping
    on every outbound alert path, even if the record remains in the database.
    The administrator may still explicitly receive their own alerts.
    """
    from app.core.auth import DEFAULT_USER_ID
    from app.services.notifications import telegram as transport

    operator_chat = str(transport.TELEGRAM_CHAT_ID or "").strip()
    return [t for t in _load_raw(user_id)
            if t.enabled and t.chat_id and (t.system_bot or t.bot_token_enc)
            and (user_id == DEFAULT_USER_ID or not operator_chat
                 or str(t.chat_id).strip() != operator_chat)]


def add(user_id: str, *, label: str, bot_token: str, chat_id: str, enabled: bool = True) -> Target:
    targets = _load_raw(user_id)
    t = Target(
        id=uuid.uuid4().hex,
        label=(label or "").strip(),
        chat_id=(chat_id or "").strip(),
        bot_token_enc=encrypt((bot_token or "").strip()) if (bot_token or "").strip() else "",
        enabled=enabled,
    )
    targets.append(t)
    _save_raw(user_id, targets)
    rotate_bot_token(bot_token or "")
    return t


def update(user_id: str, target_id: str, *, label: Optional[str] = None,
           bot_token: Optional[str] = None, chat_id: Optional[str] = None,
           enabled: Optional[bool] = None) -> Optional[Target]:
    targets = _load_raw(user_id)
    t = next((x for x in targets if x.id == target_id), None)
    if t is None:
        return None
    destination_changed = False
    if label is not None:
        t.label = label.strip()
    if chat_id is not None:
        normalized_chat = chat_id.strip()
        if normalized_chat != t.chat_id:
            destination_changed = True
        t.chat_id = normalized_chat
    # Omitted OR empty bot_token keeps the existing stored token (don't wipe it).
    if bot_token and bot_token.strip():
        normalized_token = bot_token.strip()
        try:
            old_token = t.bot_token
        except Exception:  # noqa: BLE001
            old_token = ""
        if normalized_token != old_token or t.system_bot:
            destination_changed = True
            t.system_bot = False
            # Fernet encryption is randomized. Re-encrypting the same plaintext
            # would change the ciphertext-based endpoint fingerprint and make
            # every active signal look undelivered.
            t.bot_token_enc = encrypt(normalized_token)
    if enabled is not None:
        t.enabled = enabled
    if destination_changed:
        # A green reachability badge belongs to a specific token/chat pair.
        # Editing either endpoint invalidates that proof until a new delivery/test.
        t.reachable = False
    t.updated_at_ms = _now_ms()
    _save_raw(user_id, targets)
    if bot_token and bot_token.strip():
        rotate_bot_token(bot_token)
    return t


def _bot_id(token: str) -> str:
    head, sep, _ = (token or "").strip().partition(":")
    return head if sep and head.isdigit() else ""


def rotate_bot_token(new_token: str) -> int:
    """Put ``new_token`` everywhere a token for the same bot is stored.

    BotFather /revoke issues a new token for the same bot (same numeric id before
    the colon) and kills the old one. The system bot and every user destination
    keep their own encrypted copy, so replacing only one left the others on the
    dead token: the /menu poller and system alerts failed with 401 while the
    edited destination worked. Returns how many other copies were replaced.
    """
    new_token = (new_token or "").strip()
    bot = _bot_id(new_token)
    if not bot:
        return 0
    replaced = 0

    from app.services.notifications import telegram as transport

    stored = db.get_config("telegram_bot_token", "")
    try:
        old_system = decrypt(stored) if stored else ""
    except Exception:  # noqa: BLE001
        old_system = ""
    if _bot_id(old_system) == bot and old_system != new_token:
        db.set_config_strict("telegram_bot_token", encrypt(new_token))
        transport.restore_legacy_config_from_store()  # env still wins, as at startup
        replaced += 1

    for key in db.get_all_configs():
        if not key.startswith(_KEY_PREFIX):
            continue
        user_id = key[len(_KEY_PREFIX):]
        targets = _load_raw(user_id)
        changed = False
        for t in targets:
            if t.system_bot:          # follows the system token by construction
                continue
            try:
                old = t.bot_token
            except Exception:  # noqa: BLE001
                continue
            if _bot_id(old) == bot and old != new_token:
                t.bot_token_enc = encrypt(new_token)
                t.reachable = False
                t.updated_at_ms = _now_ms()
                changed = True
                replaced += 1
        if changed:
            _save_raw(user_id, targets)
    if replaced:
        log.warning("Telegram bot %s token rotated in %d other stored location(s)", bot, replaced)
    return replaced


def set_reachable(user_id: str, target_id: str, reachable: bool) -> Optional[Target]:
    targets = _load_raw(user_id)
    t = next((x for x in targets if x.id == target_id), None)
    if t is None:
        return None
    t.reachable = reachable
    t.updated_at_ms = _now_ms()
    _save_raw(user_id, targets)
    return t


# ─── the user's chat on the shared system bot (linked by the administrator) ──
def own_chat(user_id: str) -> Optional[Target]:
    """The user's Sterling-bot destination (system bot + their chat ID), if any."""
    return next((t for t in _load_raw(user_id) if t.system_bot), None)


def set_own_chat(user_id: str, chat_id: str, *, reachable: bool,
                 label: Optional[str] = None) -> Target:
    """Create or re-point the user's system-bot destination.

    ``enabled`` is kept on an existing destination: a pause set by the
    administrator survives the user re-linking their chat.
    """
    targets = _load_raw(user_id)
    t = next((x for x in targets if x.system_bot), None)
    if t is None:
        t = Target(id=uuid.uuid4().hex, label="My Telegram", system_bot=True)
        targets.append(t)
    if label and label.strip():
        t.label = label.strip()
    t.chat_id = chat_id.strip()
    t.reachable = reachable
    t.updated_at_ms = _now_ms()
    _save_raw(user_id, targets)
    return t


def delete(user_id: str, target_id: str) -> bool:
    targets = _load_raw(user_id)
    kept = [t for t in targets if t.id != target_id]
    if len(kept) == len(targets):
        return False
    _save_raw(user_id, kept)
    return True


# ─── transport ────────────────────────────────────────────────────────────────
_PARSE_ERROR_MARKERS = (
    "can't parse entities",
    "can't find end of the entity",
    "unsupported start tag",
    "unexpected end tag",
    "can't parse message text",
)


def _description(body: dict, resp) -> str:
    desc = str((body or {}).get("description") or "")
    return desc or str(getattr(resp, "text", "") or "")[:200]


async def send_via(token: str, chat_id: str, html: str, *, reply_markup: Optional[dict] = None) -> bool:
    """Deliver one HTML message with bounded retries.

    429, 5xx and transient network failures are retryable. Authentication/chat
    errors are not. A caller only marks a signal delivered after this returns
    True, so a temporary Telegram outage cannot permanently consume an alert.

    A message Telegram refuses to *parse* (HTTP 400 "can't parse entities") or
    finds too long is re-sent once as truncated plain text: a formatting defect
    must degrade the look of an alert, never suppress it.
    """
    if not (token and chat_id):
        return False
    from app.services.notifications import lifecycle_format as fmt

    text = html
    parse_mode: Optional[str] = "HTML"
    if len(text) > fmt.TELEGRAM_MAX_CHARS:
        text = fmt.to_plain(text)[: fmt.TELEGRAM_MAX_CHARS - 1] + "…"
        parse_mode = None
    degraded = parse_mode is None

    async with httpx.AsyncClient(
        timeout=10.0,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        attempt = 0
        while attempt < 3:
            payload = {
                "chat_id": chat_id,
                "text": text,
                "disable_web_page_preview": True,
            }
            if reply_markup:
                payload["reply_markup"] = reply_markup
            if parse_mode:
                payload["parse_mode"] = parse_mode
            try:
                resp = await client.post(_TG_API.format(token=token), json=payload)
            except Exception as exc:  # noqa: BLE001
                if attempt >= 2:
                    log.warning("kite telegram send_via error: %s", type(exc).__name__)
                    return False
                await asyncio.sleep(0.5 * (2 ** attempt))
                attempt += 1
                continue

            try:
                body = resp.json()
            except Exception:  # noqa: BLE001
                body = {}

            if resp.status_code == 200 and body.get("ok"):
                return True

            description = _description(body, resp)
            if resp.status_code == 400 and not degraded:
                lowered = description.lower()
                if any(marker in lowered for marker in _PARSE_ERROR_MARKERS) or (
                    "too long" in lowered
                ):
                    log.warning("kite telegram send_via: degrading to plain text (%s)", description[:120])
                    text = fmt.to_plain(text)[: fmt.TELEGRAM_MAX_CHARS - 1]
                    parse_mode = None
                    degraded = True
                    continue  # does not consume a retry attempt

            retryable = resp.status_code == 429 or 500 <= resp.status_code < 600
            if not retryable or attempt >= 2:
                log.warning(
                    "kite telegram send_via failed (%s): %s",
                    resp.status_code,
                    description[:200],
                )
                return False

            retry_after = 0.5 * (2 ** attempt)
            if resp.status_code == 429:
                try:
                    retry_after = float(
                        (body.get("parameters") or {}).get("retry_after") or retry_after
                    )
                except (TypeError, ValueError):
                    pass
            await asyncio.sleep(max(0.1, min(retry_after, 5.0)))
            attempt += 1
    return False
