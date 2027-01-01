#!/bin/zsh
# Starts the lead engine and n8n on this Mac only. Stop both with Ctrl+C.
cd "${0:A:h}"
export N8N_USER_FOLDER="$PWD/.n8n-data" N8N_LISTEN_ADDRESS=127.0.0.1 N8N_PORT=5678 N8N_DIAGNOSTICS_ENABLED=false N8N_PERSONALIZATION_ENABLED=false N8N_RUNNERS_ENABLED=true GENERIC_TIMEZONE=Europe/Berlin
.venv/bin/python -m engine.server & P=$!
trap "kill $P" EXIT
.n8n-app/node_modules/.bin/n8n start
