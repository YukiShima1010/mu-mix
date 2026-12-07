"""分離エンジンの共通インターフェース（N-05）。

GUI・CLI はこのモジュールの型だけを使い、demucs を直接 import しない。
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

import numpy as np

# S-01: 6 パート。並び順は画面の並び順でもある。
STEM_NAMES: tuple[str, ...] = ("vocals", "drums", "bass", "guitar", "piano", "other")

STEM_LABELS_JA: dict[str, str] = {
    "vocals": "ボーカル",
    "drums": "ドラム",
    "bass": "ベース",
    "guitar": "ギター",
    "piano": "ピアノ",
    "other": "その他",
}


class SeparationMode(Enum):
    """分離モード（S-03, 要件 5.2.1）。段階モードは FAST → HQ の順に実行する（M4）。"""

    FAST = "fast"
    HQ = "hq"

    @property
    def label_ja(self) -> str:
        return {"fast": "高速", "hq": "高品質"}[self.value]


@dataclass(frozen=True)
class ModeParams:
    shifts: int
    overlap: float


# 値は M1 時点の目安。M5 で M1 Mac の実測により調整する。
MODE_PARAMS: dict[SeparationMode, ModeParams] = {
    SeparationMode.FAST: ModeParams(shifts=1, overlap=0.1),
    SeparationMode.HQ: ModeParams(shifts=4, overlap=0.25),
}

# 進捗コールバック: 0.0〜1.0
ProgressCallback = Callable[[float], None]


class SeparationCancelled(Exception):
    """キャンセルされたときに送出する（S-07）。"""


@dataclass
class SeparationResult:
    stems: dict[str, np.ndarray]  # パート名 → (channels, samples) float32
    samplerate: int
    device: str


class Separator(Protocol):
    """分離エンジン。実装は separation/ 以下に置く。"""

    def separate(
        self,
        audio: np.ndarray,
        samplerate: int,
        mode: SeparationMode,
        progress: ProgressCallback | None = None,
        cancel: threading.Event | None = None,
    ) -> SeparationResult: ...
