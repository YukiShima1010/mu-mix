"""ミックスの書き出し（X-01〜X-04）。再生中の Player とは別の Renderer で処理する。"""

from __future__ import annotations

import copy
import threading
from collections.abc import Callable
from pathlib import Path

import numpy as np
import soundfile as sf

from mu_mix.audio.mixer import MixerState
from mu_mix.audio.renderer import Renderer, SetPitch, SetSpeed

# 拡張子 → (libsndfile の format, subtype)
FORMATS: dict[str, tuple[str, str]] = {
    ".wav": ("WAV", "PCM_24"),
    ".flac": ("FLAC", "PCM_24"),
    ".mp3": ("MP3", "MPEG_LAYER_III"),
}


class ExportError(Exception):
    """書き出せないときのエラー。メッセージは画面に出せる日本語。"""


def export_mix(
    path: str | Path,
    stems: np.ndarray,
    samplerate: int,
    state: MixerState,
    speed: float = 1.0,
    region_sec: tuple[float, float] | None = None,
    progress: Callable[[float], None] | None = None,
    cancel: threading.Event | None = None,
    semitones: int = 0,
) -> Path:
    """今の設定でミックスを書き出す。

    - ``state`` はコピーして使う（書き出し中に画面で操作しても影響しない）。
    - ``speed`` が 1.0 以外なら音程を保ったまま速度を変える（X-03）。
    - ``semitones`` でキーを変える（M-13）。
    - ``region_sec`` を指定するとその区間だけ（X-04）。
    キャンセル時は ``RenderCancelled`` を送出し、ファイルは作らない。
    """
    path = Path(path)
    fmt = FORMATS.get(path.suffix.lower())
    if fmt is None:
        raise ExportError(f"対応していない形式です: {path.suffix}（WAV / MP3 / FLAC）")
    if region_sec is not None:
        a = max(int(region_sec[0] * samplerate), 0)
        b = min(int(region_sec[1] * samplerate), stems.shape[2])
        if b - a < samplerate * 0.1:
            raise ExportError("書き出す区間が短すぎます")
        stems = stems[:, :, a:b]  # コピーしない（ビュー）

    renderer = Renderer(stems, samplerate, copy.deepcopy(state))
    renderer.post(SetSpeed(speed))
    renderer.post(SetPitch(semitones))
    audio = renderer.render_all(progress=progress, cancel=cancel)

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    kwargs = {}
    if fmt[0] == "MP3":
        kwargs = {"bitrate_mode": "CONSTANT", "compression_level": 0.0}
    try:
        with sf.SoundFile(
            str(tmp), "w", samplerate, 2, subtype=fmt[1], format=fmt[0], **kwargs
        ) as f:
            f.write(np.ascontiguousarray(np.clip(audio, -1.0, 1.0).T))
        tmp.replace(path)
    except (sf.LibsndfileError, OSError, TypeError) as e:
        tmp.unlink(missing_ok=True)
        raise ExportError(f"書き出しに失敗しました: {e}") from e
    if progress is not None:
        progress(1.0)
    return path
