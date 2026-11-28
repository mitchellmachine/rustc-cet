#!/usr/bin/env python3
"""Test the standalone verifier with a disposable copy of a real profile artifact."""

import hashlib
import json
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def elf_mutations(data):
    phoff, = struct.unpack_from("<Q", data, 32)
    phsize, phnum = struct.unpack_from("<HH", data, 54)
    segments = {}
    for i in range(phnum):
        offset = phoff + i * phsize
        kind, flags, file_offset, _, _, size, _, _ = struct.unpack_from("<IIQQQQQQ", data, offset)
        segments.setdefault(kind, []).append((offset, flags, file_offset, size))

    stack, flags, _, _ = segments[0x6474E551][0]
    yield "stack is executable", [("<I", stack + 4, flags | 1)]
    relro, _, _, _ = segments[0x6474E552][0]
    yield "expected exactly one ELF GNU_RELRO", [("<I", relro, 0)]
    load, flags, _, _ = next(header for header in segments[1] if header[1] & 1)
    yield "writable executable", [("<I", load + 4, flags | 2)]
    _, _, table, size = segments[2][0]
    now_updates = []
    for offset in range(table, table + size, 16):
        tag, flags = struct.unpack_from("<qQ", data, offset)
        if tag == 0:
            break
        if tag == 24:
            now_updates.append(("<q", offset, 21))
        if tag in (30, 0x6FFFFFFB):
            now_updates.append(("<Q", offset + 8, flags & ~(8 if tag == 30 else 1)))
    yield "immediate binding flag missing", now_updates
    if 0x6474E553 in segments:  # Some linkers do not emit a GNU property note.
        _, _, note, _ = segments[0x6474E553][0]
        yield "invalid GNU property note", [("<I", note, 0)]


def pe_mutations(data):
    pe, = struct.unpack_from("<I", data, 0x3C)
    optional = pe + 24
    flags, = struct.unpack_from("<H", data, optional + 70)
    yield "ASLR, high entropy or NX", [("<H", optional + 70, flags & ~0x100)]
    yield "missing PE base relocation table", [("<I", optional + 112 + 8 * 5 + 4, 0)]
    debug_rva, debug_size = struct.unpack_from("<II", data, optional + 112 + 8 * 6)
    section_count, = struct.unpack_from("<H", data, pe + 6)
    opt_size, = struct.unpack_from("<H", data, pe + 20)
    section_table = optional + opt_size
    debug = None
    for i in range(section_count):
        section = section_table + i * 40
        address, raw_size, raw = struct.unpack_from("<III", data, section + 12)
        flags, = struct.unpack_from("<I", data, section + 36)
        if flags & 0x20000000:
            yield "writable executable PE section", [("<I", section + 36, flags | 0x80000000)]
        if address <= debug_rva < address + raw_size:
            debug = raw + debug_rva - address
    assert debug is not None
    for offset in range(debug, debug + debug_size, 28):
        kind, size, _, pointer = struct.unpack_from("<IIII", data, offset + 12)
        if kind == 20:
            assert size == 4
            yield "CET_COMPAT metadata missing", [("<I", pointer, 0)]
            yield "extended DLL characteristics location", [("<I", offset + 24, pointer + 4)]
            return
    raise AssertionError("fixture missing PE extended DLL characteristics")


def main():
    checker, source = map(Path, sys.argv[1:])
    sidecar = Path(f"{source}.mrml-profile.json")
    original_report = json.loads(sidecar.read_text(encoding="utf-8"))
    original = source.read_bytes()
    target = original_report["target"]
    is_linux = target == "x86_64-unknown-linux-gnu"
    with tempfile.TemporaryDirectory() as directory:
        artifact = Path(directory) / source.name
        report = Path(f"{artifact}.mrml-profile.json")
        command = [
            sys.executable, str(checker), str(artifact), "--compiler-commit",
            original_report["compiler_commit"], "--target", target,
        ]

        def check(expected_error=None, extra=()):
            result = subprocess.run(command + list(extra), capture_output=True, text=True)
            if expected_error is None:
                assert result.returncode == 0, (result.stdout, result.stderr)
                return json.loads(result.stdout)["artifact_mitigations"]
            assert result.returncode == 1 and expected_error in result.stderr, result

        def update(data):
            artifact.write_bytes(data)
            updated_report = dict(original_report, artifact_sha256=hashlib.sha256(data).hexdigest())
            report.write_text(json.dumps(updated_report), encoding="utf-8")

        shutil.copyfile(source, artifact)
        shutil.copyfile(sidecar, report)
        observed = check()
        if is_linux and not (observed["elf_ibt_property"] and observed["elf_shstk_property"]):
            check("lacks IBT or SHSTK", ["--require-cet"])
        else:
            check(extra=["--require-cet"])

        artifact.write_bytes(original + b"\0")
        check("artifact digest")
        update(original)
        report.write_text('{"format":1,' + report.read_text(encoding="utf-8")[1:], encoding="utf-8")
        check("duplicate report field")
        update(original[:16])
        check("truncated executable structure")

        mutations = elf_mutations(original) if is_linux else pe_mutations(original)
        for message, edits in mutations:
            modified = bytearray(original)
            for layout, offset, value in edits:
                struct.pack_into(layout, modified, offset, value)
            update(modified)
            check(message)
            print(f"rejected with matching digest: {message}")
    print(f"MRML executable verifier checks passed for {target}")


if __name__ == "__main__":
    main()
