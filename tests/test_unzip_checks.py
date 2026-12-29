"""Negative controls for the independent extraction verifier."""

import hashlib, tempfile, unittest, warnings, zipfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
from unzip_checks import digest, manifest, validate_output, validate_zip


class Validation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "out"
        self.out.mkdir()
        self.z = self.root / "test.zip"
        self.data = b"abc123"
        self.member = self.out / "a"
        self.member.write_bytes(self.data)
        self.expected = dict(
            files={"a": hashlib.sha256(self.data).hexdigest()}, size=len(self.data)
        )
        with zipfile.ZipFile(self.z, "w") as z:
            z.writestr("a", self.data)

    def test_valid(self):
        self.assertEqual(
            validate_zip(self.z, self.expected),
            validate_output(self.out, self.expected),
        )
        self.assertEqual(digest(manifest(self.out)), digest(self.expected["files"]))

    def test_same_size_edit(self):
        self.member.write_bytes(b"abc124")
        with self.assertRaises(ValueError):
            validate_output(self.out, self.expected)

    def test_missing_extra_and_renamed(self):
        self.member.unlink()
        with self.assertRaises(ValueError):
            validate_output(self.out, self.expected)
        (self.out / "b").write_bytes(self.data)
        with self.assertRaises(ValueError):
            validate_output(self.out, self.expected)
        self.member.write_bytes(self.data)
        with self.assertRaises(ValueError):
            validate_output(self.out, self.expected)

    def test_link(self):
        self.member.unlink()
        self.member.symlink_to(self.z)
        with self.assertRaises(ValueError):
            validate_output(self.out, self.expected)

    def test_crc(self):
        raw = self.z.read_bytes()
        self.z.write_bytes(raw.replace(self.data, b"abc124"))
        with self.assertRaises(zipfile.BadZipFile):
            validate_zip(self.z, self.expected)

    def test_valid_crc_wrong_source(self):
        with zipfile.ZipFile(self.z, "w") as z:
            z.writestr("a", b"abc124")
        with self.assertRaises(ValueError):
            validate_zip(self.z, self.expected)

    def test_duplicate(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(self.z, "a") as z:
                z.writestr("a", self.data)
        with self.assertRaises(ValueError):
            validate_zip(self.z, self.expected)


if __name__ == "__main__":
    unittest.main()
