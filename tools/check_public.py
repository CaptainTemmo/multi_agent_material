"""Check Git-visible files and staged blobs without printing their contents."""
import os
from pathlib import Path
import subprocess

from matkg.privacy import contains_credential

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def private_path(path):
    return (path.name.startswith(".env.") or path.name in {".env", "glm-queries.jsonl", "probe-calls.jsonl"}
            or "__pycache__" in path.parts or path.suffix.lower() in {".pyc", ".pdf", ".xml", ".zip"}
            or "build" in path.parts or ".work" in path.parts or ".sqlite" in path.name)


def main():
    try:
        names = git("ls-files", "--cached", "--others", "--exclude-standard", "-z")
        entries = git("ls-files", "--stage", "-z")
    except (FileNotFoundError, subprocess.CalledProcessError):
        raise SystemExit("无法读取 Git 文件清单，请在已信任的 Git 工作区运行") from None
    problems = []
    checked = staged = 0
    for name in set(names.split(b"\0")) - {b""}:
        rel = Path(os.fsdecode(name))
        path = ROOT / rel
        if not path.exists() and not path.is_symlink():
            continue
        checked += 1
        if (private_path(rel) or path.is_symlink() or not path.is_file()
                or contains_credential(path.read_bytes())):
            problems.append(("工作区", rel))
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, oid, _ = meta.split()
        rel = Path(os.fsdecode(name))
        staged += 1
        if (private_path(rel) or mode not in (b"100644", b"100755")
                or contains_credential(git("cat-file", "blob", oid.decode("ascii")))):
            problems.append(("索引", rel))
    print(f"检查 Git 可见文件 {checked} 个，索引条目 {staged} 个，需核对 {len(problems)} 项")
    for area, path in problems:
        print(area, "[文件名已隐藏]" if contains_credential(str(path)) else path)
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())
