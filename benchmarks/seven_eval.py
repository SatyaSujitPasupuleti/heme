"""Darwin wall time, child RSS and independent full output checks."""

import json, sys, os, tempfile
from pathlib import Path
from measure import measure, hash_stream
from unzip_checks import validate_output, manifest, digest

root = Path(__file__).resolve().parents[1]
work = root / "experiments/seven"
work.mkdir(exist_ok=True, parents=True)
fixtures = root / "experiments/rar-fixtures"
rust = root / "reference/target/release/rustyrar"
heme = work / os.environ.get("HEME_DRIVER", "driver")
tar = Path("/usr/bin/tar")
password = "demo-pass"  # generated fixtures only


def sha(p):
    with p.open("rb") as f:
        return hash_stream(f)


def sample(cmd):
    p, ms, rss = measure(cmd, timeout=1200)
    row = dict(ms=ms, rss=rss, exit=p.returncode)
    if p.returncode:
        row["error"] = p.stderr.decode(errors="replace")[-300:]
    return row


def run(profile, writer, locked, tag, mode):
    src = fixtures / profile
    expected = json.loads((fixtures / (profile + ".json")).read_text())
    inputs = sorted(expected["files"])
    os.chdir(src)
    name = f"{profile}-{writer}-{locked}-{tag}"
    arc = work / (name + ".7z")
    report = root / "benchmarks/results" / (name + ".json")
    key = str(locked)
    pw = ["-p", password] if locked else []
    tp = ["--passphrase", password] if locked else []
    if mode == "pack":
        if arc.exists():
            raise FileExistsError(arc)
        if manifest(src) != expected["files"]:
            raise ValueError("source changed")
        cmd = {
            "rust": [rust, "create", arc, "--level", "store", *pw, *inputs],
            "mac": [
                tar,
                "-cf",
                arc,
                "--format",
                "7zip",
                "--options",
                (
                    "7zip:compression=lzma2,7zip:compression-level=1"
                    if tag == "lz"
                    else "7zip:compression=deflate,7zip:compression-level=1"
                )
                + (",7zip:encryption=aes256" if locked else ""),
                *tp,
                *inputs,
            ],
            "heme": [heme, 3, inputs[0], arc, key, *inputs[1:]],
        }[writer]
        data = dict(
            profile=profile,
            source=expected,
            writer=writer,
            locked=locked,
            pack=sample(cmd),
            binary=sha(cmd[0]),
            readers={},
        )
        print(name, data["pack"], flush=True)
        if not data["pack"]["exit"]:
            data.update(size=arc.stat().st_size, sha256=sha(arc))
        report.write_text(json.dumps(data, indent=2))
    else:
        data = json.loads(report.read_text())
        if sha(arc) != data["sha256"]:
            raise ValueError("archive changed")
        data["rechecked"] = False
        for tool in mode.split(","):
            with tempfile.TemporaryDirectory(dir=work) as td:
                out = Path(td) / "out"
                if tool == "mac":
                    out.mkdir()
                cmd = {
                    "heme": [heme, 2, arc, out, key],
                    "rust": [rust, "extract", arc, "-o", out, "--allow-large", *pw],
                    "mac": [tar, "-xf", arc, *tp, "-C", out],
                }[tool]
                row = sample(cmd)
                row["binary"] = sha(cmd[0])
                try:
                    row["digest"] = validate_output(out, expected)
                    row["verified"] = row["exit"] == 0 and row["digest"] == digest(
                        expected["files"]
                    )
                except ValueError as e:
                    row.update(verified=False, validation=str(e))
                data["readers"][tool] = row
                print(name, tool, row, flush=True)
                report.write_text(json.dumps(data, indent=2))
        if sha(arc) != data["sha256"]:
            raise ValueError("archive changed")
        data["rechecked"] = True
        report.write_text(json.dumps(data, indent=2))


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2], int(sys.argv[3]), *sys.argv[4:])
