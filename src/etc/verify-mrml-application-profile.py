#!/usr/bin/env python3
"""Verify an MRML profile report and the linked executable's mitigation metadata."""

import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

TARGETS = ("x86_64-unknown-linux-gnu", "x86_64-pc-windows-gnullvm")
MAX_ARTIFACT_SIZE = 256 * 1024 * 1024
PAGE_SIZE = 4096

PT_LOAD, PT_DYNAMIC, PT_INTERP = 1, 2, 3
PT_GNU_PROPERTY, PT_GNU_STACK, PT_GNU_RELRO = 0x6474E553, 0x6474E551, 0x6474E552
PF_X, PF_W, PF_R = 1, 2, 4
DT_NULL, DT_BIND_NOW, DT_FLAGS, DT_FLAGS_1 = 0, 24, 30, 0x6FFFFFFB
DF_BIND_NOW, DF_1_NOW, DF_1_PIE = 8, 1, 0x08000000
GNU_PROPERTY_X86_FEATURE_1_AND = 0xC0000002
GNU_PROPERTY_X86_FEATURE_1_IBT, GNU_PROPERTY_X86_FEATURE_1_SHSTK = 1, 2

IMAGE_FILE_RELOCS_STRIPPED = 0x0001
IMAGE_FILE_EXECUTABLE_IMAGE = 0x0002
IMAGE_FILE_DLL = 0x2000
IMAGE_DLLCHARACTERISTICS_HIGH_ENTROPY_VA = 0x0020
IMAGE_DLLCHARACTERISTICS_DYNAMIC_BASE = 0x0040
IMAGE_DLLCHARACTERISTICS_NX_COMPAT = 0x0100
IMAGE_SCN_MEM_EXECUTE, IMAGE_SCN_MEM_WRITE = 0x20000000, 0x80000000
IMAGE_DIRECTORY_ENTRY_BASERELOC, IMAGE_DIRECTORY_ENTRY_DEBUG = 5, 6
IMAGE_DEBUG_TYPE_EX_DLLCHARACTERISTICS = 20
IMAGE_DLLCHARACTERISTICS_EX_CET_COMPAT = 1


def require(condition, message):
    if not condition:
        raise ValueError(message)


def within(start, size, limit):
    return 0 <= start <= limit and 0 <= size <= limit - start


def align_up(value, alignment):
    return (value + alignment - 1) & -alignment


def unpack(layout, data, offset):
    require(within(offset, struct.calcsize(layout), len(data)), "truncated executable structure")
    return struct.unpack_from(layout, data, offset)


def single(items, name, optional=False):
    if optional and not items:
        return None
    require(len(items) == 1, f"expected exactly one {name}")
    return items[0]


def disjoint(ranges, name):
    last_end = 0
    for start, end in sorted(ranges):
        require(start >= last_end, f"overlapping {name}")
        last_end = end


def gnu_x86_features(note):
    namesz, descsz, note_type = unpack("<III", note, 0)
    require(
        namesz == 4 and note_type == 5 and note[12:16] == b"GNU\0"
        and descsz > 0 and descsz % 8 == 0 and len(note) == 16 + descsz,
        "invalid GNU property note",
    )
    offset, previous_type, features = 16, -1, 0
    while offset < len(note):
        kind, size = unpack("<II", note, offset)
        offset += 8
        require(kind > previous_type and within(offset, align_up(size, 8), len(note)),
                "invalid or duplicate GNU property")
        if kind == GNU_PROPERTY_X86_FEATURE_1_AND:
            require(size == 4, "invalid GNU x86 feature property size")
            features, = unpack("<I", note, offset)
        previous_type = kind
        offset += align_up(size, 8)
    return features


def verify_elf(data):
    require(data[:7] == b"\x7fELF\x02\x01\x01", "expected little-endian ELF64")
    kind, machine, version, entry, phoff, _, _, ehsize, phsize, phnum = unpack(
        "<HHIQQQIHHH", data, 16
    )
    require(kind == 3 and machine == 62 and version == 1, "expected x86-64 ELF PIE")
    require(ehsize == 64 and phsize == 56 and phoff >= ehsize and 0 < phnum <= 128
            and within(phoff, phsize * phnum, len(data)), "invalid ELF program header table")

    segments = {}
    for index in range(phnum):
        kind, flags, offset, address, _, file_size, mem_size, alignment = unpack(
            "<IIQQQQQQ", data, phoff + index * phsize
        )
        require(within(offset, file_size, len(data)) and within(address, mem_size, 1 << 64),
                "ELF segment outside file or address space")
        segments.setdefault(kind, []).append((flags, offset, address, file_size, mem_size, alignment))

    loads = segments.get(PT_LOAD, [])
    require(loads, "missing ELF load segments")
    for flags, offset, address, file_size, mem_size, alignment in loads:
        require(file_size <= mem_size and offset % PAGE_SIZE == address % PAGE_SIZE
                and alignment >= PAGE_SIZE and alignment & (alignment - 1) == 0
                and offset % alignment == address % alignment, "invalid ELF load segment")
        require(flags & (PF_W | PF_X) != PF_W | PF_X, "writable executable ELF load segment")
    disjoint(
        [(address & -PAGE_SIZE, align_up(address + mem_size, PAGE_SIZE))
         for _, _, address, _, mem_size, _ in loads if mem_size],
        "ELF load pages",
    )
    require(any(flags & PF_X and address <= entry < address + file_size
                for flags, _, address, file_size, _, _ in loads), "invalid ELF entry point")

    def segment(kind, name, optional=False):
        return single(segments.get(kind, []), name, optional)

    def mapped(header, name, required_flags, forbidden_flags=0):
        flags, offset, address, file_size, mem_size, _ = header
        require(file_size > 0 and file_size <= mem_size and flags & forbidden_flags == 0
                and any(
                    load_flags & required_flags == required_flags
                    and load_flags & forbidden_flags == 0
                    and offset - load_offset == address - load_address >= 0
                    and within(offset - load_offset, file_size, load_file_size)
                    and within(address - load_address, mem_size, load_mem_size)
                    for load_flags, load_offset, load_address, load_file_size, load_mem_size, _
                    in loads
                ), f"invalid or unmapped ELF {name}")
        return data[offset:offset + file_size]

    stack_flags, _, _, stack_file, stack_mem, _ = segment(PT_GNU_STACK, "ELF GNU_STACK")
    require(stack_flags == PF_R | PF_W and stack_file == stack_mem == 0,
            "ELF stack is executable or has invalid flags")
    interpreter = mapped(segment(PT_INTERP, "ELF INTERP"), "interpreter", PF_R, PF_W | PF_X)
    require(interpreter.startswith(b"/") and interpreter.endswith(b"\0")
            and b"\0" not in interpreter[:-1], "invalid ELF interpreter path")
    mapped(segment(PT_GNU_RELRO, "ELF GNU_RELRO"), "RELRO", PF_R | PF_W, PF_X)
    dynamic = mapped(segment(PT_DYNAMIC, "ELF DYNAMIC"), "dynamic table", PF_R | PF_W, PF_X)
    require(len(dynamic) % 16 == 0, "invalid ELF dynamic table size")
    needed_flags = {}
    for tag, value in struct.iter_unpack("<qQ", dynamic):
        if tag == DT_NULL:
            break
        if tag in (DT_BIND_NOW, DT_FLAGS, DT_FLAGS_1):
            require(tag not in needed_flags, "duplicate ELF dynamic mitigation tag")
            needed_flags[tag] = value
    else:
        raise ValueError("unterminated ELF dynamic table")
    flags_1 = needed_flags.get(DT_FLAGS_1, 0)
    require(flags_1 & DF_1_PIE, "ELF dynamic PIE flag missing")
    require(DT_BIND_NOW in needed_flags or needed_flags.get(DT_FLAGS, 0) & DF_BIND_NOW
            or flags_1 & DF_1_NOW, "ELF immediate binding flag missing")

    property_header = segment(PT_GNU_PROPERTY, "ELF GNU_PROPERTY", optional=True)
    features = 0
    if property_header is not None:
        _, offset, address, file_size, mem_size, alignment = property_header
        require(alignment == 8 and offset % 8 == address % 8 == 0 and file_size == mem_size,
                "invalid ELF GNU_PROPERTY segment alignment or size")
        note = mapped(property_header, "GNU property note", PF_R, PF_W | PF_X)
        features = gnu_x86_features(note)
    return {
        "elf_pie": True,
        "elf_non_executable_stack": True,
        "elf_relro_segment": True,
        "elf_immediate_binding": True,
        "elf_no_writable_executable_load_pages": True,
        "elf_ibt_property": bool(features & GNU_PROPERTY_X86_FEATURE_1_IBT),
        "elf_shstk_property": bool(features & GNU_PROPERTY_X86_FEATURE_1_SHSTK),
    }


def verify_pe(data):
    require(data[:2] == b"MZ", "expected PE executable")
    pe, = unpack("<I", data, 0x3C)
    require(pe >= 64 and data[pe:pe + 4] == b"PE\0\0", "invalid PE signature")
    machine, count, _, _, _, opt_size, characteristics = unpack("<HHIIIHH", data, pe + 4)
    require(machine == 0x8664 and characteristics & IMAGE_FILE_EXECUTABLE_IMAGE
            and not characteristics & (IMAGE_FILE_DLL | IMAGE_FILE_RELOCS_STRIPPED),
            "expected relocatable AMD64 PE executable")
    opt = pe + 24
    require(within(opt, opt_size, len(data)) and opt_size >= 112,
            "invalid PE optional header size")
    magic, = unpack("<H", data, opt)
    entry, = unpack("<I", data, opt + 16)
    alignment, = unpack("<I", data, opt + 32)
    image_size, headers_size = unpack("<II", data, opt + 56)
    dll_flags, = unpack("<H", data, opt + 70)
    directories, = unpack("<I", data, opt + 108)
    required = (IMAGE_DLLCHARACTERISTICS_HIGH_ENTROPY_VA | IMAGE_DLLCHARACTERISTICS_DYNAMIC_BASE
                | IMAGE_DLLCHARACTERISTICS_NX_COMPAT)
    require(magic == 0x20B and dll_flags & required == required,
            "PE32+ ASLR, high entropy or NX metadata missing")
    table = opt + opt_size
    require(0 < count <= 96 and 7 <= directories <= 16 and 112 + directories * 8 <= opt_size
            and alignment >= PAGE_SIZE and alignment & (alignment - 1) == 0
            and image_size > 0 and image_size % alignment == 0
            and within(table, count * 40, headers_size) and headers_size <= len(data),
            "invalid PE section or directory table")

    sections = []
    for index in range(count):
        location = table + index * 40
        virtual_size, address, raw_size, offset = unpack("<IIII", data, location + 8)
        flags, = unpack("<I", data, location + 36)
        write_and_execute = IMAGE_SCN_MEM_WRITE | IMAGE_SCN_MEM_EXECUTE
        require(flags & write_and_execute != write_and_execute, "writable executable PE section")
        size = max(virtual_size, raw_size)
        require(address % alignment == 0 and address >= align_up(headers_size, alignment)
                and size > 0 and within(address, align_up(size, alignment), image_size)
                and (raw_size == 0 or headers_size <= offset)
                and within(offset, raw_size, len(data)), "invalid PE section bounds")
        sections.append((address, size, offset, raw_size, flags))

    disjoint([(a, a + align_up(s, alignment)) for a, s, _, _, _ in sections], "PE mapped pages")
    disjoint([(o, o + r) for _, _, o, r, _ in sections if r], "PE raw sections")
    require(any(flags & IMAGE_SCN_MEM_EXECUTE and address <= entry < address + raw_size
                for address, _, _, raw_size, flags in sections), "invalid PE entry point")

    def rva_to_offset(rva, size, name):
        require(size > 0, f"missing PE {name}")
        for address, _, offset, raw_size, _ in sections:
            if within(rva - address, size, raw_size):
                return offset + rva - address
        raise ValueError(f"unmapped PE {name}")

    def directory(index, name):
        rva, size = unpack("<II", data, opt + 112 + 8 * index)
        return rva_to_offset(rva, size, name), size

    reloc, size = directory(IMAGE_DIRECTORY_ENTRY_BASERELOC, "base relocation table")
    end = reloc + size
    seen_dir64 = False
    while reloc < end:
        require(within(reloc, 8, end), "truncated PE relocation block")
        page, block_size = unpack("<II", data, reloc)
        require(page % PAGE_SIZE == 0 and block_size >= 8 and block_size % 4 == 0
                and within(reloc, block_size, end), "invalid PE relocation block")
        for (item,) in struct.iter_unpack("<H", data[reloc + 8:reloc + block_size]):
            kind, offset = item >> 12, item & 0xFFF
            require(kind in (0, 10), "unsupported AMD64 PE relocation type")
            if kind == 10:
                rva_to_offset(page + offset, 8, "DIR64 relocation target")
                seen_dir64 = True
        reloc += block_size
    require(seen_dir64, "PE base relocations contain no DIR64 entries")

    debug, size = directory(IMAGE_DIRECTORY_ENTRY_DEBUG, "debug directory")
    require(size % 28 == 0 and size // 28 <= 256, "invalid PE debug directory size")
    extended = []
    for location in range(debug, debug + size, 28):
        kind, length, rva, pointer = unpack("<IIII", data, location + 12)
        if kind == IMAGE_DEBUG_TYPE_EX_DLLCHARACTERISTICS:
            require(length == 4 and rva_to_offset(rva, length, "extended DLL characteristics")
                    == pointer, "invalid PE extended DLL characteristics location")
            extended.append(unpack("<I", data, pointer)[0])
    cet_flags = single(extended, "PE extended DLL characteristics entry")
    require(cet_flags & IMAGE_DLLCHARACTERISTICS_EX_CET_COMPAT, "PE CET_COMPAT metadata missing")
    return {
        "pe_aslr_high_entropy": True,
        "pe_nx_compat": True,
        "pe_dir64_relocations": True,
        "pe_no_writable_executable_sections": True,
        "pe_cet_compat": True,
    }


def unique_object(pairs):
    result = {}
    for name, value in pairs:
        require(name not in result, f"duplicate report field {name!r}")
        result[name] = value
    return result


def verify_report(path, compiler_commit, target, require_cet=False):
    expected_fields = {
        "format": 1,
        "profile": "mrml-application-v1",
        "compiler_commit": compiler_commit,
        "target": target,
        "application_unsafe_code": "forbidden",
        "application_native_unsafe_ffi": "forbidden",
        "dependency_scope": "compiler-sysroot-only",
        "versioned_service_imports": None,
    }
    with Path(f"{path}.mrml-profile.json").open("rb") as report:
        encoded = report.read(4097)
    require(len(encoded) <= 4096, "oversize profile report")
    found = json.loads(encoded, object_pairs_hook=unique_object)
    with path.open("rb") as artifact:
        data = artifact.read(MAX_ARTIFACT_SIZE + 1)
    require(len(data) <= MAX_ARTIFACT_SIZE, "artifact exceeds verifier size limit")
    expected_fields["artifact_sha256"] = hashlib.sha256(data).hexdigest()
    require(found == expected_fields and type(found["format"]) is int,
            "profile fields or artifact digest do not match")
    if target == TARGETS[0]:
        observed = verify_elf(data)
        if require_cet:
            require(observed["elf_ibt_property"] and observed["elf_shstk_property"],
                    "ELF final GNU property note lacks IBT or SHSTK")
        return observed
    require(target == TARGETS[1], "unsupported MRML profile target")
    return verify_pe(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--compiler-commit", required=True)
    parser.add_argument("--target", choices=TARGETS, required=True)
    parser.add_argument("--require-cet", action="store_true",
                        help="also require final ELF IBT and SHSTK properties; PE always requires CET_COMPAT")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.compiler_commit):
        parser.error("--compiler-commit must be a full, lowercase Git commit ID")
    try:
        observed = verify_report(args.artifact, args.compiler_commit, args.target, args.require_cet)
    except (OSError, ValueError, RecursionError) as error:
        parser.exit(1, f"MRML profile verification failed: {error}\n")
    print(json.dumps({"artifact_mitigations": observed}, sort_keys=True))


if __name__ == "__main__":
    main()
