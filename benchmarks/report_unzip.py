"""Reject incomplete, unverified or noncomparable cross-tool results."""

from trial_names import load_trials
import argparse, json, statistics
from pathlib import Path

labels = {
    "original": "Original ZIP",
    "mixed": "Medium mix",
    "large": "Large files + text",
    "small": "2,000 small files",
    "tiny10k": "10,000 small files",
    "binary": "2.25 GiB stored",
    "gib": "2.25 GiB mixed",
    "zip64": "4.06 GiB repeating",
    "changing": "4.06 GiB changing",
}
tools = ["Heme", "RustyRAR", "ditto"]
parser = argparse.ArgumentParser()
parser.add_argument(
    "files",
    nargs="*",
    default=[
        "unzip-main.json",
        "unzip-tuned.json",
        "unzip-independent.json",
        "unzip-wide.json",
        "unzip-overlap.json",
    ],
)
args = parser.parse_args()
rows = {}
history = []
for name in args.files:
    trials = load_trials((Path("benchmarks/results") / (name)).read_text())
    if not trials or any(
        not r.get("verified")
        or r.get("error")
        or not (r["source_manifest"] == r["zip_manifest"] == r["output_manifest"])
        for r in trials
    ):
        raise ValueError("unverified trials in " + name)
    history.extend(trials)
    for profile in {r["profile"] for r in trials}:
        digests = {
            (r["sha"], r["source_manifest"]) for r in history if r["profile"] == profile
        }
        if len(digests) != 1:
            raise ValueError("inconsistent fixture across iterations")
        rows[profile] = [r for r in trials if r["profile"] == profile]
        for r in rows[profile]:
            r["run_file"] = name
report = [
    "# ZIP extraction on Apple silicon",
    "",
    "Each cell shows median elapsed milliseconds / highest peak resident MiB. Lower is better. The fastest median is bold.",
    "",
    "Workload | Heme | RustyRAR | macOS ditto | Runs per tool",
    "---|---:|---:|---:|---:",
]
proof = {}
losses = []
for name, label in labels.items():
    group = rows[name]
    if set(r["tool"] for r in group) != set(tools):
        raise ValueError(name + " missing comparator")
    results = []
    counts = set()
    for tool in tools:
        subset = [r for r in group if r["tool"] == tool]
        rounds = sorted(r["round"] for r in subset)
        if rounds != list(range(1, len(subset) + 1)) or len(subset) < 3:
            raise ValueError("incomplete trials")
        counts.add(len(subset))
        results.append(
            (
                statistics.median(r["ms"] for r in subset),
                max(r["rss_bytes"] for r in subset) / 2**20,
            )
        )
    if len(counts) != 1:
        raise ValueError("unbalanced comparison")
    for k in (
        "sha",
        "source_manifest",
        "zip_manifest",
        "output_manifest",
        "source_bytes",
        "archive_bytes",
        "entries",
    ):
        if len({r[k] for r in group}) != 1:
            raise ValueError("different " + k + " on " + name)
    if any(
        not r.get("verified")
        or "error" in r
        or not (r["source_manifest"] == r["zip_manifest"] == r["output_manifest"])
        for r in group
    ):
        raise ValueError("verification failed for " + name)
    if results[0][1] >= 20:
        raise ValueError("RSS gate failed for " + name)
    fastest = min(ms for ms, rss in results)
    if results[0][0] >= min(ms for ms, rss in results[1:]):
        losses.append(label)
    cells = [
        f"{'**' if ms == fastest else ''}{ms:,.1f}{'**' if ms == fastest else ''} / {rss:.2f}"
        for ms, rss in results
    ]
    report.append(" | ".join([label, *cells, str(counts.pop())]))
    proof[name] = {
        k: group[0][k]
        for k in [
            "sha",
            "source_manifest",
            "zip_manifest",
            "output_manifest",
            "source_bytes",
            "archive_bytes",
            "entries",
            "run_file",
        ]
    }
    proof[name]["verified_trials"] = len(group)
    proof[name]["tools"] = {}
    for tool in tools:
        subset = [r for r in group if r["tool"] == tool]
        proof[name]["tools"][tool] = dict(
            trials=len(subset),
            median_ms=statistics.median(r["ms"] for r in subset),
            max_peak_rss_bytes=max(r["rss_bytes"] for r in subset),
            manifest=subset[0]["output_manifest"],
        )
allrows = [r for g in rows.values() for r in g]
peak = max(r["rss_bytes"] for r in allrows if r["tool"] == "Heme") / 2**20
report += [
    "",
    f"Heme recorded the lowest median on {len(labels) - len(losses)} of {len(labels)} workloads. Its highest measured CLI peak was {peak:.2f} MiB.",
]
if losses:
    report += [
        "",
        "Workloads still behind at least one comparator include "
        + ", ".join(losses)
        + ".",
    ]
report += [
    "",
    "## Data checks",
    "",
    f"All {len(allrows)} timed outputs matched the generated source data. The [verification record](unzip-proof.json) lists SHA-256 digests of the ZIP and canonical file manifests, entry counts and byte totals. Each source manifest maps relative paths to file SHA-256 digests.",
    "",
    "Python independently read every ZIP member to EOF and validated its CRC, membership, byte count and content against the source. The harness rejected duplicate names, links and extra, missing or modified files. It rehashed the input after each tool ran and compared all three tools’ outputs. Verification took place outside the timer.",
    "",
    "These are local synthetic fixtures with flat file trees. The checks cover file paths and bytes. They do not certify origin, metadata preservation, arbitrary third-party ZIPs or general archive safety.",
    "",
    "## Method",
    "",
    "Tool order rotated each round. Wall time includes process launch and writing files, without forced disk flush or cold-cache control. Peak RSS comes from macOS wait4 for each CLI process. GUI, Python verifier and filesystem cache memory are excluded. Small timing differences can reflect disk activity.",
    "",
    "RustyRAR was built in release mode at 5b1c36f. For the two generated ZIP64 fixtures RustyRAR used --allow-large to permit the known compression ratios. macOS used /usr/bin/ditto -x -k. Python supplied identical Deflate ZIPs except the stored binary fixture. The changing ZIP64 fixture replaces eight bytes every 4 KiB.",
    "",
    "Raw results: " + ", ".join(f"[{f}]({f})" for f in args.files) + ".",
]
if len(args.files) > 1:
    report += [
        "",
        "## Tuning history",
        "",
        "The table above uses the most recent full three-tool comparison for each workload. The first pass covered all nine. The next two passes compared 2.25 GiB workloads after changing their I/O paths. The last two comparisons covered only the stored archive with four 2 MiB buffers and six rounds. The final version overlaps CRC computation and writes. Its absolute median was slightly slower than in the previous comparison, and comparator timings changed too. The lead does not establish that overlap alone improved speed. Other workloads retained their original decoder and scheduling policy. Timing varies with file cache and disk activity.",
        "",
        "Trial file | Stored ZIP median, ms | Mixed ZIP median, ms",
        "---|---:|---:",
    ]
    for file in args.files:
        cells = [f"[{file}]({file})"]
        for p in ["binary", "gib"]:
            times = [
                r["ms"]
                for r in history
                if r["run_file"] == file and r["profile"] == p and r["tool"] == "Heme"
            ]
            cells.append(f"{statistics.median(times):,.1f}" if times else "—")
        report.append(" | ".join(cells))
    report += [
        "",
        f"All {len(history)} outputs across the runs listed above passed the source and ZIP checks. Each repeated workload used the same archive SHA-256.",
    ]
(Path("benchmarks/results") / ("UNZIP.md")).write_text("\n".join(report) + "\n")
(Path("benchmarks/results") / ("unzip-proof.json")).write_text(
    json.dumps(proof, indent=2) + "\n"
)
