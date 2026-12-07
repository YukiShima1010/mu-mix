"""音声ファイルの読み込み・書き出し（F-03, F-05, E-01）。

内部表現は float32 の NumPy 配列 ``(channels, samples)``。
soundfile（libsndfile）で読めない形式（M4A など）は ffmpeg でデコードする。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

# F-03: 対応形式
SUPPORTED_EXTENSIONS = frozenset({".wav", ".mp3", ".flac", ".m4a", ".aac", ".aiff", ".aif"})

# F-05: 曲の長さの上限（秒）
MAX_DURATION_SEC = 15 * 60


class AudioLoadError(Exception):
    """音声ファイルを読めないときのエラー。メッセージは画面にそのまま出せる日本語。"""


@dataclass(frozen=True)
class AudioInfo:
    path: Path
    samplerate: int
    channels: int
    duration_sec: float


def probe(path: str | Path) -> AudioInfo:
    """ファイルを全部読まずに長さ等を調べる。"""
    path = Path(path)
    _check_path(path)
    try:
        info = sf.info(str(path))
        return AudioInfo(path, int(info.samplerate), int(info.channels), float(info.duration))
    except (sf.LibsndfileError, RuntimeError):
        return _probe_ffmpeg(path)


def load_audio(
    path: str | Path, max_duration_sec: float = MAX_DURATION_SEC
) -> tuple[np.ndarray, int]:
    """音声を ``(channels, samples)`` の float32 配列とサンプルレートで返す。

    モノラルはそのまま 1ch で返す（ステレオ化は分離エンジン側で行う）。
    """
    info = probe(path)
    if info.duration_sec > max_duration_sec:
        raise AudioLoadError(
            f"曲が長すぎます（{_fmt(info.duration_sec)}）。"
            f"{_fmt(max_duration_sec)} までの曲を選んでください。"
        )
    path = Path(path)
    try:
        data, sr = sf.read(str(path), dtype="float32", always_2d=True)
        audio = np.ascontiguousarray(data.T)
    except (sf.LibsndfileError, RuntimeError):
        audio, sr = _decode_ffmpeg(path, info)
    if audio.shape[1] == 0:
        raise AudioLoadError(f"音声データが空です: {path.name}")
    return audio, int(sr)


def save_wav(path: str | Path, audio: np.ndarray, samplerate: int) -> Path:
    """``(channels, samples)`` の配列を 24bit WAV で保存する（±1.0 を超える分はクリップ）。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(audio, -1.0, 1.0)
    sf.write(str(path), clipped.T, samplerate, subtype="PCM_24")
    return path


def _check_path(path: Path) -> None:
    if not path.is_file():
        raise AudioLoadError(f"ファイルが見つかりません: {path}")
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        exts = " / ".join(sorted(e.lstrip(".").upper() for e in SUPPORTED_EXTENSIONS))
        raise AudioLoadError(f"対応していない形式です: {path.name}（対応形式: {exts}）")


# Finder から起動した .app の PATH には Homebrew / MacPorts の場所が無いので、直接も探す
MACOS_TOOL_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/opt/local/bin")


def _find_tool(tool: str) -> str | None:
    exe = shutil.which(tool)
    if exe is None and sys.platform == "darwin":
        exe = shutil.which(tool, path=os.pathsep.join(MACOS_TOOL_DIRS))
    return exe


def _require(tool: str) -> str:
    exe = _find_tool(tool)
    if exe is None:
        raise AudioLoadError(
            f"この形式を読むには {tool} が必要です。"
            f"`{_ffmpeg_install_command()}` でインストールしてください。"
        )
    return exe


def _ffmpeg_install_command() -> str:
    if sys.platform == "win32":
        return "winget install Gyan.FFmpeg"
    if sys.platform == "darwin":
        return "brew install ffmpeg"
    return "sudo apt install ffmpeg"


# コンソールの無い Windows アプリから呼んでも、黒い画面が一瞬出ないようにする
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _probe_ffmpeg(path: Path) -> AudioInfo:
    ffprobe = _require("ffprobe")
    cmd = [
        ffprobe, "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=sample_rate,channels:format=duration",
        "-of", "json", str(path),
    ]  # fmt: skip
    # ffprobe の出力は UTF-8。日本語 Windows の既定（cp932）で読まないよう指定する
    proc = subprocess.run(
        cmd,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        creationflags=_NO_WINDOW,
    )
    try:
        meta = json.loads(proc.stdout)
        stream = meta["streams"][0]
        return AudioInfo(
            path,
            int(stream["sample_rate"]),
            int(stream["channels"]),
            float(meta["format"]["duration"]),
        )
    except (json.JSONDecodeError, KeyError, IndexError, ValueError) as e:
        raise AudioLoadError(f"音声ファイルとして読めません: {path.name}") from e


def _decode_ffmpeg(path: Path, info: AudioInfo) -> tuple[np.ndarray, int]:
    ffmpeg = _require("ffmpeg")
    channels = min(info.channels, 2)
    cmd = [
        ffmpeg, "-v", "error", "-nostdin", "-i", str(path),
        "-f", "f32le", "-acodec", "pcm_f32le",
        "-ac", str(channels), "-ar", str(info.samplerate), "-",
    ]  # fmt: skip
    proc = subprocess.run(cmd, capture_output=True, check=False, creationflags=_NO_WINDOW)
    if proc.returncode != 0:
        raise AudioLoadError(f"音声ファイルを変換できません: {path.name}")
    flat = np.frombuffer(proc.stdout, dtype="<f4")
    usable = flat.size - flat.size % channels
    audio = flat[:usable].reshape(-1, channels).T.copy()
    return audio, info.samplerate


def _fmt(sec: float) -> str:
    m, s = divmod(int(round(sec)), 60)
    return f"{m}分{s:02d}秒"
