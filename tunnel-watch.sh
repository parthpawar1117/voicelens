#!/usr/bin/env bash
# Keeps the named Cloudflare tunnel alive — restarts it if it dies.
# Run once; leave this terminal open during the demo.
set -euo pipefail
echo "Tunnel watchdog started. URL: https://voicelens.aexiz.in"
while true; do
  cloudflared tunnel --config ~/.cloudflared/config.yml run voicelens 2>&1 | tee -a /tmp/vl_tunnel.log
  echo "$(date): tunnel exited — restarting in 3s..."
  sleep 3
done
