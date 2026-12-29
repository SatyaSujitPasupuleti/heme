import gzip, random


def create_source(root, profile):
    src = root / "sample"
    src.mkdir()
    rng = random.Random(42)
    big = profile in ("gib", "binary", "zip64", "changing")
    if big:
        # Deterministic fixtures generated incrementally, never resident in full.
        log = b'{"id":12345,"status":"confirmed","source":"local"}\n'
        csv = b"".join(f"{j},{j % 41},region-{j % 7}\n".encode() for j in range(1024))
        for i in range(1 if profile in ("zip64", "changing") else 8):
            unit = [log, csv, b"\0", log][i % 4]
            block = (unit * ((1 << 20) // len(unit) + 1))[: 1 << 20]
            with (src / f"payload-{i}.bin").open("wb") as f:
                for j in range(4160 if profile in ("zip64", "changing") else 288):
                    if profile == "changing":
                        # Unique record IDs every 4 KiB prevent exact section reuse.
                        page = bytearray(block)
                        for k in range(256):
                            page[k * 4096 : k * 4096 + 8] = (
                                f"{256 * j + k:08x}".encode()
                            )
                        f.write(page)
                    elif profile == "binary" or (profile == "gib" and i == 3):
                        f.write(rng.randbytes(1 << 20))
                    else:
                        f.write(block)
    elif profile == "mixed":
        for i in range(4):
            (src / f"photo{i}.bin").write_bytes(rng.randbytes(8 << 20))
            (src / f"backup{i}.gz").write_bytes(
                gzip.compress(rng.randbytes(4 << 20), mtime=0)
            )
            (src / f"events{i}.json").write_bytes(
                (b'{"status":"ok","name":"item","value":1234}\n') * 300000
            )
            (src / f"table{i}.csv").write_bytes(
                b"".join(
                    f"{j},{j % 259},item-{j % 399}\n".encode() for j in range(400000)
                )
            )
    elif profile == "large":
        (src / "single.dat").write_bytes(rng.randbytes(64 << 20))
        (src / "large.log").write_bytes(b"foldglass archive test\n" * 3000000)
    elif profile == "original":
        (src / "random.bin").write_bytes(rng.randbytes(4 * 1024**2))
        (src / "logs.txt").write_bytes(b"foldglass archive test\n" * 400000)
    elif profile != "small":
        raise ValueError(profile)
    for i in range(0 if profile == "changing" else 2000 if profile == "small" else 150):
        (src / f"item {i}.txt").write_text(str(i) * 512)
    return src
