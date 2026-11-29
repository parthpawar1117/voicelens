#!/usr/bin/env bash
# VoiceLens — start everything in separate Terminal windows.
# Usage: ./start.sh
# Requires: python3 in PATH, node/npm, cloudflared

set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"

# Kill anything already on our ports so restarts are clean
lsof -ti :8787 | xargs kill 2>/dev/null || true
lsof -ti :5173 | xargs kill 2>/dev/null || true

open_window() {
  local title="$1"
  local cmd="$2"
  osascript - "$title" "$cmd" <<'APPLE'
    on run {t, c}
      tell application "Terminal"
        do script c
        set custom title of front window to t
        activate
      end tell
    end run
APPLE
}

echo "Starting VoiceLens..."

# 1 — Python server (Telegram + Whisper + inbox API)
open_window "VoiceLens Server" \
  "cd '${ROOT}/server' && python run.py; exec bash"

# 2 — G2 Vite dev server
open_window "G2 App (Vite :5173)" \
  "cd '${ROOT}/g2-app' && npm run dev -- --port 5173 --strictPort; exec bash"

# Wait for Vite before launching simulator
echo -n "Waiting for Vite..."
for i in $(seq 1 40); do
  curl -s http://localhost:5173 >/dev/null 2>&1 && break
  sleep 1
  echo -n "."
done
echo " ready."

# 3 — G2 simulator
open_window "G2 Simulator" \
  "cd '${ROOT}/g2-app' && npm run simulate; exec bash"

# 4 — Cloudflare named tunnel (permanent URL: https://voicelens.aexiz.in)
open_window "Cloudflare Tunnel" \
  "cloudflared tunnel --config ~/.cloudflared/config.yml run voicelens 2>&1 | tee /tmp/vl_tunnel.log; exec bash"

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  Local:  http://localhost:8787/app"
echo "  Public: https://voicelens.aexiz.in/app"
echo ""
echo "  BotFather > Bot Settings > Menu Button:"
echo "  https://voicelens.aexiz.in/app"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
