"""アプリ全体の設定（曲ごとの設定は project.py）。今は処理デバイスの選択だけ。"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from mu_mix import applog

log = logging.getLogger(__name__)

DEVICE_CHOICES = ("cpu", "gpu")


def prefs_path() -> Path:
    override = os.environ.get("MU_MIX_PREFS")
    return Path(override) if override else applog.log_path().parent / "settings.json"


def _load() -> dict:
    try:
        data = json.loads(prefs_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def device_choice() -> str | None:
    """ "cpu" / "gpu"。まだ選んでいなければ None。"""
    value = _load().get("device")
    return value if value in DEVICE_CHOICES else None


def set_device_choice(value: str) -> None:
    data = _load() | {"device": value}
    path = prefs_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    except OSError as e:
        log.error("設定を保存できません: %s", e)
