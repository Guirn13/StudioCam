from __future__ import annotations

import ctypes
import sys

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QWidget

COLOR_CANVAS = "#0B0B0D"
COLOR_WINDOW = "#121215"
COLOR_CHROME = "#18181C"
COLOR_CARD = "#1E1E24"
COLOR_CARD_HOVER = "#24242C"
COLOR_INPUT = "#26262E"
COLOR_INPUT_HOVER = "#2E2E38"
COLOR_BORDER = "rgba(255, 255, 255, 0.08)"
COLOR_BORDER_TOP = "rgba(255, 255, 255, 0.13)"
COLOR_BORDER_STRONG = "rgba(255, 255, 255, 0.18)"

COLOR_TEXT_PRIMARY = "#F5F5F7"
COLOR_TEXT_SECONDARY = "#98989F"
COLOR_TEXT_TERTIARY = "#6E6E76"

COLOR_ACCENT = "#0A84FF"
COLOR_ACCENT_HOVER = "#409CFF"
COLOR_ACCENT_PRESSED = "#006EE6"
COLOR_SUCCESS = "#30D158"
COLOR_WARNING = "#FF9F0A"
COLOR_DANGER = "#FF453A"
COLOR_DANGER_HOVER = "#FF6961"


def apply_windows_dark_titlebar(window: QWidget) -> None:
    if sys.platform != "win32":
        return
    try:
        hwnd = int(window.winId())
        value = ctypes.c_int(1)
        for attr in (20, 19):
            res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                attr,
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
            if res == 0:
                break
    except (AttributeError, OSError, ValueError):
        return


def set_windows_app_user_model_id(app_id: str = "WebcamPro.Studio.Desktop.1") -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except (AttributeError, OSError):
        return


def build_stylesheet() -> str:
    return f"""
    QMainWindow, QWidget {{
        background-color: {COLOR_WINDOW};
        color: {COLOR_TEXT_PRIMARY};
        font-family: "Segoe UI Variable", "Segoe UI", "SF Pro Text", sans-serif;
        font-size: 12.5px;
    }}

    QWidget#TopToolbar {{
        background-color: {COLOR_CHROME};
        border-bottom: 1px solid {COLOR_BORDER};
    }}

    QWidget#SidebarContainer {{
        background-color: {COLOR_CHROME};
        border-left: 1px solid {COLOR_BORDER};
    }}

    QWidget#StudioCard {{
        background-color: {COLOR_CARD};
        border: 1px solid {COLOR_BORDER};
        border-top: 1px solid {COLOR_BORDER_TOP};
        border-radius: 12px;
    }}

    QWidget#StudioCard[disabledCard="true"] {{
        background-color: rgba(30, 30, 36, 0.55);
    }}

    QLabel {{
        background-color: transparent;
        color: {COLOR_TEXT_PRIMARY};
    }}

    QLabel#ToolbarCaption {{
        color: {COLOR_TEXT_SECONDARY};
        font-size: 11.5px;
        font-weight: 500;
    }}

    QLabel#SectionTitle {{
        color: {COLOR_TEXT_PRIMARY};
        font-size: 13px;
        font-weight: 600;
    }}

    QLabel#MutedCaption {{
        color: {COLOR_TEXT_SECONDARY};
        font-size: 11px;
    }}

    QLabel#MetricValue {{
        color: {COLOR_TEXT_SECONDARY};
        font-size: 11.5px;
        font-weight: 600;
    }}

    QLabel#AccentBadge {{
        color: #64D2FF;
        background-color: rgba(10, 132, 255, 0.14);
        border: 1px solid rgba(10, 132, 255, 0.28);
        border-radius: 8px;
        padding: 4px 10px;
        font-size: 11.5px;
        font-weight: 600;
    }}

    QLabel#TimingPill {{
        color: {COLOR_TEXT_SECONDARY};
        background-color: rgba(255, 255, 255, 0.05);
        border-radius: 7px;
        padding: 2px 7px;
        font-size: 10.5px;
        font-weight: 600;
    }}

    QLabel#StatusPillIdle {{
        color: {COLOR_TEXT_SECONDARY};
        background-color: rgba(255, 255, 255, 0.06);
        border: 1px solid {COLOR_BORDER};
        border-radius: 11px;
        padding: 4px 11px;
        font-size: 11.5px;
        font-weight: 600;
    }}

    QLabel#StatusPillLive {{
        color: {COLOR_SUCCESS};
        background-color: rgba(48, 209, 88, 0.14);
        border: 1px solid rgba(48, 209, 88, 0.35);
        border-radius: 11px;
        padding: 4px 11px;
        font-size: 11.5px;
        font-weight: 600;
    }}

    QLabel#StatusPillError {{
        color: {COLOR_DANGER};
        background-color: rgba(255, 69, 58, 0.14);
        border: 1px solid rgba(255, 69, 58, 0.35);
        border-radius: 11px;
        padding: 4px 11px;
        font-size: 11.5px;
        font-weight: 600;
    }}

    QPushButton {{
        background-color: {COLOR_INPUT};
        color: {COLOR_TEXT_PRIMARY};
        border: 1px solid {COLOR_BORDER};
        border-top: 1px solid {COLOR_BORDER_TOP};
        border-radius: 8px;
        padding: 6px 12px;
        font-weight: 500;
    }}

    QPushButton:hover {{
        background-color: {COLOR_INPUT_HOVER};
        border-color: {COLOR_BORDER_STRONG};
    }}

    QPushButton:pressed {{
        background-color: #1A1A20;
        padding-top: 7px;
        padding-bottom: 5px;
    }}

    QPushButton:disabled {{
        color: {COLOR_TEXT_TERTIARY};
        background-color: rgba(38, 38, 46, 0.45);
        border-color: rgba(255, 255, 255, 0.04);
    }}

    QPushButton[variant="primary"] {{
        background-color: {COLOR_ACCENT};
        color: #FFFFFF;
        border: 1px solid rgba(255, 255, 255, 0.16);
        font-weight: 600;
    }}

    QPushButton[variant="primary"]:hover {{
        background-color: {COLOR_ACCENT_HOVER};
    }}

    QPushButton[variant="primary"]:pressed {{
        background-color: {COLOR_ACCENT_PRESSED};
    }}

    QPushButton[variant="danger"] {{
        background-color: rgba(255, 69, 58, 0.18);
        color: #FF6961;
        border: 1px solid rgba(255, 69, 58, 0.42);
        font-weight: 600;
    }}

    QPushButton[variant="danger"]:hover {{
        background-color: rgba(255, 69, 58, 0.28);
        color: #FFFFFF;
    }}

    QPushButton[variant="danger"]:pressed {{
        background-color: {COLOR_DANGER};
        color: #FFFFFF;
    }}

    QPushButton[variant="ghost"] {{
        background-color: transparent;
        border: 1px solid transparent;
        color: {COLOR_TEXT_SECONDARY};
        padding: 5px 9px;
    }}

    QPushButton[variant="ghost"]:hover {{
        background-color: rgba(255, 255, 255, 0.07);
        color: {COLOR_TEXT_PRIMARY};
    }}

    QPushButton[variant="ghost"]:pressed {{
        background-color: rgba(255, 255, 255, 0.12);
    }}

    QPushButton#OverflowButton::menu-indicator {{
        image: none;
        width: 0px;
    }}

    QPushButton#CompareButton {{
        background-color: rgba(255, 255, 255, 0.05);
        border: 1px solid {COLOR_BORDER};
        border-radius: 9px;
        padding: 7px 12px;
        color: {COLOR_TEXT_PRIMARY};
        font-weight: 500;
    }}

    QPushButton#CompareButton:hover {{
        background-color: rgba(255, 255, 255, 0.09);
        border-color: {COLOR_BORDER_STRONG};
    }}

    QPushButton#CompareButton:pressed {{
        background-color: rgba(10, 132, 255, 0.22);
        border-color: rgba(10, 132, 255, 0.55);
        color: #FFFFFF;
    }}

    QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: {COLOR_INPUT};
        color: {COLOR_TEXT_PRIMARY};
        border: 1px solid {COLOR_BORDER};
        border-top: 1px solid {COLOR_BORDER_TOP};
        border-radius: 8px;
        padding: 5px 10px;
        min-height: 18px;
    }}

    QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
        background-color: {COLOR_INPUT_HOVER};
        border-color: {COLOR_BORDER_STRONG};
    }}

    QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
        color: {COLOR_TEXT_TERTIARY};
        background-color: rgba(38, 38, 46, 0.4);
    }}

    QComboBox::drop-down {{
        border: none;
        width: 22px;
    }}

    QComboBox::down-arrow {{
        width: 0px;
        height: 0px;
        border-left: 4px solid transparent;
        border-right: 4px solid transparent;
        border-top: 5px solid {COLOR_TEXT_SECONDARY};
        margin-right: 6px;
    }}

    QComboBox QAbstractItemView {{
        background-color: #202026;
        color: {COLOR_TEXT_PRIMARY};
        border: 1px solid {COLOR_BORDER_STRONG};
        border-radius: 10px;
        padding: 4px;
        selection-background-color: {COLOR_ACCENT};
        selection-color: #FFFFFF;
        outline: 0;
    }}

    QMenu {{
        background-color: #202026;
        color: {COLOR_TEXT_PRIMARY};
        border: 1px solid {COLOR_BORDER_STRONG};
        border-radius: 10px;
        padding: 5px;
    }}

    QMenu::item {{
        padding: 6px 18px 6px 12px;
        border-radius: 6px;
    }}

    QMenu::item:selected {{
        background-color: {COLOR_ACCENT};
        color: #FFFFFF;
    }}

    QMenu::separator {{
        height: 1px;
        background-color: {COLOR_BORDER};
        margin: 4px 8px;
    }}

    QScrollArea {{
        border: none;
        background-color: transparent;
    }}

    QScrollArea > QWidget > QWidget {{
        background-color: transparent;
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 7px;
        margin: 2px 1px 2px 1px;
    }}

    QScrollBar::handle:vertical {{
        background: rgba(255, 255, 255, 0.18);
        border-radius: 3px;
        min-height: 28px;
    }}

    QScrollBar::handle:vertical:hover {{
        background: rgba(255, 255, 255, 0.32);
    }}

    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
    }}

    QStatusBar {{
        background-color: {COLOR_CHROME};
        color: {COLOR_TEXT_SECONDARY};
        border-top: 1px solid {COLOR_BORDER};
        font-size: 11px;
        padding-left: 8px;
    }}

    QStatusBar::item {{
        border: none;
    }}

    QMessageBox, QInputDialog {{
        background-color: {COLOR_CHROME};
        color: {COLOR_TEXT_PRIMARY};
    }}

    QLineEdit {{
        background-color: {COLOR_INPUT};
        color: {COLOR_TEXT_PRIMARY};
        border: 1px solid {COLOR_BORDER_STRONG};
        border-radius: 8px;
        padding: 6px 10px;
    }}

    QLineEdit:focus {{
        border-color: {COLOR_ACCENT};
    }}
    """


def apply_studio_theme(app: QApplication) -> None:
    font = QFont("Segoe UI Variable", 9)
    if not font.exactMatch():
        font = QFont("Segoe UI", 9)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)
    app.setStyleSheet(build_stylesheet())
