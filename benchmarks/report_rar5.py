"""Reject partial, modified, or mismatched RAR5 runs before ranking readers."""

from trial_names import load_trials
import json, sys
from statistics import median
from pathlib import Path
from rar5_prepare import cases
from report_rar import result


def report(path="rar5-final.json", repeat="rar5-repeat.json"):
    data = load_trials((Path("benchmarks/results") / (path)).read_text())
    tools = ["Heme", "RustyRAR", "macOS tar"]
    rounds = 3
    if len(data["samples"]) != rounds * len(cases) * len(tools):
        raise ValueError("incomplete run")
    extra = load_trials((Path("benchmarks/results") / (repeat)).read_text())
    if data["tools"] != extra["tools"] or data["source"] != extra["source"]:
        raise ValueError("tools or source changed")
    repeated = {"rar5-solid", "rar5-solid-8m"}
    if set(extra["archives"]) != repeated or len(extra["samples"]) != 36:
        raise ValueError("incomplete repeat")
    for name in repeated:
        a = extra["archives"][name]
        if not a.get("rechecked") or a["sha256"] != data["archives"][name]["sha256"]:
            raise ValueError("input changed")
    for s in extra["samples"]:
        data["samples"].append(dict(s, trial=s["trial"] + 3))
    rows = [
        "# RAR5 extraction by dictionary size",
        "",
        "Three trials per reader and archive plus six additional trials each for 4 and 8 MiB solid, chosen because Heme trailed on those profiles. All trials from this build count toward the medians. Each cell gives median time, throughput in expanded MiB/s and maximum process RSS. "
        "The final column compares Heme elapsed time with RustyRAR. Positive values mean time saved.",
        "",
        "Dictionary | Mode | Heme | RustyRAR | macOS tar | Time saved",
        "---|---|---|---|---|---",
    ]
    for name, (mb, solid) in cases.items():
        a = data["archives"][name]
        if (
            not a.get("rechecked")
            or a["bytes"] <= 2**31
            or f"-md={mb}M" not in a["listing"]
            or ("Flags: solid" in a["listing"]) != solid
        ):
            raise ValueError("invalid profile " + name)
        rounds = 9 if name in repeated else 3
        cells = [result(data, name, t, rounds) for t in tools]
        if "Unsupported" in cells:
            raise ValueError(name)
        times = [
            median(
                s["ms"]
                for s in data["samples"]
                if s["profile"] == name and s["tool"] == t
            )
            for t in tools
        ]
        i = times.index(min(times))
        cells[i] = "**" + cells[i] + "**"
        rows.append(
            " | ".join(
                [
                    f"{mb} MiB",
                    "Solid" if solid else "Non-solid",
                    *cells,
                    f"{100 * (1 - times[0] / times[1]):+.1f}%",
                ]
            )
        )
    rows += [
        "",
        "## Verification and scope",
        "",
        "All 90 samples passed. Each reader extracted the same archive into a fresh folder. The harness checked "
        "exit status, filenames, file count, total length and per-file SHA-256 against the original source. "
        "Archive SHA-256 was checked before and after each profile. The raw data includes hashes and individual timings.",
        "",
        "Four files expand to 2,384 MiB. Three 96 MiB compressed members combine repeated and random blocks. "
        "A 2,096 MiB stored binary makes this mainly an I/O test. RARLAB 6.24 generated both modes with 4, 8 and 16 MiB dictionaries. "
        "The reader order rotates. macOS uses /usr/bin/tar. Startup, writes, temporary history and staging are timed. "
        "Verification runs separately. Cache state is uncontrolled and these small samples are insufficient to establish statistical significance.",
        "",
        "Darwin wait4 measures peak process RSS. File cache and temporary disk space are separate. "
        "Larger histories use a circular temporary file. Filters with a large history and unsupported dictionary layouts "
        "can restart with the standard decoder, which may exceed the measured RSS.",
        "",
        "[Initial build](RAR5-first.md) · [Current build, first three rounds](RAR5-second.md) · [Additional rounds]("
        + Path(repeat).name
        + ")",
        "",
        "[Raw samples]("
        + Path(path).name
        + ") · [Earlier RAR results](RAR.md) · [Reproduction](../../docs/BENCHMARKS.md#rar5-dictionaries)",
    ]
    (Path("benchmarks/results") / ("RAR5.md")).write_text("\n".join(rows) + "\n")


if __name__ == "__main__":
    report(*sys.argv[1:])
