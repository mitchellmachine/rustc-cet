#!/usr/bin/env python3
"""Check a version-1 MRML application profile report against an artifact."""

import argparse
import hashlib
import json
import re
from pathlib import Path

TARGETS = ("x86_64-unknown-linux-gnu", "x86_64-pc-windows-gnullvm")


def unique_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"duplicate report field {name!r}")
        result[name] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--compiler-commit", required=True)
    parser.add_argument("--target", choices=TARGETS, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.compiler_commit):
        parser.error("--compiler-commit must be a full, lowercase Git commit ID")

    expected_fields = {
        "format": 1,
        "profile": "mrml-application-v1",
        "compiler_commit": args.compiler_commit,
        "target": args.target,
        "application_unsafe_code": "forbidden",
        "application_native_unsafe_ffi": "forbidden",
        "dependency_scope": "compiler-sysroot-only",
        "versioned_service_imports": None,
    }

    try:
        with Path(f"{args.artifact}.mrml-profile.json").open("rb") as report:
            encoded = report.read(4097)
        if len(encoded) > 4096:
            raise ValueError("oversize profile report")
        found = json.loads(encoded, object_pairs_hook=unique_object)
        with args.artifact.open("rb") as artifact:
            expected_fields["artifact_sha256"] = hashlib.file_digest(artifact, "sha256").hexdigest()
        if found != expected_fields or type(found["format"]) is not int:
            raise ValueError("profile fields or artifact digest do not match")
    except (OSError, ValueError) as error:
        parser.exit(1, f"MRML profile verification failed: {error}\n")
    print("MRML application profile fields and artifact SHA-256 match")


if __name__ == "__main__":
    main()
