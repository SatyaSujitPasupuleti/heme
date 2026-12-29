import sys
from pathlib import Path
import random, subprocess, json
from unzip_checks import manifest

base = Path("experiments/rar-fixtures").resolve()
rar = base.parent / "rar/rar"
profiles = ["rar4", "rar5", "rar4-solid", "rar5-solid"]
if __name__ == "__main__":
    src = base / "source"
    src.mkdir(parents=True, exist_ok=True)
    rng = random.Random(420)
    paths = []
    for i, ext in enumerate(["log", "csv", "txt", "bin"]):
        p = src / f"{i}.{ext}"
        paths.append(p.name)
        with p.open("wb") as f:
            for j in range(2096 if i == 3 else 96):
                f.write(
                    rng.randbytes(1048576)
                    if i == 3
                    else (rng.randbytes(65536) + bytes([65 + i]) * 65536) * 8
                )
    (base / "source.json").write_text(
        json.dumps(
            dict(files=manifest(src), size=sum(p.stat().st_size for p in src.iterdir()))
        )
    )
    if "--source-only" in sys.argv:
        sys.exit(0)
    for name in profiles:
        a = base / (name + ".rar")
        tmp = base / (name + ".part.rar")
        if tmp.exists():
            raise RuntimeError(tmp)
        subprocess.run(
            [
                rar,
                "a",
                "-cfg-",
                "-idq",
                "-ma" + name[3],
                "-m1",
                "-md4m",
                "-msbin",
                "-ds",
                "-s" if "-" in name else "-s-",
                tmp,
                *paths,
            ],
            cwd=src,
            check=True,
        )
        subprocess.run([rar, "t", "-cfg-", "-idq", tmp], check=True)
        tmp.replace(a)
        print(name, a.stat().st_size, flush=True)
