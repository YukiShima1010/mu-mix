"""パートごとの音量・ミュート・ソロとマスター音量（M-01, M-03, M-06, M-08）。

dB は float、-∞ は ``None`` で表す。ゲインの計算は純粋関数で、スレッドに依存しない。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from mu_mix.audio.io import MAX_DURATION_SEC, load_audio
from mu_mix.separation.base import STEM_NAMES

MIN_DB = -60.0
MAX_DB = 12.0

Db = float | None  # None = -∞


def clamp_db(db: Db) -> Db:
    """範囲外を丸める。MIN_DB 未満は -∞ 扱い（スライダー最下端）。"""
    if db is None or db == float("-inf") or db < MIN_DB:
        return None
    return min(float(db), MAX_DB)


def db_to_gain(db: Db) -> float:
    db = clamp_db(db)
    return 0.0 if db is None else float(10.0 ** (db / 20.0))


def gain_to_db(gain: float) -> Db:
    return None if gain <= 0 else clamp_db(20.0 * np.log10(gain))


def format_db(db: Db) -> str:
    return "-∞ dB" if db is None else f"{db:+.1f} dB"


@dataclass
class MixerState:
    """画面のフェーダー・ボタンの状態。メインスレッドから書き換え、レンダースレッドが読む。"""

    gains_db: dict[str, Db] = field(default_factory=lambda: dict.fromkeys(STEM_NAMES, 0.0))
    mutes: dict[str, bool] = field(default_factory=lambda: dict.fromkeys(STEM_NAMES, False))
    solos: dict[str, bool] = field(default_factory=lambda: dict.fromkeys(STEM_NAMES, False))
    master_db: Db = 0.0

    def set_gain_db(self, stem: str, db: Db) -> None:
        self._check(stem)
        self.gains_db[stem] = clamp_db(db)

    def reset_gain(self, stem: str) -> None:
        """M-08: ダブルクリックで 0 dB。"""
        self.set_gain_db(stem, 0.0)

    def set_mute(self, stem: str, on: bool) -> None:
        self._check(stem)
        self.mutes[stem] = bool(on)

    def set_solo(self, stem: str, on: bool) -> None:
        self._check(stem)
        self.solos[stem] = bool(on)

    def set_master_db(self, db: Db) -> None:
        self.master_db = clamp_db(db)

    def effective_gains(self) -> np.ndarray:
        """STEM_NAMES 順の実効ゲイン（float32[6]）。

        ソロが 1 つでもあればソロのパートだけ鳴らす。ミュートはソロより優先。
        """
        any_solo = any(self.solos.values())
        out = np.zeros(len(STEM_NAMES), dtype=np.float32)
        for i, name in enumerate(STEM_NAMES):
            if self.mutes[name] or (any_solo and not self.solos[name]):
                continue
            out[i] = db_to_gain(self.gains_db[name])
        return out

    def master_gain(self) -> float:
        return db_to_gain(self.master_db)

    def to_dict(self) -> dict:
        return {
            "gains_db": dict(self.gains_db),
            "mutes": dict(self.mutes),
            "solos": dict(self.solos),
            "master_db": self.master_db,
        }

    @staticmethod
    def _check(stem: str) -> None:
        if stem not in STEM_NAMES:
            raise KeyError(f"不明なパート: {stem}")


def load_stems(paths: dict[str, Path]) -> tuple[np.ndarray, int]:
    """6 本の WAV を ``float32[6, 2, N]`` にまとめて読み込む。長さは短いほうに揃える。"""
    arrays = []
    samplerate = None
    for name in STEM_NAMES:
        # 15 分ちょうどの曲は、分離後の長さがわずかに超えることがある
        audio, sr = load_audio(paths[name], max_duration_sec=MAX_DURATION_SEC + 5)
        if samplerate is None:
            samplerate = sr
        elif sr != samplerate:
            raise ValueError(f"サンプルレートが揃っていません: {name}")
        if audio.shape[0] == 1:
            audio = np.repeat(audio, 2, axis=0)
        arrays.append(audio[:2])
    length = min(a.shape[1] for a in arrays)
    stems = np.empty((len(STEM_NAMES), 2, length), dtype=np.float32)
    for i, a in enumerate(arrays):
        stems[i] = a[:, :length]
    return stems, int(samplerate)
