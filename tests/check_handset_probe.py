#!/usr/bin/env python3
"""Pin the minimal API surface and lifecycle symbols of the handset probe."""

import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def symbols(nm: str, *arguments: str) -> set[str]:
    result = subprocess.run(
        [nm, *arguments],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return {
        fields[-1]
        for line in result.stdout.splitlines()
        if len(fields := line.split()) >= 2
    }


def main() -> int:
    if len(sys.argv) != 7:
        raise SystemExit(
            "usage: check_handset_probe.py OBJECT RUNTIME_OBJECT ELF PACKAGE "
            "OBJDUMP NM"
        )
    object_path = Path(sys.argv[1])
    runtime_object_path = Path(sys.argv[2])
    elf_path = Path(sys.argv[3])
    package_path = Path(sys.argv[4])
    objdump = sys.argv[5]
    nm = sys.argv[6]
    profile = json.loads(
        (ROOT / "spec/install/sch-w8300-qpst-probe.json").read_text(
            encoding="utf-8"
        )
    )
    expected = set(profile["imports"]["required_public_apis"])
    undefined = symbols(nm, "--undefined-only", str(object_path))
    used_public = {name for name in undefined if name.startswith("MC_")}
    if used_public != expected:
        raise AssertionError(
            f"probe API surface differs: missing={sorted(expected - used_public)}, "
            f"extra={sorted(used_public - expected)}"
        )

    slot = profile["qpst_slot"]
    probe_build = slot["probe_build"]
    object_defined = symbols(nm, "--defined-only", str(object_path))
    object_data = object_path.read_bytes()
    build_label = f"QPST BUILD {probe_build}".encode("ascii") + b"\0"
    if build_label not in object_data:
        raise AssertionError(
            f"probe object does not identify itself as QPST BUILD {probe_build}"
        )
    for build in range(1, int(probe_build)):
        superseded = f"QPST BUILD {build:02d}".encode("ascii") + b"\0"
        if superseded in object_data:
            raise AssertionError("probe object still contains a superseded build label")
    lifecycle = {
        "startClet",
        "destroyClet",
        "pauseClet",
        "resumeClet",
        "paintClet",
        "handleCletEvent",
    }
    missing = lifecycle - object_defined
    if missing:
        raise AssertionError(f"probe object lacks lifecycle callbacks: {sorted(missing)}")
    elf_defined = symbols(nm, "--defined-only", str(elf_path))
    if "startClet" not in elf_defined:
        raise AssertionError("probe ELF does not keep its start callback")
    dynamic_binding = {
        "wipi_ktf_bind_kernel_interface",
        "__wipi_ktf_table_mc_knl",
        "__wipi_ktf_table_mc_grp",
    }
    missing_binding = dynamic_binding - elf_defined
    if missing_binding:
        raise AssertionError(
            "probe ELF lacks KTF dynamic-provider binding: "
            f"{sorted(missing_binding)}"
        )
    if b"WIPIC_knlInterface\0" not in elf_path.read_bytes():
        raise AssertionError("probe ELF lacks the KTF kernel provider lookup name")
    main_class = profile["lifecycle"]["main_class"]
    elf_data = elf_path.read_bytes()
    if (main_class.encode("ascii") + b"\0") not in elf_data:
        raise AssertionError(f"probe ELF does not provide main class {main_class!r}")
    if b"LibwipiClet\0" in elf_data:
        raise AssertionError("probe ELF still exposes the generic KTF main class")
    if b"libwipi SCH-W8300 probe\0" in elf_data:
        raise AssertionError("probe ELF still exposes the inferred executable name")
    for registered_name in (b"WIPI_exe\0", b"ExeInterface\0"):
        if registered_name not in elf_data:
            raise AssertionError(
                f"probe ELF lacks registered name {registered_name[:-1]!r}"
            )
    runtime_relocations = subprocess.run(
        [objdump, "-r", str(runtime_object_path)],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).stdout
    if "__wipi_ktf_class_name" not in runtime_relocations:
        raise AssertionError(
            "KTF runtime class lookup is not bound to the container class name"
        )

    slot_aid = slot["aid"]
    if package_path.name != slot["payload_archive"]:
        raise AssertionError(
            f"QPST payload archive is {package_path.name!r}, "
            f"expected {slot['payload_archive']!r}"
        )
    with zipfile.ZipFile(package_path) as archive:
        if archive.namelist() != slot["payload_files"]:
            raise AssertionError(
                f"QPST payload files differ: {archive.namelist()!r}"
            )
        if "__adf__" in archive.namelist():
            raise AssertionError("QPST replacement must preserve the slot __adf__")
        jar_name = f"{slot_aid}.jar"
        jar_data = archive.read(jar_name)
        with zipfile.ZipFile(io.BytesIO(jar_data)) as jar:
            clients = [name for name in jar.namelist() if name.startswith("client.bin")]
            if len(clients) != 1:
                raise AssertionError(
                    f"QPST replacement JAR has {len(clients)} client images"
                )
            if "META-INF/LIBWIPI.PAD" in jar.namelist():
                raise AssertionError("QPST replacement JAR still has synthetic padding")
            if slot["jar_manifest"]["mode"] == "absent" and jar.namelist() != clients:
                raise AssertionError(
                    "QPST replacement JAR does not match the D2 client-only shape: "
                    f"{jar.namelist()!r}"
                )
            client_data = jar.read(clients[0])
            if client_data[4:8] != (0x20040224).to_bytes(4, "little"):
                raise AssertionError("QPST JAR client is not a KTF relocating image")
    print(
        f"verified SCH-W8300 probe: {len(expected)} public APIs and "
        f"{len(lifecycle)} source lifecycle callbacks; KTF binding is linked; "
        f"QPST slot is {slot_aid}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
