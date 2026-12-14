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
# nsh package builds native binaries with the generated Cargo runner
# profile. Leave dev, test and the separate Web profile untouched.
if [[ $1 == package ]]; then
    target=
    previous=
    for arg in "$@"; do
        if [[ $previous == --target ]]; then target=$arg; fi
        if [[ $arg == --target=* ]]; then target=${arg#--target=}; fi
        previous=$arg
    done
    case "$target" in
        android|ios|ios-simulator) export CARGO_PROFILE_RUNNER_OPT_LEVEL=${CARGO_PROFILE_RUNNER_OPT_LEVEL:-s} ;;
        linux|windows) export CARGO_PROFILE_RUNNER_OPT_LEVEL=${CARGO_PROFILE_RUNNER_OPT_LEVEL:-3} ;;
    esac
fi
exec nsh "$@"
