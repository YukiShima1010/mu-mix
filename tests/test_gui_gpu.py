from mu_mix import gpu_hardware, prefs
from mu_mix.gui.main_window import MainWindow
from mu_mix.gui.workers import GpuStatus, gpu_worker

ARC = GpuStatus("xpu", "Intel(R) Arc(TM) 140V GPU")


def _window(qtbot, tmp_path, monkeypatch, answer=True):
    window = MainWindow(output_root=tmp_path / "out")
    qtbot.addWidget(window)
    asked = []
    monkeypatch.setattr(window, "ask_use_gpu", lambda name: asked.append(name) or answer)
    return window, asked


def _detect(qtbot, window, status):
    window.detect_gpu(gpu_worker(lambda: status))
    qtbot.waitUntil(window.device_btn.isEnabled)
    window.gpu_probe.wait()


def test_asks_once_and_remembers_the_answer(qtbot, tmp_path, monkeypatch):
    window, asked = _window(qtbot, tmp_path, monkeypatch, answer=True)
    _detect(qtbot, window, ARC)
    assert asked == [ARC.name]
    assert prefs.device_choice() == "gpu"
    assert window.device_btn.text() == "処理: GPU"

    _detect(qtbot, window, ARC)  # 次の起動では聞かない
    assert len(asked) == 1


def test_menu_switches_back_to_cpu(qtbot, tmp_path, monkeypatch):
    window, _ = _window(qtbot, tmp_path, monkeypatch)
    _detect(qtbot, window, ARC)
    cpu = next(a for a in window.device_menu.actions() if a.data() == "cpu")
    cpu.trigger()
    assert prefs.device_choice() == "cpu"
    assert window.device_btn.text() == "処理: CPU"


def test_apple_gpu_is_used_without_asking(qtbot, tmp_path, monkeypatch):
    window, asked = _window(qtbot, tmp_path, monkeypatch)
    _detect(qtbot, window, GpuStatus("mps", "Apple の GPU"))
    assert asked == []
    assert window.device_btn.text() == "処理: GPU"


def test_gpu_present_but_unusable_is_explained(qtbot, tmp_path, monkeypatch):
    window, asked = _window(qtbot, tmp_path, monkeypatch)
    _detect(qtbot, window, GpuStatus(unusable=ARC.name))
    assert asked == []
    texts = [a.text() for a in window.device_menu.actions()]
    assert f"{ARC.name} は、この版では使えません" in texts
    gpu = next(a for a in window.device_menu.actions() if a.data() == "gpu")
    assert not gpu.isEnabled()


def test_resolve_device(monkeypatch):
    from mu_mix.separation import demucs_engine

    monkeypatch.setattr(demucs_engine, "pick_device", lambda requested="auto": "xpu")
    assert demucs_engine.resolve_device(None) == "cpu"
    assert demucs_engine.resolve_device("gpu") == "xpu"
    assert demucs_engine.resolve_device("cpu") == "cpu"
    monkeypatch.setattr(demucs_engine, "pick_device", lambda requested="auto": "mps")
    assert demucs_engine.resolve_device(None) == "mps"


def test_adapter_names():
    assert isinstance(gpu_hardware.adapter_names(), list)  # Windows では実際に API を呼ぶ
    assert gpu_hardware.accelerator_name(["Intel(R) UHD Graphics"]) is None
    assert gpu_hardware.accelerator_name([ARC.name]) == ARC.name


def test_popup_returns_the_clicked_choice(qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    window = MainWindow(output_root=tmp_path)
    qtbot.addWidget(window)
    for label, expected in (("GPU に切り替える", True), ("CPU のまま", False)):

        def click(box, label=label):
            next(b for b in box.buttons() if b.text() == label).click()

        monkeypatch.setattr(QMessageBox, "exec", click)
        assert window.ask_use_gpu(ARC.name) is expected


def test_recent_keeps_ten_newest_first(tmp_path):
    from pathlib import Path

    for i in range(12):
        prefs.add_recent(Path(f"/m/{i}.mp3"))
    prefs.add_recent(Path("/m/5.mp3"))
    items = prefs.recent()
    assert len(items) == 10 and items[0] == Path("/m/5.mp3") and items.count(Path("/m/5.mp3")) == 1
