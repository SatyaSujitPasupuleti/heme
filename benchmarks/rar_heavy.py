import sys
from rar_prepare import *

if __name__ == "__main__":
    src = base / "heavy"
    src.mkdir(exist_ok=True)
    paths = []
    block = random.Random(2718).randbytes(65536)
    for i in range(8):
        p = src / f"chunk{i}.dat"
        paths.append(p.name)
        with p.open("wb") as f:
            for j in range(288):
                f.write((block + bytes([j % 256]) * 65536) * 8)
    (base / "heavy.json").write_text(
        json.dumps(
            dict(files=manifest(src), size=sum(p.stat().st_size for p in src.iterdir()))
        )
    )
    if "--source-only" in sys.argv:
        sys.exit(0)
    archive = base / "rar5-solid-heavy.rar"
    if archive.exists():
        raise RuntimeError(archive)
    subprocess.run(
        [rar, "a", "-cfg-", "-idq", "-ma5", "-m1", "-md4m", "-s", archive, *paths],
        cwd=src,
        check=True,
    )
    subprocess.run([rar, "t", "-cfg-", "-idq", archive], check=True)
