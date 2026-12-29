"""Run on macOS after rar_prepare.py. Every sample uses a fresh destination."""

import json, sys, tempfile, subprocess
from pathlib import Path
from rar_prepare import base, profiles, rar
from measure import measure, hash_stream
from unzip_checks import validate_output, digest, manifest

app = Path("Heme.app/Contents/MacOS/Heme").resolve()
rust = Path("reference/target/release/rustyrar").resolve()


def sha(path):
    with path.open("rb") as f:
        return hash_stream(f)


def run(tag, rounds, rar5=False, only=None):
    from rar5_prepare import cases

    report = {
        "samples": [],
        "archives": {},
        "tools": {str(p): sha(p) for p in (app, rust, Path("/usr/bin/tar"))},
    }
    source = json.loads((base / "source.json").read_text())
    if manifest(base / "source") != source["files"]:
        raise ValueError("source changed")
    report["source"] = source
    for name in only or list(cases) if rar5 else profiles + ["rar5-solid-heavy"]:
        heavy = name.endswith("heavy")
        if heavy:
            source = json.loads((base / "heavy.json").read_text())
            if manifest(base / "heavy") != source["files"]:
                raise ValueError("heavy source changed")
            report["heavy"] = source
        archive = base / (name + ".rar")
        details = subprocess.check_output([rar, "lt", "-cfg-", archive], text=True)
        if (
            "Details: RAR " + name[3] not in details
            or ("Flags: solid" in details) != ("solid" in name)
            or (not heavy and archive.stat().st_size <= 2**31)
        ):
            raise ValueError("unexpected profile " + name)
        if rar5 and f"-md={cases[name][0]}M" not in details:
            raise ValueError("wrong dictionary")
        report["archives"][name] = dict(
            bytes=archive.stat().st_size, sha256=sha(archive), listing=details
        )
        for i in range(rounds):
            tools = ["Heme", "RustyRAR", "macOS tar"]
            for tool in tools[i % 3 :] + tools[: i % 3]:
                with tempfile.TemporaryDirectory(dir=base) as td:
                    d = Path(td) / "output"
                    if tool == "macOS tar":
                        d.mkdir()
                    cmd = {
                        "Heme": [app, 2, archive, d],
                        "RustyRAR": [rust, "extract", archive, "-o", d]
                        + (["--allow-large"] if heavy else []),
                        "macOS tar": ["/usr/bin/tar", "-xf", archive, "-C", d],
                    }[tool]
                    p, ms, rss = measure(cmd)
                    row = dict(
                        profile=name,
                        trial=i + 1,
                        tool=tool,
                        ms=ms,
                        rss=rss,
                        exit=p.returncode,
                        verified=False,
                    )
                    try:
                        row["digest"] = validate_output(d, source)
                        row["verified"] = p.returncode == 0 and row["digest"] == digest(
                            source["files"]
                        )
                    except ValueError as e:
                        row["error"] = str(e)
                    if not row["verified"]:
                        row["log"] = p.stderr.decode(errors="replace")[-400:]
                    print(
                        name,
                        tool,
                        round(ms),
                        round(rss / 2**20, 2),
                        row["verified"],
                        row.get("log", "")[-150:],
                        flush=True,
                    )
                    report["samples"].append(row)
                    (Path("benchmarks/results") / (tag + ".json")).write_text(
                        json.dumps(report, indent=2)
                    )
        if sha(archive) != report["archives"][name]["sha256"]:
            raise ValueError("archive changed")
        report["archives"][name]["rechecked"] = True
        (Path("benchmarks/results") / (tag + ".json")).write_text(
            json.dumps(report, indent=2)
        )


if __name__ == "__main__":
    only = ["rar5-solid", "rar5-solid-8m"] if "--solid-repeat" in sys.argv else None
    run(sys.argv[1], int(sys.argv[2]), "--rar5" in sys.argv or bool(only), only)
