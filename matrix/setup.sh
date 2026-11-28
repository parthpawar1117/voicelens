#!/usr/bin/env bash
# M0 setup: Conduit homeserver + mautrix-telegram bridge
# Credentials stay in server/.env — never written into config files.
# Run once from the matrix/ directory: bash setup.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
step() { echo -e "\n${GREEN}▶ $1${NC}"; }
warn() { echo -e "${YELLOW}⚠  $1${NC}"; }
die()  { echo -e "${RED}✗  $1${NC}"; exit 1; }

# ── 0. Prerequisites ──────────────────────────────────────────────────────────
step "Checking prerequisites"
docker info &>/dev/null || die "Docker Desktop is not running."

ENV_FILE="$SCRIPT_DIR/../server/.env"
[[ -f "$ENV_FILE" ]] || die "server/.env not found."

ID=$(grep -E '^TELEGRAM_API_ID=' "$ENV_FILE" | cut -d= -f2 | tr -d ' ')
HASH=$(grep -E '^TELEGRAM_API_HASH=' "$ENV_FILE" | cut -d= -f2 | tr -d ' ')
[[ -z "$ID" || "$ID" == "123456" ]]     && die "TELEGRAM_API_ID is unset in server/.env"
[[ -z "$HASH" || "$HASH" == "replace_with_your_api_hash" ]] && die "TELEGRAM_API_HASH is unset in server/.env"
echo "  Credentials found in server/.env (not copied anywhere)."

# ── 1. Pull images ─────────────────────────────────────────────────────────────
step "Pulling Docker images"
docker compose pull

# ── 2. Generate mautrix-telegram config template (no credentials) ─────────────
step "Generating mautrix-telegram config template"
mkdir -p telegram-bridge/data

if [[ -f telegram-bridge/data/config.yaml ]]; then
    warn "config.yaml already exists — skipping."
else
    # Running without args makes the bridge write its default config and exit
    docker run --rm \
        -v "$SCRIPT_DIR/telegram-bridge/data:/data" \
        dock.mau.dev/mautrix/telegram:latest || true
    [[ -f telegram-bridge/data/config.yaml ]] || die "Bridge did not generate config.yaml"
    echo "  config.yaml generated."
fi

# ── 3. Patch config — homeserver + appservice addresses only (no secrets) ─────
step "Patching config: network addresses and permissions"
CONFIG="telegram-bridge/data/config.yaml"

sed -i.bak \
    -e 's|address: https\?://localhost:8008|address: http://conduit:6167|g' \
    -e 's|domain: example\.com|domain: localhost|g' \
    -e 's|address: https\?://localhost:29316|address: http://telegram-bridge:29317|g' \
    -e 's|hostname: 127\.0\.0\.1|hostname: 0.0.0.0|g' \
    "$CONFIG"

# Replace hardcoded api_id / api_hash with env-var placeholders.
# mautrix reads ${VAR} substitutions from the environment at startup.
sed -i.bak \
    -e 's|api_id: [0-9]*|api_id: ${TELEGRAM_API_ID}|g' \
    -e 's|api_hash: [a-f0-9]*|api_hash: ${TELEGRAM_API_HASH}|g' \
    "$CONFIG"

# Give @admin:localhost admin rights over the bridge
python3 - <<'PYEOF'
import re, pathlib
p = pathlib.Path("telegram-bridge/data/config.yaml")
content = p.read_text()
content = re.sub(
    r'(permissions:\s*\n)(\s+)"\*":.*',
    lambda m: (
        m.group(1)
        + m.group(2) + '"@admin:localhost": "admin"\n'
        + m.group(2) + '"*": "relaybot"\n'
    ),
    content,
)
p.write_text(content)
PYEOF

rm -f "$CONFIG.bak"
echo "  Addresses patched. Credentials will be injected by Docker at runtime."

# ── 4. Generate registration.yaml (bridge auto-generates on first run) ─────────
step "Generating appservice registration.yaml"

if [[ -f telegram-bridge/data/registration.yaml ]]; then
    warn "registration.yaml already exists — skipping."
else
    # Run the bridge once; it auto-generates registration.yaml when missing, then exits
    docker run --rm \
        -v "$SCRIPT_DIR/telegram-bridge/data:/data" \
        dock.mau.dev/mautrix/telegram:latest || true
    [[ -f telegram-bridge/data/registration.yaml ]] || die "Bridge did not generate registration.yaml"
    echo "  registration.yaml generated."
fi

mkdir -p appservices
cp telegram-bridge/data/registration.yaml appservices/telegram.yaml

# ── 5. Start Conduit ──────────────────────────────────────────────────────────
step "Starting Conduit"
docker compose up -d conduit

echo -n "  Waiting for Conduit"
for i in $(seq 1 30); do
    if curl -sf http://localhost:6167/_matrix/client/versions &>/dev/null; then
        echo " ready."
        break
    fi
    echo -n "."
    sleep 1
    [[ $i == 30 ]] && die "Conduit didn't start. Check: docker compose logs conduit"
done

# ── 6. Create Matrix admin user ───────────────────────────────────────────────
step "Creating Matrix admin user (@admin:localhost)"

REG=$(curl -sf -X POST http://localhost:6167/_matrix/client/v3/register \
    -H 'Content-Type: application/json' \
    -d '{"username":"admin","password":"adminpass","auth":{"type":"m.login.dummy"}}' || true)

if echo "$REG" | grep -q access_token; then
    TOKEN=$(echo "$REG" | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
    echo "$TOKEN" > .admin_token
    echo "  Admin user created."
else
    warn "User may exist — logging in."
    LOGIN=$(curl -sf -X POST http://localhost:6167/_matrix/client/v3/login \
        -H 'Content-Type: application/json' \
        -d '{"type":"m.login.password","identifier":{"type":"m.id.user","user":"admin"},"password":"adminpass"}')
    TOKEN=$(echo "$LOGIN" | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
    echo "$TOKEN" > .admin_token
    echo "  Logged in."
fi
TOKEN=$(cat .admin_token)

# ── 7. Register appservice with Conduit via admin room ────────────────────────
# Conduit v0.10 ignores app_service_files in conduit.toml — registration must
# go through the built-in admin room using the register-appservice command.
step "Registering bridge with Conduit (via admin room)"

ADMIN_ROOM=$(curl -sf "http://localhost:6167/_matrix/client/v3/joined_rooms" \
    -H "Authorization: Bearer $TOKEN" | \
    python3 -c "import sys,json; rooms=json.load(sys.stdin)['joined_rooms']; print(rooms[0] if rooms else '')" 2>/dev/null || true)
[[ -z "$ADMIN_ROOM" ]] && die "Could not find admin room."

# Check if already registered
EXISTING=$(curl -sf -X PUT \
    "http://localhost:6167/_matrix/client/v3/rooms/$ADMIN_ROOM/send/m.room.message/check_$(date +%s%N)" \
    -H "Authorization: Bearer $TOKEN" \
    -H 'Content-Type: application/json' \
    -d '{"msgtype":"m.text","body":"@conduit:localhost: list-appservices"}' 2>/dev/null && sleep 3)

REGCONTENT=$(cat appservices/telegram.yaml)
TXN="reg_$(date +%s%N)"
curl -sf -X PUT \
    "http://localhost:6167/_matrix/client/v3/rooms/$ADMIN_ROOM/send/m.room.message/$TXN" \
    -H "Authorization: Bearer $TOKEN" \
    -H 'Content-Type: application/json' \
    --data-binary "$(python3 -c "
import json, sys
reg = open('appservices/telegram.yaml').read()
body = '@conduit:localhost: register-appservice\n\`\`\`\n' + reg + '\n\`\`\`'
print(json.dumps({'msgtype': 'm.text', 'body': body}))
")" > /dev/null

sleep 3
# Verify registration
RESP=$(curl -sf "http://localhost:6167/_matrix/client/v3/rooms/$ADMIN_ROOM/messages?limit=3&dir=b" \
    -H "Authorization: Bearer $TOKEN" | \
    python3 -c "
import sys,json
d=json.load(sys.stdin)
for c in d.get('chunk', []):
    body = c.get('content',{}).get('body','')
    if 'registered' in body.lower() or 'already' in body.lower() or 'appservice' in body.lower():
        print(body[:200])
        break
" 2>/dev/null || true)
echo "  $RESP"

# ── 8. Start bridge ───────────────────────────────────────────────────────────
step "Starting mautrix-telegram bridge"
docker compose up -d telegram-bridge
echo -n "  Waiting for bridge to start"
sleep 8
echo " done."

# ── 9. Open DM with bridge bot ────────────────────────────────────────────────
step "Opening DM with @telegrambot:localhost"
TOKEN=$(cat .admin_token)

ROOM=$(curl -sf -X POST http://localhost:6167/_matrix/client/v3/createRoom \
    -H "Authorization: Bearer $TOKEN" \
    -H 'Content-Type: application/json' \
    -d '{"is_direct":true,"invite":["@telegrambot:localhost"],"preset":"trusted_private_chat"}' || true)

ROOM_ID=$(echo "$ROOM" | python3 -c "import sys,json; print(json.load(sys.stdin)['room_id'])" 2>/dev/null || true)
[[ -z "$ROOM_ID" ]] && die "Could not create DM room. Check: docker compose logs telegram-bridge"
echo "$ROOM_ID" > .bridge_room
echo "  Room: $ROOM_ID"

# ── 10. Kick off Telegram login ───────────────────────────────────────────────
step "Sending 'login' to bridge bot"
TXN=$(date +%s%N)
curl -sf -X PUT \
    "http://localhost:6167/_matrix/client/v3/rooms/$ROOM_ID/send/m.room.message/$TXN" \
    -H "Authorization: Bearer $TOKEN" \
    -H 'Content-Type: application/json' \
    -d '{"msgtype":"m.text","body":"login"}' > /dev/null

echo ""
echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${GREEN}  Scaffold is running. Complete Telegram login:${NC}"
echo ""
echo "  1. Watch bridge output:    docker compose logs -f telegram-bridge"
echo "  2. Send your phone number: bash login.sh +91XXXXXXXXXX"
echo "  3. Send the OTP:           bash login.sh 12345"
echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
