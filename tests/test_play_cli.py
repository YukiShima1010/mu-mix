import pytest
from audio_helpers import SR, make_stems, peak_freq

from mu_mix import play_cli
from mu_mix.audio.io import AudioLoadError, load_audio, save_wav
from mu_mix.separation.base import STEM_NAMES


@pytest.fixture
def stem_dir(tmp_path):
    stems = make_stems(1.0)
    for i, name in enumerate(STEM_NAMES):
        save_wav(tmp_path / "song" / f"song_{name}.wav", stems[i], SR)
    return tmp_path / "song"


def test_find_stem_paths(stem_dir, tmp_path):
    paths = play_cli.find_stem_paths(stem_dir)
    assert set(paths) == set(STEM_NAMES)
    (stem_dir / "song_bass.wav").unlink()
    with pytest.raises(AudioLoadError, match="ベース"):
        play_cli.find_stem_paths(stem_dir)


def test_parse_db():
    assert play_cli.parse_db("-inf") is None
    assert play_cli.parse_db("+4") == 4.0
    assert play_cli.parse_db("-3dB") == -3.0
    assert play_cli.parse_gain_arg("bass=-inf") == ("bass", None)


def test_render_solo_and_speed(stem_dir, tmp_path):
    out = tmp_path / "out.wav"
    rc = play_cli.main(
        [str(stem_dir), "--render", str(out), "--speed", "0.5"]
        + [f"--gain={n}=-inf" for n in STEM_NAMES if n != "bass"]
    )
    assert rc == 0
    audio, sr = load_audio(out)
    assert audio.shape[1] == 2 * SR
    assert peak_freq(audio[0, SR // 2 :]) == pytest.approx(400, abs=5)


def test_bad_dir(tmp_path, capsys):
    assert play_cli.main([str(tmp_path / "nope")]) == 2
    assert "見つかりません" in capsys.readouterr().err


def test_handle_commands(stem_dir):
    from mu_mix.audio.mixer import load_stems
    from mu_mix.audio.player import Player

    class Null:
        def __init__(self, *a):
            pass

        start = stop = close = lambda self: None

    stems, sr = load_stems(play_cli.find_stem_paths(stem_dir))
    with Player(stems, sr, stream_factory=Null) as p:
        h = play_cli.handle_command
        assert h("bass -inf", p) and p.state.gains_db["bass"] is None
        assert h("m drums", p) and p.state.mutes["drums"]
        assert h("s guitar", p) and p.state.solos["guitar"]
        assert h("master -6", p) and p.state.master_db == -6.0
        assert h("speed 80", p)
        assert h("loop 0.1 0.6", p)
        assert h("seek 0.5", p)
        assert h("nonsense", p)
        assert h("bass abc", p)
        assert "速度" in play_cli.describe(p.state, p)
        assert not h("q", p)
