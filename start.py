"""前端页面启动入口：python start.py [--mode replay|rule|llm] [--port 8765]"""
import argparse
import os
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

sys.dont_write_bytecode = True

import demo
from matkg import db

# 打包为 exe 后，只读资源随程序解包到临时目录，运行数据写到用户目录，避免重复建库
if getattr(sys, "frozen", False):
    local = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "LPBF-Ti64"
    db.LOCAL = local
    db.BUILD = local / "build"
    db.DB = db.BUILD / "knowledge.sqlite"


def open_browser(port):
    url = f"http://127.0.0.1:{port}/"
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1):
                break
        except OSError:
            time.sleep(0.5)
    else:
        return
    webbrowser.open(url)


def main():
    parser = argparse.ArgumentParser(description="启动本地知识查询界面")
    parser.add_argument("--mode", choices=("replay", "rule", "llm"), default="replay",
                        help="replay 回放已录制计划并自动建库，rule 纯规则，llm 在线调用智谱")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", type=Path, default=db.DB)
    parser.add_argument("--version", type=int)
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    args = parser.parse_args()

    if not args.no_browser:
        threading.Thread(target=open_browser, args=(args.port,), daemon=True).start()
    sys.argv = ["demo.py", "--db", str(args.db), "serve", "--mode", args.mode, "--port", str(args.port)]
    if args.version is not None:
        sys.argv += ["--version", str(args.version)]
    demo.main()


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, PermissionError, OSError) as exc:
        print(exc, file=sys.stderr)
        if getattr(sys, "frozen", False):
            input("按回车退出…")
        sys.exit(1)
