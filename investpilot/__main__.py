"""The single project command: python -m investpilot --help."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

from . import __version__
from .paths import PROJECT_ROOT


def run(*args):
    # Windows distributes npm as a .cmd shim; use its full resolved path.
    result = subprocess.run([str(arg) for arg in args], cwd=PROJECT_ROOT, check=False)
    if result.returncode:
        raise SystemExit(result.returncode)


def npm(*args):
    exe = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not exe:
        raise SystemExit("构建前端需要 Node.js 与 npm；已构建的离线包无需安装 Node.js。")
    run(exe, *args)


def parser():
    from .server.routes import WORKSPACES
    p = argparse.ArgumentParser(prog="investpilot", description="InvestPilot 本地投资研究工作区，不执行交易")
    p.add_argument("--version", action="version", version=__version__)
    cmds = p.add_subparsers(dest="command", required=True)
    start = cmds.add_parser("serve", help="启动本地工作区")
    start.add_argument("--workspace", choices=("demo", *WORKSPACES), default="assets")
    start.add_argument("--port", type=int, default=8785)
    start.add_argument("--no-browser", action="store_true")
    for name in ("backup", "restore"):
        q = cmds.add_parser(name, help="停服后完整备份或验证恢复，不覆盖现有目标")
        q.add_argument("--data-dir", required=True, type=Path, help="源数据目录或备份目录")
        q.add_argument("--destination", required=True, type=Path, help="必须是不存在的新目录")
        if name == "restore":
            q.add_argument("--legacy", action="store_true", help="明确允许恢复完整性可验证的旧版部分备份")
    exp = cmds.add_parser("export", help="可选：导出获授权的本地证据至新的 Parquet 文件")
    exp.add_argument("output", type=Path)
    setup = cmds.add_parser("install", help="安装当前工作所需依赖")
    setup.add_argument("group", nargs="?", default="frontend", choices=("frontend", "akshare", "test"))
    cmds.add_parser("build", help="构建网页资源")
    cmds.add_parser("test", help="构建并运行类型检查、前后端测试及浏览器测试")
    return p


def main():
    args = parser().parse_args()
    if args.command == "serve":
        if not 0 <= args.port <= 65535:
            raise SystemExit("--port 必须是 0–65535。")
        from .server.http import serve
        serve(args)
    elif args.command in ("backup", "restore"):
        from .backup.snapshots import transfer
        transfer(args.command, args.data_dir, args.destination, legacy=getattr(args, "legacy", False))
        print("OK:", args.destination)
    elif args.command == "export":
        from .data.export import export
        from .paths import evidence_database
        print("导出本地证据版本：", export(evidence_database(), args.output))
    elif args.command == "install":
        if args.group == "frontend":
            npm("ci")
        else:
            run(sys.executable, "-m", "pip", "install", "-r", PROJECT_ROOT / "requirements" / (args.group + ".txt"))
            if args.group == "test" and not os.environ.get("INVESTPILOT_CHROMIUM"):
                run(sys.executable, "-m", "playwright", "install", "chromium")
    elif args.command == "build":
        npm("run", "build")
    elif args.command == "test":
        npm("run", "typecheck")
        npm("run", "build")
        npm("test")
        run(sys.executable, "-m", "unittest", "discover", "-s", "tests/python", "-v")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit("InvestPilot: " + str(exc)) from None
