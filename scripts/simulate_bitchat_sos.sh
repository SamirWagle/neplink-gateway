#!/usr/bin/env bash
# Send a sample BitChat-style !SOS message to the gateway via the simulation API.

set -euo pipefail

HOST="${1:-http://localhost:8080}"
SOS_ID="${SOS_ID:-sos-$(date +%s)}"

PAYLOAD=$(cat <<EOF
{
  "message": "!SOS {\"id\":\"${SOS_ID}\",\"lat\":28.2111,\"lon\":85.5667,\"alt\":3500,\"urgency\":\"CRITICAL\",\"text\":\"Need help near trail\",\"battery\":61,\"sender\":\"android-phone-1\"}"
}
EOF
)

echo "POST ${HOST}/simulate/bitchat-message"
echo "Body: ${PAYLOAD}"
echo

curl -sS -X POST "${HOST}/simulate/bitchat-message" \
    -H 'Content-Type: application/json' \
    -d "${PAYLOAD}"
echo
