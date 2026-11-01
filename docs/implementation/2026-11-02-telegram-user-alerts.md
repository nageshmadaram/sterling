# Admin-managed Telegram alerts for Sterling users

Status: **Approved 2026-11-02 with the recommended answers to Q1–Q4; implemented.**
Branch: `feat/telegram-self-service-chat`
Date: 2026-11-02

---

## 1. Problem

- Only the operator (`default`) gets Telegram alerts today. Other users, such as the family user
  `USR-0FD8F15C82`, have **no destination**, so their alerts pile up in the queue
  (34 trade alerts queued, the oldest about 5 days old, as of 2026-11-02).
- Adding a destination for a user today needs a **separate bot token** per destination
  (`POST /admin/users/{id}/telegram` requires `bot_token`). Users do not own or run bots.
- There is no single place where the admin can see who receives alerts, pause someone, or
  remove them.

## 2. Goal

The **administrator controls who receives Sterling alerts on Telegram**:

1. Each Sterling user is identified on Telegram by their **chat ID** (their Telegram user ID).
2. Only chat IDs the admin has linked receive alerts. Nobody else does.
3. All alerts go out through the **one existing Sterling bot** (the system bot). Users never
   create, own, or configure a bot.
4. The admin can link, pause, resume, test, and remove each user's chat from Administration.
5. Users have **no bot access and no Telegram settings to change**. The control bot (`/menu`,
   trade buttons) stays operator-only, as it is today.

### Non-goals

- Users controlling trading from Telegram (stays operator-only).
- Group chats as user destinations (possible later; private chats only for now).
- Changing what alerts a user's tenant produces (signal engines, lifecycle events are unchanged).

## 3. The one unavoidable Telegram rule

A bot **cannot message a person until that person has opened the bot and pressed Start once**
(Telegram anti-spam rule; no way around it).

So onboarding a user is:

1. Admin shares the bot link (`https://t.me/<bot_username>`, shown in Administration).
2. User opens it and taps **Start**. This is a one-time tap; the user gets no access to anything.
3. The bot replies with their chat ID and *"Send it to your Sterling administrator."*
4. Admin pastes the chat ID into Administration → Telegram → *user* → **Link chat**.
5. Sterling sends a confirmation message to that chat. The admin sees ✅ reachable or ⚠ not reachable.

If the admin links a chat before the user pressed Start, the link is still saved but marked
**not reachable**. The admin presses **Send test** after the user taps Start.

## 4. Who receives what

Unchanged routing, new destinations. A linked user receives **their own tenant's** alerts only:

| Alert | Source | Reaches linked user? |
| --- | --- | --- |
| Trade lifecycle (entry, exit, SL, protection) | `telegram_kite._drain_lifecycle` via `enabled_targets(uid)` | Yes, always (not gated by market hours) |
| Signal cards (SuperTrend, Gamma, Snapback, …) | `telegram_kite._push_user` | Yes, if that user's signal-alert preference is on |
| Notification-router Telegram channel (CRITICAL/WARNING for the user) | `channels.TelegramChannel` → `enabled_targets(uid)` | Yes |
| Snapback operational alerts | `snapback_alert_telegram` → `enabled_targets(uid)` | Yes |
| Simulation tenant alerts | routed to the **owner's** destinations (unchanged) | Owner only |
| Another user's alerts | n/a | **Never** |
| Interactive menu / Buy / Square-off buttons | control bot | **No**. Buttons are stripped for linked users (they would only answer "not authorized") |

The admin's own alerts are unchanged (existing `default` destination keeps working).

## 5. Data model

No new tables. Destinations stay in `system_config` under `kite_tg_targets:{user_id}` (JSON list).

`Target` gains one field:

```python
system_bot: bool = False   # delivered by the shared Sterling bot; no token stored
```

- `system_bot=True` targets store **only** `chat_id` (`bot_token_enc == ""`).
- `Target.bot_token` returns the **current** system token for these targets, so a future
  BotFather `/revoke` plus a system-bot update (PR #412) moves every linked user automatically.
- At most **one** `system_bot` target per user. Linking again re-points it instead of adding a second.
- `enabled` is the **admin pause** switch. Re-linking keeps the existing pause state.
- Existing own-bot destinations (with a token) keep working unchanged. Setting a bot token on a
  system-bot destination converts it to an own-bot destination.

One new config key:

| Key | Values | Default | Meaning |
| --- | --- | --- | --- |
| `telegram_self_service` | `"0"` / `"1"` | `"0"` | Reserved switch for letting users link their own chat. **Off**, with no UI, per the "only admin" decision (see §10 Q1) |

Delivery dedupe (`_target_delivery_id`) hashes `bot_token_enc + chat_id`. For system-bot targets
that is `"" + chat_id`, so the identity is stable across system-token rotation: **no duplicate
resend** of already-delivered alerts after a token change.

## 6. Backend API

### 6.1 Admin (all require the designated administrator; `admin_connections.py`)

| Route | Change | Behavior |
| --- | --- | --- |
| `GET /admin/users/{id}/telegram` | + `system_bot` field in each target | List a user's destinations |
| `POST /admin/users/{id}/telegram` | `bot_token` becomes **optional** | Blank token: link `chat_id` on the shared bot. Validates `^-?\d{4,20}$`, 409 if the system bot is not configured, saves, sends *"Your Sterling administrator linked this chat for Sterling alerts."*, and returns `reachable` true/false. With token: unchanged |
| `PATCH /admin/users/{id}/telegram/{tid}` | none | `enabled:false` = **pause**, `true` = resume; `chat_id` = re-point |
| `POST /admin/users/{id}/telegram/{tid}/test` | none | Sends a test; updates `reachable` |
| `DELETE /admin/users/{id}/telegram/{tid}` | none | Unlink; alerts stop immediately |
| `GET /admin/users` (overview) | + `system_bot` in `telegram[]` | Already returns each user's targets; drives the recipients table |
| `GET /kite/telegram/system` | + `bot_username`, `bot_link` | Link the admin shares with users |

### 6.2 User (read-only)

| Route | Behavior |
| --- | --- |
| `GET /kite/telegram/me` | `{linked, chat_id_masked, reachable, paused, bot_link}`. Any active live-view user. **No write routes** |

The draft also contains `PUT/DELETE /kite/telegram/me` and `POST /kite/telegram/me/test`
(self-service). Per the "only admin" decision these are **removed** (§10 Q1).

### 6.3 Validation and errors

| Case | Response |
| --- | --- |
| Chat ID not numeric | 400 *"A Telegram chat ID is a number, like 123456789."* |
| System bot not configured | 409 *"Set up the system bot first…"* |
| User inactive or unknown | 422 (existing `_target`) |
| Non-admin on admin routes | 403 |
| Simulation view on `/me` | 403 |

## 7. Bot behavior (`telegram_bot._handle_update`)

- A message from a chat that is **not** the operator now gets:
  > 👋 Sterling alerts. Your Telegram chat ID is `<id>`. Send it to your Sterling administrator.
  > Once they link it, your trade alerts arrive in this chat. This bot only sends alerts.
- It **no longer reveals the operator's chat ID**. Today's message prints it to anyone who
  messages the bot; this is a small privacy fix.
- Commands and callback buttons from non-operator chats remain rejected (`_authorized_controller`
  unchanged).
- Welcome and login events sent to linked users are sent **without** the control keyboard.

## 8. Frontend

### 8.1 Administration → Telegram integrations (`CentralIntegrations.tsx`)

1. **System bot card** (exists). Add the **bot link** with a Copy button and the line
   *"Users open this link and tap Start once, then send you the chat ID the bot shows them."*
2. **Recipients table** (new, top of section). One row per active user:
   user · chat ID · status (✅ Reachable / ⚠ Not reachable / ⏸ Paused / — Not linked) · actions
   (**Link / Change**, **Pause / Resume**, **Send test**, **Remove**). Built from `GET /admin/users`.
3. **Per-user panel** (`UserTelegram`, exists). The add form defaults to **"Sterling bot (chat ID only)"**;
   "Own bot token" moves under an *Advanced* toggle. System-bot rows are labeled "Sterling bot".

### 8.2 User Settings → Notifications (`ConnectPane.tsx`)

- The section becomes visible to every live user (today it is hidden without a `telegram` grant).
- Non-admins see a **read-only "Telegram alerts" card**:
  - Linked: *"Alerts go to Telegram chat ••••1234. Managed by your administrator."* plus a Paused
    note when paused.
  - Not linked: *"Not set up. Open the Sterling bot, tap Start, and send the chat ID it shows
    you to your administrator."* plus the bot link.
- The admin keeps the existing full panel (`KiteTelegramPanel`). Delegated-grant users keep
  `DelegatedTelegramPanel` below the card.

## 9. Security and privacy

- Users can't add, change, or remove any destination. Only the admin can. This closes the
  "point my alerts at someone else" path.
- Linking requires the person to have pressed Start, so the bot cannot spam strangers.
- Chat IDs are shown masked to users (`••••1234`), in full only to the admin.
- No bot token is ever stored per user. The one system token stays encrypted (Fernet), and env still wins.
- `security.py` startup credential check skips empty `bot_token_enc` (already true).
- Operator chat ID is no longer disclosed by the bot.
- Audit: link, pause, resume, and remove log at WARNING with admin id, user id, and the last 4 digits of the chat.

## 10. Decisions needed

| # | Question | Recommendation |
| --- | --- | --- |
| Q1 | Allow users to link their own chat at all? | **No.** Remove the self-service write routes, keep the read-only card. (The `telegram_self_service` key is dropped too, unless you want the switch for later) |
| Q2 | Should the admin choose **which alert types** each user gets (lifecycle / signal cards / CRITICAL system)? | **Phase 2.** Phase 1 sends all of a user's own alerts. Signal cards already follow that user's existing preference |
| Q3 | Deliver the **34 queued** family alerts once linked? | **No, drop them.** On first link, and on resume after a pause, alerts older than 1 hour are retired (user + their simulation tenant); newer ones are delivered |
| Q4 | More than one Telegram chat per user (e.g. phone + spouse)? | **Not in phase 1.** One Sterling-bot chat per user. The admin can still add own-bot destinations if needed |

## 11. Draft already on the branch (uncommitted)

The draft was written before this spec was requested. It covers §5, §6.1 (`POST` optional token,
policy routes), §7, and the self-service `/me` routes. 618 related backend tests pass. After approval:

- Remove self-service write routes and the policy routes (Q1).
- Add `chat_id_masked` and `linked` to `GET /me`, and `bot_username` / `bot_link` to `GET /system`.
- Expire stale queued alerts on first link (Q3).
- Build the §8 UI.

## 12. Test plan

Backend (pytest):
- Admin links a chat with no token → `system_bot` target, confirmation sent via the system token, `reachable` set.
- Link before Start → saved, `reachable=false`; a test after Start → `true`.
- Re-link re-points (single target); a pause survives re-link.
- Pause → `enabled_targets` excludes it; lifecycle and signal drains skip it.
- System token rotation → linked users follow; delivery ids unchanged (no resend).
- Non-admin → 403 on every admin route; `/me` read-only and masked; simulation → 403.
- Bot `/start` from a stranger → reply has their ID and **not** the operator's.
- Welcome/login event to a linked user → no keyboard.
- Existing suites: `tests/*telegram*`, notification router, snapback alert (618 tests).

Frontend (vitest + `npm run build`):
- Recipients table states (linked/reachable/paused/not linked) and actions call the right routes.
- Add form defaults to chat-ID-only; token under Advanced.
- User card: linked/paused/not-linked copy, masked ID, bot link; no inputs.

Live check after deploy:
- Link the family user's chat → confirmation arrives → next lifecycle alert arrives → pause → nothing arrives → resume.

## 13. Rollout

1. PR with backend + frontend; local pytest + vitest + `npm run build`.
2. Merge, fast-forward the `main` checkout, restart `sterling-backend.service`, wait for the web stack release gate.
3. Admin shares the bot link with each user, collects chat IDs, and links them in Administration.
4. Docs: update `docs/telegram.md` and `docs/operator/ALERTS.md` ("Adding a user's Telegram").

Rollback: revert the PR. Linked destinations remain in config and are ignored by old code
(`enabled_targets` filtered on `bot_token_enc`), so nothing is sent to them. No data migration needed.
