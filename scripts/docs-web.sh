#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p .nsh
rustc --edition=2024 scripts/generate-tsx.rs -o .nsh/generate-tsx
.nsh/generate-tsx
if [ "$#" -eq 0 ]; then
    nsh package --target web --out dist
    .nsh/generate-tsx dist/nsh-foundation
    cp apps/docs/assets/create-icons/LICENSES.txt dist/nsh-foundation/create-icon-licenses.txt
    exec python3 scripts/generate-registry.py dist/nsh-foundation
fi
exec nsh "$@"
