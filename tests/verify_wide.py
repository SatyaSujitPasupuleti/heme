"""Stress ZIP64 offsets on a real >4 GiB archive. Needs 14 GiB free."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import os, zipfile, tempfile, shutil, random
from measure import hash_stream, measure

exe = Path("Heme.app/Contents/MacOS/Heme").resolve()
with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    assert shutil.disk_usage(root).free > (14 << 30)
    src = root / "input"
    src.mkdir()
    large = src / "sparse.bin"
    size = (4 << 30) + 12345
    # Force STORE on sparse data to exercise wide physical offsets cheaply.
    rng = random.Random(17)
    with large.open("wb") as f:
        f.truncate(size)
        for i in range(3):
            f.seek(i * ((size - 16384) // 2))
            f.write(rng.randbytes(16384))
    (src / "tail.txt").write_bytes(b"tail")
    with large.open("rb") as f:
        expected = hash_stream(f)
    z = root / "wide.zip"
    out = root / "out"
    for mode, srcfile, dest in [(3, src, z), (2, z, out)]:
        proc, elapsed, mem = measure([exe, mode, srcfile, dest])
        proc.check_returncode()
        print(mode, round(elapsed), round(mem / 2**20, 1), flush=True)
        if mode == 3:
            assert z.stat().st_size > 2**32
            with zipfile.ZipFile(z) as archive:
                assert archive.start_dir > 2**32
                with archive.open("input/sparse.bin") as f:
                    assert hash_stream(f) == expected
    with (out / "input/sparse.bin").open("rb") as f:
        assert hash_stream(f) == expected
    assert (out / "input/tail.txt").read_bytes() == b"tail"
    print("Verified ZIP64 directory beyond 4 GiB, output bytes:", z.stat().st_size)
