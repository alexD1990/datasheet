#!/usr/bin/env bash
# Kjører en kommando med Node 22 i Docker, for maskiner som bare har en eldre Node.
#
#   bash scripts/node22.sh npx vitest run
#   bash scripts/node22.sh npm install --save-exact pakke@1.2.3
#
# Bruker et glibc-bilde (bookworm), så node_modules fra en vanlig Linux-vert virker i begge.
# Nettet er vertens, så Vite og testene når compose-miljøet på localhost.
set -euo pipefail
ROT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MAPPE="$(realpath --relative-to="$ROT" "$PWD" 2>/dev/null || echo addin)"
[[ "$MAPPE" == ..* ]] && MAPPE=addin
exec docker run --rm -i --network host \
  -u "$(id -u):$(id -g)" -e HOME=/tmp -e npm_config_cache=/tmp/npm-cache \
  -v "$ROT":/repo -w "/repo/$MAPPE" \
  node:22.23.5-bookworm-slim "$@"
