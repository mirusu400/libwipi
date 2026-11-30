#!/usr/bin/env python3
"""Pin the KTF handset relocation stub, body layout, and loaded metadata."""

from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import build_ktf_client


LOAD_ADDRESS = 0x03D00000


def run(*arguments: str) -> str:
    return subprocess.run(
        list(arguments),
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ).stdout


def symbols(nm: str, elf: Path) -> dict[str, int]:
    result: dict[str, int] = {}
    for line in run(nm, "-a", "-P", str(elf)).splitlines():
        fields = line.split()
        if len(fields) >= 3:
            try:
                result[fields[0]] = int(fields[2], 16)
            except ValueError:
                pass
    return result


def word(image: bytes, offset: int) -> int:
    if offset < 0 or offset + 4 > len(image):
        raise AssertionError(f"word body+0x{offset:x} is outside loaded image")
    return struct.unpack_from("<I", image, offset)[0]


def c_string(image: bytes, offset: int) -> str:
    if offset < 0 or offset >= len(image):
        raise AssertionError(f"string body+0x{offset:x} is outside loaded image")
    end = image.find(b"\0", offset)
    if end < 0:
        raise AssertionError(f"string body+0x{offset:x} is unterminated")
    return image[offset:end].decode("ascii")


def relocated(names: dict[str, int], name: str, thumb: bool = False) -> int:
    value = LOAD_ADDRESS + names[name]
    return value | 1 if thumb else value


def main() -> int:
    if len(sys.argv) != 8:
        raise SystemExit(
            "usage: check_ktf_reloc_image.py ELF BODY STUB CLIENT "
            "OBJDUMP NM READELF"
        )
    elf = Path(sys.argv[1])
    body = Path(sys.argv[2])
    stub = Path(sys.argv[3])
    client = Path(sys.argv[4])
    objdump, nm, readelf = sys.argv[5:]

    body_data = body.read_bytes()
    stub_data = stub.read_bytes()
    client_data = client.read_bytes()
    names = symbols(nm, elf)
    required = {
        "__wipi_ktf_body_header",
        "__image_end",
        "__bss_start",
        "__bss_end",
        "__wipi_bss_size",
        "__wipi_ktf_wipi_exe",
        "__wipi_ktf_wipi_exe_name",
        "__wipi_ktf_exe_interface",
        "__wipi_ktf_exe_interface_name",
        "__wipi_ktf_exe_functions",
        "__wipi_ktf_main_class",
        "__wipi_ktf_class_descriptor",
        "__wipi_ktf_class_name",
        "__wipi_ktf_interface_init",
        "__wipi_ktf_executable_init",
        "__wipi_ktf_executable_fini",
        "__wipi_ktf_get_state",
        "__wipi_ktf_set_state",
        "__wipi_ktf_get_class",
        "__wipi_ktf_contains_address",
    }
    missing = sorted(required.difference(names))
    if missing:
        raise AssertionError(f"KTF handset body is missing symbols: {missing}")
    if names["__wipi_ktf_body_header"] != 0:
        raise AssertionError("KTF handset body header is not linked at zero")
    if names["__image_end"] != len(body_data):
        raise AssertionError("KTF handset body length differs from __image_end")
    if names["__bss_start"] != names["__image_end"]:
        raise AssertionError("KTF handset BSS is not adjacent to the body")
    bss_size = names["__wipi_bss_size"]
    if names["__bss_end"] - names["__bss_start"] != bss_size:
        raise AssertionError("KTF handset BSS symbol differs from its bounds")

    if len(stub_data) < 12 or stub_data[4:8] != struct.pack("<I", 0x20040224):
        raise AssertionError("KTF handset stub lacks magic 0x20040224")
    if stub_data[8:12] != struct.pack("<I", 0x00020001):
        raise AssertionError("KTF handset stub lacks version 0x00020001")
    if struct.unpack_from("<I", stub_data, len(stub_data) - 4)[0] != 0xFFFFFFFF:
        raise AssertionError("KTF handset stub lacks its relocation sentinel")
    if client_data[: len(stub_data) - 4] != stub_data[:-4]:
        raise AssertionError("KTF client does not begin with the checked stub")
    relocations = build_ktf_client.read_relocations(elf, readelf, len(body_data))
    count = struct.unpack_from("<I", client_data, len(stub_data) - 4)[0]
    if count != len(relocations) or count == 0:
        raise AssertionError("KTF client relocation count is not pinned")

    loaded = build_ktf_client.simulate_client(
        client_data,
        stub_size=len(stub_data),
        load_address=LOAD_ADDRESS,
        bss_size=bss_size,
    )
    if loaded.entry_result != relocated(names, "__wipi_ktf_wipi_exe"):
        raise AssertionError("KTF handset stub does not return WipiExe")
    expected_client_size = len(stub_data) + 4 * len(relocations) + len(body_data)
    if len(client_data) != expected_client_size:
        raise AssertionError("KTF client length differs from stub, table, and body")

    image = loaded.body
    executable = names["__wipi_ktf_wipi_exe"]
    interface = names["__wipi_ktf_exe_interface"]
    functions = names["__wipi_ktf_exe_functions"]
    if word(image, executable) != relocated(names, "__wipi_ktf_exe_interface"):
        raise AssertionError("relocated WipiExe does not point at ExeInterface")
    if word(image, executable + 4) != relocated(names, "__wipi_ktf_wipi_exe_name"):
        raise AssertionError("relocated WipiExe name pointer is wrong")
    if c_string(image, names["__wipi_ktf_wipi_exe_name"]) != "WIPI_exe":
        raise AssertionError("relocated WipiExe name is not WIPI_exe")
    if word(image, interface) != relocated(names, "__wipi_ktf_exe_functions"):
        raise AssertionError("relocated ExeInterface function pointer is wrong")
    if word(image, interface + 4) != relocated(
        names, "__wipi_ktf_exe_interface_name"
    ):
        raise AssertionError("relocated ExeInterface name pointer is wrong")
    if c_string(image, names["__wipi_ktf_exe_interface_name"]) != "ExeInterface":
        raise AssertionError("relocated ExeInterface name is wrong")
    if word(image, functions + 2 * 4) != relocated(
        names, "__wipi_ktf_interface_init", thumb=True
    ):
        raise AssertionError("relocated ExeInterface init slot is wrong")
    if word(image, functions + 5 * 4) != relocated(
        names, "__wipi_ktf_get_class", thumb=True
    ):
        raise AssertionError("relocated ExeInterface class slot is wrong")
    if c_string(image, names["__wipi_ktf_class_name"]) != "Clet":
        raise AssertionError("relocated KTF main class is not Clet")

    disassembly = run(
        objdump,
        "-D",
        "-b",
        "binary",
        "-m",
        "arm",
        "-M",
        "force-thumb",
        str(stub),
    ).lower()
    for instruction in ("push", "ldr", "str", "cmp", "pop", "bx"):
        if instruction not in disassembly:
            raise AssertionError(f"KTF relocation stub lacks {instruction}")
    print(
        f"KTF relocating client verified: {len(client_data)} bytes, "
        f"{len(relocations)} relocations, BSS {bss_size} bytes"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
