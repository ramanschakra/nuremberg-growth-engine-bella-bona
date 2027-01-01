#!/bin/zsh
# Double-click after a restart of the Mac. Starts what is missing, updates the sheet and opens the call page. Starting it twice does no harm.
cd "${0:A:h}/.." || exit 1
up() { nc -z 127.0.0.1 $1 2>/dev/null }
wait_for() { for i in {1..60}; do up $1 && return 0; sleep 1; done; return 1 }
if ! up 5678 && ! up 8765; then
  echo "Starting n8n and the lead engine (about 20 seconds)..."
  nohup ./start.sh >> data/n8n-start.log 2>&1 &!
elif ! up 5678 || ! up 8765; then echo "Only one of n8n and the lead engine is running. Close it and run start.sh, or the sheet may not update."
fi
if ! up 8770; then
  echo "Starting the call page..."
  nohup .venv/bin/python -u -m outreach.server >> data/outreach/server.log 2>&1 &!
fi
wait_for 8770 || { echo "The call page did not start. Look in data/outreach/server.log"; tail -5 data/outreach/server.log; exit 1 }
if wait_for 5678; then
  for i in {1..30}; do curl -sf -o /dev/null http://127.0.0.1:5678/healthz && break; sleep 1; done; sleep 3
  curl -s -o /dev/null -X POST -H "Content-Type: application/json" -d '{}' http://127.0.0.1:8770/sync
  echo "The sheet is being updated."
else echo "n8n is not running, so results will not reach the Google Sheet. The calls themselves work and are saved on this Mac."
fi
open -a "Google Chrome" http://127.0.0.1:8770/ 2>/dev/null || open http://127.0.0.1:8770/
echo "Ready: http://127.0.0.1:8770  You can close this window."
