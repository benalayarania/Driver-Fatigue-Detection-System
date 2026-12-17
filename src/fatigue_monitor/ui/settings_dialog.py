"""Settings form, generated from the field descriptions in `Settings`."""

from __future__ import annotations

from dataclasses import fields

from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..settings import Settings


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(600, 660)
        self.inputs: dict[str, QWidget] = {}
        form_box = QWidget()
        form = QFormLayout(form_box)
        form.setContentsMargins(0, 8, 12, 8)
        form.setSpacing(14)
        for f in fields(Settings):
            form.addRow(f.metadata["label"], self._row(f))
        self.fill(settings)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(form_box)
        self.error = QLabel(objectName="error")
        self.error.setWordWrap(True)
        defaults, cancel = QPushButton("Restore defaults"), QPushButton("Cancel")
        save = QPushButton("Save", objectName="primary")
        defaults.clicked.connect(lambda: self.fill(Settings()))
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self.save)
        save.setDefault(True)
        buttons = QHBoxLayout()
        buttons.addWidget(defaults)
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        intro = "The defaults are starting points, not medically validated limits."
        layout.addWidget(QLabel(intro, objectName="muted"))
        layout.addWidget(scroll, 1)
        layout.addWidget(self.error)
        layout.addLayout(buttons)

    def _row(self, f) -> QWidget:
        meta = f.metadata
        if isinstance(f.default, bool):
            control = QCheckBox(meta["help"])
            self.inputs[f.name] = control
            return control
        control = QSpinBox() if isinstance(f.default, int) else QDoubleSpinBox()
        control.setRange(meta["low"], meta["high"])
        unit = meta.get("unit", "")
        if isinstance(control, QDoubleSpinBox):
            control.setSingleStep(1.0 if unit == "°" else 0.05)
        control.setSuffix(f" {unit}" if unit == "s" else unit)
        control.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        control.wheelEvent = lambda event: event.ignore()  # scrolling the form must not change values
        control.setAccessibleName(meta["label"])
        self.inputs[f.name] = control
        note = QLabel(meta["help"], objectName="muted")
        note.setWordWrap(True)
        cell = QWidget()
        column = QVBoxLayout(cell)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(3)
        column.addWidget(control)
        column.addWidget(note)
        return cell

    def fill(self, settings: Settings) -> None:
        for name, control in self.inputs.items():
            value = getattr(settings, name)
            if isinstance(control, QCheckBox):
                control.setChecked(value)
            else:
                control.setValue(value)

    def value(self) -> Settings:
        return Settings(
            **{n: c.isChecked() if isinstance(c, QCheckBox) else c.value() for n, c in self.inputs.items()}
        )

    def save(self) -> None:
        problems = self.value().validate()
        self.error.setText("\n".join(problems))
        if not problems:
            self.accept()
