"""M1: 音源分離 CLI ``mu-mix-separate``。

例::

    uv run mu-mix-separate song.mp3
    uv run mu-mix-separate song.mp3 --mode hq --out ./out
"""

from __future__ import annotations

import argparse
import logging
import sys
import threading
import time
from pathlib import Path

from mu_mix import __version__
from mu_mix.audio.io import AudioLoadError
from mu_mix.console import make_output_safe
from mu_mix.separation.base import STEM_LABELS_JA, SeparationCancelled, SeparationMode
from mu_mix.stems import default_output_root


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="mu-mix-separate",
        description=(
            "曲を 6 パート（ボーカル/ドラム/ベース/ギター/ピアノ/その他）に分離して"
            " WAV で保存します。"
        ),
    )
    p.add_argument("input", type=Path, help="音声ファイル（WAV/MP3/FLAC/M4A/AIFF、15 分まで）")
    p.add_argument(
        "--mode",
        choices=[m.value for m in SeparationMode],
        default=SeparationMode.FAST.value,
        help="fast=高速（既定） / hq=高品質（数倍時間がかかる）",
    )
    p.add_argument(
        "--out", type=Path, default=None, help=f"保存先フォルダ（既定: {default_output_root()}）"
    )
    p.add_argument(
        "--device",
        choices=["auto", "mps", "cuda", "xpu", "cpu"],
        default="auto",
        help="計算に使うデバイス（既定: auto = Mac の GPU があれば使う）",
    )
    p.add_argument("--force", action="store_true", help="保存済みのステムがあっても分離し直す")
    p.add_argument("-v", "--verbose", action="store_true", help="詳細なログを出す")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


class _Bar:
    def __init__(self) -> None:
        self.start = time.monotonic()

    def __call__(self, value: float) -> None:
        elapsed = time.monotonic() - self.start
        width = 30
        filled = int(width * value)
        eta = f"残り約 {_fmt(elapsed / value - elapsed)}" if 0.02 < value < 1 else ""
        bar = "█" * filled + "░" * (width - filled)
        sys.stderr.write(f"\r分離中 {bar} {value * 100:5.1f}%  経過 {_fmt(elapsed)}  {eta}   ")
        sys.stderr.flush()


def _fmt(sec: float) -> str:
    m, s = divmod(int(sec), 60)
    return f"{m}:{s:02d}"


def main(argv: list[str] | None = None) -> int:
    make_output_safe()
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s: %(message)s"
    )
    # モデルのダウンロード時の HTTP ログは詳細表示でも出さない
    logging.getLogger("httpx").setLevel(logging.WARNING)
    mode = SeparationMode(args.mode)
    output_root = args.out or default_output_root()

    # torch の読み込みは数秒かかるので、引数チェックの後で import する
    from mu_mix.pipeline import separate_file
    from mu_mix.separation.demucs_engine import DEFAULT_MODEL, DemucsSeparator

    separator = DemucsSeparator(DEFAULT_MODEL, device=args.device)
    print(f"モード: {mode.label_ja} / デバイス: {separator.device}", file=sys.stderr)
    cancel = threading.Event()
    try:
        stems, reused = separate_file(
            args.input,
            mode,
            output_root,
            separator,
            DEFAULT_MODEL,
            progress=_Bar(),
            cancel=cancel,
            reuse=not args.force,
        )
    except AudioLoadError as e:
        print(f"\nエラー: {e}", file=sys.stderr)
        return 2
    except (KeyboardInterrupt, SeparationCancelled):
        print("\n中断しました。", file=sys.stderr)
        return 130
    print(file=sys.stderr)
    print("保存済みのステムを再利用しました。" if reused else "分離が終わりました。")
    print(f"保存先: {stems.directory}")
    for name, path in stems.paths.items():
        print(f"  {STEM_LABELS_JA[name]:　<5} {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
