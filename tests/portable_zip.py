"""Independent ZIP interoperability and process memory checks for the Blood CLI."""

import ctypes
import hashlib
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

exe = Path(sys.argv[1]).resolve()
mib = 1024 * 1024


def timed(*args, native=None):
    start = time.perf_counter()
    # A Linux wait4 child can inherit the Python fixture process's high-water
    # mark at fork. Use a fresh, small GNU time process as the measuring parent.
    cmd = native or [exe, *args]
    if sys.platform == "linux":
        cmd = ["/usr/bin/time", "-f", "%M", "-o", "peak.txt", *cmd]
    child = subprocess.Popen(cmd)
    if os.name == "nt":
        # Windows retains peak working set counters until the handle is closed.
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("faults", wintypes.DWORD),
                ("peak", ctypes.c_size_t),
                ("other", ctypes.c_size_t * 7),
            ]

        status = child.wait()
        usage = Counters()
        usage.cb = ctypes.sizeof(usage)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
            wintypes.HANDLE(int(child._handle)), ctypes.byref(usage), usage.cb
        ):
            raise ctypes.WinError()
        peak = usage.peak
    elif sys.platform == "linux":
        status = child.wait()
        peak = int(Path("peak.txt").read_text().splitlines()[-1]) * 1024
    else:
        _, status, usage = os.wait4(child.pid, 0)
        child.returncode = os.waitstatus_to_exitcode(status)
        peak = usage.ru_maxrss
    elapsed = time.perf_counter() - start
    print(
        f"{'native' if native else 'Blood'} {args[0]} {Path(args[1]).name} {elapsed:.4f}s peak {peak / mib:.2f} MiB",
        flush=True,
    )
    assert status == 0 and peak > 0
    if not native:
        assert peak < 10 * mib


def rejected(*args):
    assert subprocess.run([exe, *args], capture_output=True).returncode != 0


def manifest(directory):
    return {
        p.name: hashlib.sha256(p.read_bytes()).digest()
        for p in Path(directory).iterdir()
    }


def digest(stream):
    result = hashlib.sha256()
    while chunk := stream.read(mib):
        result.update(chunk)
    return result.digest()


def native_commands(root, archive, packed, dest, names):
    if sys.platform == "darwin" and packed.stem != "wide":
        return (
            ["/usr/bin/ditto", "-c", "-k", "--norsrc", root, archive],
            ["/usr/bin/ditto", "-x", "-k", packed, dest],
        )
    if os.name == "nt":
        tar = Path(os.environ["SystemRoot"]) / "System32" / "tar.exe"
        return (
            [tar, "-cf", archive, "--format", "zip", "-C", root, *names],
            [tar, "-xf", packed, "-C", dest],
        )
    return (
        ["zip", "-q", "-j", archive, *[root / n for n in names]],
        ["unzip", "-qq", packed, "-d", dest],
    )


def check_archive(path, expected, method=None):
    with zipfile.ZipFile(path) as archive:
        assert len(archive.infolist()) == len(expected)
        assert set(archive.namelist()) == set(expected)
        for info in archive.infolist():
            if method is not None:
                assert info.compress_type == method
            with archive.open(info) as reader:
                assert digest(reader) == expected[info.filename]


def check_directory(path, expected):
    assert {p.name for p in path.iterdir()} == set(expected)
    for member in path.iterdir():
        with member.open("rb") as f:
            assert digest(f) == expected[member.name]


def large_trial(label):
    with tempfile.TemporaryDirectory(dir=".") as folder:
        work = Path(Path(folder).name)
        root = work / "source"
        root.mkdir()
        expected = {}
        method = zipfile.ZIP_STORED if label == "stored" else zipfile.ZIP_DEFLATED
        if label == "deflate":
            block = b"100,archive,ok,1" * (2 * mib // 16)
            for i in range(1025):
                source = root / f"part{i}.csv"
                data = i.to_bytes(4, "little") + block[4:]
                source.write_bytes(data)
                expected[source.name] = hashlib.sha256(data).digest()
        else:
            rng = random.Random(501)
            source = root / "payload.bin"
            checksum = hashlib.sha256()
            with source.open("wb") as f:
                for i in range(4097 if label == "wide" else 2096):
                    block = (
                        b"100,archive,ok,1" * (mib // 16)
                        if label == "wide"
                        else rng.randbytes(mib)
                    )
                    checksum.update(block)
                    f.write(block)
            expected[source.name] = checksum.digest()
        packed = work / f"{label}.zip"
        other = work / "reference.zip"
        out = work / "out"
        native_pack, native_read = native_commands(
            root, other, packed, out, sorted(expected)
        )
        timed("pack", packed, *sorted(root.iterdir()))
        check_archive(packed, expected, method)
        if label == "wide":
            with packed.open("rb") as f:
                f.seek(-98, 2)
                assert f.read(4) == b"PK\x06\x06"
        timed("pack", packed, native=native_pack)
        check_archive(other, expected)
        print(
            label,
            "verified archive bytes Blood",
            packed.stat().st_size,
            "native",
            other.stat().st_size,
            flush=True,
        )
        other.unlink()
        shutil.rmtree(root)
        timed("unpack", packed, out)
        check_directory(out, expected)
        shutil.rmtree(out)
        out.mkdir()
        timed("unpack", packed, native=native_read)
        check_directory(out, expected)
        print(label, "multi-GiB verified", flush=True)


with tempfile.TemporaryDirectory() as temp:
    previous = Path.cwd()
    os.chdir(temp)
    try:
        root = Path("source")
        root.mkdir()
        rng = random.Random(520)
        (root / "zeros.txt").write_bytes(b"zip\n" * (mib // 2))
        (root / "empty").touch()
        (root / "世界.bin").write_bytes(rng.randbytes(mib))
        (root / "stream.bin").write_bytes(rng.randbytes(3 * mib + 5))
        (root / "long.csv").write_bytes((b"abcdef" * mib) + rng.randbytes(321101))
        expected = manifest(root)
        timed("pack", "heme.zip", *sorted(root.iterdir()))
        with zipfile.ZipFile("heme.zip") as archive:
            assert len(archive.infolist()) == len(expected)
            assert {entry.compress_type for entry in archive.infolist()} == {0, 8}
            assert {
                name: hashlib.sha256(archive.read(name)).digest()
                for name in archive.namelist()
            } == expected
        timed("unpack", "heme.zip", "roundtrip")
        assert manifest("roundtrip") == expected
        with zipfile.ZipFile("other.zip", "w") as archive:
            for path in sorted(root.iterdir()):
                archive.write(path, path.name, 0 if path.name == "stream.bin" else 8)
        timed("unpack", "other.zip", "external")
        assert manifest("external") == expected
        with zipfile.ZipFile("force64.zip", "w", compression=8) as archive:
            for path in sorted(root.iterdir()):
                with archive.open(path.name, "w", force_zip64=True) as f:
                    f.write(path.read_bytes())
        timed("unpack", "force64.zip", "forced")
        assert manifest("forced") == expected
        rejected("pack", "heme.zip", root / "empty")
        rejected("unpack", "heme.zip", "roundtrip")
        assert manifest("roundtrip") == expected
        rejected("pack", "duplicate.zip", root / "empty", root / "empty")
        assert not Path("duplicate.zip").exists()
        for name in ("../escape", "nested/file", "nul.txt"):
            with zipfile.ZipFile("bad.zip", "w") as archive:
                archive.writestr("first", b"ok")
                archive.writestr(name, b"bad")
            rejected("unpack", "bad.zip", "failed")
            assert not Path("failed").exists() and not Path("escape").exists()
        data = bytearray(Path("heme.zip").read_bytes())
        with zipfile.ZipFile("heme.zip") as archive:
            info = archive.getinfo("stream.bin")
            data[info.header_offset + 30 + len(info.filename)] ^= 1
        Path("bad.zip").write_bytes(data)
        rejected("unpack", "bad.zip", "failed")
        assert not Path("failed").exists()
        for source, member in (("heme.zip", "long.csv"), ("force64.zip", "empty")):
            data = bytearray(Path(source).read_bytes())
            with zipfile.ZipFile(source) as archive:
                info = archive.getinfo(member)
                assert info.compress_type == zipfile.ZIP_DEFLATED
                offset = info.header_offset + 30 + len(member)
                if member == "empty":
                    data[offset + 4] = 1  # Incorrect ZIP64 local size
                else:
                    data[offset] |= 6  # Reserved Deflate block type
            Path("bad.zip").write_bytes(data)
            rejected("unpack", "bad.zip", "failed")
            assert not Path("failed").exists()
        print("ZIP interoperability, SHA-256 and rollback passed")
        if os.environ.get("HEME_LARGE_ZIP") == "true":
            for profile in ("wide", "deflate", "stored"):
                large_trial(profile)
    finally:
        os.chdir(previous)
