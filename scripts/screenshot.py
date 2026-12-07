"""画面の見た目を画像に保存する（開発機用。音声デバイス不要）。

    QT_QPA_PLATFORM=offscreen MU_MIX_AUDIO=null \\
        uv run python scripts/screenshot.py OUT.png [幅x高さ] [--closed]

``--closed`` を付けると、ミキサーを閉じた画面（パートの消音ボタン）を撮る。
``--preset=karaoke`` などを付けると、そのモードプリセット（M-16）を選んだ状態で撮る。

合成音のデモ曲とステムを一時フォルダに作り、見本の操作をした状態の画面を保存する。
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QApplication

from mu_mix.audio.io import save_wav
from mu_mix.gui.main_window import MainWindow
from mu_mix.gui.theme import apply_theme
from mu_mix.separation.base import STEM_NAMES, SeparationMode
from mu_mix.stems import stem_path

SR = 44100


def synth_song(dirpath: Path) -> Path:
    """デモ用: パートごとに違う音の 30 秒の曲と、そのステムを作る。"""
    t = np.arange(SR * 30) / SR
    rng = np.random.default_rng(0)
    env = 0.5 + 0.5 * np.sin(2 * np.pi * t / 7)
    parts = {
        "vocals": 0.25 * np.sin(2 * np.pi * 330 * t) * env,
        "drums": 0.5 * rng.standard_normal(len(t)) * (np.sin(2 * np.pi * 2 * t) > 0.95),
        "bass": 0.35 * np.sin(2 * np.pi * 55 * t),
        "guitar": 0.2 * np.sign(np.sin(2 * np.pi * 196 * t)) * (1 - env),
        "piano": 0.15 * np.sin(2 * np.pi * 523 * t) * np.exp(-((t % 2) * 2)),
        "other": 0.05 * rng.standard_normal(len(t)),
    }
    mix = sum(parts.values())
    source = save_wav(dirpath / "demo song.wav", np.stack([mix, mix]).astype(np.float32), SR)
    out = dirpath / "out"
    for name in STEM_NAMES:
        x = parts[name].astype(np.float32)
        save_wav(stem_path(out, source, SeparationMode.FAST, name), np.stack([x, x]), SR)
    return source


class DemoSeparator:
    """画面確認用: 段階モードの「裏で作成中」を見せるため、ゆっくり進むだけの偽エンジン。"""

    def separate(self, audio, samplerate, mode, progress=None, cancel=None):
        from mu_mix.separation.base import SeparationCancelled

        for i in range(1000):
            if cancel is not None and cancel.is_set():
                raise SeparationCancelled()
            time.sleep(0.01)
            if progress:
                progress(min(0.05 + i / 400, 0.99))
        raise SeparationCancelled()


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    closed = "--closed" in sys.argv
    preset = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--preset=")), None)
    out_png = Path(args[0])
    app = QApplication(sys.argv[:1])
    apply_theme(app)
    tmp = Path(tempfile.mkdtemp())
    os.environ["MU_MIX_PREFS"] = str(tmp / "settings.json")  # 本物の設定を書き換えない
    source = synth_song(tmp)
    others = []
    for name in ("練習曲 B", "とても長い名前のライブ音源 2026 リマスター"):
        t = np.arange(SR) / SR
        x = (0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        others.append(save_wav(tmp / f"{name}.wav", np.stack([x, x]), SR))

    # 保存済みのステムとして扱わせるため manifest を作る
    from mu_mix.audio.mixer import load_stems
    from mu_mix.separation.base import SeparationResult
    from mu_mix.stems import write_stems

    paths = {n: stem_path(tmp / "out", source, SeparationMode.FAST, n) for n in STEM_NAMES}
    stems, sr = load_stems(paths)
    write_stems(
        tmp / "out",
        source,
        SeparationMode.FAST,
        SeparationResult({n: stems[i] for i, n in enumerate(STEM_NAMES)}, sr, "demo"),
        "demo",
    )

    w = MainWindow(output_root=tmp / "out", separator_factory=lambda **k: ("demo", DemoSeparator()))
    w.resize(*(int(v) for v in (args[1].split("x") if len(args) > 1 else (1280, 760))))
    w.show()
    w.playlist.add_paths([source, *others])
    w.open_file(source)
    deadline = time.monotonic() + 20
    while w.player is None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)
    # 見本の状態: ベースを消し、ドラムを上げ、ギターをソロ…ではなくミュート、ループ区間を設定
    w.strips["bass"].fader.setValue(None, emit=True)
    w.strips["drums"].fader.setValue(4.0, emit=True)
    w.strips["vocals"].fader.setValue(-6.0, emit=True)
    w.strips["other"].mute.setChecked(True)
    w.transport.speed_slider.setValue(16)  # 80%
    w.set_loop((8.0, 14.5), enable=True)
    w.transport.set_semitones(2, emit=True)
    w.transport.gap_combo.setCurrentIndex(2)
    w.transport.count_box.setChecked(True)
    if preset:
        w.apply_preset(preset)
    if closed:
        w.set_mix_open(False)
    w.toggle_play()
    end = time.monotonic() + 1.5
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.02)
    w.grab().save(str(out_png))
    print(f"saved {out_png}")
    w.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
