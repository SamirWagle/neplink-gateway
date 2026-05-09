#!/usr/bin/env bash
# NepLink gateway installer.
# Creates a virtualenv, installs dependencies, and prints next steps.

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: python3 is not installed."
    echo "On Raspberry Pi OS:  sudo apt update && sudo apt install -y python3 python3-venv python3-pip"
    exit 1
fi

if [ ! -d ".venv" ]; then
    echo "[install] creating virtualenv at .venv"
    python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "[install] upgrading pip"
pip install --upgrade pip >/dev/null

echo "[install] installing requirements"
pip install -r requirements.txt

echo
echo "[install] done."
echo
echo "Next steps:"
echo "  1. Copy environment defaults:"
echo "       cp .env.example .env"
echo "  2. Edit .env to set EMERGENCY_PHONE, GSM_PORT, etc.:"
echo "       nano .env"
echo "  3. Start the gateway:"
echo "       bash scripts/run_gateway.sh"
echo "  4. In another terminal, send a test SOS:"
echo "       bash scripts/simulate_bitchat_sos.sh"
