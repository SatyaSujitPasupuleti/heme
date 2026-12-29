"""Checks run outside timed regions. Fixtures are flat, regular files only."""

import hashlib, json, stat, zipfile
from measure import hash_stream


def digest(entries):
    raw = json.dumps(
        entries, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(raw).hexdigest()


def manifest(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("invalid output directory")
    result = {}
    for p in root.iterdir():
        if p.is_symlink() or not p.is_file():
            raise ValueError(f"unexpected entry {p.name}")
        with p.open("rb") as f:
            result[p.name] = hash_stream(f)
    return result


def validate_zip(archive, source):
    paths = {}
    size = 0
    with zipfile.ZipFile(archive) as z:
        for p in z.infolist():
            name = p.filename
            if name in paths:
                raise ValueError(f"duplicate ZIP member {name}")
            if name not in source["files"] or stat.S_ISLNK(p.external_attr >> 16):
                raise ValueError(f"unexpected ZIP member {name}")
            # Reading to EOF makes Python check ZIP CRC independently of each reader.
            with z.open(p) as f:
                paths[name] = hash_stream(f)
            size += p.file_size
    if paths != source["files"] or size != source["size"]:
        raise ValueError("archive differs from original source")
    return digest(paths)


def validate_output(root, source):
    got = manifest(root)
    if got != source["files"]:
        raise ValueError("output paths or contents differ from source")
    if sum(p.stat().st_size for p in root.iterdir()) != source["size"]:
        raise ValueError("output length mismatch")
    return digest(got)
