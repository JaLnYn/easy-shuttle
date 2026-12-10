#!/usr/bin/env bash
# Start Shuttle in the background. Safe to run if it is already running.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
if curl -sf -o /dev/null http://127.0.0.1:8765/list; then
  echo "Port 8765 is already serving Shuttle."
else
  ip=$(tailscale ip -4 2>/dev/null | head -1)
  [ -n "$ip" ] || echo "Tailscale is not up; starting on localhost only."
  setsid nohup python3 server.py 127.0.0.1 $ip > server.log 2>&1 < /dev/null &
  sleep 1
  curl -sf -o /dev/null http://127.0.0.1:8765/list || { echo "Failed to start:"; cat server.log; exit 1; }
  echo "Started."
fi
ip=$(tailscale ip -4 2>/dev/null | head -1)
echo "Open http://${ip:-localhost}:8765"
