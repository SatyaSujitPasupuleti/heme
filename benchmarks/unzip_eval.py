"""Darwin CLI extraction comparisons. Generate trusted fixtures once per suite."""

import argparse, json, tempfile, zipfile
from pathlib import Path
from measure import measure, hash_stream
from fixtures import create_source
from unzip_checks import manifest, digest, validate_zip, validate_output

profiles = [
    "original",
    "mixed",
    "large",
    "small",
    "tiny10k",
    "binary",
    "gib",
    "zip64",
    "changing",
]
tools = {
    "Heme": Path("Heme.app/Contents/MacOS/Heme").resolve(),
    "before": Path("experiments/before-unzip").resolve(),
    "RustyRAR": Path("reference/target/release/rustyrar").resolve(),
    "ditto": Path("/usr/bin/ditto"),
}
parser = argparse.ArgumentParser()
parser.add_argument("--profiles", nargs="+", default=profiles, choices=profiles)
parser.add_argument("--tools", nargs="+", default=["Heme", "RustyRAR", "ditto"])
parser.add_argument("--runs", type=int, default=3)
parser.add_argument("--output", default="unzip-results.json")
parser.add_argument("--prepare", action="store_true")
parser.add_argument("--cache", type=Path)
parser.add_argument(
    "--baseline", type=Path, help="Prior Heme executable for the before trials"
)
args = parser.parse_args()
if args.baseline:
    tools["before"] = args.baseline.resolve()
if args.runs < 1:
    parser.error("--runs must be positive")


def fixture(cache, name):
    archive = cache / (name + ".zip")
    meta = cache / (name + ".json")
    if not meta.exists():
        with tempfile.TemporaryDirectory(dir=cache) as d:
            src = create_source(Path(d), name if name != "tiny10k" else "small")
            if name == "tiny10k":
                for i in range(2000, 10000):
                    (src / f"item {i}.txt").write_text(str(i) * 128)
            files = sorted(src.iterdir())
            with zipfile.ZipFile(
                archive,
                "w",
                zipfile.ZIP_STORED if name == "binary" else zipfile.ZIP_DEFLATED,
            ) as z:
                for p in files:
                    z.write(p, p.name)
            with archive.open("rb") as stream:
                archive_hash = hash_stream(stream)
            meta.write_text(
                json.dumps(
                    dict(
                        files=manifest(src),
                        size=sum(p.stat().st_size for p in files),
                        sha=archive_hash,
                    )
                )
            )
    data = json.loads(meta.read_text())
    with archive.open("rb") as stream:
        if hash_stream(stream) != data["sha"]:
            raise ValueError("fixture mismatch")
    data["source_manifest"] = digest(data["files"])
    data["zip_manifest"] = validate_zip(archive, data)
    return archive, data


def run(cache):
    for name in args.profiles:
        archive, data = fixture(cache, name)
        print(name, "ready", flush=True)
        if args.prepare:
            continue
        for n in range(args.runs):
            for j in range(len(args.tools)):
                tool = args.tools[(n + j) % len(args.tools)]
                with tempfile.TemporaryDirectory() as d:
                    out = Path(d).resolve() / "extracted"
                    cmd = [tools[tool]] + {
                        "RustyRAR": ["extract", archive, "-o", out],
                        "ditto": ["-x", "-k", archive, out],
                    }.get(tool, [2, archive, out])
                    if tool == "RustyRAR" and name in ["zip64", "changing"]:
                        cmd.append("--allow-large")
                    row = dict(
                        profile=name,
                        round=n + 1,
                        tool=tool,
                        source_bytes=data["size"],
                        archive_bytes=archive.stat().st_size,
                        entries=len(data["files"]),
                        sha=data["sha"],
                        source_manifest=data["source_manifest"],
                        zip_manifest=data["zip_manifest"],
                        allow_large="--allow-large" in cmd,
                    )
                    proc, row["ms"], row["rss_bytes"] = measure(cmd)
                    try:
                        if proc.returncode:
                            raise ValueError(
                                proc.stderr.decode(errors="replace")[-350:]
                            )
                        row["output_manifest"] = validate_output(out, data)
                        with archive.open("rb") as f:
                            if hash_stream(f) != data["sha"]:
                                raise ValueError("input ZIP changed")
                        if (
                            len(
                                {
                                    row[k]
                                    for k in (
                                        "source_manifest",
                                        "zip_manifest",
                                        "output_manifest",
                                    )
                                }
                            )
                            != 1
                        ):
                            raise ValueError("cross-check mismatch")
                        row["verified"] = True
                    except Exception as e:
                        row["error"] = str(e)
                    records.append(row)
                    print(
                        name,
                        tool,
                        n + 1,
                        round(row["ms"], 1),
                        round(row["rss_bytes"] / 2**20, 2),
                        row.get("error", ""),
                        flush=True,
                    )
                    (Path("benchmarks/results") / (args.output)).write_text(
                        json.dumps(records, indent=2)
                    )


records = []
if args.cache:
    args.cache.mkdir(exist_ok=True)
    run(args.cache.resolve())
else:
    with tempfile.TemporaryDirectory() as d:
        run(Path(d).resolve())
if any(
    "error" in r or (r["tool"] == "Heme" and r["rss_bytes"] >= 20 * 2**20)
    for r in records
):
    raise SystemExit("verification or RSS gate failed")
