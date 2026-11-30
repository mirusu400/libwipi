#!/usr/bin/env python3
"""Pin the KTF raw-image entry, BSS placement, and bootstrap structures."""

from pathlib import Path
import struct
import subprocess
import sys


IMAGE_BASE = 0x00100000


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


def word(image: bytes, address: int) -> int:
    offset = address - IMAGE_BASE
    if offset < 0 or offset + 4 > len(image):
        raise AssertionError(f"word 0x{address:08x} is outside raw image")
    return struct.unpack_from("<I", image, offset)[0]


def c_string(image: bytes, address: int) -> str:
    offset = address - IMAGE_BASE
    if offset < 0 or offset >= len(image):
        raise AssertionError(f"string 0x{address:08x} is outside raw image")
    end = image.find(b"\0", offset)
    if end < 0:
        raise AssertionError(f"string 0x{address:08x} is unterminated")
    return image[offset:end].decode("ascii")


def main() -> int:
    if len(sys.argv) != 5:
        raise SystemExit("usage: check_ktf_image.py ELF CLIENT OBJDUMP NM")
    elf = Path(sys.argv[1])
    client = Path(sys.argv[2])
    objdump = sys.argv[3]
    nm = sys.argv[4]

    if elf.read_bytes()[:4] != b"\x7fELF":
        raise AssertionError("KTF link output is not ELF")
    image = client.read_bytes()
    if not image:
        raise AssertionError("KTF raw client image is empty")
    names = symbols(nm, elf)
    required = {
        "_start",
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
        "__wipi_ktf_get_class",
        "__wipi_ktf_java_constructor",
        "__wipi_ktf_java_start_app",
    }
    missing = sorted(required.difference(names))
    if missing:
        raise AssertionError(f"KTF ELF is missing symbols: {missing}")
    if names["_start"] != IMAGE_BASE:
        raise AssertionError(f"KTF entry = 0x{names['_start']:08x}")
    if names["__image_end"] != IMAGE_BASE + len(image):
        raise AssertionError(
            "raw image length does not end at __image_end: "
            f"0x{names['__image_end']:08x} != 0x{IMAGE_BASE + len(image):08x}"
        )
    if names["__bss_start"] != names["__image_end"]:
        raise AssertionError("KTF BSS is not adjacent to the raw image")
    if names["__bss_end"] - names["__bss_start"] != names["__wipi_bss_size"]:
        raise AssertionError("KTF BSS size symbol does not match its bounds")

    executable = names["__wipi_ktf_wipi_exe"]
    interface = names["__wipi_ktf_exe_interface"]
    functions = names["__wipi_ktf_exe_functions"]
    if word(image, executable) != interface:
        raise AssertionError("WipiExe does not point at ExeInterface")
    if word(image, executable + 4) != names["__wipi_ktf_wipi_exe_name"]:
        raise AssertionError("WipiExe does not point at its registered name")
    if c_string(image, names["__wipi_ktf_wipi_exe_name"]) != "WIPI_exe":
        raise AssertionError("WipiExe registered name is not WIPI_exe")
    if word(image, executable + 5 * 4) != names["__wipi_ktf_executable_init"] | 1:
        raise AssertionError("WipiExe init slot is not pinned")
    if word(image, interface) != functions:
        raise AssertionError("ExeInterface does not point at its function table")
    if word(image, interface + 4) != names["__wipi_ktf_exe_interface_name"]:
        raise AssertionError("ExeInterface does not point at its registered name")
    if c_string(image, names["__wipi_ktf_exe_interface_name"]) != "ExeInterface":
        raise AssertionError("ExeInterface registered name is not ExeInterface")
    if (
        word(image, names["__wipi_ktf_class_descriptor"])
        != names["__wipi_ktf_class_name"]
    ):
        raise AssertionError("KTF class descriptor does not point at its class name")
    if word(image, functions + 2 * 4) != names["__wipi_ktf_interface_init"] | 1:
        raise AssertionError("ExeInterface init slot is not pinned")
    if word(image, interface + 2 * 4) == 1:
        expected_main_class = "Clet"
        candidate_required = {
            "__wipi_ktf_executable_fini",
            "__wipi_ktf_get_state",
            "__wipi_ktf_set_state",
            "__wipi_ktf_contains_address",
        }
        candidate_missing = sorted(candidate_required.difference(names))
        if candidate_missing:
            raise AssertionError(
                f"device-candidate ELF is missing symbols: {candidate_missing}"
            )
        if word(image, functions + 5 * 4) != names["__wipi_ktf_get_class"] | 1:
            raise AssertionError("device-candidate class slot is not +0x14")
        if word(image, executable + 4 * 4) != names["__wipi_ktf_executable_init"] | 1:
            raise AssertionError("device-candidate WipiExe +0x10 is not active")
        if word(image, executable + 8 * 4) != names["__wipi_ktf_executable_fini"] | 1:
            raise AssertionError("device-candidate WipiExe +0x20 is not active")
    else:
        expected_main_class = "LibwipiClet"
        if word(image, functions + 4 * 4) != names["__wipi_ktf_get_class"] | 1:
            raise AssertionError("ExeInterface class slot is not pinned")
        # The host routes keys and paints through the Card on the display, so
        # the ARAM image must carry a native Card subclass next to the Clet.
        card_required = {
            "__wipi_ktf_card_class",
            "__wipi_ktf_card_descriptor",
            "__wipi_ktf_card_class_name",
            "__wipi_ktf_card_init",
            "__wipi_ktf_card_paint",
            "__wipi_ktf_card_key_notify",
        }
        card_missing = sorted(card_required.difference(names))
        if card_missing:
            raise AssertionError(f"KTF image is missing Card symbols: {card_missing}")
        card_descriptor = names["__wipi_ktf_card_descriptor"]
        if word(image, card_descriptor) != names["__wipi_ktf_card_class_name"]:
            raise AssertionError("Card descriptor does not point at its class name")
        if c_string(image, names["__wipi_ktf_card_class_name"]) != "LibwipiCletCard":
            raise AssertionError("Card class name is not LibwipiCletCard")
        if word(image, card_descriptor + 6 * 4) & 0xFFFF != 3:
            raise AssertionError("Card class must declare init, paint and keyNotify")
        card_methods = word(image, card_descriptor + 3 * 4)
        expected_bodies = [
            names["__wipi_ktf_card_init"] | 1,
            names["__wipi_ktf_card_paint"] | 1,
            names["__wipi_ktf_card_key_notify"] | 1,
        ]
        expected_names = ["()V+<init>", "(Lorg/kwis/msp/lcdui/Graphics;)V+paint", "(II)Z+keyNotify"]
        for index, (body, signature) in enumerate(zip(expected_bodies, expected_names)):
            method = word(image, card_methods + index * 4)
            if word(image, method) != body:
                raise AssertionError(f"Card method {index} has the wrong body")
            if word(image, method + 4) != names["__wipi_ktf_card_class"]:
                raise AssertionError(f"Card method {index} has the wrong class")
            if c_string(image, word(image, method + 12) + 1) != signature:
                raise AssertionError(f"Card method {index} is not {signature}")
    actual_main_class = c_string(image, names["__wipi_ktf_class_name"])
    if actual_main_class != expected_main_class:
        raise AssertionError(
            f"KTF main class is {actual_main_class!r}, expected {expected_main_class!r}"
        )

    disassembly = run(objdump, "-d", str(elf)).lower()
    start_marker = f"<{('_start')}>:"
    if start_marker not in disassembly:
        raise AssertionError("KTF bootstrap is absent from disassembly")
    start_body = disassembly.split(start_marker, 1)[1].split("\n\n", 1)[0]
    for instruction in ("str", "bx"):
        if instruction not in start_body:
            raise AssertionError(f"KTF bootstrap does not contain {instruction}")
    print(
        f"KTF image verified: {len(image)} bytes, "
        f"BSS {names['__wipi_bss_size']} bytes"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
