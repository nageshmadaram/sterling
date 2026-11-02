# Alerts: where they go and how to set them up

Sterling sends every alert through one place, the **notification router**. That
covers the kill switch, trading halts, recovery required, SAFE_MODE, the
daily-loss halt, broker login required, an order whose outcome is unknown,
storage and backup failures, Snapback operational faults, and trade updates
(entry, exit, protection).

From there each alert goes to **every channel you have set up** that accepts its
severity:

| Channel | Reaches you | Set up in |
|---|---|---|
| In-app (bell + red banner) | Any open Sterling tab | Always on |
| Telegram | Your Telegram chat or group | Settings → Notifications |
| Web push | Browser, installed Sterling app, Android/iPhone home screen | Settings → Push notifications |
| Apprise URL | Email, ntfy, Discord, Slack, Teams, Pushover, Gotify, Signal, Matrix, SMS (Twilio) and 100+ more | Settings → Alert channels, or `STERLING_NOTIFY_URLS` |

Every alert states the four things from the daily runbook: **what happened**,
**whether new trading is blocked**, **which positions are affected**, and **the
next safe action**.

## What "CRITICAL is never lost" means

- A CRITICAL alert is retried on every channel, every 30 s to 2 min, with no
  retry limit and no expiry.
- If **no** channel has delivered it within 5 minutes
  (`STERLING_NOTIFY_ESCALATE_AFTER_S`, default `300`), Sterling escalates: it
  retries every channel again (including ones that were skipped or added since),
  logs an ERROR, and keeps doing so every 5 minutes.
- It stays in the **red banner** at the top of Sterling until someone presses
  **Acknowledge**. Acknowledging stops the retries.
- If the database itself is down, the alert is kept in memory and still sent to
  the in-app centre and to every `STERLING_NOTIFY_URLS` channel (they need no
  database). Set at least one URL there so a storage failure can still reach you.

INFO alerts give up after 3 failed tries and WARNING after 8; both close after 7
days. They stay visible in the bell either way.

## Check it works

1. Open **Settings → Alert channels**.
2. Press **Send test notification** on each channel and confirm it arrived.
3. Run `sterlingctl doctor`. The `notification_channels` check **fails** until at
   least one channel that does not need an open tab (Telegram, web push or a URL)
   has delivered something. It lists every channel and when it last delivered.

## Telegram

Follow [docs/telegram.md](../telegram.md): create a bot with BotFather, press
Start in the chat, add the bot token and chat ID in Settings → Notifications,
then press Test. Telegram trade alerts are still sent by the existing Telegram
worker; the router only watches them, so you never get the same message twice.

**Replacing a bot token** (for example after `/revoke` in BotFather), signed in
as `admin`:

- **System bot** (system alerts and the `/menu` control bot):
  `/administration` → Telegram integrations → **System bot** → new token and/or
  chat ID → **Test and save**. Sterling sends a confirmation message with the
  new details and saves only if Telegram accepts it; it takes effect at once.
  If `TELEGRAM_BOT_TOKEN`/`TELEGRAM_TOKEN` is set in `backend/.env`, that wins
  and the page says so: remove it there and restart to manage it in the UI.
- **A user's destination:** same page, select the user, **Replace token or
  chat** → **Save changes**, then **Send test**.
  Replacing the token of one copy of a bot updates every stored copy of the
  same bot (system bot and all destinations), and users linked to the Sterling
  bot follow the system token automatically.

**Giving a Sterling user Telegram alerts** (admin only; users cannot change it):

1. `/administration` → **Telegram** → copy the bot link and send it to the user.
2. The user opens it and taps **Start** once (Telegram will not let a bot
   message anyone who has not). The bot replies with their chat ID.
3. In the recipients table, **Link** on that user → paste the chat ID →
   **Link chat**. Sterling sends a confirmation; the status shows
   *Reachable*, or *Not reachable yet* until the user taps Start (then **Test**).
4. **Pause** / **Resume** / **Remove** in the same row. Only linked, unpaused
   chats receive alerts, and each user only gets their own alerts. Alerts queued
   while a user had no active chat and older than one hour are dropped on link
   or resume instead of arriving as a burst.

## Web push on your phone

- **Android (Chrome):** open your Sterling HTTPS address, go to Settings → Push
  notifications, press **Enable on this device**, allow notifications.
- **iPhone/iPad (iOS 16.4+):** open Sterling in Safari, Share → **Add to Home
  Screen**, open Sterling from the new icon, then Settings → Push notifications →
  **Enable on this device**.
- Make sure "Risk, protection & lifecycle alerts" is ticked. CRITICAL alerts
  ignore quiet hours.

## Any other service (Apprise URLs)

Sterling uses [Apprise](https://github.com/caronc/apprise), the open-source
universal notifier. Each service is one URL. Add it in **Settings → Alert
channels** (administrator only), choose what it should get (everything,
warnings & critical, or critical only), then **Send test notification**. URLs are
stored encrypted and only ever shown masked, like `ntfy://•••opic`.

Common examples (replace the parts in capitals):

| Service | URL |
|---|---|
| ntfy (free phone app, easiest) | `ntfy://ntfy.sh/A-LONG-RANDOM-TOPIC` — install the ntfy app and subscribe to the same topic |
| Self-hosted ntfy | `ntfys://ntfy.example.com/TOPIC` |
| Email (Gmail app password) | `mailtos://YOU:APP-PASSWORD@gmail.com?to=YOU@gmail.com` |
| Other SMTP | `mailtos://USER:PASSWORD@mail.example.com?smtp=smtp.example.com&to=YOU@example.com` |
| Discord (channel webhook) | `discord://WEBHOOK_ID/WEBHOOK_TOKEN` |
| Slack (incoming webhook) | `slack://TOKEN_A/TOKEN_B/TOKEN_C/#alerts` |
| Microsoft Teams | `msteams://TEAM/TOKEN_A/TOKEN_B/TOKEN_C` |
| Pushover | `pover://USER_KEY@APP_TOKEN` |
| Gotify | `gotifys://gotify.example.com/APP_TOKEN` |
| Telegram (extra chat) | `tgram://BOT_TOKEN/CHAT_ID` |
| Signal (signal-cli REST) | `signals://signal-api.example.com/FROM_NUMBER/TO_NUMBER` |
| SMS via Twilio | `twilio://ACCOUNT_SID:AUTH_TOKEN@FROM_NUMBER/TO_NUMBER` |

The full list is in the Apprise wiki (search "Apprise supported notifications").
A topic name on public ntfy.sh is the only secret: make it long and random.

## Server configuration (environment)

For alerts that must work even when the database is broken, set them on the
server (for example in `backend/.env`):

```bash
# One or more Apprise URLs, separated by spaces or commas
STERLING_NOTIFY_URLS="ntfy://ntfy.sh/my-long-random-topic mailtos://me:app-pass@gmail.com?to=me@gmail.com"
# Lowest severity these URLs receive: INFO (default), WARNING or CRITICAL
STERLING_NOTIFY_MIN_SEVERITY=WARNING
# Optional: only these categories (control, risk, broker, order, trade, storage, system)
# STERLING_NOTIFY_CATEGORIES=
# Which Sterling user these alerts belong to (default: default, the operator)
# STERLING_NOTIFY_UID=default
# Escalate an undelivered CRITICAL after this many seconds (default 300)
# STERLING_NOTIFY_ESCALATE_AFTER_S=300
```

Restart Sterling after changing them. Environment channels appear in Settings
→ Alert channels marked "(environment)" and can be tested there, but are changed
only in the environment. URLs are never written to the log.

If the `apprise` package is missing, Sterling still starts; URL channels show
"Apprise is not installed" until it is (`pip install apprise`, already listed in
`backend/requirements.txt`).
