"""Block accidental publication of local artifacts and common secret formats."""

from pathlib import Path
import re
import subprocess
import sys


def git(*args):
    return subprocess.check_output(["git", *args])


for role in ("AUTHOR", "COMMITTER"):
    identity = git("var", f"GIT_{role}_IDENT")
    if not re.search(rb"<[^<>\s]+@users\.noreply\.github\.com>", identity):
        sys.exit(f"Use your GitHub no-reply email for the Git {role.lower()}.")

sensitive = re.compile(
    rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|github_pat_[\w]{25,}|gh[pousr]_[\w]{25,}"
    rb"|sk-[\w-]{30,}|AKIA[A-Z0-9]{16}|/(?:Users|home)/[^/\s]+/"
)
email = re.compile(rb"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b")
blocked = []
paths = (
    git("ls-files", "-z")
    if "--all" in sys.argv
    else git("diff", "--cached", "--name-only", "--diff-filter=ACMRT", "-z")
)
for raw in paths.split(b"\0"):
    if not raw:
        continue
    name = raw.decode("utf-8", "surrogateescape")
    if git("ls-files", "--stage", "--", name).startswith(b"160000 "):
        continue
    path = Path(name)
    data = git("show", ":" + name)
    if (
        path.parts[0] in {"experiments", "reference", ".cargo", ".blood", ".rustup"}
        or name.startswith("benchmarks/results/")
        or path.name.startswith(".env")
        or path.suffix.lower()
        in {".zip", ".rar", ".7z", ".log", ".pem", ".key", ".p12"}
        or b"\0" in data
        or sensitive.search(data)
        or sensitive.search(raw)
        or (path.parts[0] != "vendor" and email.search(data))
    ):
        blocked.append(name)
if blocked:
    sys.exit("Review staged private data or generated files:\n" + "\n".join(blocked))
