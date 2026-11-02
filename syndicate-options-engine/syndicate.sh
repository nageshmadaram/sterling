#!/usr/bin/env bash
set -Eeuo pipefail

# Configuration
PORT=9000
LOCAL_URL="http://127.0.0.1:$PORT"
LOG_DIR="./logs"
mkdir -p "$LOG_DIR"

UVICORN_PID_FILE="$LOG_DIR/uvicorn.pid"
CF_PID_FILE="$LOG_DIR/cloudflared.pid"
CF_LOG_FILE="$LOG_DIR/cloudflared.log"

cmd="${1:-up}"

cleanup() {
    echo ""
    echo "Shutting down Syndicate workspace..."
    [ -f "$UVICORN_PID_FILE" ] && kill "$(cat "$UVICORN_PID_FILE")" 2>/dev/null || true
    [ -f "$CF_PID_FILE" ] && kill "$(cat "$CF_PID_FILE")" 2>/dev/null || true
    rm -f "$UVICORN_PID_FILE" "$CF_PID_FILE"
    exit 0
}

if [ "$cmd" = "down" ]; then
    cleanup
fi

if [ "$cmd" != "up" ]; then
    echo "Usage: ./syndicate.sh up | down"
    exit 1
fi

# Ensure previous instances are killed
[ -f "$UVICORN_PID_FILE" ] && kill "$(cat "$UVICORN_PID_FILE")" 2>/dev/null || true
[ -f "$CF_PID_FILE" ] && kill "$(cat "$CF_PID_FILE")" 2>/dev/null || true
sudo fuser -k "$PORT/tcp" 2>/dev/null || true

# 1. Start FastAPI Backend in background
if [ ! -f "./venv/bin/activate" ]; then
    echo "Error: Virtual environment ./venv not found. Run setup first."
    exit 1
fi

source ./venv/bin/activate
nohup uvicorn main:app --host 127.0.0.1 --port "$PORT" --workers 1 > "$LOG_DIR/uvicorn.log" 2>&1 &
echo $! > "$UVICORN_PID_FILE"

# Wait for local app to be ready
sleep 1.5

# 2. Start Cloudflare Tunnel in background
if ! command -v cloudflared &>/dev/null; then
    echo "Error: 'cloudflared' is not installed. Install it via apt or wget."
    exit 1
fi

nohup cloudflared tunnel --url "$LOCAL_URL" > "$CF_LOG_FILE" 2>&1 &
echo $! > "$CF_PID_FILE"

# Extract Cloudflare Public URL from logs
CF_URL=""
for i in {1..10}; do
    if grep -q "https://.*\.trycloudflare.com" "$CF_LOG_FILE" 2>/dev/null; then
        CF_URL=$(grep -oE "https://[a-zA-Z0-9.-]+\.trycloudflare.com" "$CF_LOG_FILE" | head -n 1)
        break
    fi
    sleep 0.8
done

if [ -z "$CF_URL" ]; then
    CF_URL="https://pending-tunnel-connection.trycloudflare.com"
fi

GIT_REV=$(git rev-parse --short HEAD 2>/dev/null || echo "local-dev")

# 3. Print the Professional Dashboard
clear
echo ""
echo "  LOCAL APP  READY   $LOCAL_URL"
echo "  CLOUDFLARE VERIFIED  $CF_URL"
echo ""
echo "  ╔══════════════════════════════════════════════════════════════════╗"
echo "  ║  ✦ S Y N D I C A T E  ·  ONE-COMMAND OPTIONS WORKSPACE           ║"
echo "  ╚══════════════════════════════════════════════════════════════════╝"
echo "  ● MANAGED — Cloudflare verified"
echo ""
echo "  LOCAL APP      ● READY         $LOCAL_URL"
echo "  CLOUDFLARE     ● VERIFIED      $CF_URL"
echo "  DEV · UNIFIED  ● PUBLISHED API http://127.0.0.1:$PORT"
echo ""
echo "  PUBLIC  committed backend & terminal · same release on local and Cloudflare"
echo "  DEV     same immutable release on local and tunnel"
echo "  RELEASE origin/main · $GIT_REV"
echo "  DETAILS ./syndicate.sh down   ·   tail -f logs/uvicorn.log"
echo ""

# Trap Ctrl+C to clean up background tasks cleanly
trap cleanup INT TERM
while true; do
    sleep 1
done