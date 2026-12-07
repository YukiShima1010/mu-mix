import numpy as np
import pytest

from mu_mix import cli
from mu_mix.audio.io import save_wav


def test_help(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--help"])
    assert e.value.code == 0
    assert "6 パート" in capsys.readouterr().out


def test_bad_mode_is_rejected():
    with pytest.raises(SystemExit) as e:
        cli.main(["x.wav", "--mode", "turbo"])
    assert e.value.code == 2


def test_cli_with_fake_separator(tmp_path, monkeypatch, capsys, fake_separator):
    pytest.importorskip("demucs")
    import mu_mix.separation.demucs_engine as eng

    monkeypatch.setattr(eng, "DemucsSeparator", lambda *a, **k: _with_device(fake_separator))
    src = save_wav(tmp_path / "s.wav", np.zeros((2, 4410), np.float32), 44100)
    assert cli.main([str(src), "--out", str(tmp_path / "out")]) == 0
    out = capsys.readouterr().out
    assert "分離が終わりました" in out
    assert "s_bass.wav" in out
    assert cli.main([str(src), "--out", str(tmp_path / "out")]) == 0
    assert "再利用" in capsys.readouterr().out


def test_cli_reports_load_error(tmp_path, capsys):
    pytest.importorskip("demucs")
    assert cli.main([str(tmp_path / "none.wav"), "--out", str(tmp_path)]) == 2
    assert "見つかりません" in capsys.readouterr().err


def _with_device(sep):
    sep.device = "fake"
    return sep
