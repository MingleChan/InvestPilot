"""Product locations shared by the CLI, ASGI application and provider subprocess."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DIST = PROJECT_ROOT / "dist"


def data_directory():
    """Never move, merge, replace, or silently abandon an existing ledger."""
    override = os.environ.get("INVESTPILOT_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    base = Path.home() / ".investpilot"
    current, legacy = base / "data", base / "r1"
    if current.exists() and legacy.exists():
        raise ValueError("检测到两个 InvestPilot 数据目录；请通过 INVESTPILOT_DATA_DIR 指定要使用的目录。不自动合并或覆盖。")
    return legacy if legacy.exists() else current


def evidence_database():
    return data_directory() / "evidence.sqlite3"
