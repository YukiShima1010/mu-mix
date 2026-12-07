import importlib.util
import sys
from pathlib import Path

LAUNCHER = Path(__file__).parents[1] / "packaging" / "launcher.py"


def _load():
    spec = importlib.util.spec_from_file_location("mu_mix_launcher", LAUNCHER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_redirect_output_writes_to_log_when_no_console(tmp_path, monkeypatch):
    launcher = _load()
    path = tmp_path / "logs" / "mu-mix.log"
    monkeypatch.setattr(launcher, "log_path", lambda: path)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)

    launcher.redirect_output()
    print("進捗", file=sys.stderr)
    sys.stderr.close()

    assert path.read_text(encoding="utf-8") == "進捗\n"
