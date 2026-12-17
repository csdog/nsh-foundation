#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
# NSH builds a separate Cargo workspace. Seed its first resolution from
# our lock so nsh-icon's >=0.7 dependency uses the same nsh-core as docs.
# Re-seed after a CLI upgrade too, before Cargo can keep an older
# transitive nsh-core for the icon libraries.
core_versions() {
    awk '/^name = "nsh-core"$/ { getline; print $3 }' "$1"
}
seed_runner() {
    local runner_lock="$1/.nsh/rust-describe/Cargo.lock"
    mkdir -p "$(dirname "$runner_lock")"
    if [[ ! -s "$runner_lock" || "$(core_versions "$runner_lock")" != "$(core_versions Cargo.lock)" ]]; then
        cp Cargo.lock "$runner_lock"
    fi
}
# A full local package is the publishable build. Tests keep NSH's fast
# sidecars unless an explicit release is requested (including on CI).
quality11=1
case ${CI:-} in true|1) quality11=0 ;; esac
if [[ $# == 1 ]]; then
    case $1 in
        --dev) quality11=0; shift ;;
        --release) quality11=1; shift ;;
    esac
fi
seed_runner .
rustc --edition=2024 scripts/generate-tsx.rs -o .nsh/generate-tsx
.nsh/generate-tsx
if [ "$#" -eq 0 ]; then
    # Only a Rust root lets NSH split components constructed by name.
    nsh package --target web --out dist
    # Keep a separate JS runtime for actually executing the TSX samples.
    # Nothing in the gallery imports the runner until Run example.
    seed_runner apps/docs/web/examples
    nsh package apps/docs/web/examples --target web --out "$PWD/dist/nsh-foundation"
    if [[ ${NSH_WEB_BROTLI_11:-$quality11} == 1 ]]; then
        cargo run --release --locked --manifest-path scripts/wasm-audit/Cargo.toml -- \
            precompress dist/nsh-foundation/{,examples/}nsh.*.wasm
    fi
    .nsh/generate-tsx dist/nsh-foundation
    cp apps/docs/assets/create-icons/LICENSES.txt dist/nsh-foundation/create-icon-licenses.txt
    python3 scripts/generate-registry.py dist/nsh-foundation
    if [[ $quality11 == 1 ]]; then
        python3 deploy/sites-build.py
    fi
    exit 0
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
