"""アプリ全体の設定（曲ごとの設定は project.py）。

処理デバイス・最近の曲・プレイリスト・画面の状態などを ``settings.json`` に保存する。
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from mu_mix import applog

log = logging.getLogger(__name__)

DEVICE_CHOICES = ("cpu", "gpu")
MAX_RECENT = 10


def prefs_path() -> Path:
    override = os.environ.get("MU_MIX_PREFS")
    return Path(override) if override else applog.log_path().parent / "settings.json"


def _load() -> dict:
    try:
        data = json.loads(prefs_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def get(key: str, default: Any = None) -> Any:
    return _load().get(key, default)


def set_value(key: str, value: Any) -> None:
    data = _load() | {key: value}
    path = prefs_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as e:
        log.error("設定を保存できません: %s", e)


def device_choice() -> str | None:
    """ "cpu" / "gpu"。まだ選んでいなければ None。"""
    value = get("device")
    return value if value in DEVICE_CHOICES else None


def set_device_choice(value: str) -> None:
    set_value("device", value)


def _paths(key: str) -> list[Path]:
    value = get(key, [])
    return [Path(p) for p in value if isinstance(p, str)] if isinstance(value, list) else []


def recent() -> list[Path]:
    """P-02: 最近開いた曲（新しい順）。"""
    return _paths("recent")[:MAX_RECENT]


def add_recent(path: Path) -> None:
    items = [path, *(p for p in recent() if p != path)]
    set_value("recent", [str(p) for p in items[:MAX_RECENT]])


def playlist() -> list[Path]:
    return _paths("playlist")


def set_playlist(paths: list[Path]) -> None:
    set_value("playlist", [str(p) for p in paths])
