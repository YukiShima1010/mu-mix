import numpy as np
import pytest

from mu_mix.audio.io import save_wav
from mu_mix.audio.mixer import (
    MixerState,
    clamp_db,
    db_to_gain,
    format_db,
    gain_to_db,
    load_stems,
)
from mu_mix.audio.transport import Transport
from mu_mix.separation.base import STEM_NAMES


def test_db_conversion():
    assert db_to_gain(0.0) == pytest.approx(1.0)
    assert db_to_gain(-6.0) == pytest.approx(0.501, abs=1e-3)
    assert db_to_gain(None) == 0.0
    assert db_to_gain(float("-inf")) == 0.0
    assert gain_to_db(1.0) == pytest.approx(0.0)
    assert gain_to_db(0.0) is None


def test_clamp():
    assert clamp_db(20.0) == 12.0
    assert clamp_db(-80.0) is None
    assert clamp_db(-60.0) == -60.0
    assert format_db(None) == "-∞ dB"
    assert format_db(4.0) == "+4.0 dB"


def test_default_all_unity():
    np.testing.assert_allclose(MixerState().effective_gains(), np.ones(6))


def test_mute_and_reset():
    s = MixerState()
    s.set_gain_db("drums", 6.0)
    s.set_mute("bass", True)
    g = dict(zip(STEM_NAMES, s.effective_gains(), strict=True))
    assert g["bass"] == 0.0
    assert g["drums"] == pytest.approx(1.995, abs=1e-3)
    s.reset_gain("drums")
    assert s.gains_db["drums"] == 0.0


def test_solo_only_solo_stems_play_and_mute_wins():
    s = MixerState()
    s.set_solo("guitar", True)
    s.set_solo("bass", True)
    s.set_mute("bass", True)
    g = dict(zip(STEM_NAMES, s.effective_gains(), strict=True))
    assert g["guitar"] == 1.0
    assert g["bass"] == 0.0  # ミュート優先
    assert sum(g.values()) == 1.0


def test_unknown_stem():
    with pytest.raises(KeyError):
        MixerState().set_gain_db("kazoo", 0)


def test_master():
    s = MixerState()
    s.set_master_db(None)
    assert s.master_gain() == 0.0


def test_mix_is_weighted_sum():
    rng = np.random.default_rng(1)
    stems = rng.standard_normal((6, 2, 1000)).astype(np.float32)
    gains = np.array([1, 0, 0.5, 0, 2, 1], dtype=np.float32)
    t = Transport(stems, 44100)
    t.read(10, gains)  # ゲインのランプを避けるため 1 回読んでおく
    out = t.read(500, gains)
    np.testing.assert_allclose(out, np.einsum("s,scn->cn", gains, stems[:, :, 10:510]), atol=1e-5)


def test_gain_change_is_ramped():
    stems = np.ones((6, 2, 2000), dtype=np.float32)
    t = Transport(stems, 44100)
    t.read(100, np.zeros(6, np.float32))
    out = t.read(100, np.ones(6, np.float32))
    assert out[0, 0] == pytest.approx(0.0)
    assert np.all(np.diff(out[0]) > 0)  # 段差なく増える
    assert out[0, -1] < 6.0


def test_load_stems_aligns_length(tmp_path):
    paths = {}
    for i, name in enumerate(STEM_NAMES):
        mono = i == 0
        data = np.zeros((1 if mono else 2, 1000 + i * 10), np.float32)
        paths[name] = save_wav(tmp_path / f"x_{name}.wav", data, 44100)
    stems, sr = load_stems(paths)
    assert stems.shape == (6, 2, 1000)
    assert sr == 44100
