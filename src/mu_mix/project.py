"""曲ごとの設定の保存と復元（P-01, M-13, M-15）。

``<出力先>/<曲名>/project.json`` に、フェーダー・ミュート・ソロ・速度・キー・ループ区間・
保存した区間を保存する。
壊れた値は項目ごとに既定値へ戻し、読み込みで落ちないようにする。
"""

from __future__ import annotations

import json
import logging
import math
import os
from dataclasses import dataclass, field
from pathlib import Path

from mu_mix.audio.mixer import MixerState, clamp_db
from mu_mix.audio.timestretch import clamp_semitones, clamp_speed
from mu_mix.separation.base import STEM_NAMES
from mu_mix.stems import safe_name

log = logging.getLogger(__name__)

PROJECT_NAME = "project.json"
PROJECT_VERSION = 1
MAX_REGIONS = 20
MAX_REGION_NAME = 40


@dataclass(frozen=True)
class Region:
    """M-15: 名前付きの A-B 区間（秒）。"""

    name: str
    a: float
    b: float


def _is_number(v) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def project_path(output_root: Path, source: Path) -> Path:
    return output_root / safe_name(source.stem) / PROJECT_NAME


@dataclass
class ProjectSettings:
    mixer: MixerState = field(default_factory=MixerState)
    speed: float = 1.0
    loop: tuple[float, float] | None = None
    loop_enabled: bool = False
    position_sec: float = 0.0
    semitones: int = 0
    regions: list[Region] = field(default_factory=list)

    def is_default(self) -> bool:
        return self.to_dict(None) == ProjectSettings().to_dict(None)

    def to_dict(self, source: Path | None) -> dict:
        return {
            "version": PROJECT_VERSION,
            "source": str(source) if source else None,
            "mixer": self.mixer.to_dict(),
            "speed": self.speed,
            "loop": list(self.loop) if self.loop else None,
            "loop_enabled": self.loop_enabled,
            "position_sec": round(self.position_sec, 3),
            "semitones": self.semitones,
            "regions": [{"name": r.name, "a": r.a, "b": r.b} for r in self.regions],
        }

    @classmethod
    def from_dict(cls, data: dict) -> ProjectSettings:
        """不正な項目は既定値にする。"""
        s = cls()
        if not isinstance(data, dict):
            return s
        mixer = data.get("mixer") if isinstance(data.get("mixer"), dict) else {}
        gains = mixer.get("gains_db") if isinstance(mixer.get("gains_db"), dict) else {}
        for name in STEM_NAMES:
            v = gains.get(name, 0.0)
            if v is None or (_is_number(v) and math.isfinite(v)):
                s.mixer.set_gain_db(name, v)
        for key, setter in (("mutes", s.mixer.set_mute), ("solos", s.mixer.set_solo)):
            values = mixer.get(key) if isinstance(mixer.get(key), dict) else {}
            for name in STEM_NAMES:
                if isinstance(values.get(name), bool):
                    setter(name, values[name])
        master = mixer.get("master_db", 0.0)
        if master is None or (_is_number(master) and math.isfinite(master)):
            s.mixer.set_master_db(clamp_db(master))
        speed = data.get("speed")
        if _is_number(speed) and math.isfinite(speed):
            s.speed = clamp_speed(speed)
        loop = data.get("loop")
        if (
            isinstance(loop, list)
            and len(loop) == 2
            and all(_is_number(x) and math.isfinite(x) for x in loop)
            and 0 <= loop[0] < loop[1]
        ):
            s.loop = (float(loop[0]), float(loop[1]))
            s.loop_enabled = bool(data.get("loop_enabled", False))
        semitones = data.get("semitones")
        if _is_number(semitones) and math.isfinite(semitones):
            s.semitones = clamp_semitones(semitones)
        regions = data.get("regions") if isinstance(data.get("regions"), list) else []
        for r in regions[:MAX_REGIONS]:
            if not isinstance(r, dict) or not isinstance(r.get("name"), str):
                continue
            a, b = r.get("a"), r.get("b")
            if all(_is_number(x) and math.isfinite(x) for x in (a, b)) and 0 <= a < b:
                s.regions.append(Region(r["name"][:MAX_REGION_NAME], float(a), float(b)))
        pos = data.get("position_sec")
        if _is_number(pos) and math.isfinite(pos) and pos >= 0:
            s.position_sec = float(pos)
        return s


def load_project(output_root: Path, source: Path) -> ProjectSettings | None:
    """保存された設定を読む。無い・読めない場合は None。"""
    path = project_path(output_root, source)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as e:
        log.warning("設定ファイルを読めませんでした（既定値を使います）: %s", e)
        return None
    if not isinstance(data, dict) or data.get("version") != PROJECT_VERSION:
        return None
    return ProjectSettings.from_dict(data)


def save_project(output_root: Path, source: Path, settings: ProjectSettings) -> Path:
    """一時ファイルに書いてから置き換える（書き込み途中で落ちても壊れない）。"""
    path = project_path(output_root, source)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(settings.to_dict(source), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    os.replace(tmp, path)
    return path
