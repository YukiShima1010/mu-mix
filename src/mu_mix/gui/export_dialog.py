"""書き出しオプションのダイアログ（X-03, X-04, M-13）。"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLabel, QVBoxLayout, QWidget

from mu_mix.gui.transport_bar import format_semitones, format_time


@dataclass
class ExportOptions:
    apply_speed: bool
    region_only: bool
    apply_key: bool = False


class ExportDialog(QDialog):
    def __init__(
        self,
        speed: float,
        loop: tuple[float, float] | None,
        loop_enabled: bool,
        parent: QWidget,
        semitones: int = 0,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("書き出し")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("今の音量バランスで 1 つのファイルに書き出します。"))

        self.speed_box = QCheckBox(f"再生速度（{speed * 100:.0f}%）を反映する")
        self.speed_box.setEnabled(speed != 1.0)
        self.speed_box.setChecked(speed != 1.0)
        lay.addWidget(self.speed_box)

        self.key_box = QCheckBox(f"キー（{format_semitones(semitones)}）を反映する")
        self.key_box.setEnabled(semitones != 0)
        self.key_box.setChecked(semitones != 0)
        lay.addWidget(self.key_box)

        region = "区間なし" if loop is None else f"{format_time(loop[0])} 〜 {format_time(loop[1])}"
        self.region_box = QCheckBox(f"A-B ループ区間だけ書き出す（{region}）")
        self.region_box.setEnabled(loop is not None)
        self.region_box.setChecked(loop is not None and loop_enabled)
        lay.addWidget(self.region_box)

        note = QLabel("次の画面でファイル名と形式（WAV / MP3 / FLAC）を選びます。")
        note.setObjectName("sub")
        lay.addWidget(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("次へ")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("やめる")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def options(self) -> ExportOptions:
        return ExportOptions(
            self.speed_box.isChecked(), self.region_box.isChecked(), self.key_box.isChecked()
        )
