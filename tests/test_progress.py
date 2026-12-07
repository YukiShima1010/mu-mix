import threading

import pytest

pytest.importorskip("demucs")

from mu_mix.separation.demucs_engine import _Progress  # noqa: E402


def _info(offset, shift=0, state="end", length=1000, models=1):
    return {
        "state": state,
        "segment_offset": offset,
        "audio_length": length,
        "shift_idx": shift,
        "model_idx_in_bag": 0,
        "models": models,
    }


def test_progress_is_monotonic_and_scaled_by_shifts():
    values = []
    p = _Progress(shifts=2, progress=values.append, cancel=None)
    for shift in range(2):
        for off in (0, 500, 900):
            p(_info(off, shift))
    assert values == sorted(values)
    assert values[-1] == pytest.approx(0.95)
    assert all(v < 1.0 for v in values)


def test_start_events_are_ignored():
    values = []
    _Progress(1, values.append, None)(_info(500, state="start"))
    assert values == []


def test_cancel_raises_keyboard_interrupt():
    ev = threading.Event()
    ev.set()
    with pytest.raises(KeyboardInterrupt):
        _Progress(1, None, ev)(_info(0))
