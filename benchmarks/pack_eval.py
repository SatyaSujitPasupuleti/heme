"""Compare packers on identical inputs. Keep test data only within the temp directory."""

import argparse, json, tempfile, zipfile, platform
from pathlib import Path
from measure import measure, hash_stream
from fixtures import create_source

parser = argparse.ArgumentParser()
parser.add_argument("--runs", type=int, default=3)
parser.add_argument("--tools", nargs="+", default=["Heme", "RustyRAR", "ditto"])
parser.add_argument("--profiles", nargs="+", default=["zip64", "gib", "binary"])
parser.add_argument("--output", default="pack-trials.json")
parser.add_argument(
    "--baseline", type=Path, help="Prior Heme executable for the before trials"
)
args = parser.parse_args()
tools = {
    "before": Path("experiments/before20").resolve(),
    "Heme": Path("Heme.app/Contents/MacOS/Heme").resolve(),
    "RustyRAR": Path("reference/target/release/rustyrar").resolve(),
    "ditto": Path("/usr/bin/ditto"),
}
if args.baseline:
    tools["before"] = args.baseline.resolve()
records = []
for profile in args.profiles:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        src = create_source(root, profile)
        expected = {}
        paths = sorted(src.iterdir())
        for p in paths:
            with p.open("rb") as f:
                expected["sample/" + p.name] = hash_stream(f)
        size = sum(p.stat().st_size for p in paths)
        for n in range(args.runs):
            for i in range(len(args.tools)):
                tool = args.tools[(i + n) % len(args.tools)]
                out = root / "output.zip"
                cmd = [tools[tool]] + (
                    {
                        "RustyRAR": ["create", out, src],
                        "ditto": ["-c", "-k", "--norsrc", "--keepParent", src, out],
                    }.get(tool, [3, src, out])
                )
                row = dict(
                    profile=profile,
                    round=n + 1,
                    tool=tool,
                    source_bytes=size,
                    os=platform.mac_ver()[0],
                )
                proc, row["ms"], row["rss_bytes"] = measure(cmd)
                try:
                    if proc.returncode:
                        raise ValueError(proc.stderr.decode(errors="replace")[-300:])
                    row["bytes"] = out.stat().st_size
                    got = {}
                    with zipfile.ZipFile(out) as z:
                        for p in z.infolist():
                            if p.is_dir():
                                continue
                            if p.filename in got:
                                raise ValueError("duplicate member")
                            with z.open(p) as f:
                                got[p.filename] = hash_stream(f)
                    if got != expected:
                        raise ValueError("content mismatch")
                except Exception as e:
                    row["error"] = str(e)
                finally:
                    out.unlink(missing_ok=True)
                records.append(row)
                print(
                    profile,
                    tool,
                    n + 1,
                    round(row["ms"]),
                    round(row["rss_bytes"] / 2**20, 2),
                    row.get("bytes"),
                    row.get("error", ""),
                    flush=True,
                )
                (Path("benchmarks/results") / (args.output)).write_text(
                    json.dumps(records, indent=2)
                )
if any("error" in r for r in records):
    raise SystemExit(1)
if any(r["tool"] == "Heme" and r["rss_bytes"] >= 20 * 2**20 for r in records):
    raise SystemExit("Heme pack RSS reached 20 MiB")
