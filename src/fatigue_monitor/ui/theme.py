"""Colours and the application style sheet."""

from ..analyzer import Level

BG, PANEL, RAISED, BORDER = "#0f1318", "#171d24", "#212932", "#2d3742"
TEXT, MUTED, ACCENT = "#edf1f5", "#9aa7b5", "#5fb4e8"
LEVEL_COLOR = {Level.NORMAL: "#4cc38a", Level.LOW: "#f2c94c", Level.MEDIUM: "#f2994a", Level.CRITICAL: "#ff6b6b"}
# Level is always shown with its name and an instruction, never by colour alone.
LEVEL_NAME = {Level.NORMAL: "Awake", Level.LOW: "Early signs", Level.MEDIUM: "Drowsy", Level.CRITICAL: "Danger"}
LEVEL_ADVICE = {
    Level.NORMAL: "No signs of fatigue.",
    Level.LOW: "First signs of fatigue. Plan a break.",
    Level.MEDIUM: "Take a break at the next safe place.",
    Level.CRITICAL: "Stop as soon as it is safe.",
}

STYLE = f"""
* {{ font-family: "Segoe UI", "Inter", "Helvetica Neue", sans-serif; font-size: 14px; color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QFrame#card {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 12px; }}
QLabel#title {{ font-size: 19px; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#section {{ font-weight: 600; }}
QLabel#error {{ color: {LEVEL_COLOR[Level.CRITICAL]}; }}
QPushButton {{ background: {RAISED}; border: 1px solid {BORDER}; border-radius: 8px; padding: 9px 16px; }}
QPushButton:hover {{ border-color: {MUTED}; }}
QPushButton:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: 2px solid {ACCENT}; }}
QPushButton:disabled {{ color: #66727f; }}
QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: #07151f; font-weight: 600; }}
QPushButton#primary:hover {{ background: #83c7f0; }}
QPushButton#primary:disabled {{ background: {RAISED}; border-color: {BORDER}; color: #66727f; }}
QComboBox, QSpinBox, QDoubleSpinBox {{
  background: {RAISED}; border: 1px solid {BORDER}; border-radius: 8px; padding: 8px 10px; min-height: 20px; }}
QComboBox QAbstractItemView {{
  background: {RAISED}; border: 1px solid {BORDER}; selection-background-color: {BORDER}; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ padding: 5px 0; border-bottom: 1px solid {BORDER}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QCheckBox {{ spacing: 8px; }}
QToolTip {{ background: {RAISED}; border: 1px solid {BORDER}; padding: 6px; }}
"""
