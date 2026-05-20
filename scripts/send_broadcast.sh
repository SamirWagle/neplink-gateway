#!/usr/bin/env bash
# Post an admin broadcast to the NepLink gateway.
#
# Usage:
#   ./scripts/send_broadcast.sh "Trail closed past Lama Hotel"
#   ./scripts/send_broadcast.sh "Storm incoming — return to base" URGENT
#   API_HOST=192.168.1.50 ADMIN_TOKEN=secret ./scripts/send_broadcast.sh "msg"

set -euo pipefail

API_HOST="${API_HOST:-localhost}"
API_PORT="${API_PORT:-8080}"
ADMIN_TOKEN="${ADMIN_TOKEN:-}"
SENDER="${SENDER:-NepLink Gateway}"

TEXT="${1:-}"
URGENCY="${2:-INFO}"

if [[ -z "$TEXT" ]]; then
  echo "usage: $0 \"broadcast text\" [URGENCY]" >&2
  echo "urgency: INFO | STABLE | URGENT | CRITICAL" >&2
  exit 2
fi

AUTH_HEADER=()
if [[ -n "$ADMIN_TOKEN" ]]; then
  AUTH_HEADER=(-H "Authorization: Bearer $ADMIN_TOKEN")
fi

BODY=$(printf '{"text":%s,"sender":%s,"urgency":%s}' \
  "$(printf '%s' "$TEXT"    | python3 -c 'import json,sys;print(json.dumps(sys.stdin.read()))')" \
  "$(printf '%s' "$SENDER"  | python3 -c 'import json,sys;print(json.dumps(sys.stdin.read()))')" \
  "$(printf '%s' "$URGENCY" | python3 -c 'import json,sys;print(json.dumps(sys.stdin.read()))')")

curl -sS -X POST \
  "http://${API_HOST}:${API_PORT}/broadcasts" \
  -H "Content-Type: application/json" \
  "${AUTH_HEADER[@]}" \
  -d "$BODY" | python3 -m json.tool
