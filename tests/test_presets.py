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
        assert set(p.gains_db) <= set(STEM_NAMES)
        assert p.color_stem is None or p.color_stem in STEM_NAMES


def test_karaoke_lowers_vocals_and_boosts_drums():
    s = apply_preset(MixerState(), get_preset("karaoke"))
    assert s.gains_db == {**dict.fromkeys(STEM_NAMES, 0.0), "vocals": -6.0, "drums": 6.0}
    assert not any(s.mutes.values())


@pytest.mark.parametrize("stem", ["guitar", "piano", "bass", "drums"])
def test_instrument_preset_boosts_it_and_cuts_the_rest(stem):
    state = MixerState()
    state.set_mute(stem, True)
    s = apply_preset(state, get_preset(stem))
    assert s.gains_db == {n: 6.0 if n == stem else -6.0 for n in STEM_NAMES}
    assert not any(s.mutes.values())


def test_mute_becomes_custom():
    s = apply_preset(MixerState(), get_preset("bass"))
    s.set_mute("vocals", True)
    assert match_preset(s) is None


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
    assert out.gains_db["other"] == -6.0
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
