"""Check interoperability, fallback, CRC failures and transactional cleanup."""

import subprocess, tempfile, zipfile, os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))

exe = Path("Heme.app/Contents/MacOS/Heme").resolve()


def run(mode, src, out, ok=True):
    p = subprocess.run([exe, str(mode), src, out], capture_output=True)
    assert (p.returncode == 0) == ok, p.stderr
    if not ok:
        assert not out.exists()


with tempfile.TemporaryDirectory() as d:
    root = Path(d).resolve()
    src = root / "nested"
    src.mkdir()
    (src / "empty").mkdir()
    for i, n in enumerate([0, 1, 31, 32, 4095, 4096, 262143, 262144, 1048576]):
        (src / f"世界-{i}").write_bytes(os.urandom(n))
    z = root / "out.zip"
    run(3, src, z)
    subprocess.run(["/usr/bin/unzip", "-tq", z], check=True)
    out = root / "read"
    run(2, z, out)
    assert (out / "nested/empty").is_dir()
    for p in src.glob("世界*"):
        assert p.read_bytes() == (out / "nested" / p.name).read_bytes()
    for method in [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED]:
        with zipfile.ZipFile(z, "w", method) as f:
            f.writestr("test", b"hello world" * 2048)
        data = bytearray(z.read_bytes())
        data[35] ^= 7
        z.write_bytes(data)
        run(2, z, root / "invalid", False)
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../outside", b"bad")
    run(2, z, root / "invalid", False)
    assert not (root / "outside").exists()
    with zipfile.ZipFile(z, "w") as f:
        f.comment = b"fallback"
        f.writestr("sub/ok", b"yes")
    run(2, z, root / "fallback")
    assert (root / "fallback/sub/ok").read_bytes() == b"yes"
print("ZIP checks passed")

# Exercise the low-ratio streaming decoder and an incompressible stored entry.
with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    data = os.urandom(34 << 20)
    for method in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED):
        z = root / "large.zip"
        with zipfile.ZipFile(z, "w", method) as f:
            f.writestr("large.bin", data)
        out = root / str(method)
        run(2, z, out)
        assert (out / "large.bin").read_bytes() == data
print("Large-entry decoder checks passed")

# Cross the former cutoff by an odd byte and include a partial final chunk.
from measure import hash_stream

with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    src = root / "boundary.dat"
    with src.open("wb") as f:
        f.truncate((128 << 20) + 1)
        f.seek(-1, 2)
        f.write(b"X")
    with src.open("rb") as f:
        expected = hash_stream(f)
    z = root / "boundary.zip"
    run(3, src, z)
    with zipfile.ZipFile(z) as archive:
        with archive.open(src.name) as f:
            assert hash_stream(f) == expected
    run(2, z, root / "out")
    with (root / "out" / src.name).open("rb") as f:
        assert hash_stream(f) == expected
    # Corrupt the payload without changing its length.
    with z.open("r+b") as f:
        f.seek(30 + len(src.name))
        b = f.read(1)
        f.seek(30 + len(src.name))
        f.write(bytes([b[0] | 6]))
    run(2, z, root / "bad", False)
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as archive:
        with archive.open("forced", "w", force_zip64=True) as f:
            f.write(b"wide local header")
    run(2, z, root / "wide")
    assert (root / "wide" / "forced").read_bytes() == b"wide local header"
print("128 MiB boundary and forced ZIP64 local header checks passed")

# Exact repeats followed by changes, partial sections, and exact multiples.
with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    src = root / "blocks"
    src.mkdir()
    unit = (b"repeating-json-record\n" * 50000)[: 1 << 20]
    for i, n in enumerate([0, 1, 262143, 262144, 1048575]):
        with (src / str(i)).open("wb") as f:
            f.write(unit * 3)
            f.write(unit[:-1] + b"!")
            f.write(unit * 2)
            f.write(unit[:n])
    with (src / "mixed").open("wb") as f:
        f.write(unit * 2)
        f.write(os.urandom(2 << 20))
        f.write(unit)
    z = root / "repeats.zip"
    run(3, src, z)
    with zipfile.ZipFile(z) as archive:
        for p in src.iterdir():
            with archive.open("blocks/" + p.name) as member, p.open("rb") as raw:
                assert hash_stream(member) == hash_stream(raw)
print("Repeated-section transitions passed")

# Corrupt a central and local CRC together so the streamed data check,
# rather than a header mismatch, must reject the output after decoding.
import struct

with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    z = root / "bad-crc.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as archive:
        with archive.open("single.dat", "w") as member:
            for _ in range(129):
                member.write(b"x" * (1 << 20))
    run(2, z, root / "clean")
    with (root / "clean/single.dat").open("rb") as f:
        for _ in range(129):
            assert f.read(1 << 20) == b"x" * (1 << 20)
        assert not f.read(1)
    with zipfile.ZipFile(z) as archive:
        central = archive.start_dir
        bad = archive.infolist()[0].CRC ^ 1
    with z.open("r+b") as f:
        for position in [14, central + 16]:
            f.seek(position)
            f.write(struct.pack("<I", bad))
    run(2, z, root / "should-not-exist", False)
    assert sorted(p.name for p in root.iterdir()) == ["bad-crc.zip", "clean"]
print("Streamed CRC and staging cleanup passed")

# The wide stored-file path must verify every buffer, even when writes
# overlap CRC computation. Flip a byte in the last partial buffer.
with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    z = root / "stored.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as archive:
        for i in range(4):
            with archive.open(f"store-{i}", "w") as member:
                for _ in range(32):
                    member.write(bytes([i + 1]) * (1 << 20))
                member.write(b"last")
    run(2, z, root / "clean")
    for i in range(4):
        with (root / f"clean/store-{i}").open("rb") as f:
            for _ in range(32):
                assert f.read(1 << 20) == bytes([i + 1]) * (1 << 20)
            assert f.read() == b"last"
    with zipfile.ZipFile(z) as archive:
        end = archive.start_dir
    with z.open("r+b") as f:
        f.seek(end - 1)
        f.write(b"!")
    run(2, z, root / "invalid", False)
    assert sorted(p.name for p in root.iterdir()) == ["clean", "stored.zip"]
print("Concurrent stored CRC and rollback checks passed")
