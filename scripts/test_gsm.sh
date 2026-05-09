#!/usr/bin/env bash
# Test the GSM modem (or simulation path) by sending one SMS to EMERGENCY_PHONE.

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [ -d ".venv" ]; then
    # shellcheck disable=SC1091
    source .venv/bin/activate
fi

python - <<'PY'
from src.config import CONFIG
from src.sms_gateway import send_sms

print(f"Gateway:        {CONFIG.gateway_id}")
print(f"GSM_ENABLED:    {CONFIG.gsm_enabled}")
print(f"GSM_PORT:       {CONFIG.gsm_port}")
print(f"GSM_BAUD:       {CONFIG.gsm_baud}")
print(f"EMERGENCY_PHONE:{CONFIG.emergency_phone}")
print()

if not CONFIG.gsm_enabled:
    print("GSM_ENABLED=false — SMS will be simulated, no serial port opened.")

body = "NepLink GSM test SMS - if you see this, the modem path works."
result = send_sms(CONFIG.emergency_phone, body)
print()
print(f"Result status:  {result.status}")
print(f"Result error:   {result.error}")
print(f"Modem response: {result.raw_response}")
PY
