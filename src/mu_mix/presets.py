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
    mutes: frozenset[str] = frozenset()
    gains_db: dict[str, Db] = field(default_factory=dict)  # 0 dB 以外のパートだけ

    def gain(self, stem: str) -> Db:
        return self.gains_db.get(stem, 0.0)


PRESETS: list[Preset] = [
    Preset("normal", "通常", "元の曲どおり（全パート 0 dB）"),
    Preset("karaoke", "カラオケ", "ボーカルを消す（歌の練習）", "vocals", frozenset({"vocals"})),
    Preset(
        "guitar",
        "ギター",
        "ギターを消して、弾いて合わせる\n※ギターは分離しきれず少し残ることがあります",
        "guitar",
        frozenset({"guitar"}),
    ),
    Preset(
        "piano",
        "ピアノ",
        "ピアノを消して、弾いて合わせる\n※ピアノは分離しきれず少し残ることがあります",
        "piano",
        frozenset({"piano"}),
    ),
    Preset(
        "bass",
        "ベース",
        "ベースを消して、弾いて合わせる（ドラムを少し大きく）",
        "bass",
        frozenset({"bass"}),
        {"drums": 3.0},
    ),
    Preset(
        "drums",
        "ドラム",
        "ドラムを消して、叩いて合わせる（ベースを少し大きく）",
        "drums",
        frozenset({"drums"}),
        {"bass": 3.0},
    ),
]
PRESETS_BY_KEY = {p.key: p for p in PRESETS}


def get_preset(key: str) -> Preset:
    return PRESETS_BY_KEY[key]


def apply_preset(state: MixerState, preset: Preset) -> MixerState:
    """プリセットを当てた新しい状態。マスター音量はそのまま、ソロは解除する。"""
    out = copy.deepcopy(state)
    for name in STEM_NAMES:
        out.set_gain_db(name, preset.gain(name))
        out.set_mute(name, name in preset.mutes)
        out.set_solo(name, False)
    return out


def match_preset(state: MixerState) -> Preset | None:
    """今の状態と一致するプリセット。どれとも違えば None（カスタム）。"""
    for preset in PRESETS:
        if all(
            state.gains_db[n] == preset.gain(n)
            and state.mutes[n] == (n in preset.mutes)
            and not state.solos[n]
            for n in STEM_NAMES
        ):
            return preset
    return None
