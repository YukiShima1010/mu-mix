import time

import numpy as np
import pytest
from audio_helpers import SR, make_stems

from mu_mix.audio.player import Player, RingBuffer


class FakeStream:
    """sounddevice の代わり。pump() でコールバックを手動で呼ぶ。"""

    def __init__(self, samplerate, callback):
        self.callback = callback
        self.started = False
        self.closed = False

    def start(self):
        self.started = True

    def stop(self):
        self.started = False

    def close(self):
        self.closed = True

    def pump(self, blocks=1, frames=512):
        outs = []
        for _ in range(blocks):
            out = np.zeros((frames, 2), np.float32)
            self.callback(out, frames)
            outs.append(out)
        return np.concatenate(outs)


@pytest.fixture
def player():
    streams = []

    def factory(sr, cb):
        streams.append(FakeStream(sr, cb))
        return streams[-1]

    p = Player(make_stems(3.0), SR, stream_factory=factory)
    p.streams = streams
    yield p
    p.close()


def _wait_fill(p, timeout=2.0):
    t0 = time.monotonic()
    while p.ring.fill() < 2048 and time.monotonic() - t0 < timeout:
        time.sleep(0.005)


def test_ring_buffer_wraps():
    rb = RingBuffer(2, 8)
    rb.write(np.arange(12, dtype=np.float32).reshape(2, 6))
    out = np.zeros((4, 2), np.float32)
    assert rb.read_into(out) == 4
    rb.write(np.ones((2, 5), np.float32))
    out = np.zeros((10, 2), np.float32)
    assert rb.read_into(out) == 7
    assert out[0, 0] == 4 and out[2, 0] == 1 and out[7, 0] == 0
    with pytest.raises(OverflowError):
        rb.write(np.zeros((2, 9), np.float32))


def test_play_outputs_sound(player):
    player.play()
    assert player.streams[0].started
    _wait_fill(player)
    out = player.streams[0].pump(4)
    assert np.abs(out).max() > 0.1
    assert player.underruns == 0


def test_pause_outputs_silence(player):
    player.play()
    _wait_fill(player)
    player.pause()
    assert np.abs(player.streams[0].pump(2)).max() == 0.0


def test_mute_all_reaches_output(player):
    player.play()
    _wait_fill(player)
    for name in ("vocals", "drums", "bass", "guitar", "piano", "other"):
        player.set_mute(name, True)
    # 先読み分を出し切った後は無音
    player.streams[0].pump(8)
    _wait_fill(player)
    player.streams[0].pump(6)
    _wait_fill(player)
    assert np.abs(player.streams[0].pump(2)).max() == 0.0


def test_seek_flushes_and_moves_position(player):
    player.play()
    _wait_fill(player)
    player.seek(2.0)
    player.streams[0].pump(1)  # ここでリングが捨てられる
    _wait_fill(player)
    assert 1.9 < player.position_sec < 2.1


def test_underrun_is_counted(player):
    player.play()
    player.streams[0].pump(50)  # レンダーが追いつく前に大量に読む
    assert player.underruns >= 1


def test_levels_and_duration(player):
    player.play()
    _wait_fill(player)
    lv = player.levels()
    assert set(lv) == {"vocals", "drums", "bass", "guitar", "piano", "other", "master"}
    assert max(lv["bass"]) > 0 and len(lv["master"]) == 2
    assert player.duration_sec == pytest.approx(3.0)


def test_close_stops_stream(player):
    player.play()
    player.close()
    assert player.streams[0].closed
