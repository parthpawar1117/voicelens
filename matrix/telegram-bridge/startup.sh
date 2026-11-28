#!/bin/sh
# Injected at container start: replaces the api_hash placeholder with the
# real value from TELEGRAM_API_HASH env var (passed via docker-compose env_file).
# The placeholder lives in a gitignored directory; the env var is the secret.
set -e

if [ -z "$TELEGRAM_API_HASH" ]; then
    echo "ERROR: TELEGRAM_API_HASH is not set. Add it to server/.env" >&2
    exit 1
fi

sed -i "s|api_hash: TGAPIHASHGOESHERE|api_hash: ${TELEGRAM_API_HASH}|g" /data/config.yaml

exec /docker-run.sh
