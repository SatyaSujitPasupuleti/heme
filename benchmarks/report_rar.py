"""Recompute verification gates, speed and high-water memory from raw samples."""

from trial_names import load_trials
import json, statistics
from pathlib import Path
from rar_prepare import profiles
from unzip_checks import digest


def result(data, name, tool, rounds):
    rows = [r for r in data["samples"] if (r["profile"], r["tool"]) == (name, tool)]
    if sorted(r["trial"] for r in rows) != list(range(1, rounds + 1)):
        raise ValueError(f"incomplete trials for {name} {tool}")
    source = data["heavy" if name.endswith("heavy") else "source"]
    if any(
        not r["verified"] or r["exit"] or r.get("digest") != digest(source["files"])
        for r in rows
    ):
        if (
            (tool == "macOS tar" or (rounds == 1 and tool == "Heme"))
            and name == "rar4-solid"
            and all(
                r["exit"] and "solid archive support unavailable" in r.get("log", "")
                for r in rows
            )
        ):
            return "Unsupported"
        raise ValueError(f"unverified output for {name} {tool}")
    peak = max(r["rss"] for r in rows) / 2**20
    if tool == "Heme" and rounds > 1 and peak >= 20:
        raise ValueError(f"RSS budget exceeded for {name}")
    seconds = statistics.median(r["ms"] for r in rows) / 1000
    return f"{seconds:.2f} s · {source['size'] / 2**20 / seconds:.0f} MiB/s · {peak:.2f} MiB"


def render():
    data = load_trials((Path("benchmarks/results") / ("rar-proof.json")).read_text())
    before = load_trials((Path("benchmarks/results") / ("rar-before.json")).read_text())
    lines = [
        "# RAR extraction on Apple silicon",
        "",
        "Each cell gives median elapsed time, throughput in expanded MiB/s and maximum process RSS. "
        "Three trials per reader rotate the starting order. The last column shows a single exploratory run with the previous Heme reader.",
        "",
        "Profile | Heme | RustyRAR 0.3.1 | macOS tar | Previous Heme",
        "---|---|---|---|---",
    ]
    for name in profiles + ["rar5-solid-heavy"]:
        a = data["archives"][name]
        same_input = (
            name in profiles and before["archives"][name]["sha256"] == a["sha256"]
        )
        cells = [result(data, name, t, 3) for t in ["Heme", "RustyRAR", "macOS tar"]]
        cells.append(result(before, name, "Heme", 1) if same_input else "—")
        lines.append(" | ".join([name, *cells]))
    lines += [
        "",
        "## How to interpret the results",
        "",
        "The four mixed archives are each 2.06–2.07 GiB on disk and expand to 2,384 MiB. "
        "Three compressed 96 MiB files contain synthetic repeated and random blocks. "
        "A 2,096 MiB stored binary dominates the I/O. The separate solid RAR5 decode test expands "
        f"{data['archives']['rar5-solid-heavy']['bytes']:,} compressed bytes into eight 288 MiB files. "
        "RustyRAR uses --allow-large only for this generated high-ratio workload.",
        "",
        "RARLAB 6.24 created and tested all archives with a 4 MiB dictionary. Larger dictionaries, "
        "other compression methods and GUI memory are outside this measurement. "
        "macOS means /usr/bin/tar (bsdtar 3.5.3, libarchive 3.7.4). "
        "It rejected solid RAR4, so that row has only two verified readers.",
        "",
        "Each invocation includes startup and extraction into a fresh destination. macOS wait4 measures "
        "peak child RSS. The harness checks archive SHA-256 before and after each profile. "
        "Outside the timer it compares every filename, file SHA-256 and total length against the original "
        "source and rejects links, extra entries and nonzero exits. The sample digest hashes the sorted "
        "filename-to-SHA-256 map. Cache state is uncontrolled. Three runs show local variation only.",
        "",
        "[Samples and hashes](rar-proof.json) · [Baseline](rar-before.json) · [Reproduction](../../docs/BENCHMARKS.md#rar-extraction)",
    ]
    (Path("benchmarks/results") / ("RAR.md")).write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    render()
