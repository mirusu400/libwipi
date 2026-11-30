import subprocess
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PATCHER = ROOT / "tools/patch_ktf_adf.py"
BUILD06_NAME = "libwipi SCH-W8300 probe BUILD 06"


def synthetic_adf(newline: bytes) -> bytes:
    return newline.join(
        (
            b"PID:010100D2",
            b"AID:010100D2",
            b"Name:DRM UI App ",
            b"Ver:01.00.00",
            b"MClass:Clet",
            b"DisplaySize:240*320",
            b"Vdr:GEOTEL",
            b"Unknown:\x80\x81",
            b"",
        )
    )


class KTFAdfPatchTests(unittest.TestCase):
    def run_patcher(
        self, directory: Path, data: bytes, *extra_arguments: str
    ) -> tuple[subprocess.CompletedProcess[str], Path, Path]:
        source = directory / "__adf__.original"
        output = directory / "__adf__.BUILD06"
        source.write_bytes(data)
        result = subprocess.run(
            [
                sys.executable,
                str(PATCHER),
                "--input",
                str(source),
                "--output",
                str(output),
                "--name",
                BUILD06_NAME,
                *extra_arguments,
            ],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        return result, source, output

    def test_only_name_value_changes_and_crlf_is_preserved(self):
        with tempfile.TemporaryDirectory() as raw_directory:
            original = synthetic_adf(b"\r\n")
            result, source, output = self.run_patcher(
                Path(raw_directory), original
            )

            self.assertEqual(result.returncode, 0, result.stdout)
            expected = original.replace(
                b"Name:DRM UI App \r\n",
                b"Name:" + BUILD06_NAME.encode("ascii") + b"\r\n",
            )
            self.assertEqual(output.read_bytes(), expected)
            self.assertEqual(source.read_bytes(), original)
            for identity in (
                b"PID:010100D2\r\n",
                b"AID:010100D2\r\n",
                b"MClass:Clet\r\n",
            ):
                self.assertIn(identity, output.read_bytes())

    def test_lf_input_and_unknown_bytes_are_preserved(self):
        with tempfile.TemporaryDirectory() as raw_directory:
            original = synthetic_adf(b"\n")
            result, _, output = self.run_patcher(Path(raw_directory), original)

            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(
                output.read_bytes(),
                original.replace(
                    b"Name:DRM UI App \n",
                    b"Name:" + BUILD06_NAME.encode("ascii") + b"\n",
                ),
            )
            self.assertTrue(output.read_bytes().endswith(b"Unknown:\x80\x81\n"))

    def test_wrong_registration_identity_is_rejected(self):
        with tempfile.TemporaryDirectory() as raw_directory:
            original = synthetic_adf(b"\r\n").replace(
                b"PID:010100D2", b"PID:libwipi"
            )
            result, source, output = self.run_patcher(
                Path(raw_directory), original
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("PID", result.stdout)
            self.assertFalse(output.exists())
            self.assertEqual(source.read_bytes(), original)

    def test_reported_handset_adf_can_be_named_and_unhidden_explicitly(self):
        with tempfile.TemporaryDirectory() as raw_directory:
            original = b"\r\n".join(
                (
                    b"PID:010100D2",
                    b"AID:010100D2",
                    b"Name:DRM UI App ",
                    b"MClass:Clet",
                    b"FSize:188153",
                    b"Hidden:1",
                    b"Unknown:\x80\x81",
                    b"",
                )
            )
            result, source, output = self.run_patcher(
                Path(raw_directory),
                original,
                "--expected-pid",
                "010100D2",
                "--expected-aid",
                "010100D2",
                "--expected-main-class",
                "Clet",
                "--visible",
            )

            self.assertEqual(result.returncode, 0, result.stdout)
            expected = original.replace(
                b"Name:DRM UI App \r\n",
                b"Name:" + BUILD06_NAME.encode("ascii") + b"\r\n",
            ).replace(b"Hidden:1\r\n", b"Hidden:0\r\n")
            self.assertEqual(output.read_bytes(), expected)
            self.assertEqual(source.read_bytes(), original)
            self.assertIn(b"PID:010100D2\r\n", output.read_bytes())
            self.assertIn(b"MClass:Clet\r\n", output.read_bytes())

    def test_in_place_patch_is_rejected(self):
        with tempfile.TemporaryDirectory() as raw_directory:
            directory = Path(raw_directory)
            source = directory / "__adf__"
            original = synthetic_adf(b"\r\n")
            source.write_bytes(original)
            result = subprocess.run(
                [
                    sys.executable,
                    str(PATCHER),
                    "--input",
                    str(source),
                    "--output",
                    str(source),
                    "--name",
                    BUILD06_NAME,
                ],
                cwd=ROOT,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("must differ", result.stdout)
            self.assertEqual(source.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
