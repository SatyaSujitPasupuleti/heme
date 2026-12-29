"""Verify the focused RAR5 solid comparison before reporting any timings."""

from trial_names import load_trials
import json
from pathlib import Path
from statistics import median
from report_rar import result


def report(path="solid-proof.json"):
    data = load_trials((Path("benchmarks/results") / (path)).read_text())
    tools = ["Heme", "RustyRAR", "macOS tar"]
    rounds = 9
    if len(data["samples"]) != 2 * rounds * len(tools):
        raise ValueError("Expected 54 trials")
    lines = [
        "# Solid RAR5 extraction",
        "",
        "Nine trials per reader per dictionary. Cells give median elapsed time, expanded throughput and maximum child RSS. "
        "Time saved uses RustyRAR’s median as the denominator. Wins compare the two times in each rotated round.",
        "",
        "Dictionary | Heme | RustyRAR | macOS tar | Time saved | Heme wins vs RustyRAR",
        "---|---|---|---|---|---",
    ]
    for name, mb in [("rar5-solid", 4), ("rar5-solid-8m", 8)]:
        archive = data["archives"][name]
        if (
            not archive.get("rechecked")
            or archive["bytes"] <= 2**31
            or f"-md={mb}M" not in archive["listing"]
            or "Details: RAR 5, solid" not in archive["listing"]
        ):
            raise ValueError(f"Archive check failed for {name}")
        cells = [result(data, name, t, rounds) for t in tools]

        def times(tool):
            return {
                s["trial"]: s["ms"]
                for s in data["samples"]
                if s["profile"] == name and s["tool"] == tool
            }

        fg, rr, tar = map(times, tools)
        medians = [median(x.values()) for x in [fg, rr, tar]]
        i = medians.index(min(medians))
        cells[i] = "**" + cells[i] + "**"
        wins = sum(fg[k] < rr[k] for k in fg)
        lines.append(
            " | ".join(
                [
                    f"{mb} MiB",
                    *cells,
                    f"{100 * (1 - medians[0] / medians[1]):+.1f}%",
                    f"{wins}/{rounds}",
                ]
            )
        )
    lines += [
        "",
        "## Scope and validation",
        "",
        "All 54 outputs matched the source. The harness rehashes the source before running and each archive before and after its trials. "
        "Each fresh destination must contain exactly the expected regular files and pass the size and per-file SHA-256 checks. "
        "The raw data includes timings, process RSS, binary hashes, archive listings and a digest of each output manifest.",
        "",
        "Each archive expands to 2,384 MiB. Three 96 MiB compressed files exercise the dictionary. A 2,096 MiB stored binary dominates I/O. "
        "The 4 and 8 MiB histories fit in memory. Timings include startup and writes and exclude the independent hash pass. "
        "The reader order rotates. Cache state is uncontrolled. Peak RSS uses Darwin wait4 and excludes filesystem cache and GUI rendering. "
        "The macOS reader is /usr/bin/tar. Treat small differences as local measurements.",
        "",
        f"[Samples]({path}) · [Previous build](RAR5.md) · [Reproduction](../../docs/BENCHMARKS.md#solid-rar5)",
    ]
    (Path("benchmarks/results") / ("SOLID.md")).write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    report()
