#!/usr/bin/env bash
# Start the NepLink gateway from the project root.

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [ ! -d ".venv" ]; then
    echo "ERROR: .venv not found. Run scripts/install.sh first."
    exit 1
fi

# shellcheck disable=SC1091
source .venv/bin/activate

exec python -m src.main
