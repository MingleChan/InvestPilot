"""The single, eight-store backup catalog, in the historical order of store introduction."""
import json
from . import assets, research, funds, monitor, lab, strategies, review
from .storage import copy_snapshot

# Persisted names and SQLite schema versions are intentionally stable across the source rename.
STORES = {
    "evidence.sqlite3": (2, assets.verify),
    "assets-r2.sqlite3": (1, assets.verify),
    research.RESEARCH_FILE: (1, research.verify),
    funds.FILE: (1, funds.verify), monitor.FILE: (1, monitor.verify), lab.FILE: (1, lab.verify),
    strategies.FILE: (1, strategies.verify), review.FILE: (1, review.verify),
}
ALL = tuple(STORES)
LEGACY_PROFILES = {frozenset(ALL[:n]) for n in range(2, len(ALL) + 1)} | {frozenset([research.RESEARCH_FILE])}


def copy_profile(mode, source, destination, names):
    """Copy a complete, known snapshot profile with independent per-store validators."""
    if mode not in {"backup", "restore"} or frozenset(names) not in LEGACY_PROFILES:
        raise ValueError("不支持的备份操作或数据库组合")
    files = {name: STORES[name][0] for name in names}
    return copy_snapshot(mode, source, destination, files, lambda p, v: STORES[p.name][1](p, v))


def transfer(mode, source, destination, *, legacy=False):
    names = ALL
    if legacy:
        if mode != "restore":
            raise ValueError("旧版兼容模式仅用于恢复")
        manifest = json.loads((source / "backup.json").read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or manifest.get("version") != 1 or not isinstance(manifest.get("files"), dict):
            raise ValueError("备份清单格式不匹配")
        names = tuple(manifest["files"])
        if set(names) != {p.name for p in source.glob("*.sqlite3")}:
            raise ValueError("备份清单与实际数据库不一致")
    return copy_profile(mode, source, destination, names)
