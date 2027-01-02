#!/usr/bin/env bash
# rustc's frontend thread count is still unstable on the pinned stable toolchain.
set -euo pipefail
threads=${NSH_FRONTEND_THREADS:-4}
if [[ ! $threads =~ ^[1-9][0-9]*$ ]]; then
    echo "NSH_FRONTEND_THREADS must be a positive integer" >&2
    exit 2
fi
if [[ ${CARGO_ENCODED_RUSTFLAGS+x} ]]; then
    export CARGO_ENCODED_RUSTFLAGS="${CARGO_ENCODED_RUSTFLAGS:+$CARGO_ENCODED_RUSTFLAGS$'\x1f'}-Zunstable-options"$'\x1f'"--jobs-frontend=$threads"
else
    export RUSTFLAGS="${RUSTFLAGS:+$RUSTFLAGS }-Zunstable-options --jobs-frontend=$threads"
fi
exec cargo +nightly "$@"
