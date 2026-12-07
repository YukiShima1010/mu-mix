"""動作確認用の診断コマンド ``mu-mix-diagnose``（M5）。

Mac での確認結果を開発者に送ってもらうため、環境・GPU・音声デバイス・分離速度を 1 回で調べて
コピーしやすいテキストで表示する。曲のファイル名など個人的な情報は含めない。

    uv run mu-mix-diagnose            # 環境チェック + 20 秒の合成音で分離速度を測る
    uv run mu-mix-diagnose --quick    # 分離速度は測らない
"""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
import time

import numpy as np

from mu_mix import __version__
from mu_mix.console import make_output_safe

SR = 44100


def _line(name: str, value: object) -> str:
    return f"- {name}: {value}"


def environment() -> list[str]:
    lines = [
        _line("mu-mix", __version__),
        _line("OS", f"{platform.system()} {platform.release()} ({platform.machine()})"),
        _line("macOS", platform.mac_ver()[0] or "-"),
        _line("Python", platform.python_version()),
    ]
    try:
        import torch

        lines.append(_line("PyTorch", torch.__version__))
        cuda = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "使えない"
        lines.append(_line("CUDA（NVIDIA の GPU）", cuda))
        xpu = getattr(torch, "xpu", None)
        intel = xpu.get_device_name(0) if xpu is not None and xpu.is_available() else "使えない"
        lines.append(_line("XPU（Intel の GPU）", intel))
        lines.append(
            _line(
                "MPS（Mac の GPU）", "使える" if torch.backends.mps.is_available() else "使えない"
            )
        )
    except Exception as e:  # noqa: BLE001
        lines.append(_line("PyTorch", f"読み込めません: {e}"))
    try:
        import demucs

        lines.append(_line("demucs", getattr(demucs, "__version__", "?")))
    except Exception as e:  # noqa: BLE001
        lines.append(_line("demucs", f"読み込めません: {e}"))
    try:
        import PySide6

        lines.append(_line("PySide6", PySide6.__version__))
    except Exception as e:  # noqa: BLE001
        lines.append(_line("PySide6", f"読み込めません: {e}"))
    import shutil

    lines.append(
        _line("ffmpeg", "あり" if shutil.which("ffmpeg") else "なし（M4A を読むには必要）")
    )
    lines.append(_line("CPU", _cpu_name()))
    mem = _total_memory_bytes()
    if mem:
        lines.append(_line("メモリ", f"{mem / 1024**3:.0f} GB"))
    return lines


def _total_memory_bytes() -> int | None:
    if sys.platform == "win32":
        import ctypes

        kb = ctypes.c_ulonglong(0)
        if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kb)):
            return kb.value * 1024
        return None
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):
        return None


def _cpu_name() -> str:
    if sys.platform == "darwin":
        try:
            out = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
            )
            if out.stdout.strip():
                return out.stdout.strip()
        except OSError:
            pass
    return f"{platform.processor() or platform.machine()}（{os.cpu_count()} コア）"


def audio_devices() -> list[str]:
    try:
        import sounddevice as sd

        out = sd.query_devices(kind="output")
        return [
            _line("既定の出力デバイス", out["name"]),
            _line("出力の遅延（low）", f"{out['default_low_output_latency'] * 1000:.0f} ms"),
        ]
    except Exception as e:  # noqa: BLE001
        return [_line("音声出力", f"使えません: {e}")]


def playback_check(seconds: float = 3.0) -> list[str]:
    """無音を実際のデバイスで再生し、音切れ（アンダーラン）が出ないか調べる。"""
    from mu_mix.audio.player import Player, PlayerError

    stems = np.zeros((6, 2, int(SR * (seconds + 1))), dtype=np.float32)
    try:
        with Player(stems, SR) as p:
            p.set_speed(0.8)  # 速度変更の処理込みで確認
            p.play()
            time.sleep(seconds)
            return [_line(f"再生テスト（{seconds:.0f} 秒・速度 80%）", f"音切れ {p.underruns} 回")]
    except PlayerError as e:
        return [_line("再生テスト", f"失敗: {e}")]


def separation_benchmark(seconds: float = 20.0) -> list[str]:
    """合成音で高速モードの分離時間を測る（初回はモデルをダウンロードする）。"""
    from mu_mix.separation.base import SeparationMode
    from mu_mix.separation.demucs_engine import DemucsSeparator

    t = np.arange(int(SR * seconds)) / SR
    rng = np.random.default_rng(0)
    mix = 0.3 * np.sin(2 * np.pi * 55 * t) + 0.1 * rng.standard_normal(len(t)) * (
        np.sin(2 * np.pi * 2 * t) > 0.9
    )
    audio = np.stack([mix, mix]).astype(np.float32)
    sep = DemucsSeparator()
    t0 = time.monotonic()
    sep.load()
    load_sec = time.monotonic() - t0
    t0 = time.monotonic()
    result = sep.separate(audio, SR, SeparationMode.FAST)
    sec = time.monotonic() - t0
    per_4min = sec / seconds * 240
    return [
        _line("分離デバイス", result.device),
        _line("モデル読み込み", f"{load_sec:.1f} 秒"),
        _line(f"高速モード（{seconds:.0f} 秒の音）", f"{sec:.1f} 秒"),
        _line("4 分の曲の目安（高速）", f"約 {per_4min / 60:.1f} 分"),
        _line("4 分の曲の目安（高品質）", f"約 {per_4min * 4 / 60:.1f} 分"),
    ]


def main(argv: list[str] | None = None) -> int:
    make_output_safe()
    p = argparse.ArgumentParser(prog="mu-mix-diagnose", description="動作環境を調べて表示します。")
    p.add_argument("--quick", action="store_true", help="分離速度の測定を省く")
    p.add_argument("--no-sound", action="store_true", help="再生テストを省く")
    args = p.parse_args(argv)

    print("## mu-mix 診断結果\n")
    print("\n".join(environment()))
    print("\n".join(audio_devices()))
    if not args.no_sound:
        print("\n".join(playback_check()))
    if not args.quick:
        print("（分離速度を測っています。初回は AI モデルをダウンロードします…）", file=sys.stderr)
        try:
            print("\n".join(separation_benchmark()))
        except Exception as e:  # noqa: BLE001
            print(_line("分離テスト", f"失敗: {e}"))
    print("\nこの内容をそのままコピーして開発者に送ってください。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
