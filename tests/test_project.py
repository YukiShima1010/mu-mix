import json
from pathlib import Path

from mu_mix.project import (
    ProjectSettings,
    load_project,
    project_path,
    save_project,
)


def test_roundtrip(tmp_path):
    src = tmp_path / "My Song.mp3"
    s = ProjectSettings()
    s.mixer.set_gain_db("bass", None)
    s.mixer.set_gain_db("drums", 4.0)
    s.mixer.set_mute("vocals", True)
    s.mixer.set_solo("guitar", True)
    s.mixer.set_master_db(-3.0)
    s.speed = 0.8
    s.loop, s.loop_enabled = (30.0, 45.5), True
    s.position_sec = 31.2
    path = save_project(tmp_path, src, s)
    assert path == project_path(tmp_path, src) == tmp_path / "My Song" / "project.json"
    loaded = load_project(tmp_path, src)
    assert loaded.to_dict(src) == s.to_dict(src)
    assert loaded.mixer.gains_db["bass"] is None
    assert not loaded.is_default()


def test_missing_returns_none(tmp_path):
    assert load_project(tmp_path, tmp_path / "x.wav") is None


def test_broken_json_returns_none(tmp_path):
    src = tmp_path / "x.wav"
    p = project_path(tmp_path, src)
    p.parent.mkdir(parents=True)
    p.write_text("{ broken")
    assert load_project(tmp_path, src) is None


def test_invalid_values_fall_back(tmp_path):
    src = tmp_path / "x.wav"
    p = project_path(tmp_path, src)
    p.parent.mkdir(parents=True)
    p.write_text(
        json.dumps(
            {
                "version": 1,
                "mixer": {
                    "gains_db": {"bass": "loud", "drums": 99, "vocals": None},
                    "mutes": {"bass": "yes", "drums": True},
                    "master_db": True,
                },
                "speed": 7,
                "loop": [50, 10],
                "position_sec": -4,
            }
        )
    )
    s = load_project(tmp_path, src)
    assert s.mixer.gains_db["bass"] == 0.0
    assert s.mixer.gains_db["drums"] == 12.0  # 範囲に丸める
    assert s.mixer.gains_db["vocals"] is None
    assert not s.mixer.mutes["bass"] and s.mixer.mutes["drums"]
    assert s.mixer.master_db == 0.0
    assert s.speed == 1.5
    assert s.loop is None
    assert s.position_sec == 0.0


def test_default_detection():
    assert ProjectSettings().is_default()


def test_semitones_and_regions_roundtrip(tmp_path):
    from mu_mix.project import Region

    s = ProjectSettings(semitones=-3, regions=[Region("サビ", 61.0, 75.5)])
    save_project(tmp_path, Path("曲.mp3"), s)
    back = load_project(tmp_path, Path("曲.mp3"))
    assert back.semitones == -3
    assert back.regions == [Region("サビ", 61.0, 75.5)]


def test_bad_regions_are_dropped():
    s = ProjectSettings.from_dict(
        {
            "semitones": 99,
            "regions": [{"name": "x", "a": 5, "b": 1}, "bad", {"name": "ok", "a": 0, "b": 2}],
        }
    )
    assert s.semitones == 6
    assert [r.name for r in s.regions] == ["ok"]
