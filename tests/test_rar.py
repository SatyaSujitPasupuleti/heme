"""Local integration tests, using RARLAB CLI only to generate trusted inputs."""

import tempfile, subprocess, unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
from rar_eval import rar, app


class TestRar(unittest.TestCase):
    def invoke(self, mode, archive, out="-", success=True):
        p = subprocess.run([app, str(mode), archive, out], capture_output=True)
        self.assertEqual(p.returncode == 0, success, p.stderr)
        return p.stderr

    def test_solid_selection(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            driver = root / "selection"
            subprocess.run(
                ["sh", "scripts/link.sh", "tests/test_rar_selection.m", driver],
                check=True,
            )
            import random

            block = random.Random(828).randbytes(131072)
            (root / "first.txt").write_bytes(block * 3)
            (root / "last.txt").write_bytes(block + b"last")
            for version in ["4", "5"]:
                archive = root / (version + ".rar")
                out = root / ("selected" + version)
                subprocess.run(
                    [
                        rar,
                        "a",
                        "-cfg-",
                        "-idq",
                        "-ma" + version,
                        "-m1",
                        "-s",
                        "-ds",
                        archive,
                        "first.txt",
                        "last.txt",
                    ],
                    cwd=root,
                    check=True,
                )
                subprocess.run([driver, archive, out, "last.txt"], check=True)
                self.assertEqual(list(out.iterdir()), [out / "last.txt"])
                self.assertEqual((out / "last.txt").read_bytes(), block + b"last")

    def test_parallel_stored_crc(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "large.bin"
            src.write_bytes(bytes(range(256)) * 40961 + b"end")
            arc = root / "stored.rar"
            subprocess.run(
                [rar, "a", "-cfg-", "-idq", "-ma5", "-m0", arc, src.name],
                cwd=root,
                check=True,
            )
            self.invoke(2, arc, root / "good")
            self.assertEqual((root / "good" / src.name).read_bytes(), src.read_bytes())
            for i in [1, 5, 9]:
                with arc.open("r+b") as f:
                    off = i * 1024**2
                    f.seek(off)
                    value = f.read(1)
                    f.seek(off)
                    f.write(bytes([value[0] ^ 1]))
                self.invoke(2, arc, root / "bad", False)
                self.assertFalse((root / "bad").exists())
                with arc.open("r+b") as f:
                    f.seek(off)
                    f.write(value)

    def test_long_history(self):
        # Incompressible seed repeated 6 MiB later and across a solid boundary.
        import random

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            seed = random.Random(7182).randbytes(6 * 1024 * 1024 + 7)
            (root / "first.dat").write_bytes(seed * 3)
            (root / "next.dat").write_bytes(seed * 2)
            for mb in (8, 16):
                for solid in [True, False]:
                    name = f"{mb}-{solid}"
                    archive = root / (name + ".rar")
                    out = root / name
                    subprocess.run(
                        [
                            rar,
                            "a",
                            "-cfg-",
                            "-idq",
                            "-ma5",
                            "-m3",
                            f"-md{mb}m",
                            "-s" if solid else "-s-",
                            "-ds",
                            archive,
                            "first.dat",
                            "next.dat",
                        ],
                        cwd=root,
                        check=True,
                    )
                    self.assertLess(
                        archive.stat().st_size, (7 if solid else 13) * 1024**2
                    )
                    self.invoke(1, archive)
                    self.invoke(2, archive, out)
                    for f in ["first.dat", "next.dat"]:
                        self.assertEqual(
                            (out / f).read_bytes(), (root / f).read_bytes()
                        )
                    with archive.open("r+b") as f:
                        f.seek(65536)
                        byte = f.read(1)[0]
                        f.seek(65536)
                        f.write(bytes([byte ^ 1]))
                    self.invoke(2, archive, root / "bad", False)
                    self.assertFalse((root / "bad").exists())

    def test_nested_and_corrupt(self):
        for version in ["4", "5"]:
            with self.subTest(version=version), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                src = root / "nested"
                src.mkdir()
                (src / "empty").touch()
                (src / "世界.txt").write_bytes(b"hello" * 4096)
                archive = root / "sample.rar"
                subprocess.run(
                    [
                        rar,
                        "a",
                        "-cfg-",
                        "-idq",
                        "-ma" + version,
                        "-s",
                        "-m0",
                        archive,
                        "nested",
                    ],
                    cwd=root,
                    check=True,
                )
                self.invoke(0, archive)
                self.invoke(1, archive)
                out = root / "out"
                self.invoke(2, archive, out)
                self.assertEqual(
                    {p.name: p.read_bytes() for p in src.iterdir()},
                    {p.name: p.read_bytes() for p in (out / "nested").iterdir()},
                )
                self.invoke(2, archive, out, False)
                damaged = bytearray(archive.read_bytes())
                damaged[damaged.index(b"hello") + 7] ^= 1
                archive.write_bytes(damaged)
                self.invoke(1, archive, success=False)
                before = set(root.iterdir())
                self.invoke(2, archive, root / "failed", False)
                self.assertEqual(set(root.iterdir()), before)


if __name__ == "__main__":
    unittest.main()
