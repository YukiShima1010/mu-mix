"""リアルタイム再生（N-02, M-02）。

レンダースレッドが Renderer でリングバッファを先読みで埋め、
オーディオコールバックはリングバッファからコピーするだけにする（ロック・ログ・大きな確保をしない）。
GUI・CLI はこのクラスのメソッドだけを呼ぶ。
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from typing import Protocol

import numpy as np

from mu_mix.audio.mixer import Db, MixerState
from mu_mix.audio.renderer import (
    Command,
    EnableLoop,
    Renderer,
    ReplaceStems,
    Seek,
    SetLoop,
    SetLoopGap,
    SetPitch,
    SetSpeed,
)
from mu_mix.separation.base import STEM_NAMES

BLOCK = 512  # 出力ブロック（11.6 ms）
TARGET_FILL = 2560  # 先読み量（58 ms）
RING_CAPACITY = 16384


class PlayerError(Exception):
    """再生を始められないときのエラー。メッセージは画面に出せる日本語。"""


class OutputStream(Protocol):
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def close(self) -> None: ...


StreamFactory = Callable[[int, Callable], OutputStream]


class RingBuffer:
    """単一生産者・単一消費者のリングバッファ。

    書き込み位置・読み出し位置はそれぞれ片方のスレッドだけが更新する。
    Python の int の代入は GIL で原子的なのでロック不要。
    """

    def __init__(self, channels: int, capacity: int) -> None:
        self.buf = np.zeros((channels, capacity), dtype=np.float32)
        self.capacity = capacity
        self.write_pos = 0  # 生産者だけが更新
        self.read_pos = 0  # 消費者だけが更新

    def fill(self) -> int:
        return self.write_pos - self.read_pos

    def write(self, x: np.ndarray) -> None:
        n = x.shape[1]
        if n > self.capacity - self.fill():
            raise OverflowError("リングバッファが溢れました")
        i = self.write_pos % self.capacity
        first = min(n, self.capacity - i)
        self.buf[:, i : i + first] = x[:, :first]
        self.buf[:, : n - first] = x[:, first:]
        self.write_pos += n

    def read_into(self, out: np.ndarray) -> int:
        """out（[frames, channels]）に読み出し、読めたフレーム数を返す。足りない分は 0。"""
        n = min(out.shape[0], self.fill())
        i = self.read_pos % self.capacity
        first = min(n, self.capacity - i)
        out[:first] = self.buf[:, i : i + first].T
        out[first:n] = self.buf[:, : n - first].T
        out[n:] = 0.0
        self.read_pos += n
        return n

    def clear(self) -> None:
        """消費者側から呼ぶ（読み出し位置を書き込み位置に揃える）。"""
        self.read_pos = self.write_pos


def sounddevice_stream(samplerate: int, callback: Callable) -> OutputStream:
    try:
        import sounddevice as sd
    except OSError as e:  # PortAudio が無い（Linux で libportaudio2 未導入など）
        raise PlayerError(
            "音声出力を使えません（PortAudio が見つかりません）。"
            "Linux では `sudo apt install libportaudio2` が必要です。"
        ) from e

    def cb(outdata, frames, time_info, status):  # noqa: ARG001
        callback(outdata, frames)

    try:
        return sd.OutputStream(
            samplerate=samplerate,
            channels=2,
            dtype="float32",
            blocksize=BLOCK,
            latency="low",
            callback=cb,
        )
    except sd.PortAudioError as e:
        raise PlayerError(f"音声出力デバイスを開けません: {e}") from e


class NullStream:
    """音声デバイスを使わず、実時間でコールバックを呼ぶだけの出力（開発機・画面確認用）。

    環境変数 ``MU_MIX_AUDIO=null`` で使われる。
    """

    def __init__(self, samplerate: int, callback: Callable) -> None:
        self._callback = callback
        self._interval = BLOCK / samplerate
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._out = np.zeros((BLOCK, 2), dtype=np.float32)

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="mu-mix-null-audio", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        next_t = time.monotonic()
        while not self._stop.is_set():
            self._callback(self._out, BLOCK)
            next_t += self._interval
            time.sleep(max(0.0, next_t - time.monotonic()))

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1)

    def close(self) -> None:
        self.stop()


def default_stream_factory() -> StreamFactory:
    """``MU_MIX_AUDIO=null`` なら NullStream、それ以外は sounddevice。"""
    if os.environ.get("MU_MIX_AUDIO", "").lower() == "null":
        return NullStream
    return sounddevice_stream


class Player:
    def __init__(
        self,
        stems: np.ndarray,
        samplerate: int,
        state: MixerState | None = None,
        stream_factory: StreamFactory | None = None,
    ) -> None:
        self.renderer = Renderer(stems, samplerate, state)
        self.samplerate = samplerate
        self.ring = RingBuffer(2, RING_CAPACITY)
        self.underruns = 0
        self._stream_factory = stream_factory or default_stream_factory()
        self._stream: OutputStream | None = None
        self._playing = False
        self._flush = False  # シーク時: コールバック側でリングバッファを捨てる
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._rendered_pos = 0  # リングバッファ末尾に対応するステム上の位置

    # ---- 状態 ----
    @property
    def state(self) -> MixerState:
        return self.renderer.state

    @property
    def playing(self) -> bool:
        return self._playing

    @property
    def duration_sec(self) -> float:
        return self.renderer.transport.length / self.samplerate

    @property
    def speed(self) -> float:
        return self.renderer.speed

    @property
    def position_sec(self) -> float:
        """いま聞こえているおおよその位置（シークバー用）。"""
        ahead = self.ring.fill() * self.renderer.speed + self.renderer.latency_samples()
        pos = max(self._rendered_pos - ahead, 0)
        return pos / self.samplerate

    def levels(self) -> dict[str, tuple[float, float]]:
        """直近ブロックの左右のピーク（パートごと + master）。レベルメーター用（M-07）。"""
        peaks = self.renderer.transport.last_peaks
        out = {name: (float(peaks[i, 0]), float(peaks[i, 1])) for i, name in enumerate(STEM_NAMES)}
        master = self.renderer.master_peak
        out["master"] = (float(master[0]), float(master[1]))
        return out

    # ---- 操作 ----
    def set_gain_db(self, stem: str, db: Db) -> None:
        if stem == "master":
            self.state.set_master_db(db)
        else:
            self.state.set_gain_db(stem, db)

    def set_mute(self, stem: str, on: bool) -> None:
        self.state.set_mute(stem, on)

    def set_solo(self, stem: str, on: bool) -> None:
        self.state.set_solo(stem, on)

    def set_speed(self, speed: float) -> None:
        self._post(SetSpeed(speed))

    def set_semitones(self, semitones: int) -> None:
        self._post(SetPitch(semitones))

    def set_loop_gap(self, seconds: float, click: bool) -> None:
        self._post(SetLoopGap(seconds, click))

    def set_loop(self, a_sec: float | None, b_sec: float | None = None) -> None:
        if a_sec is None:
            self._post(SetLoop(None))
        else:
            self._post(SetLoop(int(a_sec * self.samplerate), int(b_sec * self.samplerate)))

    def enable_loop(self, on: bool) -> None:
        self._post(EnableLoop(on))

    def seek(self, sec: float) -> None:
        self._post(Seek(int(sec * self.samplerate)))
        self._flush = True

    def replace_stems(self, stems: np.ndarray) -> None:
        self._post(ReplaceStems(stems))

    def play(self) -> None:
        """再生を始める。出力デバイスを開けなければ PlayerError。"""
        if self.renderer.finished:
            self.seek(0)
        self._ensure_started()
        self._playing = True

    def pause(self) -> None:
        self._playing = False

    def toggle(self) -> None:
        self.pause() if self._playing else self.play()

    def stop(self) -> None:
        """停止して先頭に戻す。"""
        self._playing = False
        self.seek(0)

    def close(self) -> None:
        self._playing = False
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def __enter__(self) -> Player:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ---- 内部 ----
    def _post(self, cmd: Command) -> None:
        self.renderer.post(cmd)
        if self._thread is None:
            # 再生を始める前は反映する人がいないので、ここで反映する（位置・区間がすぐ読めるように）
            self.renderer.apply_pending()
            self._rendered_pos = self.renderer.transport.pos

    def _ensure_started(self) -> None:
        if self._stream is None:
            stream = self._stream_factory(self.samplerate, self._callback)
            try:
                stream.start()
            except Exception as e:  # sounddevice は PortAudioError を送出する
                stream.close()
                raise PlayerError(f"音声の再生を始められません: {e}") from e
            self._stream = stream
        if self._thread is None:
            self._thread = threading.Thread(
                target=self._render_loop, name="mu-mix-render", daemon=True
            )
            self._thread.start()

    def _render_loop(self) -> None:
        while not self._stop.is_set():
            if self._flush:
                # コールバックがリングを捨てるまで書かない
                time.sleep(0.002)
                continue
            if self.ring.fill() < TARGET_FILL and not self.renderer.finished:
                block = self.renderer.render(BLOCK)
                self.ring.write(block)
                self._rendered_pos = self.renderer.transport.pos
            else:
                if self.renderer.finished and self.ring.fill() == 0:
                    self._playing = False
                time.sleep(0.005)

    def _callback(self, outdata: np.ndarray, frames: int) -> None:
        """オーディオスレッド。コピーだけ行う。"""
        if self._flush:
            self.ring.clear()
            self._flush = False
        if not self._playing:
            outdata.fill(0.0)
            return
        got = self.ring.read_into(outdata)
        if got < frames and not self.renderer.finished:
            self.underruns += 1
