from rar_prepare import base, rar, subprocess

sizes = (4, 8, 16)
cases = {
    ("rar5" + suffix + ("" if mb == 4 else f"-{mb}m")): (mb, solid)
    for mb in sizes
    for suffix, solid in [("", False), ("-solid", True)]
}
if __name__ == "__main__":
    for name, (mb, solid) in cases.items():
        a = base / (name + ".rar")
        if a.exists():
            continue
        tmp = base / (name + ".tmp.rar")
        if tmp.exists():
            raise RuntimeError(tmp)
        subprocess.run(
            [
                rar,
                "a",
                "-cfg-",
                "-idq",
                "-ma5",
                "-m1",
                f"-md{mb}m",
                "-msbin",
                "-ds",
                "-s" if solid else "-s-",
                tmp,
                "0.log",
                "1.csv",
                "2.txt",
                "3.bin",
            ],
            cwd=base / "source",
            check=True,
        )
        subprocess.run([rar, "t", "-cfg-", "-idq", tmp], check=True)
        tmp.replace(a)
        print(name, flush=True)
