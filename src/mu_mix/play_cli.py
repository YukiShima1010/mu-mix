"""M2: 試聴 CLI ``mu-mix-play``。分離済みのステムを再生しながら対話で操作する。

例::

    uv run mu-mix-play ~/Music/mu-mix/song/fast
    uv run mu-mix-play ~/Music/mu-mix/song/fast --render out.wav --speed 0.8 --gain bass=-inf
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mu_mix.audio.export import ExportError, export_mix
from mu_mix.audio.io import AudioLoadError
from mu_mix.audio.mixer import Db, MixerState, format_db, load_stems
from mu_mix.audio.player import Player, PlayerError
from mu_mix.audio.timestretch import clamp_speed
from mu_mix.console import make_output_safe
from mu_mix.separation.base import STEM_LABELS_JA, STEM_NAMES

HELP = """コマンド:
  <パート> <dB>      音量（例: bass -inf / drums +4 / master -3）
  m <パート>          ミュート切り替え
  s <パート>          ソロ切り替え
  speed <%>          再生速度（50〜150、例: speed 80）
  loop <A秒> <B秒>   A-B ループ（loop off で解除）
  seek <秒>          再生位置
  p                  再生 / 一時停止
  st                 状態表示
  q                  終了
パート: """ + " ".join([*STEM_NAMES, "master"])


def find_stem_paths(directory: Path) -> dict[str, Path]:
    """フォルダから ``*_<パート>.wav`` を探す。"""
    if not directory.is_dir():
        raise AudioLoadError(f"フォルダが見つかりません: {directory}")
    paths = {}
    for name in STEM_NAMES:
        found = sorted(directory.glob(f"*_{name}.wav"))
        if not found:
            raise AudioLoadError(
                f"{STEM_LABELS_JA[name]}（*_{name}.wav）が見つかりません: {directory}"
            )
        paths[name] = found[0]
    return paths


def parse_db(text: str) -> Db:
    t = text.strip().lower().removesuffix("db")
    if t in ("-inf", "-∞", "inf", "off"):
        return None
    return float(t)


def parse_gain_arg(text: str) -> tuple[str, Db]:
    stem, _, value = text.partition("=")
    if stem not in (*STEM_NAMES, "master") or not value:
        raise argparse.ArgumentTypeError(f"--gain は <パート>=<dB> の形で指定してください: {text}")
    try:
        return stem, parse_db(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"dB の値が読めません: {value}") from e


def apply_gain(state: MixerState, stem: str, db: Db) -> None:
    if stem == "master":
        state.set_master_db(db)
    else:
        state.set_gain_db(stem, db)


def describe(state: MixerState, player: Player | None = None) -> str:
    lines = []
    for name in STEM_NAMES:
        flags = ("M" if state.mutes[name] else "-") + ("S" if state.solos[name] else "-")
        lines.append(f"  {name:<7} {format_db(state.gains_db[name]):>9}  {flags}")
    lines.append(f"  {'master':<7} {format_db(state.master_db):>9}")
    if player is not None:
        t = player.renderer.transport
        loop = "なし"
        if t.loop is not None:
            a, b = (x / player.samplerate for x in t.loop)
            loop = f"{a:.1f}〜{b:.1f} 秒 ({'ON' if t.loop_enabled else 'OFF'})"
        lines.append(
            f"  位置 {player.position_sec:6.1f} / {player.duration_sec:.1f} 秒  "
            f"速度 {player.speed * 100:.0f}%  ループ {loop}  "
            f"{'再生中' if player.playing else '停止中'}  音切れ {player.underruns} 回"
        )
    return "\n".join(lines)


def handle_command(line: str, player: Player) -> bool:
    """1 行のコマンドを実行する。終了なら False。"""
    parts = line.split()
    if not parts:
        return True
    cmd, args = parts[0].lower(), parts[1:]
    state = player.state
    try:
        if cmd in ("q", "quit", "exit"):
            return False
        if cmd in ("h", "help", "?"):
            print(HELP)
        elif cmd == "p":
            player.toggle()
        elif cmd == "st":
            print(describe(state, player))
        elif cmd in ("m", "s") and len(args) == 1 and args[0] in STEM_NAMES:
            if cmd == "m":
                state.set_mute(args[0], not state.mutes[args[0]])
            else:
                state.set_solo(args[0], not state.solos[args[0]])
        elif cmd in (*STEM_NAMES, "master") and len(args) == 1:
            apply_gain(state, cmd, parse_db(args[0]))
        elif cmd == "speed" and len(args) == 1:
            speed = clamp_speed(float(args[0].rstrip("%")) / 100)
            player.set_speed(speed)
            print(f"速度 {speed * 100:.0f}%")
        elif cmd == "loop" and args == ["off"]:
            player.enable_loop(False)
        elif cmd == "loop" and len(args) == 2:
            player.set_loop(float(args[0]), float(args[1]))
            player.enable_loop(True)
        elif cmd == "seek" and len(args) == 1:
            player.seek(float(args[0]))
        else:
            print("コマンドが分かりません（h でヘルプ）")
    except ValueError:
        print("数値が読めません（h でヘルプ）")
    return True


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="mu-mix-play",
        description="分離済みのステムを再生しながら、パートごとの音量・速度・ループを操作します。",
    )
    p.add_argument("stems", type=Path, help="ステムのフォルダ（例: ~/Music/mu-mix/song/fast）")
    p.add_argument(
        "--gain",
        type=parse_gain_arg,
        action="append",
        default=[],
        metavar="パート=dB",
        help="初期音量（例: --gain bass=-inf --gain drums=+4）",
    )
    p.add_argument("--speed", type=float, default=1.0, help="再生速度（0.5〜1.5）")
    p.add_argument(
        "--render", type=Path, metavar="OUT", help="再生せず書き出す（拡張子で WAV/MP3/FLAC）"
    )
    p.add_argument("--start", type=float, help="書き出す区間の開始（秒）")
    p.add_argument("--end", type=float, help="書き出す区間の終了（秒）")
    return p


def main(argv: list[str] | None = None) -> int:
    make_output_safe()
    args = build_parser().parse_args(argv)
    try:
        stems, sr = load_stems(find_stem_paths(args.stems))
    except AudioLoadError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    state = MixerState()
    for stem, db in args.gain:
        apply_gain(state, stem, db)

    if args.render is not None:
        region = None
        if args.start is not None or args.end is not None:
            region = (args.start or 0.0, args.end if args.end is not None else stems.shape[2] / sr)
        try:
            export_mix(args.render, stems, sr, state, speed=args.speed, region_sec=region)
        except ExportError as e:
            print(f"エラー: {e}", file=sys.stderr)
            return 2
        print(f"書き出しました: {args.render}（速度 {clamp_speed(args.speed) * 100:.0f}%）")
        return 0

    try:
        with Player(stems, sr, state) as player:
            player.set_speed(args.speed)
            player.play()
            print(HELP)
            print(describe(state, player))
            while True:
                try:
                    line = input("mu-mix> ")
                except EOFError:
                    break
                if not handle_command(line, player):
                    break
    except PlayerError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
