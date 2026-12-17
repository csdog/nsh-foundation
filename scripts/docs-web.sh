#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
# NSH builds a separate Cargo workspace. Seed its first resolution from
# our lock so nsh-icon's >=0.7 dependency uses the same nsh-core as docs.
mkdir -p .nsh/rust-describe
runner_lock=.nsh/rust-describe/Cargo.lock
if [[ ! -s "$runner_lock" ]] || grep -q '^[[:space:]]*"nsh-core [0-9]' "$runner_lock"; then
    cp Cargo.lock "$runner_lock"
fi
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
