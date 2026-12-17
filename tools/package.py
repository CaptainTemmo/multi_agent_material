"""Create a source-only archive and replay it in a fresh, cache-free directory."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))
from matkg.privacy import contains_credential
from matkg.db import BUILD

PUBLIC_REPORTS = {
    "checks.json", "evaluation.json", "events.jsonl", "examples.json", "facts.json",
    "glm-attempts.json", "glm-calls.jsonl", "glm-checks.json", "glm-evaluation.json",
    "glm-events.jsonl", "glm-facts.json", "glm-history.jsonl", "glm-probe.json", "glm-standby.jsonl",
}
ALLOW = {
    "data": {".csv", ".json", ".txt", ".md"},
    "docs": {".md"},
    "matkg": {".py"},
    "tests": {".py"},
    "tools": {".py"},
    "web": {".html", ".js", ".css"},
}


def public_files(root):
    files = [root / "demo.py", root / "README.md", root / ".gitignore"]
    files.extend(root / "reports" / name for name in sorted(PUBLIC_REPORTS))
    for folder, suffixes in ALLOW.items():
        files.extend(sorted(p for p in (root / folder).iterdir()
                            if not p.name.startswith(".") and p.is_file() and p.suffix in suffixes))
    for file in files:
        if file.is_symlink() or file.parent.is_symlink() or contains_credential(file.read_bytes()):
            raise ValueError(f"Excluded link or possible credential in {file.name}")
    return files


def main():
    archive = BUILD / "LPBF-Ti64-Demo.zip"
    archive.parent.mkdir(parents=True, exist_ok=True)
    files = public_files(ROOT)
    with ZipFile(archive, "w", ZIP_DEFLATED) as z:
        for file in files:
            z.write(file, file.relative_to(ROOT))
    with tempfile.TemporaryDirectory() as temp, ZipFile(archive) as z:
        working = Path(temp) / "demo"
        output = Path(temp) / "demo-local" / "build"
        z.extractall(working)
        for args in (["demo.py", "run"],
                     ["demo.py", "--db", str(output / "replay.sqlite"), "run", "--mode", "replay"],
                     ["-m", "unittest", "discover"]):
            proc = subprocess.run([sys.executable, "-B", "-X", "utf8", *args], cwd=working,
                                  capture_output=True, text=True, encoding="utf-8",
                                  env={k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "ZHIPUAI_API_KEY"}})
            if proc.returncode:
                raise RuntimeError(proc.stdout + proc.stderr)
            print("\n".join((proc.stderr or proc.stdout).splitlines()[-3:]))
        for file in ("evaluation.json", "facts.json", "examples.json"):
            ref, replay = [json.loads((directory / file).read_text(encoding="utf-8"))
                           for directory in (working / "reports", output / "v1")]
            if file == "evaluation.json":
                if ref["run"]["digest"] != replay["run"]["digest"] or ref["baseline_correct_by_k"] != replay["baseline_correct_by_k"]:
                    raise ValueError("Input or sensitivity results differ")
                ref, replay = ref["bench"], replay["bench"]
            if ref != replay:
                raise ValueError(f"Replay mismatch in {file}")
        print(f"{len(files)} files, replay matched: {archive}")


if __name__ == "__main__":
    main()
