#!/usr/bin/env python3
"""Patch display metadata in a backed-up SCH-W8300 slot __adf__ file."""

import argparse
from pathlib import Path
import re
import sys


EXPECTED_IDENTITY = {
    "PID": b"010100D2",
    "AID": b"010100D2",
    "MClass": b"Clet",
}


def field_values(data: bytes, field: str) -> list[bytes]:
    pattern = re.compile(
        rb"(?m)^"
        + re.escape(field.encode("ascii"))
        + rb":([^\r\n]*)(?=\r?$)"
    )
    return pattern.findall(data)


def validate_name(name: str) -> bytes:
    encoded = name.encode("ascii")
    if not encoded:
        raise ValueError("Name must not be empty")
    if len(encoded) > 255 or any(byte < 0x20 or byte > 0x7E for byte in encoded):
        raise ValueError("Name must be 1..255 printable ASCII bytes")
    return encoded


def replace_field(data: bytes, field: str, replacement: bytes) -> bytes:
    pattern = re.compile(
        rb"(?m)(^" + re.escape(field.encode("ascii")) + rb":)[^\r\n]*(?=\r?$)"
    )
    patched, count = pattern.subn(
        lambda match: match.group(1) + replacement, data
    )
    if count != 1:
        raise ValueError(f"expected exactly one {field} field; found {count}")
    return patched


def patch_adf(
    data: bytes,
    name: str,
    expected_identity: dict[str, bytes] | None = None,
    visible: bool = False,
) -> bytes:
    identity = EXPECTED_IDENTITY if expected_identity is None else expected_identity
    for field, expected in identity.items():
        values = field_values(data, field)
        if len(values) != 1:
            raise ValueError(
                f"expected exactly one {field} field; found {len(values)}"
            )
        if values[0] != expected:
            actual = values[0].decode("ascii", errors="backslashreplace")
            raise ValueError(
                f"{field} is {actual!r}; expected {expected.decode('ascii')!r}"
            )
    patched = replace_field(data, "Name", validate_name(name))
    if visible:
        hidden = field_values(patched, "Hidden")
        if len(hidden) != 1:
            raise ValueError(
                f"expected exactly one Hidden field; found {len(hidden)}"
            )
        if hidden[0] not in {b"0", b"1"}:
            actual = hidden[0].decode("ascii", errors="backslashreplace")
            raise ValueError(f"Hidden is {actual!r}; expected '0' or '1'")
        patched = replace_field(patched, "Hidden", b"0")
    return patched


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--name", required=True)
    parser.add_argument("--expected-pid", default="010100D2")
    parser.add_argument("--expected-aid", default="010100D2")
    parser.add_argument("--expected-main-class", default="Clet")
    parser.add_argument(
        "--visible",
        action="store_true",
        help="also change a single Hidden:1 field to Hidden:0",
    )
    args = parser.parse_args()

    try:
        source = args.input.resolve()
        output = args.output.resolve()
        if source == output:
            raise ValueError("--input and --output must differ to preserve the backup")
        if not source.is_file():
            raise ValueError(f"input is not a file: {source}")
        if output.exists():
            raise ValueError(f"output already exists: {output}")
        expected_identity = {
            "PID": validate_name(args.expected_pid),
            "AID": validate_name(args.expected_aid),
            "MClass": validate_name(args.expected_main_class),
        }
        patched = patch_adf(
            source.read_bytes(),
            args.name,
            expected_identity=expected_identity,
            visible=args.visible,
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(patched)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    changes = "Name and Hidden" if args.visible else "Name"
    print(
        f"patched {output}: {changes}; Name={args.name!r}; "
        f"original preserved at {source}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
