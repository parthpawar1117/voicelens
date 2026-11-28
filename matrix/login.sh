#!/usr/bin/env bash
# Send a reply to the bridge bot during the Telegram login flow.
# Usage:
#   bash login.sh +91XXXXXXXXXX     # your phone number
#   bash login.sh 12345             # the OTP Telegram sends
#   bash login.sh yourpassword      # 2FA password if enabled
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

[[ $# -lt 1 ]] && { echo "Usage: bash login.sh <value>"; exit 1; }

TOKEN=$(cat .admin_token 2>/dev/null) || { echo "Run setup.sh first."; exit 1; }
ROOM_ID=$(cat .bridge_room 2>/dev/null) || { echo "Run setup.sh first."; exit 1; }

TXN_ID=$(date +%s%N)
curl -sf -X PUT \
    "http://localhost:6167/_matrix/client/v3/rooms/$ROOM_ID/send/m.room.message/$TXN_ID" \
    -H "Authorization: Bearer $TOKEN" \
    -H 'Content-Type: application/json' \
    -d "{\"msgtype\":\"m.text\",\"body\":\"$1\"}" > /dev/null

echo "Sent: $1"
echo "Watch the bridge: docker compose logs -f telegram-bridge"
