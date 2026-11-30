#!/usr/bin/env python3
"""Build and inspect the self-relocating KTF ``client.bin`` container."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import struct
import subprocess
import sys


RELOCATION_COUNT_SENTINEL = 0xFFFFFFFF
BODY_HEADER_SIZE = 20
ABSOLUTE_RELOCATIONS = {"R_ARM_ABS32", "R_ARM_TARGET1"}
POSITION_RELATIVE_RELOCATIONS = {
    "R_ARM_NONE",
    "R_ARM_PC24",
    "R_ARM_REL32",
    "R_ARM_THM_CALL",
    "R_ARM_CALL",
    "R_ARM_JUMP24",
    "R_ARM_THM_JUMP24",
    "R_ARM_PREL31",
    "R_ARM_V4BX",
}
RELOCATION_ROW = re.compile(
    r"^\s*([0-9A-Fa-f]+)\s+[0-9A-Fa-f]+\s+(R_ARM_[A-Z0-9_]+)\b"
)


@dataclass(frozen=True)
class LoadedClient:
    body_offset: int
    body: bytes
    entry_result: int


def parse_relocations(report: str, body_size: int) -> list[int]:
    if body_size < BODY_HEADER_SIZE:
        raise ValueError("KTF body is smaller than its five-word header")
    absolute: list[int] = []
    for line in report.splitlines():
        match = RELOCATION_ROW.match(line)
        if match is None:
            continue
        offset = int(match.group(1), 16)
        kind = match.group(2)
        if kind in ABSOLUTE_RELOCATIONS:
            if offset % 4 != 0 or offset + 4 > body_size:
                raise ValueError(
                    f"unsafe {kind} relocation at body offset 0x{offset:x}"
                )
            absolute.append(offset)
        elif kind not in POSITION_RELATIVE_RELOCATIONS:
            raise ValueError(
                f"unsupported target relocation {kind} at body offset 0x{offset:x}"
            )
    if len(absolute) != len(set(absolute)):
        raise ValueError("duplicate absolute relocation offsets")
    return sorted(absolute)


def build_client(stub: bytes, body: bytes, relocations: list[int]) -> bytes:
    if len(stub) < 4 or len(stub) % 4 != 0:
        raise ValueError("KTF relocation stub must have a nonempty aligned size")
    if struct.unpack_from("<I", stub, len(stub) - 4)[0] != RELOCATION_COUNT_SENTINEL:
        raise ValueError("KTF relocation stub lacks its count sentinel")
    if len(body) < BODY_HEADER_SIZE:
        raise ValueError("KTF body is smaller than its five-word header")
    if relocations != sorted(set(relocations)):
        raise ValueError("KTF relocations must be sorted and unique")
    for offset in relocations:
        if offset % 4 != 0 or offset + 4 > len(body):
            raise ValueError(f"unsafe absolute relocation offset 0x{offset:x}")
    required = set(range(0, BODY_HEADER_SIZE, 4))
    missing = sorted(required.difference(relocations))
    if missing:
        raise ValueError(
            "KTF image lacks required body-header relocations: "
            + ", ".join(f"0x{offset:x}" for offset in missing)
        )
    if len(relocations) >= RELOCATION_COUNT_SENTINEL:
        raise ValueError("KTF relocation count does not fit in 32 bits")
    count = struct.pack("<I", len(relocations))
    table = b"".join(struct.pack("<I", offset) for offset in relocations)
    return stub[:-4] + count + table + body


def simulate_client(
    client: bytes, *, stub_size: int, load_address: int, bss_size: int
) -> LoadedClient:
    if stub_size < 4 or stub_size % 4 != 0 or stub_size > len(client):
        raise ValueError("invalid KTF relocation-stub size")
    if not 0 <= load_address <= 0xFFFFFFFF:
        raise ValueError("invalid KTF body load address")
    if not 0 <= bss_size <= 0xFFFFFFFF:
        raise ValueError("invalid KTF BSS size")
    count = struct.unpack_from("<I", client, stub_size - 4)[0]
    table_end = stub_size + count * 4
    if table_end > len(client):
        raise ValueError("KTF relocation table exceeds the client image")
    relocations = [
        struct.unpack_from("<I", client, stub_size + index * 4)[0]
        for index in range(count)
    ]
    body = bytearray(client[table_end:])
    if len(body) < BODY_HEADER_SIZE:
        raise ValueError("KTF body is smaller than its five-word header")
    for offset in relocations:
        if offset % 4 != 0 or offset + 4 > len(body):
            raise ValueError(f"unsafe absolute relocation offset 0x{offset:x}")
        value = struct.unpack_from("<I", body, offset)[0]
        struct.pack_into("<I", body, offset, (value + load_address) & 0xFFFFFFFF)

    got_start, got_end, bss_start, bss_end, entry_result = struct.unpack_from(
        "<IIIII", body, 0
    )
    image_end = load_address + len(body)
    if not load_address <= got_start <= got_end <= image_end:
        raise ValueError("KTF body has an unsafe secondary relocation range")
    if (got_start - load_address) % 4 != 0 or (got_end - got_start) % 4 != 0:
        raise ValueError("KTF secondary relocation range is unaligned")
    for address in range(got_start, got_end, 4):
        offset = address - load_address
        value = struct.unpack_from("<I", body, offset)[0]
        struct.pack_into("<I", body, offset, (value + load_address) & 0xFFFFFFFF)
    if bss_start != image_end or bss_end - bss_start != bss_size:
        raise ValueError("KTF body BSS bounds do not match the client suffix")
    if not load_address <= entry_result < image_end:
        raise ValueError("KTF body entry result is outside the loaded image")
    body.extend(bytes(bss_size))
    return LoadedClient(table_end, bytes(body), entry_result)


def read_relocations(elf: Path, readelf: str, body_size: int) -> list[int]:
    result = subprocess.run(
        [readelf, "-rW", str(elf)],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return parse_relocations(result.stdout, body_size)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--body", type=Path, required=True)
    parser.add_argument("--stub", type=Path, required=True)
    parser.add_argument("--readelf", default="arm-none-eabi-readelf")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        body = args.body.read_bytes()
        stub = args.stub.read_bytes()
        relocations = read_relocations(args.elf, args.readelf, len(body))
        client = build_client(stub, body, relocations)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(client)
        print(
            f"built {args.output} ({len(client)} bytes, "
            f"{len(relocations)} absolute relocations)"
        )
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
