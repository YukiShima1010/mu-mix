import pytest
from PySide6.QtCore import QPoint, Qt

from mu_mix.gui.fader import Fader, db_to_pos, peak_to_pos, pos_to_db


@pytest.mark.parametrize("db", [12.0, 6.0, 0.0, -3.5, -12.0, -30.0, -59.0])
def test_roundtrip(db):
    assert pos_to_db(db_to_pos(db)) == pytest.approx(db, abs=1e-6)


def test_taper_points_and_monotonic():
    assert pos_to_db(1.0) == 12.0
    assert pos_to_db(0.75) == 0.0
    assert pos_to_db(0.0) is None
    assert db_to_pos(None) == 0.0
    values = [pos_to_db(i / 100) for i in range(3, 101)]
    assert values == sorted(values)


def test_meter_aligns_with_zero_db():
    assert peak_to_pos(1.0) == pytest.approx(0.75)
    assert peak_to_pos(0.0) == 0.0


@pytest.fixture
def fader(qtbot):
    f = Fader("#ff0000")
    f.resize(100, 300)
    qtbot.addWidget(f)
    f.show()
    return f


def test_click_top_sets_max(qtbot, fader):
    with qtbot.waitSignal(fader.valueChanged) as sig:
        qtbot.mouseClick(fader, Qt.MouseButton.LeftButton, pos=QPoint(50, 2))
    assert sig.args == [12.0]


def test_click_bottom_sets_minus_inf(qtbot, fader):
    qtbot.mouseClick(fader, Qt.MouseButton.LeftButton, pos=QPoint(50, 299))
    assert fader.value() is None


def test_double_click_resets(qtbot, fader):
    fader.setValue(-20.0)
    qtbot.mouseDClick(fader, Qt.MouseButton.LeftButton, pos=QPoint(50, 150))
    assert fader.value() == 0.0


def test_keys_nudge(qtbot, fader):
    fader.setFocus()
    qtbot.keyClick(fader, Qt.Key.Key_Up)
    assert fader.value() == 0.5
    qtbot.keyClick(fader, Qt.Key.Key_Down)
    qtbot.keyClick(fader, Qt.Key.Key_Down)
    assert fader.value() == -0.5


def test_meter_decays(fader):
    fader.set_level(1.0)
    fader.set_level(0.0)
    assert fader._meter == pytest.approx(0.8)


def test_meter_shows_left_and_right(fader):
    fader.set_level((0.5, 0.0))
    assert fader._meters == [0.5, 0.0]
