"""M-16: モードプリセットのロジック。"""

import pytest

from mu_mix.audio.mixer import MixerState
from mu_mix.presets import PRESETS, apply_preset, get_preset, match_preset
from mu_mix.separation.base import STEM_NAMES


def test_default_state_is_normal():
    assert match_preset(MixerState()).key == "normal"


def test_keys_are_unique_and_parts_are_valid():
    assert len({p.key for p in PRESETS}) == len(PRESETS)
    for p in PRESETS:
        assert p.mutes <= set(STEM_NAMES)
        assert set(p.gains_db) <= set(STEM_NAMES)
        assert p.color_stem is None or p.color_stem in STEM_NAMES


def test_karaoke_mutes_only_vocals():
    s = apply_preset(MixerState(), get_preset("karaoke"))
    assert s.mutes == {n: n == "vocals" for n in STEM_NAMES}
    assert all(s.gains_db[n] == 0.0 for n in STEM_NAMES)


def test_bass_preset_boosts_drums():
    s = apply_preset(MixerState(), get_preset("bass"))
    assert s.mutes["bass"] and not s.mutes["drums"]
    assert s.gains_db["drums"] == 3.0


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.key)
def test_applied_preset_is_matched(preset):
    assert match_preset(apply_preset(MixerState(), preset)) is preset


def test_apply_keeps_master_clears_solo_and_copies():
    state = MixerState()
    state.set_master_db(-6.0)
    state.set_solo("piano", True)
    state.set_gain_db("other", None)
    out = apply_preset(state, get_preset("guitar"))
    assert out.master_db == -6.0
    assert not any(out.solos.values())
    assert out.gains_db["other"] == 0.0
    assert state.solos["piano"]  # 元の状態は変えない


def test_manual_change_becomes_custom():
    s = apply_preset(MixerState(), get_preset("karaoke"))
    s.set_gain_db("bass", 2.0)
    assert match_preset(s) is None
    s = MixerState()
    s.set_solo("drums", True)
    assert match_preset(s) is None


def test_master_does_not_affect_match():
    s = MixerState()
    s.set_master_db(-12.0)
    assert match_preset(s).key == "normal"
