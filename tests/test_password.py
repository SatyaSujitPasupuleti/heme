import sys
import subprocess as sp, tempfile
from pathlib import Path

root = Path.cwd()
sp.run(["sh", "protected/build.sh", "--locked", "--example", "fixture"], check=True)
with tempfile.TemporaryDirectory() as temp:
    d = Path(temp)

    def run(*cmd):
        return sp.run(cmd, cwd=d, check=True, stdout=sp.DEVNULL)

    sp.run(["sh", "scripts/link.sh", "tests/test_password.m", d / "check"], check=True)
    src = d / "sample.txt"
    src.write_bytes(b"example data\n" * 20000)
    run(root / "protected/target/release/examples/fixture")
    run("/usr/bin/zip", "-P", "demo-pass", "legacy.zip", src.name)
    for arg, name in (
        []
        if "--skip-rar" in sys.argv
        else [("-p", "plain.rar"), ("-hp", "hidden.rar"), ("-hp", "v4.rar")]
    ):
        run(
            root / "experiments/rar/rar",
            "a",
            "-cfg-",
            "-idq",
            "-ma4" if name == "v4.rar" else "-ma5",
            arg + "demo-pass",
            name,
            src.name,
        )
    run(d / "check", "3", src, "encrypted.zip", "1")
    for path in sorted(d.glob("*.*")):
        if path == src:
            continue
        print(path.name, flush=True)
        for mode, key, expected in [
            (0, 0, 2),
            (0, 2, 1),
            (1, 2, 1),
            (2, 2, 1),
            (0, 1, 0),
            (1, 1, 0),
            (2, 1, 0),
        ]:
            out = d / ("out-" + path.stem)
            r = sp.run(
                [d / "check", str(mode), path, out, str(key)], capture_output=True
            )
            if r.returncode != expected:
                raise SystemExit((mode, key, r.returncode, r.stderr[:300]))
            if mode == 2 and key == 2:
                assert not out.exists()
            if mode == 0 and key == 1:
                assert b"sample.txt" in r.stderr
        assert next(out.rglob("sample.txt")).read_bytes() == src.read_bytes()
    folder = d / "Assets"
    (folder / "Empty").mkdir(parents=True)
    (folder / "blank.txt").touch()
    (folder / "世界.bin").write_bytes(bytes(range(256)) * 100)
    for fmt in ("zip", "7z"):
        for key in ("0", "1"):
            archive = d / f"bundle-{key}.{fmt}"
            dest = d / f"extracted-{key}-{fmt}"
            run(d / "check", "3", src, archive, key, folder)
            if key == "1":
                for mode in ("0", "1", "2"):
                    r = sp.run(
                        [d / "check", mode, archive, dest, "2"], capture_output=True
                    )
                    assert r.returncode == 1 and not dest.exists(), (
                        r.returncode,
                        r.stderr,
                    )
            if fmt == "7z" and key == "1":
                assert "sample.txt".encode("utf-16le") not in archive.read_bytes()
                assert (
                    sp.run(
                        [d / "check", "0", archive, "-", "0"], capture_output=True
                    ).returncode
                    == 2
                )
            for mode in ("0", "1", "2"):
                run(d / "check", mode, archive, dest, key)
            assert (dest / src.name).read_bytes() == src.read_bytes()
            assert (dest / "Assets/Empty").is_dir()
            assert (dest / "Assets/blank.txt").read_bytes() == b""
            assert (dest / "Assets/世界.bin").read_bytes() == (
                folder / "世界.bin"
            ).read_bytes()
            if fmt == "7z" and key == "0":
                other = d / "native"
                other.mkdir()
                run("/usr/bin/tar", "-xf", archive, "-C", other)
                for item in dest.rglob("*"):
                    match = other / item.relative_to(dest)
                    assert (
                        match.is_dir()
                        if item.is_dir()
                        else match.read_bytes() == item.read_bytes()
                    )
            print(archive.name, "round trip passed", flush=True)
    tiny = d / "x"
    tiny.write_bytes(b"a")
    run(d / "check", "3", tiny, "tiny.7z", "1")
    assert (
        sp.run(
            [d / "check", "0", d / "tiny.7z", "-", "0"], capture_output=True
        ).returncode
        == 2
    )
    run(d / "check", "2", "tiny.7z", "tiny-out", "1")
    assert (d / "tiny-out/x").read_bytes() == b"a"

    for key in ("0", "1"):
        out = d / ("empty-" + key + ".7z")
        run(d / "check", "3", folder / "Empty", out, key)
        target = d / ("empty-out-" + key)
        run(d / "check", "2", out, target, key)
        assert (target / "Empty").is_dir()
    # Force an odd-length, incompressible COPY member. Validate both the
    # original stream and transactional cleanup after payload corruption.
    import random

    binary = d / "random.bin"
    binary.write_bytes(random.Random(65).randbytes(3 * 1024**2 + 11))
    for key in ("0", "1"):
        archive = d / f"copy-{key}.7z"
        run(d / "check", "3", binary, archive, key)
        target = d / f"read-{key}"
        run(d / "check", "2", archive, target, key)
        assert (target / binary.name).read_bytes() == binary.read_bytes()
        assert archive.stat().st_size < binary.stat().st_size + 4096
        if key == "0":
            run("/usr/bin/tar", "-xf", archive, "-C", other)
            assert (other / binary.name).read_bytes() == binary.read_bytes()
        with archive.open("r+b") as f:
            f.seek(65536)
            byte = f.read(1)[0]
            f.seek(65536)
            f.write(bytes([byte ^ 1]))
        invalid = d / "invalid"
        result = sp.run([d / "check", "2", archive, invalid, key], capture_output=True)
        assert result.returncode == 1 and not invalid.exists()
