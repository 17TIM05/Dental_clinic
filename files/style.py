"""
Светлая тема с зелёным акцентом. Профессиональный медицинский стиль.

Палитра и названия констант сохранены — их используют окна приложения
(в том числе для определения статуса ячейки расписания по цвету фона).
"""
import os
import tempfile

from PyQt5.QtWidgets import QStyledItemDelegate, QStyle
from PyQt5.QtCore import Qt, QRectF
from PyQt5.QtGui import QBrush, QColor, QPen, QPainter, QFont


# ================= ПАЛИТРА =================
BG_APP = "#f3f6f5"
BG_CARD = "#ffffff"
BG_HOVER = "#f0f5f2"
BG_INPUT = "#ffffff"
BG_TABLE_ALT = "#fafcfb"
BG_HEADER = "#f6f9f7"

BORDER = "#e3e9e6"
BORDER_INPUT = "#d5ddd9"
BORDER_STRONG = "#c4d1c8"   # контрастная граница для сетки расписания
GRID_LINE = "#edf1ef"

ACCENT = "#2f9e64"
ACCENT_HOVER = "#278554"
ACCENT_PRESSED = "#1f6b44"
ACCENT_SOFT = "#e8f5ee"
ACCENT_SOFT_2 = "#d3ecdf"

TEXT_MAIN = "#1a1d1f"
TEXT_MUTED = "#6b7a72"
TEXT_SUBTLE = "#98a69e"
TEXT_ON_ACCENT = "#ffffff"

STATUS_FREE = "#d4f1dd"
STATUS_BUSY = "#fde0dc"
STATUS_PAST = "#d6e9f8"   # светло-голубой
STATUS_PENDING = "#fff4d6"

DANGER = "#d1453c"
DANGER_HOVER = "#b53a32"
DANGER_SOFT = "#fdecea"

WARNING = "#b7791f"
WARNING_SOFT = "#fff4d6"

INFO = "#2b6cb0"
INFO_SOFT = "#e6f0fa"

STAR_COLOR = "#f0a500"


# ================= ИКОНКИ ДЛЯ STYLESHEET =================
# Qt-stylesheet умеет подставлять картинки только из файлов, поэтому
# маленькие SVG-иконки (стрелки, галочка) один раз записываются
# во временную папку при импорте модуля.
_ICON_DIR = os.path.join(tempfile.gettempdir(), "dental_ais_ui_icons")

_ICON_SOURCES = {
    "chevron_down.svg":
        '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" '
        'viewBox="0 0 12 12"><path d="M2.5 4.5 L6 8 L9.5 4.5" fill="none" '
        f'stroke="{TEXT_MUTED}" stroke-width="1.6" stroke-linecap="round" '
        'stroke-linejoin="round"/></svg>',
    "chevron_up.svg":
        '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" '
        'viewBox="0 0 12 12"><path d="M2.5 7.5 L6 4 L9.5 7.5" fill="none" '
        f'stroke="{TEXT_MUTED}" stroke-width="1.6" stroke-linecap="round" '
        'stroke-linejoin="round"/></svg>',
    "chevron_left_white.svg":
        '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" '
        'viewBox="0 0 14 14"><path d="M8.5 3 L4.5 7 L8.5 11" fill="none" '
        'stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" '
        'stroke-linejoin="round"/></svg>',
    "chevron_right_white.svg":
        '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" '
        'viewBox="0 0 14 14"><path d="M5.5 3 L9.5 7 L5.5 11" fill="none" '
        'stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" '
        'stroke-linejoin="round"/></svg>',
    "check_white.svg":
        '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" '
        'viewBox="0 0 14 14"><path d="M3 7.3 L5.8 10 L11 4.2" fill="none" '
        'stroke="#ffffff" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round"/></svg>',
}


def _icon(name):
    """Возвращает путь к иконке (с прямыми слэшами — так требует Qt)."""
    path = os.path.join(_ICON_DIR, name)
    try:
        if not os.path.exists(path):
            os.makedirs(_ICON_DIR, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(_ICON_SOURCES[name])
    except OSError:
        return ""
    return path.replace("\\", "/")


ICON_CHEVRON_DOWN = _icon("chevron_down.svg")
ICON_CHEVRON_UP = _icon("chevron_up.svg")
ICON_PREV_WHITE = _icon("chevron_left_white.svg")
ICON_NEXT_WHITE = _icon("chevron_right_white.svg")
ICON_CHECK_WHITE = _icon("check_white.svg")


STYLESHEET = f"""
/* ================= БАЗА ================= */
QWidget {{
    background-color: {BG_APP};
    color: {TEXT_MAIN};
    font-family: "Segoe UI", "Inter", Arial, sans-serif;
    font-size: 13px;
}}
QLabel {{ background: transparent; }}
QWidget#clear {{ background: transparent; }}
QWidget#loginWindow {{ background-color: {BG_CARD}; }}

QToolTip {{
    background-color: {TEXT_MAIN}; color: white; border: none;
    padding: 6px 10px; border-radius: 6px; font-size: 12px;
}}

/* ================= ТИПОГРАФИКА ================= */
QLabel#pageTitle {{ font-size: 24px; font-weight: 700; color: {TEXT_MAIN}; }}
QLabel#pageSubtitle {{ color: {TEXT_MUTED}; font-size: 13px; }}
QLabel#sectionTitle {{ font-size: 16px; font-weight: 700; padding: 2px 0; }}
QLabel#fieldCaption {{
    color: {TEXT_MUTED}; font-size: 12px; font-weight: 600; padding-left: 2px;
}}
QLabel#mutedSmall {{ color: {TEXT_SUBTLE}; font-size: 11px; }}
QLabel#emptyState {{
    color: {TEXT_MUTED}; font-size: 14px; padding: 40px;
    background-color: {BG_CARD}; border: 1px dashed {BORDER_STRONG};
    border-radius: 14px;
}}

/* ================= ШАПКА ================= */
QFrame#headerBar {{ background-color: {BG_CARD}; border-bottom: 1px solid {BORDER}; }}
QLabel#headerBrand {{
    font-size: 15px; font-weight: 800; color: {TEXT_MAIN}; letter-spacing: 2px;
}}
QLabel#headerBrandSub {{ font-size: 11px; color: {TEXT_MUTED}; }}
QLabel#headerUserName {{ font-size: 13px; font-weight: 600; color: {TEXT_MAIN}; }}
QLabel#headerUserRole {{ font-size: 11px; color: {TEXT_MUTED}; }}
QFrame#vSeparator {{ background-color: {BORDER}; border: none; }}

QPushButton#bellButton {{
    background-color: transparent; border: none; border-radius: 10px;
    padding: 0; min-height: 0;
}}
QPushButton#bellButton:hover {{ background-color: {BG_HOVER}; }}
QPushButton#bellButton:pressed {{ background-color: {ACCENT_SOFT}; }}

QPushButton#logoutButton {{
    background-color: transparent; border: 1px solid {BORDER_INPUT};
    color: {TEXT_MUTED}; padding: 7px 16px; font-weight: 600;
}}
QPushButton#logoutButton:hover {{
    border: 1px solid {DANGER}; color: {DANGER}; background-color: {DANGER_SOFT};
}}

/* ================= БОКОВОЕ МЕНЮ ================= */
QFrame#sidebar {{ background-color: {BG_CARD}; border-right: 1px solid {BORDER}; }}
QLabel#navCaption {{
    color: {TEXT_SUBTLE}; font-size: 10px; font-weight: 700;
    letter-spacing: 1.5px; padding: 0 10px 6px 10px;
}}
QListWidget#navList {{
    background-color: {BG_CARD}; border: none; outline: none; padding: 0;
}}
QListWidget#navList::item {{
    color: {TEXT_MUTED}; padding: 11px 14px; margin: 2px 0;
    border-radius: 10px; font-weight: 600; font-size: 13px;
    border-left: 3px solid transparent;
}}
QListWidget#navList::item:hover {{ color: {TEXT_MAIN}; background-color: {BG_HOVER}; }}
QListWidget#navList::item:selected {{
    color: {ACCENT_PRESSED}; background-color: {ACCENT_SOFT};
    border-left: 3px solid {ACCENT};
}}
QLabel#sidebarFooter {{ color: {TEXT_SUBTLE}; font-size: 11px; padding: 0 10px; }}

/* ================= КАРТОЧКИ ================= */
QFrame#card {{
    background-color: {BG_CARD}; border: 1px solid {BORDER}; border-radius: 14px;
}}
QFrame#summaryBar {{
    background-color: {BG_CARD}; border: 1px solid {BORDER}; border-radius: 14px;
}}
QFrame#divider {{ background-color: {BORDER}; max-height: 1px; min-height: 1px; border: none; }}

QLabel#notification {{
    background-color: {ACCENT_SOFT}; color: {ACCENT_PRESSED};
    border: 1px solid {ACCENT_SOFT_2};
    padding: 12px 16px; border-radius: 10px; font-size: 13px; font-weight: 600;
}}
QLabel#badge {{
    background-color: {DANGER}; color: white; font-weight: 700;
    border-radius: 11px; padding: 2px 10px; font-size: 12px; min-width: 22px;
}}

/* Пилюли-метки */
QLabel#chip {{
    border-radius: 10px; padding: 3px 10px; font-size: 12px; font-weight: 600;
    background-color: {BG_HOVER}; color: {TEXT_MUTED};
}}
QLabel#chip[kind="accent"] {{ background-color: {ACCENT_SOFT}; color: {ACCENT_PRESSED}; }}
QLabel#chip[kind="info"] {{ background-color: {INFO_SOFT}; color: {INFO}; }}
QLabel#chip[kind="warning"] {{ background-color: {WARNING_SOFT}; color: {WARNING}; }}
QLabel#chip[kind="danger"] {{ background-color: {DANGER_SOFT}; color: {DANGER}; }}

QLabel#ratingBig {{ font-size: 15px; font-weight: 700; color: {STAR_COLOR}; }}
QLabel#ratingInline {{ font-size: 13px; font-weight: 600; color: {WARNING}; }}
QLabel#starLabel {{ font-size: 13px; color: {TEXT_MUTED}; padding-left: 8px; }}

/* Карточка врача на странице записи */
QLabel#doctorName {{ font-size: 16px; font-weight: 700; color: {TEXT_MAIN}; }}
QLabel#nearestValue {{ font-size: 14px; font-weight: 700; color: {ACCENT_PRESSED}; }}

/* Окно просмотра отзыва / рекомендации / деталей записи */
QFrame#detailCard {{
    background-color: {BG_HEADER}; border: 1px solid {BORDER}; border-radius: 12px;
}}
QLabel#detailCaption {{ color: {TEXT_MUTED}; font-size: 12px; font-weight: 600; }}
QLabel#detailValue {{ color: {TEXT_MAIN}; font-size: 13px; font-weight: 600; }}
QTextEdit#quoteBox {{
    background-color: {BG_CARD}; border: 1px solid {BORDER};
    border-left: 4px solid {ACCENT}; border-radius: 10px;
    padding: 12px 14px; font-size: 14px; color: {TEXT_MAIN};
}}

/* Результаты поиска врача */
QFrame#searchResults {{
    background-color: {BG_HEADER}; border: 1px solid {BORDER}; border-radius: 12px;
}}
QFrame#resultRow {{
    background-color: {BG_CARD}; border: 1px solid {BORDER}; border-radius: 10px;
}}
QFrame#resultRow:hover {{ background-color: {ACCENT_SOFT}; border: 1px solid {ACCENT_SOFT_2}; }}
QFrame#resultRow[current="true"] {{ border: 1px solid {ACCENT}; }}

/* Колонки дней со свободным временем */
QFrame#dayColumn {{
    background-color: {BG_CARD}; border: 1px solid {BORDER}; border-radius: 14px;
}}
QFrame#dayHeader {{
    background-color: {BG_HEADER}; border: none;
    border-bottom: 1px solid {BORDER};
    border-top-left-radius: 14px; border-top-right-radius: 14px;
}}
QFrame#dayHeader[today="true"] {{ background-color: {ACCENT_SOFT}; }}
QLabel#dayWeekday {{ font-size: 12px; font-weight: 600; color: {TEXT_MUTED}; }}
QLabel#dayDate {{ font-size: 17px; font-weight: 700; color: {TEXT_MAIN}; }}
QLabel#dayCount {{ font-size: 11px; color: {TEXT_SUBTLE}; }}
QLabel#dayPart {{
    font-size: 10px; font-weight: 700; color: {TEXT_SUBTLE}; letter-spacing: 1.2px;
}}

QPushButton#slotChip {{
    background-color: {BG_CARD}; color: {TEXT_MAIN};
    border: 1px solid {BORDER_INPUT}; border-radius: 8px;
    padding: 6px 4px; font-size: 13px; font-weight: 600; min-height: 20px;
}}
QPushButton#slotChip:hover {{
    border: 1px solid {ACCENT}; color: {ACCENT_PRESSED}; background-color: {ACCENT_SOFT};
}}
QPushButton#slotChip:checked {{
    background-color: {ACCENT}; color: white; border: 1px solid {ACCENT};
}}

QScrollArea#slotsScroll {{ background: transparent; border: none; }}
QWidget#slotsContainer {{ background: transparent; }}

/* ================= КНОПКИ ================= */
QPushButton {{
    background-color: {ACCENT}; color: {TEXT_ON_ACCENT}; border: none;
    border-radius: 9px; padding: 9px 18px; font-weight: 600; font-size: 13px;
    min-height: 18px;
}}
QPushButton:hover {{ background-color: {ACCENT_HOVER}; }}
QPushButton:pressed {{ background-color: {ACCENT_PRESSED}; }}
QPushButton:disabled {{ background-color: #dfe5e1; color: #9aa79f; }}
QPushButton:default {{ border: none; }}

QPushButton#primaryLarge {{ padding: 12px 18px; font-size: 14px; border-radius: 10px; }}

QPushButton#dangerButton {{
    background-color: {BG_CARD}; color: {DANGER}; border: 1px solid #f1c3bf;
}}
QPushButton#dangerButton:hover {{
    background-color: {DANGER}; color: white; border: 1px solid {DANGER};
}}
QPushButton#dangerButton:pressed {{ background-color: {DANGER_HOVER}; color: white; }}

QPushButton#secondaryButton {{
    background-color: {BG_CARD}; color: {TEXT_MAIN}; border: 1px solid {BORDER_INPUT};
}}
QPushButton#secondaryButton:hover {{
    background-color: {ACCENT_SOFT}; border: 1px solid {ACCENT}; color: {ACCENT_PRESSED};
}}
QPushButton#secondaryButton:pressed {{ background-color: {ACCENT_SOFT_2}; }}

QPushButton#pillButton {{
    background-color: {BG_HOVER}; color: {TEXT_MUTED}; border: 1px solid transparent;
    border-radius: 14px; padding: 5px 12px; font-size: 12px; font-weight: 600;
    min-height: 0;
}}
QPushButton#pillButton:hover {{
    background-color: {ACCENT_SOFT}; color: {ACCENT_PRESSED}; border: 1px solid {ACCENT_SOFT_2};
}}

/* ================= ПОЛЯ ВВОДА ================= */
QLineEdit, QComboBox, QDateEdit, QTimeEdit, QTextEdit, QSpinBox, QPlainTextEdit {{
    background-color: {BG_INPUT}; border: 1px solid {BORDER_INPUT}; border-radius: 9px;
    padding: 8px 12px; color: {TEXT_MAIN};
    selection-background-color: {ACCENT}; selection-color: white;
}}
QLineEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox {{ min-height: 20px; }}
QLineEdit:hover, QComboBox:hover, QDateEdit:hover, QTimeEdit:hover,
QTextEdit:hover, QSpinBox:hover {{ border: 1px solid #b9c7bf; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTimeEdit:focus,
QTextEdit:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border: 1px solid {ACCENT}; }}
QLineEdit:read-only {{ background-color: {BG_HEADER}; color: {TEXT_MUTED}; }}
QLineEdit#searchInput {{ padding-left: 6px; }}

QComboBox::drop-down, QDateEdit::drop-down {{
    subcontrol-origin: padding; subcontrol-position: center right;
    border: none; width: 30px;
}}
QComboBox::down-arrow, QDateEdit::down-arrow {{
    image: url("{ICON_CHEVRON_DOWN}"); width: 12px; height: 12px;
}}
QComboBox QAbstractItemView {{
    background-color: {BG_CARD}; selection-background-color: {ACCENT_SOFT};
    selection-color: {ACCENT_PRESSED}; border: 1px solid {BORDER};
    border-radius: 8px; outline: none; padding: 4px;
}}
QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 4px 8px; }}

QSpinBox, QTimeEdit {{ padding-right: 26px; }}
QSpinBox::up-button, QTimeEdit::up-button {{
    subcontrol-origin: border; subcontrol-position: top right;
    width: 24px; border: none; border-left: 1px solid {BORDER};
    border-top-right-radius: 9px; background: transparent;
}}
QSpinBox::down-button, QTimeEdit::down-button {{
    subcontrol-origin: border; subcontrol-position: bottom right;
    width: 24px; border: none; border-left: 1px solid {BORDER};
    border-bottom-right-radius: 9px; background: transparent;
}}
QSpinBox::up-button:hover, QTimeEdit::up-button:hover,
QSpinBox::down-button:hover, QTimeEdit::down-button:hover {{ background: {BG_HOVER}; }}
QSpinBox::up-arrow, QTimeEdit::up-arrow {{
    image: url("{ICON_CHEVRON_UP}"); width: 10px; height: 10px;
}}
QSpinBox::down-arrow, QTimeEdit::down-arrow {{
    image: url("{ICON_CHEVRON_DOWN}"); width: 10px; height: 10px;
}}

/* ================= ТАБЛИЦЫ ================= */
QTableWidget {{
    background-color: {BG_CARD}; alternate-background-color: {BG_TABLE_ALT};
    gridline-color: transparent; border: 1px solid {BORDER};
    border-radius: 12px; outline: none;
    selection-background-color: {ACCENT_SOFT}; selection-color: {TEXT_MAIN};
}}
QTableWidget::item {{
    padding: 4px 10px; border-bottom: 1px solid {GRID_LINE};
}}
QTableWidget::item:selected {{
    background-color: {ACCENT_SOFT}; color: {TEXT_MAIN};
}}
QHeaderView {{ background-color: {BG_HEADER}; border: none; }}
QHeaderView::section {{
    background-color: {BG_HEADER}; color: {TEXT_MUTED}; font-weight: 700;
    padding: 11px 10px; border: none; border-bottom: 1px solid {BORDER};
    font-size: 11px; letter-spacing: 0.4px;
}}
QTableCornerButton::section {{ background-color: {BG_HEADER}; border: none; }}

/* ================= ВКЛАДКИ ================= */
QTabWidget::pane {{
    border: 1px solid {BORDER}; border-radius: 12px; top: -1px;
    background-color: {BG_CARD};
}}
QStackedWidget#qt_tabwidget_stackedwidget {{ background-color: {BG_CARD}; }}
QStackedWidget#qt_tabwidget_stackedwidget > QWidget {{ background-color: {BG_CARD}; }}
QTabBar::tab {{
    background-color: transparent; color: {TEXT_MUTED}; padding: 10px 20px;
    margin-right: 4px; font-weight: 600; border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {ACCENT}; border-bottom: 2px solid {ACCENT}; }}
QTabBar::tab:hover {{ color: {TEXT_MAIN}; }}

QTabWidget#nsiTabs::pane {{
    border: 1px solid {BORDER}; border-radius: 12px; top: -1px;
    background-color: {BG_CARD}; padding: 4px;
}}
QTabWidget#nsiTabs QTabBar::tab {{
    background-color: transparent; color: {TEXT_MUTED};
    padding: 12px 24px; margin-right: 4px; font-weight: 600; font-size: 13px;
    border-bottom: 2px solid transparent; min-width: 180px;
}}
QTabWidget#nsiTabs QTabBar::tab:selected {{
    color: {ACCENT_PRESSED}; border-bottom: 2px solid {ACCENT};
    background-color: {ACCENT_SOFT};
    border-top-left-radius: 10px; border-top-right-radius: 10px;
}}
QTabWidget#nsiTabs QTabBar::tab:hover {{
    color: {TEXT_MAIN}; background-color: {BG_HOVER};
    border-top-left-radius: 10px; border-top-right-radius: 10px;
}}

/* ================= КАЛЕНДАРЬ ================= */
QCalendarWidget QWidget {{ background-color: {BG_CARD}; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{
    background-color: {ACCENT}; min-height: 40px;
}}
QCalendarWidget QToolButton {{
    background-color: transparent; color: white; font-weight: 700;
    border: none; border-radius: 6px; padding: 4px 10px; margin: 4px;
    min-height: 0;
}}
QCalendarWidget QToolButton:hover {{ background-color: {ACCENT_HOVER}; }}
QCalendarWidget QToolButton#qt_calendar_prevmonth {{
    qproperty-icon: url("{ICON_PREV_WHITE}");
}}
QCalendarWidget QToolButton#qt_calendar_nextmonth {{
    qproperty-icon: url("{ICON_NEXT_WHITE}");
}}
QCalendarWidget QToolButton::menu-indicator {{ image: none; }}
QCalendarWidget QMenu {{ background-color: {BG_CARD}; color: {TEXT_MAIN}; }}
QCalendarWidget QSpinBox {{
    background: white; color: {TEXT_MAIN}; padding: 2px 6px; min-height: 0;
}}
QCalendarWidget QAbstractItemView:enabled {{
    background-color: {BG_CARD}; color: {TEXT_MAIN};
    selection-background-color: {ACCENT}; selection-color: white;
    outline: none;
}}
QCalendarWidget QAbstractItemView:disabled {{ color: #c3ccc7; }}

/* ================= ДИАЛОГИ, ЧЕКБОКСЫ, МЕНЮ ================= */
QDialog {{ background-color: {BG_CARD}; }}
QMessageBox {{ background-color: {BG_CARD}; }}
QDialog QLabel {{ background: transparent; }}

QMenu {{
    background-color: {BG_CARD}; border: 1px solid {BORDER};
    border-radius: 8px; padding: 4px;
}}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background-color: {ACCENT_SOFT}; color: {ACCENT_PRESSED}; }}

QCheckBox {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border: 1px solid {BORDER_INPUT};
    border-radius: 5px; background: {BG_CARD};
}}
QCheckBox::indicator:hover {{ border: 1px solid {ACCENT}; }}
QCheckBox::indicator:checked {{
    background-color: {ACCENT}; border: 1px solid {ACCENT};
    image: url("{ICON_CHECK_WHITE}");
}}

QRadioButton {{ spacing: 8px; background: transparent; }}
QRadioButton::indicator {{
    width: 16px; height: 16px; border-radius: 9px;
    border: 1px solid {BORDER_INPUT}; background: {BG_CARD};
}}
QRadioButton::indicator:hover {{ border: 1px solid {ACCENT}; }}
QRadioButton::indicator:checked {{
    border: 5px solid {ACCENT}; background: {BG_CARD};
    width: 8px; height: 8px;
}}

/* ================= ПРОКРУТКА ================= */
QScrollArea {{ border: none; }}
QScrollBar:vertical {{
    background: transparent; width: 10px; margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #cdd6d1; border-radius: 3px; min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: {ACCENT}; }}
QScrollBar:horizontal {{
    background: transparent; height: 10px; margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: #cdd6d1; border-radius: 3px; min-width: 30px;
}}
QScrollBar::handle:horizontal:hover {{ background: {ACCENT}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


# Цвет текста для ячеек расписания — подбирается к цвету фона статуса
_STATUS_TEXT = {
    STATUS_FREE.lower(): "#1f6b44",
    STATUS_BUSY.lower(): "#9b2c24",
    STATUS_PAST.lower(): "#3b5f80",
}


class ScheduleItemDelegate(QStyledItemDelegate):
    """Делегат для сетки расписания.

    Сам рисует ячейку целиком: тонкую сетку, цветную «плашку» статуса
    со скруглёнными углами (цвет берётся из Qt.BackgroundRole),
    рамку выбранной ячейки и центрированный текст. Так обходится
    известная проблема Qt: правило QTableWidget::item в stylesheet
    отключает отрисовку фона из Qt.BackgroundRole.

    Сам цвет из BackgroundRole не меняется — по нему окна определяют
    статус ячейки при клике."""

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = option.rect
        is_time_col = index.column() == 0

        # 1. Белая подложка и тонкая сетка
        painter.fillRect(rect, QColor(BG_CARD))
        painter.setPen(QPen(QColor(GRID_LINE), 1))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.drawLine(rect.topRight(), rect.bottomRight())

        # 2. Цвет статуса
        bg = index.data(Qt.BackgroundRole)
        if isinstance(bg, QBrush):
            color = bg.color()
        elif bg is not None:
            color = QColor(bg)
        else:
            color = QColor(BG_CARD)

        inner = QRectF(rect).adjusted(3, 3, -3, -3)
        has_status = (not is_time_col
                      and color.name().lower() != BG_CARD.lower())
        if has_status:
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(inner, 6, 6)

        # 3. Выделенная ячейка — акцентная рамка
        if option.state & QStyle.State_Selected and not is_time_col:
            painter.setPen(QPen(QColor(ACCENT), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(inner.adjusted(1, 1, -1, -1), 6, 6)

        # 4. Текст
        text = index.data(Qt.DisplayRole)
        if text:
            font = QFont(option.font)
            custom_font = index.data(Qt.FontRole)
            if custom_font is not None:
                font = QFont(custom_font)
            if is_time_col:
                font.setBold(True)
                text_color = QColor(TEXT_MUTED)
            else:
                text_color = QColor(_STATUS_TEXT.get(color.name().lower(), TEXT_MAIN))
                font.setWeight(QFont.DemiBold)
            painter.setFont(font)
            painter.setPen(text_color)
            elided = painter.fontMetrics().elidedText(
                str(text), Qt.ElideRight, max(10, rect.width() - 10)
            )
            painter.drawText(rect, Qt.AlignCenter, elided)

        painter.restore()


def configure_table(table):
    from PyQt5.QtWidgets import QAbstractItemView, QHeaderView
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(44)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setCornerButtonEnabled(False)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.Stretch)
    header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    header.setHighlightSections(False)
    header.setFixedHeight(42)
    table.setMinimumHeight(220)
    table.setFocusPolicy(Qt.NoFocus)


def configure_schedule_grid(table):
    from PyQt5.QtWidgets import QAbstractItemView, QHeaderView
    table.setSelectionBehavior(QAbstractItemView.SelectItems)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setAlternatingRowColors(False)
    table.verticalHeader().setVisible(False)
    table.setShowGrid(False)
    table.setMouseTracking(True)

    # Кастомный делегат сам рисует фон (Qt.BackgroundRole),
    # скруглённую плашку статуса и сетку.
    table.setItemDelegate(ScheduleItemDelegate(table))

    table.setStyleSheet(f"""
        QTableWidget {{
            background-color: {BG_CARD};
            border: 1px solid {BORDER};
            border-radius: 12px;
            outline: none;
        }}
        QHeaderView::section {{
            background-color: {BG_HEADER};
            color: {TEXT_MUTED};
            font-weight: 700;
            padding: 8px 6px;
            border: none;
            border-bottom: 1px solid {BORDER};
            border-right: 1px solid {GRID_LINE};
            font-size: 11px;
        }}
    """)

    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.horizontalHeader().setHighlightSections(False)
    table.verticalHeader().setDefaultSectionSize(36)
    table.setFocusPolicy(Qt.NoFocus)