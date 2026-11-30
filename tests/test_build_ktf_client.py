import struct
import unittest

from tools import build_ktf_client


class KTFRelocatingClientTests(unittest.TestCase):
    def test_relocation_table_builds_and_simulates_position_independent_body(self):
        stub = b"KTF!" + struct.pack(
            "<I", build_ktf_client.RELOCATION_COUNT_SENTINEL
        )
        body = bytearray(32)
        struct.pack_into("<IIIII", body, 0, 32, 32, 32, 40, 20)
        struct.pack_into("<I", body, 20, 4)
        relocations = [0, 4, 8, 12, 16, 20]

        client = build_ktf_client.build_client(stub, bytes(body), relocations)
        self.assertEqual(struct.unpack_from("<I", client, 4)[0], len(relocations))
        self.assertEqual(
            client[8 : 8 + 4 * len(relocations)],
            b"".join(struct.pack("<I", offset) for offset in relocations),
        )

        loaded = build_ktf_client.simulate_client(
            client,
            stub_size=len(stub),
            load_address=0x03000000,
            bss_size=8,
        )
        self.assertEqual(loaded.body_offset, 8 + 4 * len(relocations))
        self.assertEqual(loaded.entry_result, 0x03000014)
        self.assertEqual(struct.unpack_from("<I", loaded.body, 20)[0], 0x03000004)

    def test_readelf_relocations_classify_absolute_and_position_relative_types(self):
        report = """
Relocation section '.rel.text' at offset 0x100 contains 3 entries:
 Offset     Info    Type                Sym. Value  Symbol's Name
00000010  00000102 R_ARM_ABS32           00000020   target
00000018  0000020a R_ARM_THM_CALL        00000040   function
0000001c  0000032a R_ARM_PREL31          00000050   __aeabi_unwind_cpp_pr0
"""
        self.assertEqual(
            build_ktf_client.parse_relocations(report, body_size=0x80),
            [0x10],
        )

    def test_unknown_or_unsafe_relocations_are_rejected(self):
        unknown = "00000010  00000109 R_ARM_SBREL32 00000020 target\n"
        with self.assertRaisesRegex(ValueError, "unsupported target relocation"):
            build_ktf_client.parse_relocations(unknown, body_size=0x80)

        stub = b"KTF!" + struct.pack(
            "<I", build_ktf_client.RELOCATION_COUNT_SENTINEL
        )
        with self.assertRaisesRegex(ValueError, "required body-header relocations"):
            build_ktf_client.build_client(stub, bytes(32), [0, 4])


if __name__ == "__main__":
    unittest.main()
