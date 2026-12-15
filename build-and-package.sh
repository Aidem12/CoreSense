#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
pnpm install --frozen-lockfile
pnpm run typecheck
pnpm run build
python3 tools/package.py
