"""Check the complete matrix and regenerate the measured tables."""

from pathlib import Path
import json, sys
from unzip_checks import digest

root = Path(__file__).resolve().parent / "results"
proof = root / "seven-proof.json"
names = ["heme-0-checked", "heme-1-checked", "rust-0-ref", "rust-1-ref", "mac-0-lz"]
cases = [p + "-" + s for p in ("source", "heavy") for s in names] + [
    "source-mac-0-ref",
    "source-mac-1-ref",
]
collect = "--collect" in sys.argv
data = (
    {n: json.loads((root / (n + ".json")).read_text()) for n in cases}
    if collect
    else json.loads(proof.read_text())
)
binary = data[cases[0]]["binary"]
tools = ["heme", "rust", "mac"]
mib = 2**20


def measure(r):
    return f"{r['ms'] / 1000:.2f} / {r['rss'] / mib:.2f}"


def require(ok):
    if not ok:
        raise ValueError(name)


lines = []
for name in cases:
    d = data[name]
    profile, writer, lock, tag = name.split("-")
    require((d["profile"], d["writer"], d["locked"]) == (profile, writer, int(lock)))
    require(d["source"] == data[profile + "-heme-0-checked"]["source"])
    if writer == "mac" and lock == "1":
        require(d["pack"]["exit"] and "Undefined option" in d["pack"]["error"])
        continue
    require(
        d["rechecked"] and not d["pack"]["exit"] and set(d["readers"]) == set(tools)
    )
    if writer == "heme":
        require(d["binary"] == binary and d["pack"]["rss"] < 20 * mib)
    label = {
        "heme": "Heme",
        "rust": "RustyRAR",
        "mac": "macOS LZMA2" if tag == "lz" else "macOS Deflate",
    }[writer]
    row = [
        "Mixed" if profile == "source" else "Repetitive",
        label,
        "Yes" if int(lock) else "No",
        f"{d['size'] / mib:.2f}",
        measure(d["pack"]),
    ]
    for tool in tools:
        r = d["readers"][tool]
        if tool == "heme":
            require(r["binary"] == binary and r["rss"] < 20 * mib)
        if r["exit"]:
            expected_failure = (
                tool == "mac" and (writer == "rust" or lock == "1")
            ) or (tool == "rust" and writer == "mac" and tag == "ref")
            require(not r["verified"] and expected_failure)
            error = r["error"]
            row.append(
                next(
                    (
                        v
                        for k, v in [
                            ("encrypted", "No AES"),
                            ("Malformed", "Rejected"),
                            ("UnsupportedCompression", "No codec"),
                        ]
                        if k in error
                    ),
                    "Failed",
                )
            )
        else:
            require(r["verified"] and r["digest"] == digest(d["source"]["files"]))
            row.append(measure(r))
    lines.append("| " + " | ".join(row) + " |")
if collect:
    proof.write_text(json.dumps(data, indent=2) + "\n")
print("\n".join(lines))
