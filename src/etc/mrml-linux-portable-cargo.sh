#!/usr/bin/env bash
# Fetch the portable Cargo component from the pinned upstream compiler nightly.
set -euo pipefail

if [ "$#" -ne 1 ]; then
    echo "usage: $0 COMPONENT_ARCHIVE_DIRECTORY" >&2
    exit 2
fi

mkdir -p -- "$1"
cd -- "$1"
base=https://static.rust-lang.org/dist/2026-11-26

fetch() {
    local name=$1 hash=$2
    if [ ! -f "$name" ]; then
        curl --proto '=https' --fail --location --silent --show-error --retry 2 \
            "$base/$name" --output "$name.partial"
        printf '%s  %s\n' "$hash" "$name.partial" | sha256sum --check
        mv -- "$name.partial" "$name"
    fi
    printf '%s  %s\n' "$hash" "$name" | sha256sum --check
}

fetch cargo-nightly-x86_64-unknown-linux-gnu.tar.xz \
    5665b7bd28d7ce0593db66c8aebc6f6d75a89e08c61f1afcc6d5f014b5c2b44c
