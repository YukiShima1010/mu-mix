"""ファイルを読み込み → 分離 → ステム保存までをまとめた処理。CLI と GUI の共通入口。"""

from __future__ import annotations

import threading
from pathlib import Path

from mu_mix.audio.io import load_audio
from mu_mix.separation.base import ProgressCallback, SeparationMode, Separator
from mu_mix.stems import StemSet, find_existing, write_stems


def separate_file(
    source: str | Path,
    mode: SeparationMode,
    output_root: Path,
    separator: Separator,
    model_name: str,
    progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
    reuse: bool = True,
) -> tuple[StemSet, bool]:
    """曲を分離してステムを保存する。

    戻り値は (ステム, 再利用したか)。``reuse`` が真で保存済みのステムがあれば分離しない（S-08）。
    """
    source = Path(source)
    if reuse:
        existing = find_existing(output_root, source, mode)
        if existing is not None:
            if progress is not None:
                progress(1.0)
            return existing, True
    audio, sr = load_audio(source)
    result = separator.separate(audio, sr, mode, progress=progress, cancel=cancel)
    return write_stems(output_root, source, mode, result, model_name), False
