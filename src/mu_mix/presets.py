"""モードプリセット（M-16）。用途を選ぶだけで 6 パートの音量をまとめて整える。

GUI に依存しない。選ばれているプリセットは保存せず、ミキサーの状態から毎回判定する。
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

from mu_mix.audio.mixer import Db, MixerState
from mu_mix.separation.base import STEM_NAMES


@dataclass(frozen=True)
class Preset:
    key: str
    label: str
    tip: str
    color_stem: str | None = None  # 表示色に使うパート（None はアクセント色）
    gains_db: dict[str, Db] = field(default_factory=dict)  # 0 dB 以外のパートだけ

    def gain(self, stem: str) -> Db:
        return self.gains_db.get(stem, 0.0)


BOOST_DB = 6.0
CUT_DB = -6.0


def _focus(stem: str, label: str, note: str = "") -> Preset:
    """その楽器を大きく、ほかを小さくする（聴き取り・耳コピ用）。"""
    gains = {n: BOOST_DB if n == stem else CUT_DB for n in STEM_NAMES}
    tip = f"{label}を大きく（+6 dB）、ほかを小さく（-6 dB）" + note
    return Preset(stem, label, tip, stem, gains_db=gains)


_BLEED = "\n※分離しきれず、ほかの音が少し混ざることがあります"

PRESETS: list[Preset] = [
    Preset("normal", "通常", "元の曲どおり（全パート 0 dB）"),
    Preset(
        "karaoke",
        "カラオケ",
        "ボーカルを小さく（-6 dB）、ドラムを大きく（+6 dB）",
        "vocals",
        gains_db={"vocals": CUT_DB, "drums": BOOST_DB},
    ),
    _focus("guitar", "ギター", _BLEED),
    _focus("piano", "ピアノ", _BLEED),
    _focus("bass", "ベース"),
    _focus("drums", "ドラム"),
]
PRESETS_BY_KEY = {p.key: p for p in PRESETS}


def get_preset(key: str) -> Preset:
    return PRESETS_BY_KEY[key]


def apply_preset(state: MixerState, preset: Preset) -> MixerState:
    """プリセットを当てた新しい状態。マスター音量はそのまま、ミュートとソロは解除する。"""
    out = copy.deepcopy(state)
    for name in STEM_NAMES:
        out.set_gain_db(name, preset.gain(name))
        out.set_mute(name, False)
        out.set_solo(name, False)
    return out


def match_preset(state: MixerState) -> Preset | None:
    """今の状態と一致するプリセット。どれとも違えば None（カスタム）。"""
    for preset in PRESETS:
        if all(
            state.gains_db[n] == preset.gain(n) and not state.mutes[n] and not state.solos[n]
            for n in STEM_NAMES
        ):
            return preset
    return None
