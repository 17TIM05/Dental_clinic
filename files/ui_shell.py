from datetime import date, timedelta

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame, QLabel, QListWidget,
    QComboBox, QDateEdit, QTextEdit,
    QListWidgetItem, QStackedWidget, QPushButton, QDialog, QScrollArea,
    QLineEdit, QGraphicsDropShadowEffect, QGraphicsOpacityEffect,
    QApplication,  # нужен для QApplication.beep() в StyledMessageBox
)
from PyQt5.QtCore import (
    Qt, QRectF, QPointF, QSize, QDate, QByteArray, QVariantAnimation,
    QEasingCurve, QPropertyAnimation, QParallelAnimationGroup, QTimer,
    QPoint, QEvent, pyqtSignal,
)
from PyQt5.QtGui import (
    QPainter, QColor, QFont, QPen, QPainterPath, QPixmap, QIcon,
    QLinearGradient, QFontMetrics,
)
from PyQt5.QtSvg import QSvgWidget, QSvgRenderer

from style import (
    ACCENT, ACCENT_SOFT, ACCENT_PRESSED, DANGER, DANGER_SOFT,
    WARNING, WARNING_SOFT, INFO, INFO_SOFT,
    TEXT_MAIN, TEXT_MUTED, TEXT_SUBTLE, STAR_COLOR, BG_HOVER,
)


# ================= ВСПОМОГАТЕЛЬНЫЕ ВИДЖЕТЫ =================
def initials_of(full_name):
    """«Иванов Пётр Сергеевич» → «ИП»."""
    parts = [p for p in (full_name or "").split() if p]
    if not parts:
        return "?"
    letters = parts[0][0]
    if len(parts) > 1:
        letters += parts[1][0]
    return letters.upper()


class Avatar(QWidget):
    """Круглый аватар с инициалами (вместо фотографии)."""

    def __init__(self, full_name="", size=36, parent=None):
        super().__init__(parent)
        self._size = size
        self._initials = initials_of(full_name)
        self.setFixedSize(size, size)

    def set_name(self, full_name):
        self._initials = initials_of(full_name)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ACCENT_SOFT))
        p.drawEllipse(QRectF(0, 0, self._size, self._size))
        p.setPen(QPen(QColor("#cfe8da"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(0.5, 0.5, self._size - 1, self._size - 1))
        font = QFont()
        font.setPixelSize(max(10, int(self._size * 0.38)))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor(ACCENT_PRESSED))
        p.drawText(self.rect(), Qt.AlignCenter, self._initials)


def _search_icon():
    pm = QPixmap(32, 32)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(TEXT_SUBTLE), 1.7)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.drawEllipse(QRectF(2.5, 2.5, 9, 9))
    p.drawLine(QPointF(10.2, 10.2), QPointF(13.5, 13.5))
    p.end()
    return QIcon(pm)


def make_search_input(placeholder="Поиск…"):
    """Поле поиска с иконкой лупы и кнопкой очистки."""
    edit = QLineEdit()
    edit.setObjectName("searchInput")
    edit.setPlaceholderText(placeholder)
    edit.setClearButtonEnabled(True)
    edit.addAction(_search_icon(), QLineEdit.LeadingPosition)
    return edit


def debounce_search(edit, handler, delay_ms=250):
    """Живой поиск без лишней нагрузки: handler вызывается не на каждую
    букву, а после короткой паузы в наборе (или сразу по Enter)."""
    timer = QTimer(edit)
    timer.setSingleShot(True)
    timer.setInterval(delay_ms)
    timer.timeout.connect(lambda: handler())
    edit.textChanged.connect(lambda *_: timer.start())

    def _now(*_):
        timer.stop()
        handler()

    edit.returnPressed.connect(_now)
    edit._debounce_timer = timer
    return timer


def make_field(caption, widget):
    """Подпись над полем ввода — как в веб-формах."""
    box = QWidget()
    box.setObjectName("clear")
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(6)
    lbl = QLabel(caption)
    lbl.setObjectName("fieldCaption")
    v.addWidget(lbl)
    if isinstance(widget, QWidget):
        v.addWidget(widget)
    else:
        v.addLayout(widget)
    return box


def make_chip(text, kind="accent"):
    """Пилюля-метка: kind = accent | info | warning | danger | neutral."""
    lbl = QLabel(text)
    lbl.setObjectName("chip")
    lbl.setProperty("kind", kind)
    return lbl


def set_chip_kind(label, kind):
    label.setProperty("kind", kind)
    label.style().unpolish(label)
    label.style().polish(label)


def add_shadow(widget, blur=28, y_offset=6, alpha=22):
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, y_offset)
    effect.setColor(QColor(20, 60, 40, alpha))
    widget.setGraphicsEffect(effect)
    return effect


# ================= ИКОНКИ БОКОВОГО МЕНЮ =================
# Линейные иконки 24×24 в стиле логотипа. «{c}» — цвет заливки
# для мелких точек; цвет линий подставляется в атрибут stroke.
TOOTH_PATH = (
    "M7 3C4.6 3 3.5 5 3.5 7.6c0 2.4.9 4 1.5 6 .7 2.6 1 7.4 3.3 7.4 "
    "1.9 0 1.9-4.4 3.7-4.4s1.8 4.4 3.7 4.4c2.3 0 2.6-4.8 3.3-7.4"
    ".6-2 1.5-3.6 1.5-6C20.5 5 19.4 3 17 3c-2 0-3 1-5 1S9 3 7 3z"
)

_CALENDAR = ('<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/>'
             '<path d="M3.5 10h17M8 3v4M16 3v4"/>')

_NAV_ICONS = {
    "calendar_plus": _CALENDAR + '<path d="M12 12.6v5.2M9.4 15.2h5.2"/>',
    "calendar_today": _CALENDAR + (
        '<rect x="7.3" y="12.8" width="4.4" height="4.4" rx="1.1" '
        'fill="{c}" stroke="none"/>'),
    "schedule": _CALENDAR + "".join(
        f'<circle cx="{x}" cy="{y}" r="1.05" fill="{{c}}" stroke="none"/>'
        for y in (13.6, 17.2) for x in (8, 12, 16)),
    "history": ('<path d="M3.6 12a8.4 8.4 0 1 0 2.5-6L3.4 8.6"/>'
                '<path d="M3.4 4v4.6H8"/><path d="M12 7.6V12l3 2"/>'),
    "clock": ('<circle cx="12" cy="12" r="8.5"/>'
              '<path d="M12 7.5V12l3 2"/>'),
    "alert": ('<circle cx="12" cy="12" r="8.5"/><path d="M12 7.4v5.4"/>'
              '<circle cx="12" cy="16.4" r="1.1" fill="{c}" stroke="none"/>'),
    "check": ('<circle cx="12" cy="12" r="8.5"/>'
              '<path d="M8 12.3l2.7 2.7L16 9.7"/>'),
    "users": ('<circle cx="9" cy="8" r="3.5"/>'
              '<path d="M2.8 20c0-3.6 2.8-6 6.2-6s6.2 2.4 6.2 6"/>'
              '<path d="M15.6 4.7a3.4 3.4 0 0 1 0 6.6"/>'
              '<path d="M18.2 14.5c1.9.8 3 2.8 3 5.5"/>'),
    "user": ('<circle cx="12" cy="8" r="4"/>'
             '<path d="M4.6 20.6c0-4.1 3.3-6.6 7.4-6.6s7.4 2.5 7.4 6.6"/>'),
    "doctor": ('<circle cx="12" cy="7.4" r="3.9"/>'
               '<path d="M4.6 20.6c0-4 3.3-6.6 7.4-6.6s7.4 2.6 7.4 6.6"/>'
               '<path d="M12 15.9v3.6M10.2 17.7h3.6"/>'),
    "tooth": f'<path d="{TOOTH_PATH}"/>',
    "book": ('<path d="M5 18.5V5.5A2.5 2.5 0 0 1 7.5 3H19v13.5H7.5'
             'A2.5 2.5 0 0 0 5 19a2 2 0 0 0 2 2h12"/>'
             '<path d="M9 7.5h6M9 11h4"/>'),
    "star": ('<path d="M12 3.6l2.6 5.3 5.8.85-4.2 4.1 1 5.8L12 16.9'
             'l-5.2 2.75 1-5.8-4.2-4.1 5.8-.85z"/>'),
    "chart": ('<path d="M3.5 20.5h17"/>'
              '<rect x="5.2" y="12" width="3.2" height="5.5" rx="1"/>'
              '<rect x="10.4" y="6.5" width="3.2" height="11" rx="1"/>'
              '<rect x="15.6" y="9.5" width="3.2" height="8" rx="1"/>'),
    "cancel": ('<circle cx="12" cy="12" r="8.5"/>'
               '<path d="M9.2 9.2l5.6 5.6M14.8 9.2l-5.6 5.6"/>'),
    "noshow": ('<circle cx="12" cy="12" r="8.5"/>'
               '<path d="M6.2 6.2l11.6 11.6"/>'),
    # ---- кнопки действий ----
    "calendar_check": _CALENDAR + '<path d="M8.8 15.3l2.2 2.2 4.3-4.4"/>',
    "calendar_x": _CALENDAR + '<path d="M9.9 13.1l4.2 4.2M14.1 13.1l-4.2 4.2"/>',
    "file_down": ('<path d="M14 3H7.5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h9'
                  'a2 2 0 0 0 2-2V7.5z"/><path d="M14 3v4.5h4.5"/>'
                  '<path d="M12 10.5v6.5M9.4 14.4L12 17l2.6-2.6"/>'),
    "grid_plus": ('<rect x="3.5" y="3.5" width="7" height="7" rx="1.6"/>'
                  '<rect x="13.5" y="3.5" width="7" height="7" rx="1.6"/>'
                  '<rect x="3.5" y="13.5" width="7" height="7" rx="1.6"/>'
                  '<path d="M17 14v6M14 17h6"/>'),
    "logout": ('<path d="M14 4h3.5A1.5 1.5 0 0 1 19 5.5v13a1.5 1.5 0 0 1'
               '-1.5 1.5H14"/><path d="M9.5 8L5.5 12l4 4M5.5 12h9.5"/>'),
    # ---- отчёты ----
    "coin": ('<circle cx="12" cy="12" r="8.5"/>'
             '<path d="M10.2 16.6V7.4h2.9a2.5 2.5 0 0 1 0 5H8.6M8.6 14.6h4.6"/>'),
    "load": ('<circle cx="9" cy="7.6" r="3.3"/>'
             '<path d="M3 19.6c0-3.3 2.6-5.7 6-5.7 1 0 1.9.2 2.7.5"/>'
             '<circle cx="17" cy="16.6" r="4.3"/>'
             '<path d="M17 14.5v2.3l1.5 1"/>'),
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/>',
    "receipt": ('<path d="M6 3.5h12v17l-2-1.4-2 1.4-2-1.4-2 1.4-2-1.4-2 1.4z"/>'
                '<path d="M9 8h6M9 11.5h6M9 15h3.5"/>'),
    "dot": '<circle cx="12" cy="12" r="3" fill="{c}" stroke="none"/>',
}

# Пункт меню → иконка. Окна передают только название страницы.
NAV_ICON_BY_LABEL = {
    "Запись на приём": "calendar_plus",
    "История записей": "history",
    "История": "history",
    "Записи на сегодня": "calendar_today",
    "Предстоящие": "clock",
    "Предстоящие посещения": "clock",
    "Требует проверки": "alert",
    "Расписание": "schedule",
    "Отзывы": "star",
    "Пользователи": "users",
    "Врачи": "doctor",
    "Услуги": "tooth",
    "Справочники": "book",
    "Завершённые посещения": "check",
    "Отчёты": "chart",
    "Мой профиль": "user",
}

# Подпись под названием кабинета в шапке: «СТОМАТОЛОГИЯ / Дентал»
CLINIC_SUBTITLE = "Дентал"

NAV_ICON_SIZE = 20   # размер самой иконки
NAV_ICON_GAP = 10    # отступ от иконки до текста пункта


def line_icon_svg(key, color, stroke_width=1.8):
    body = _NAV_ICONS.get(key, _NAV_ICONS["dot"]).replace("{c}", color)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="{stroke_width}" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</svg>'
    )


def _icon_pixmap(key, color, scale):
    """Иконка с прозрачным «хвостом» справа — он даёт отступ до текста."""
    renderer = QSvgRenderer(QByteArray(line_icon_svg(key, color).encode("utf-8")))
    pm = QPixmap(int((NAV_ICON_SIZE + NAV_ICON_GAP) * scale),
                 int(NAV_ICON_SIZE * scale))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    renderer.render(p, QRectF(0, 0, NAV_ICON_SIZE * scale, NAV_ICON_SIZE * scale))
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm


def nav_icon(key):
    """Обычный пункт — серая иконка, выбранный — акцентная."""
    icon = QIcon()
    for scale in (1, 2):
        icon.addPixmap(_icon_pixmap(key, TEXT_MUTED, scale), QIcon.Normal)
        icon.addPixmap(_icon_pixmap(key, ACCENT, scale), QIcon.Selected)
    return icon


# ================= КОЛОКОЛЬЧИК =================
class BellButton(QPushButton):
    """Кнопка-колокольчик с бейджем количества уведомлений.

    И колокольчик, и бейдж рисуются в paintEvent, поэтому клик
    срабатывает по всей кнопке (включая область бейджа)."""

    def __init__(self, parent=None):
        super().__init__("", parent)
        self._badge_count = 0
        self.setObjectName("bellButton")
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Уведомления")
        self.setFixedSize(44, 44)

    def set_user_name(self, full_name):
        """Обновляет имя и инициалы в шапке (после смены ФИО)."""
        self.header_user_name.setText(full_name)
        self.header_avatar.set_name(full_name)

    def set_badge(self, count):
        self._badge_count = int(count or 0)
        self.setToolTip(
            f"Уведомления: {self._badge_count}" if self._badge_count
            else "Новых уведомлений нет"
        )
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)   # фон при наведении — из stylesheet
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        color = QColor(TEXT_MAIN if self.underMouse() else TEXT_MUTED)
        pen = QPen(color, 1.7)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        cx = self.width() / 2
        cy = self.height() / 2 + 1
        path = QPainterPath()
        path.moveTo(cx - 6.5, cy + 4)
        path.lineTo(cx - 6.5, cy - 1.5)
        path.cubicTo(cx - 6.5, cy - 6.5, cx - 3.5, cy - 9, cx, cy - 9)
        path.cubicTo(cx + 3.5, cy - 9, cx + 6.5, cy - 6.5, cx + 6.5, cy - 1.5)
        path.lineTo(cx + 6.5, cy + 4)
        path.lineTo(cx + 8.5, cy + 6)
        path.lineTo(cx - 8.5, cy + 6)
        path.closeSubpath()
        p.drawPath(path)
        p.drawArc(QRectF(cx - 2.5, cy + 5.2, 5, 4.6), 180 * 16, 180 * 16)
        p.drawLine(QPointF(cx, cy - 9), QPointF(cx, cy - 10.8))

        if self._badge_count <= 0:
            return

        text = str(self._badge_count) if self._badge_count < 100 else "99+"
        font = QFont()
        font.setPixelSize(10)
        font.setBold(True)
        p.setFont(font)
        text_w = p.fontMetrics().horizontalAdvance(text)
        h = 17.0
        w = max(h, text_w + 10.0)
        x = cx + 1
        y = 4.0
        badge = QRectF(x, y, w, h)

        p.setPen(QPen(QColor("white"), 2))
        p.setBrush(QColor(DANGER))
        p.drawRoundedRect(badge, h / 2, h / 2)
        p.setPen(QColor("white"))
        p.drawText(badge, Qt.AlignCenter, text)


# ================= КАРКАС ОКНА =================
class AppShell(QWidget):
    def __init__(self, brand_title, user_full_name, user_role_label,
                 on_logout, on_bell_clicked=None):
        super().__init__()
        self._on_logout = on_logout
        self._on_bell_clicked = on_bell_clicked
        self._build_ui(brand_title, user_full_name, user_role_label)

    def _build_ui(self, brand_title, user_full_name, user_role_label):
        # ---------- Шапка ----------
        header = QFrame()
        header.setObjectName("headerBar")
        header.setFixedHeight(68)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(24, 0, 24, 0)
        header_layout.setSpacing(0)

        logo = QSvgWidget("logo.svg")
        logo.setFixedSize(40, 40)

        brand_col = QVBoxLayout()
        brand_col.setSpacing(0)
        brand_col.setContentsMargins(0, 0, 0, 0)
        brand = QLabel(brand_title)
        brand.setObjectName("headerBrand")
        brand_sub = QLabel(CLINIC_SUBTITLE)
        brand_sub.setObjectName("headerBrandSub")
        brand_col.addStretch()
        brand_col.addWidget(brand)
        brand_col.addWidget(brand_sub)
        brand_col.addStretch()

        header_layout.addWidget(logo)
        header_layout.addSpacing(12)
        header_layout.addLayout(brand_col)
        header_layout.addStretch()

        self.bell_button = BellButton()
        self.bell_button.clicked.connect(self._on_bell)
        if self._on_bell_clicked is None:
            self.bell_button.hide()

        separator = QFrame()
        separator.setObjectName("vSeparator")
        separator.setFixedSize(1, 30)

        avatar = self.header_avatar = Avatar(user_full_name, size=38)

        user_col = QVBoxLayout()
        user_col.setSpacing(1)
        user_col.setContentsMargins(0, 0, 0, 0)
        user_name = self.header_user_name = QLabel(user_full_name)
        user_name.setObjectName("headerUserName")
        user_role = QLabel(user_role_label)
        user_role.setObjectName("headerUserRole")
        user_col.addStretch()
        user_col.addWidget(user_name)
        user_col.addWidget(user_role)
        user_col.addStretch()

        logout_btn = QPushButton("Выйти")
        logout_btn.setObjectName("logoutButton")
        set_button_icon(logout_btn, "logout", TEXT_MUTED)
        logout_btn.setCursor(Qt.PointingHandCursor)
        logout_btn.clicked.connect(self._on_logout)

        header_layout.addWidget(self.bell_button)
        header_layout.addSpacing(14)
        header_layout.addWidget(separator)
        header_layout.addSpacing(16)
        header_layout.addWidget(avatar)
        header_layout.addSpacing(10)
        header_layout.addLayout(user_col)
        header_layout.addSpacing(22)
        header_layout.addWidget(logout_btn)

        # ---------- Боковое меню ----------
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(240)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(12, 20, 12, 16)
        sidebar_layout.setSpacing(4)

        nav_caption = QLabel("МЕНЮ")
        nav_caption.setObjectName("navCaption")
        sidebar_layout.addWidget(nav_caption)

        self.nav_list = QListWidget()
        self.nav_list.setObjectName("navList")
        self.nav_list.setFocusPolicy(Qt.NoFocus)
        self.nav_list.setCursor(Qt.PointingHandCursor)
        self.nav_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav_list.setIconSize(
            QSize(NAV_ICON_SIZE + NAV_ICON_GAP, NAV_ICON_SIZE)
        )
        sidebar_layout.addWidget(self.nav_list, stretch=1)


        # ---------- Контент ----------
        self.stack = QStackedWidget()
        self.nav_list.currentRowChanged.connect(self.stack.setCurrentIndex)

        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)
        body_row.addWidget(sidebar)
        body_row.addWidget(self.stack, stretch=1)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(header)
        outer.addLayout(body_row)

    def add_page(self, label, widget, icon_key=None):
        """Добавляет страницу. Страница помещается в область прокрутки,
        чтобы длинные формы не «сжимались» на небольших экранах.
        Иконка пункта меню подбирается по названию страницы."""
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(widget)

        key = icon_key or NAV_ICON_BY_LABEL.get(label, "dot")
        item = QListWidgetItem(nav_icon(key), label)
        item.setSizeHint(QSize(0, 44))
        self.nav_list.addItem(item)
        self.stack.addWidget(scroll)
        if self.nav_list.count() == 1:
            self.nav_list.setCurrentRow(0)

    def _on_bell(self):
        if self._on_bell_clicked:
            self._on_bell_clicked()

    def set_badge(self, count):
        """Устанавливает количество уведомлений на колокольчике.
        count == 0 или None → бейдж скрывается."""
        self.bell_button.set_badge(count or 0)


def make_page_container():
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(32, 28, 32, 28)
    layout.setSpacing(16)
    return widget, layout


# ================= КОМПАКТНОЕ МОДАЛЬНОЕ ОКНО =================
_DIALOG_KINDS = {
    #            символ  цвет      фон
    "info":     ("i",    ACCENT,   ACCENT_SOFT),
    "warning":  ("!",    WARNING,  WARNING_SOFT),
    "critical": ("×",    DANGER,   DANGER_SOFT),
    "question": ("?",    INFO,     INFO_SOFT),
}


def _dialog_icon(kind, size=44):
    symbol, fg, bg = _DIALOG_KINDS.get(kind, _DIALOG_KINDS["info"])
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(bg))
    p.drawEllipse(QRectF(0, 0, size, size))
    font = QFont()
    font.setPixelSize(int(size * (0.62 if symbol == "×" else 0.5)))
    font.setBold(True)
    p.setFont(font)
    p.setPen(QColor(fg))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, symbol)
    p.end()
    return pm


class StyledMessageBox(QDialog):
    """Компактное модальное окно вместо QMessageBox.

    Позволяет полностью контролировать отступы, иконку, перенос
    текста и расположение кнопок — в отличие от QMessageBox, чья
    внутренняя сеточная раскладка оставляет огромные пробелы между
    иконкой и текстом."""

    def __init__(self, parent, icon_type, title, text, confirm=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(400)
        self.setMaximumWidth(580)

        # Системный звук — как у стандартного QMessageBox.
        #Раскомментировать следующую строку (QApplication.beep()) для того что бы звук проигрывался при всплывающих предупреждениях!
        #QApplication.beep()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(20)

        row = QHBoxLayout()
        row.setSpacing(16)

        icon_lbl = QLabel()
        icon_lbl.setFixedSize(44, 44)
        icon_lbl.setPixmap(_dialog_icon(icon_type))
        row.addWidget(icon_lbl, alignment=Qt.AlignTop)

        text_col = QVBoxLayout()
        text_col.setSpacing(4)
        title_lbl = QLabel(title)
        title_lbl.setStyleSheet(
            f"font-size: 15px; font-weight: 700; color: {TEXT_MAIN};"
        )
        text_col.addWidget(title_lbl)

        text_lbl = QLabel(text)
        text_lbl.setWordWrap(True)
        text_lbl.setStyleSheet(
            f"font-size: 13px; color: {TEXT_MUTED}; background: transparent;"
        )
        text_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        text_col.addWidget(text_lbl)
        row.addLayout(text_col, stretch=1)

        layout.addLayout(row)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()

        if confirm:
            no_btn = QPushButton("Нет")
            no_btn.setObjectName("secondaryButton")
            no_btn.setMinimumWidth(100)
            no_btn.setCursor(Qt.PointingHandCursor)
            no_btn.clicked.connect(self.reject)
            btn_row.addWidget(no_btn)

            yes_btn = QPushButton("Да")
            yes_btn.setMinimumWidth(100)
            yes_btn.setDefault(True)
            yes_btn.setCursor(Qt.PointingHandCursor)
            yes_btn.clicked.connect(self.accept)
            btn_row.addWidget(yes_btn)
        else:
            ok_btn = QPushButton("ОК")
            ok_btn.setMinimumWidth(100)
            ok_btn.setDefault(True)
            ok_btn.setCursor(Qt.PointingHandCursor)
            ok_btn.clicked.connect(self.accept)
            btn_row.addWidget(ok_btn)

        layout.addLayout(btn_row)


def show_info(parent, text, title="Готово"):
    StyledMessageBox(parent, "info", title, text).exec_()


def show_error(parent, text, title="Ошибка"):
    StyledMessageBox(parent, "critical", title, text).exec_()


def show_warning(parent, text, title="Внимание"):
    StyledMessageBox(parent, "warning", title, text).exec_()


def show_confirm(parent, text, title="Подтверждение"):
    dlg = StyledMessageBox(parent, "question", title, text, confirm=True)
    return dlg.exec_() == QDialog.Accepted


# ================= ФИРМЕННЫЙ ФОН (окно входа, регистрация) =================
def brand_background_svg(w, h):
    """Мягкий градиент от белого к светло-мятному, полупрозрачные круги,
    волна внизу и еле заметный узор из маленьких зубов."""
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}">',
        '<defs>'
        '<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#ffffff"/>'
        '<stop offset="0.6" stop-color="#f9fcfa"/>'
        '<stop offset="1" stop-color="#e4f3ea"/>'
        '</linearGradient>'
        '<radialGradient id="spot" cx="0.5" cy="0.5" r="0.5">'
        f'<stop offset="0" stop-color="{ACCENT}" stop-opacity="0.13"/>'
        f'<stop offset="1" stop-color="{ACCENT}" stop-opacity="0.03"/>'
        '</radialGradient>'
        '</defs>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="url(#bg)"/>',
        # большие полупрозрачные круги по углам
        f'<circle cx="{w + 20}" cy="-20" r="150" fill="url(#spot)"/>',
        f'<circle cx="{w - 70}" cy="96" r="34" fill="{ACCENT}" fill-opacity="0.05"/>',
        f'<circle cx="-50" cy="{h - 190}" r="130" fill="url(#spot)"/>',
    ]

    # узор из маленьких зубов: в шахматном порядке, к центру почти исчезает
    step = 46
    row = 0
    y = 18
    while y < h - 40:
        x = 16 + (step // 2 if row % 2 else 0)
        while x < w:
            fade = abs(y - h / 2) / (h / 2)          # 0 в центре, 1 у краёв
            opacity = 0.025 + 0.06 * fade
            angle = -14 if (row + int(x // step)) % 2 else 12
            parts.append(
                f'<path d="{TOOTH_PATH}" fill="none" stroke="{ACCENT}" '
                f'stroke-opacity="{opacity:.3f}" stroke-width="1.6" '
                f'stroke-linejoin="round" '
                f'transform="translate({x} {y}) rotate({angle}) '
                f'scale(0.58) translate(-12 -12)"/>'
            )
            x += step
        y += step
        row += 1

    # тематические элементы: крупный контурный зуб с бликом в правом
    # верхнем углу, мягкие «медицинские» крестики и искорки по краям.
    # Прозрачность низкая — фон не спорит с формой.
    parts.append(
        f'<g transform="translate({w - 118} -22) rotate(12) scale(6.2)">'
        f'<path d="{TOOTH_PATH}" fill="#ffffff" fill-opacity="0.35" '
        f'stroke="{ACCENT}" stroke-opacity="0.10" stroke-width="0.32" '
        f'stroke-linejoin="round"/>'
        f'<path d="M6.6 6.3c-1.2.2-1.8 1.1-1.8 2.4" fill="none" stroke="{ACCENT}" '
        f'stroke-opacity="0.12" stroke-width="0.3" stroke-linecap="round"/>'
        '</g>'
    )

    def cross(cx, cy, size, opacity):
        arm = size / 3
        return (
            f'<path d="M{cx - arm / 2} {cy - size / 2}h{arm}v{arm}h{arm}v{arm}'
            f'h-{arm}v{arm}h-{arm}v-{arm}h-{arm}v-{arm}h{arm}z" '
            f'fill="{ACCENT}" fill-opacity="{opacity}" stroke="{ACCENT}" '
            f'stroke-opacity="{opacity}" stroke-width="{arm * 0.5}" '
            f'stroke-linejoin="round"/>'
        )

    def sparkle(cx, cy, r, opacity):
        return (
            f'<path d="M{cx} {cy - r} Q{cx} {cy} {cx + r} {cy} Q{cx} {cy} '
            f'{cx} {cy + r} Q{cx} {cy} {cx - r} {cy} Q{cx} {cy} {cx} {cy - r}Z" '
            f'fill="{ACCENT}" fill-opacity="{opacity}"/>'
        )

    parts += [
        cross(26, h * 0.30, 14, 0.07),
        cross(w - 24, h * 0.52, 12, 0.06),
        cross(30, h * 0.70, 10, 0.06),
        cross(w - 34, h - 120, 15, 0.07),
        sparkle(w - 140, 30, 7, 0.16),
        sparkle(w - 22, 150, 5, 0.14),
        sparkle(20, 64, 5, 0.12),
    ]

    # волна внизу: две полупрозрачные полосы
    parts.append(
        f'<path d="M0 {h - 62} C{w * 0.25} {h - 92} {w * 0.5} {h - 34} '
        f'{w * 0.75} {h - 56} S{w} {h - 78} {w} {h - 70} '
        f'L{w} {h} L0 {h} Z" fill="{ACCENT}" fill-opacity="0.08"/>'
    )
    parts.append(
        f'<path d="M0 {h - 36} C{w * 0.3} {h - 64} {w * 0.55} {h - 8} '
        f'{w} {h - 44} L{w} {h} L0 {h} Z" fill="{ACCENT}" fill-opacity="0.13"/>'
    )
    parts.append('</svg>')
    return "".join(parts)


class BrandBackground:
    """Рисует фирменный фон в окне. Картинка кэшируется и строится
    заново только при смене размера окна или масштаба экрана.
    Использование: в paintEvent окна вызвать self._bg.paint(self)."""

    def __init__(self):
        self._pixmap = None
        self._key = None

    def paint(self, widget):
        dpr = widget.devicePixelRatioF()
        key = (widget.width(), widget.height(), dpr)
        if self._key != key:
            pm = QPixmap(int(widget.width() * dpr), int(widget.height() * dpr))
            pm.fill(Qt.white)
            svg = brand_background_svg(widget.width(), widget.height())
            renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            renderer.render(p, QRectF(0, 0, pm.width(), pm.height()))
            p.end()
            pm.setDevicePixelRatio(dpr)
            self._pixmap, self._key = pm, key
        p = QPainter(widget)
        p.drawPixmap(0, 0, self._pixmap)
        p.end()


# ================= ПРИВЕТСТВИЕ ПАЦИЕНТА =================
def _sparkle(x, y, r, opacity):
    return (f'<path d="M{x} {y - r} Q{x} {y} {x + r} {y} Q{x} {y} {x} {y + r} '
            f'Q{x} {y} {x - r} {y} Q{x} {y} {x} {y - r}Z" '
            f'fill="{ACCENT}" fill-opacity="{opacity}"/>')


def greeting_illustration_svg():
    """Зуб со щёткой для полосы приветствия (200×104)."""
    bristles = "".join(
        f'<rect x="{64 + i * 5}" y="-13" width="3.2" height="9" rx="1.2" '
        f'fill="#ffffff" stroke="{ACCENT}" stroke-width="1.2"/>'
        for i in range(5)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="104" '
        'viewBox="0 0 200 104">'
        f'<circle cx="146" cy="54" r="44" fill="{ACCENT}" fill-opacity="0.10"/>'
        f'<circle cx="188" cy="16" r="9" fill="{ACCENT}" fill-opacity="0.08"/>'
        '<g transform="translate(108 12) scale(3.1)">'
        f'<path d="{TOOTH_PATH}" fill="#ffffff" stroke="{ACCENT}" '
        'stroke-width="0.8" stroke-linejoin="round"/>'
        f'<path d="M6.6 6.3c-1.2.2-1.8 1.1-1.8 2.4" fill="none" stroke="{ACCENT}" '
        'stroke-opacity="0.55" stroke-width="0.7" stroke-linecap="round"/>'
        '</g>'
        '<g transform="translate(66 90) rotate(-32)">'
        f'<rect x="0" y="-4" width="60" height="8" rx="4" fill="{ACCENT}"/>'
        f'<rect x="58" y="-4.5" width="31" height="9" rx="3.5" fill="{ACCENT_PRESSED}"/>'
        f'{bristles}</g>'
        + _sparkle(98, 22, 7, 0.55) + _sparkle(192, 70, 5, 0.45)
        + _sparkle(84, 48, 4, 0.35)
        + '</svg>'
    )


class GreetingBanner(QWidget):
    """Полоса приветствия: заголовок и подзаголовок слева,
    иллюстрация справа. Фон рисуется вручную (градиент + рамка)."""

    HEIGHT = 104

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(self.HEIGHT)
        self._art = QSvgRenderer(
            QByteArray(greeting_illustration_svg().encode("utf-8"))
        )

        self.title_label = QLabel()
        self.title_label.setStyleSheet(
            f"font-size: 20px; font-weight: 700; color: {TEXT_MAIN}; "
            f"background: transparent;"
        )
        self.subtitle_label = QLabel()
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setStyleSheet(
            f"font-size: 13px; color: {TEXT_MUTED}; background: transparent;"
        )

        text_col = QVBoxLayout()
        text_col.setSpacing(6)
        text_col.addStretch()
        text_col.addWidget(self.title_label)
        text_col.addWidget(self.subtitle_label)
        text_col.addStretch()

        row = QHBoxLayout(self)
        row.setContentsMargins(24, 0, 230, 0)   # справа место под рисунок
        row.addLayout(text_col)

    def set_texts(self, title, subtitle):
        self.title_label.setText(title)
        self.subtitle_label.setText(subtitle)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 14, 14)

        grad = QLinearGradient(rect.topLeft(), rect.topRight())
        grad.setColorAt(0.0, QColor(ACCENT_SOFT))
        grad.setColorAt(1.0, QColor("#ffffff"))
        p.fillPath(path, grad)

        p.save()
        p.setClipPath(path)
        art = QRectF(rect.right() - 216, rect.top(), 200, self.HEIGHT)
        self._art.render(p, art)
        p.restore()

        p.setPen(QPen(QColor("#dfe8e3"), 1))
        p.drawPath(path)
        p.end()


# ================= УСПЕШНАЯ ОПЕРАЦИЯ: АНИМИРОВАННАЯ ГАЛОЧКА =================
class AnimatedCheck(QWidget):
    """Круг «прорисовывается» по контуру, затем рисуется галочка."""

    def __init__(self, size=72, parent=None):
        super().__init__(parent)
        self._size = size
        self._progress = 0.0
        self.setFixedSize(size, size)
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(750)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_value)

    def start(self):
        self._anim.start()

    def _on_value(self, value):
        self._progress = float(value)
        self.update()

    def paintEvent(self, event):
        t = self._progress
        s = self._size
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        # мягкая подложка проявляется вместе с анимацией
        bg = QColor(ACCENT_SOFT)
        bg.setAlphaF(min(1.0, t * 1.6))
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawEllipse(QRectF(2, 2, s - 4, s - 4))

        pen = QPen(QColor(ACCENT), max(3.0, s / 18))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        # 1-я часть (0…0.55): окружность
        ring = min(1.0, t / 0.55)
        if ring > 0:
            m = pen.widthF() / 2 + 2
            p.drawArc(QRectF(m, m, s - 2 * m, s - 2 * m),
                      90 * 16, int(-360 * 16 * ring))

        # 2-я часть (0.45…1): галочка из двух отрезков
        check = max(0.0, min(1.0, (t - 0.45) / 0.55))
        if check > 0:
            a = QPointF(s * 0.29, s * 0.52)
            b = QPointF(s * 0.44, s * 0.66)
            c = QPointF(s * 0.72, s * 0.37)
            first = (b - a)
            second = (c - b)
            len1 = (first.x() ** 2 + first.y() ** 2) ** 0.5
            len2 = (second.x() ** 2 + second.y() ** 2) ** 0.5
            drawn = check * (len1 + len2)
            path = QPainterPath(a)
            if drawn <= len1:
                path.lineTo(a + first * (drawn / len1))
            else:
                path.lineTo(b)
                path.lineTo(b + second * ((drawn - len1) / len2))
            p.drawPath(path)
        p.end()


class SuccessDialog(QDialog):
    """Окно успешной операции с анимированной галочкой."""

    def __init__(self, parent, title, text, button_text="Отлично"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(380)
        self.setMaximumWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 26, 28, 22)
        layout.setSpacing(10)

        self.check = AnimatedCheck(72)
        layout.addWidget(self.check, alignment=Qt.AlignHCenter)
        layout.addSpacing(6)

        title_lbl = QLabel(title)
        title_lbl.setAlignment(Qt.AlignCenter)
        title_lbl.setStyleSheet(
            f"font-size: 17px; font-weight: 700; color: {TEXT_MAIN};"
        )
        layout.addWidget(title_lbl)

        text_lbl = QLabel(text)
        text_lbl.setAlignment(Qt.AlignCenter)
        text_lbl.setWordWrap(True)
        text_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        text_lbl.setStyleSheet(
            f"font-size: 13px; color: {TEXT_MUTED}; background: transparent;"
        )
        layout.addWidget(text_lbl)
        layout.addSpacing(10)

        ok_btn = QPushButton(button_text)
        ok_btn.setMinimumWidth(140)
        ok_btn.setDefault(True)
        ok_btn.setCursor(Qt.PointingHandCursor)
        ok_btn.clicked.connect(self.accept)
        layout.addWidget(ok_btn, alignment=Qt.AlignHCenter)

    def showEvent(self, event):
        super().showEvent(event)
        self.check.start()


def show_success(parent, text, title="Готово"):
    SuccessDialog(parent, title, text).exec_()

# ================= ИКОНКИ НА КНОПКАХ =================
BUTTON_ICON = 16     # размер значка на кнопке
BUTTON_ICON_GAP = 7  # отступ от значка до текста


def set_button_icon(button, key, color, disabled_color="#9aa79f"):
    """Значок слева от текста кнопки, в цвет текста кнопки."""
    w = BUTTON_ICON + BUTTON_ICON_GAP
    icon = QIcon()
    for scale in (1, 2):
        for mode, c in ((QIcon.Normal, color), (QIcon.Disabled, disabled_color)):
            svg = line_icon_svg(key, c, stroke_width=2)
            renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
            pm = QPixmap(int(w * scale), int(BUTTON_ICON * scale))
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            renderer.render(p, QRectF(0, 0, BUTTON_ICON * scale,
                                      BUTTON_ICON * scale))
            p.end()
            pm.setDevicePixelRatio(scale)
            icon.addPixmap(pm, mode)
    button.setIcon(icon)
    button.setIconSize(QSize(w, BUTTON_ICON))


# ================= ВСПЛЫВАЮЩИЕ УВЕДОМЛЕНИЯ (ТОСТЫ) =================
_TOAST_KINDS = {
    "success": ("check", ACCENT),
    "info": ("alert", INFO),
    "warning": ("alert", WARNING),
}


class Toast(QWidget):
    """Плашка в правом нижнем углу окна: появляется, ждёт и сама
    исчезает. Клик по ней закрывает её сразу."""

    SHADOW = 10      # поле под мягкую тень вокруг карточки
    RADIUS = 12

    def __init__(self, host, text, kind="success"):
        super().__init__(host)
        icon_key, self._accent = _TOAST_KINDS.get(kind, _TOAST_KINDS["info"])
        self.setCursor(Qt.PointingHandCursor)

        icon_lbl = QLabel()
        icon_lbl.setFixedSize(20, 20)
        icon_lbl.setStyleSheet("background: transparent;")
        icon_lbl.setPixmap(_svg_pixmap(
            line_icon_svg(icon_key, self._accent, stroke_width=2.2), 20, 2
        ))
        text_lbl = QLabel(text)
        text_lbl.setWordWrap(True)
        text_lbl.setMaximumWidth(340)
        text_lbl.setStyleSheet(
            f"font-size: 13px; font-weight: 600; color: {TEXT_MAIN}; "
            f"background: transparent;"
        )

        row = QHBoxLayout(self)
        m = self.SHADOW
        row.setContentsMargins(m + 18, m + 12, m + 18, m + 12)
        row.setSpacing(10)
        row.addWidget(icon_lbl, alignment=Qt.AlignTop)
        row.addWidget(text_lbl)

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._anim = None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        card = QRectF(self.rect()).adjusted(
            self.SHADOW, self.SHADOW, -self.SHADOW, -self.SHADOW
        )
        # мягкая тень: несколько полупрозрачных слоёв
        p.setPen(Qt.NoPen)
        for i in range(self.SHADOW, 0, -2):
            p.setBrush(QColor(20, 40, 30, int(5 + (self.SHADOW - i) * 1.4)))
            p.drawRoundedRect(card.adjusted(-i / 2, -i / 2 + 2, i / 2, i / 2 + 2),
                              self.RADIUS + i / 2, self.RADIUS + i / 2)
        path = QPainterPath()
        path.addRoundedRect(card, self.RADIUS, self.RADIUS)
        p.fillPath(path, QColor("#ffffff"))
        # цветная полоска слева
        p.save()
        p.setClipPath(path)
        p.fillRect(QRectF(card.left(), card.top(), 4, card.height()),
                   QColor(self._accent))
        p.restore()
        p.setPen(QPen(QColor("#e3e9e6"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.end()

    def mousePressEvent(self, event):
        self.hide_animated()

    def show_animated(self, msec):
        host = self.parentWidget()
        self.adjustSize()
        end = QPoint(host.width() - self.width() - 12,
                     host.height() - self.height() - 12)
        start = end + QPoint(0, 14)
        self.move(start)
        self.show()
        self.raise_()

        fade = QPropertyAnimation(self._effect, b"opacity", self)
        fade.setDuration(220)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        slide = QPropertyAnimation(self, b"pos", self)
        slide.setDuration(260)
        slide.setStartValue(start)
        slide.setEndValue(end)
        slide.setEasingCurve(QEasingCurve.OutCubic)
        group = QParallelAnimationGroup(self)
        group.addAnimation(fade)
        group.addAnimation(slide)
        group.start()
        self._anim = group
        QTimer.singleShot(msec, self.hide_animated)

    def hide_animated(self):
        if getattr(self, "_closing", False):
            return
        self._closing = True
        try:
            fade = QPropertyAnimation(self._effect, b"opacity", self)
            fade.setDuration(300)
            fade.setStartValue(self._effect.opacity())
            fade.setEndValue(0.0)
            fade.finished.connect(self.deleteLater)
            fade.start()
            self._anim = fade
        except RuntimeError:
            # окно уже закрыто (например, выход из системы) — тост
            # удалён вместе с ним, делать ничего не нужно
            pass


def show_toast(parent, text, kind="success", msec=3000):
    """Ненавязчивое уведомление для рутинных действий («Запись отменена»,
    «Статус изменён»). Важные сообщения по-прежнему — модальные окна."""
    host = parent.window() if parent is not None else None
    if host is None or not host.isVisible():
        show_info(parent, text)
        return
    old = getattr(host, "_active_toast", None)
    if old is not None:
        try:
            old.hide_animated()
        except RuntimeError:       # прошлый тост уже удалён Qt
            pass
    toast = Toast(host, text, kind)
    host._active_toast = toast
    toast.show_animated(msec)


# ================= ПУСТЫЕ ЭКРАНЫ =================
class EmptyState(QWidget):
    """Заглушка поверх пустой таблицы: значок в мягком круге,
    заголовок и подсказка. Мышь «проходит» сквозь неё к таблице."""

    def __init__(self, table, icon_key, title, subtitle=""):
        super().__init__(table.viewport())
        self._table = table
        self._title = title
        self._subtitle = subtitle
        self._icon = QSvgRenderer(QByteArray(
            line_icon_svg(icon_key, ACCENT, stroke_width=1.6).encode("utf-8")
        ))
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        table.viewport().installEventFilter(self)
        model = table.model()
        for sig in (model.rowsInserted, model.rowsRemoved,
                    model.modelReset, model.layoutChanged):
            sig.connect(self._refresh)
        self._refresh()

    def set_text(self, title, subtitle=""):
        """Сменить текст заглушки (например, «Ничего не найдено»)."""
        self._title = title
        self._subtitle = subtitle
        self.update()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize:
            self.setGeometry(self._table.viewport().rect())
        return False

    def _refresh(self, *args):
        self.setGeometry(self._table.viewport().rect())
        self.setVisible(self._table.rowCount() == 0)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        circle = 76
        block_h = circle + 14 + 22 + (40 if self._subtitle else 0)
        top = max(16, (h - block_h) / 2)

        cx = w / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ACCENT_SOFT))
        p.drawEllipse(QRectF(cx - circle / 2, top, circle, circle))
        icon = 34
        self._icon.render(p, QRectF(cx - icon / 2, top + (circle - icon) / 2,
                                    icon, icon))

        f = QFont(self.font())
        f.setPixelSize(15)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(TEXT_MAIN))
        y = top + circle + 14
        p.drawText(QRectF(0, y, w, 22), Qt.AlignHCenter | Qt.AlignVCenter,
                   self._title)
        if self._subtitle:
            f = QFont(self.font())
            f.setPixelSize(13)
            p.setFont(f)
            p.setPen(QColor(TEXT_MUTED))
            p.drawText(QRectF(24, y + 24, w - 48, 40),
                       Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
                       self._subtitle)
        p.end()


def attach_empty_state(table, icon_key, title, subtitle=""):
    """Показывать заглушку, когда в таблице нет строк.
    Загрузку данных менять не нужно — заглушка следит за таблицей сама."""
    table._empty_state = EmptyState(table, icon_key, title, subtitle)
    return table._empty_state

# ================= ВЫБОР ПЕРИОДА РАСПИСАНИЯ =================
class PeriodSelector(QWidget):
    """Период для сетки расписания и генерации слотов.

    Готовые варианты (сегодня, 1–4 недели от сегодняшнего дня) плюс
    «Свой период» — даты «с» и «по». Начало не раньше сегодняшнего дня,
    конец не позже 4 недель от сегодня (как у варианта «4 недели»)."""

    changed = pyqtSignal()

    PRESETS = (
        ("Сегодня", 1),
        ("Неделя", 7),
        ("2 недели", 14),
        ("3 недели", 21),
        ("4 недели", 28),
    )
    MAX_DAYS = 28
    CUSTOM_LABEL = "Свой период"

    def __init__(self, default_index=1, parent=None):
        super().__init__(parent)
        self.setObjectName("clear")

        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)

        self.combo = QComboBox()
        for caption, _ in self.PRESETS:
            self.combo.addItem(caption)
        self.combo.addItem(self.CUSTOM_LABEL)
        self.combo.setCurrentIndex(default_index)
        self.combo.setMinimumWidth(150)
        h.addWidget(self.combo)

        today = QDate.currentDate()
        last = today.addDays(self.MAX_DAYS - 1)

        self.from_edit = QDateEdit(calendarPopup=True)
        self.to_edit = QDateEdit(calendarPopup=True)
        for edit in (self.from_edit, self.to_edit):
            edit.setDisplayFormat("dd.MM.yyyy")
            edit.setMinimumDate(today)
            edit.setMaximumDate(last)
            edit.setMinimumWidth(130)
        self.from_edit.setDate(today)
        self.to_edit.setDate(today.addDays(6))

        self.custom_box = QWidget()
        self.custom_box.setObjectName("clear")
        cb = QHBoxLayout(self.custom_box)
        cb.setContentsMargins(0, 0, 0, 0)
        cb.setSpacing(8)
        cb.addWidget(QLabel("с"))
        cb.addWidget(self.from_edit)
        cb.addWidget(QLabel("по"))
        cb.addWidget(self.to_edit)
        self.custom_box.setVisible(False)
        h.addWidget(self.custom_box)

        self.combo.currentIndexChanged.connect(self._on_mode_changed)
        self.from_edit.dateChanged.connect(self._on_dates_changed)
        self.to_edit.dateChanged.connect(self._on_dates_changed)
        self._on_mode_changed(emit=False)

    def is_custom(self):
        return self.combo.currentIndex() == len(self.PRESETS)

    def _on_mode_changed(self, *_, emit=True):
        self.custom_box.setVisible(self.is_custom())
        if emit:
            self.changed.emit()

    def _on_dates_changed(self, *_):
        # «по» не может быть раньше «с»
        if self.to_edit.date() < self.from_edit.date():
            self.to_edit.blockSignals(True)
            self.to_edit.setDate(self.from_edit.date())
            self.to_edit.blockSignals(False)
        self.to_edit.setMinimumDate(self.from_edit.date())
        if self.is_custom():
            self.changed.emit()

    def date_range(self):
        """Возвращает (первый_день, количество_дней)."""
        today = date.today()
        if self.is_custom():
            start = max(self.from_edit.date().toPyDate(), today)
            end = self.to_edit.date().toPyDate()
            end = min(end, today + timedelta(days=self.MAX_DAYS - 1))
            if end < start:
                end = start
            return start, (end - start).days + 1
        return today, self.PRESETS[self.combo.currentIndex()][1]

    def dates(self):
        start, days = self.date_range()
        return [start + timedelta(days=i) for i in range(days)]


class HistoryPeriodSelector(QWidget):
    """Период для истории (отзывы, завершённые посещения).

    Готовые варианты: всё время, сегодня, неделя, месяц, 3 месяца, полгода,
    год — считаются назад от сегодняшнего дня. «Свой период» — даты «с» и
    «по». Для разбора данных используйте bounds() и description()."""

    changed = pyqtSignal()

    PRESETS = (
        ("Всё время", None),
        ("Сегодня", 1),
        ("Неделя", 7),
        ("Месяц", 30),
        ("3 месяца", 90),
        ("Полгода", 182),
        ("Год", 365),
    )
    CUSTOM_LABEL = "Свой период"

    def __init__(self, default_index=0, parent=None):
        super().__init__(parent)
        self.setObjectName("clear")

        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)

        self.combo = QComboBox()
        for caption, _ in self.PRESETS:
            self.combo.addItem(caption)
        self.combo.addItem(self.CUSTOM_LABEL)
        self.combo.setCurrentIndex(default_index)
        self.combo.setMinimumWidth(140)
        h.addWidget(self.combo)

        today = QDate.currentDate()
        self.from_edit = QDateEdit(calendarPopup=True)
        self.to_edit = QDateEdit(calendarPopup=True)
        for edit in (self.from_edit, self.to_edit):
            edit.setDisplayFormat("dd.MM.yyyy")
            edit.setMinimumDate(QDate(2020, 1, 1))
            edit.setMaximumDate(today.addDays(365))
            edit.setMinimumWidth(130)
        self.from_edit.setDate(today.addMonths(-1))
        self.to_edit.setDate(today)

        self.custom_box = QWidget()
        self.custom_box.setObjectName("clear")
        cb = QHBoxLayout(self.custom_box)
        cb.setContentsMargins(0, 0, 0, 0)
        cb.setSpacing(8)
        cb.addWidget(QLabel("с"))
        cb.addWidget(self.from_edit)
        cb.addWidget(QLabel("по"))
        cb.addWidget(self.to_edit)
        self.custom_box.setVisible(False)
        h.addWidget(self.custom_box)

        self.combo.currentIndexChanged.connect(self._on_mode_changed)
        self.from_edit.dateChanged.connect(self._on_dates_changed)
        self.to_edit.dateChanged.connect(self._on_dates_changed)
        self._on_mode_changed(emit=False)

    def is_custom(self):
        return self.combo.currentIndex() == len(self.PRESETS)

    def _on_mode_changed(self, *_, emit=True):
        self.custom_box.setVisible(self.is_custom())
        if emit:
            self.changed.emit()

    def _on_dates_changed(self, *_):
        # «по» не может быть раньше «с»
        if self.to_edit.date() < self.from_edit.date():
            self.to_edit.blockSignals(True)
            self.to_edit.setDate(self.from_edit.date())
            self.to_edit.blockSignals(False)
        self.to_edit.setMinimumDate(self.from_edit.date())
        if self.is_custom():
            self.changed.emit()

    def bounds(self):
        """(начало, конец) периода включительно; None — без ограничения."""
        if self.is_custom():
            start = self.from_edit.date().toPyDate()
            end = self.to_edit.date().toPyDate()
            if end < start:
                end = start
            return start, end
        days = self.PRESETS[self.combo.currentIndex()][1]
        if days is None:
            return None, None
        today = date.today()
        return today - timedelta(days=days - 1), today

    def description(self):
        """Текст для подписи: «за всё время», «с 01.10.2026 по 19.11.2026»."""
        start, end = self.bounds()
        if start is None:
            return "за всё время"
        if self.is_custom() or start != end:
            return f"с {start:%d.%m.%Y} по {end:%d.%m.%Y}"
        return f"за {start:%d.%m.%Y}"


# ================= ОКНО ПРОСМОТРА (отзыв, рекомендация, детали) =================
class DetailDialog(QDialog):
    """Окно просмотра записи: заголовок, карточка с полями
    «название — значение», необязательная оценка звёздами и блок
    с основным текстом (отзыв, рекомендация врача)."""

    def __init__(self, title, fields=None, body=None, body_title=None,
                 subtitle=None, rating=None, kind="info", parent=None,
                 empty_text="—"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(520)
        self.resize(600, 520 if body is not None else 380)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(16)

        # ---------- Шапка ----------
        head = QHBoxLayout()
        head.setSpacing(14)
        icon = QLabel()
        icon.setFixedSize(44, 44)
        icon.setPixmap(_dialog_icon(kind))
        head.addWidget(icon, alignment=Qt.AlignTop)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("pageTitle")
        t.setStyleSheet("font-size: 20px;")
        title_col.addWidget(t)
        if subtitle:
            st = QLabel(subtitle)
            st.setObjectName("pageSubtitle")
            st.setWordWrap(True)
            title_col.addWidget(st)
        head.addLayout(title_col, stretch=1)
        layout.addLayout(head)

        # ---------- Поля ----------
        if fields or rating is not None:
            card = QFrame()
            card.setObjectName("detailCard")
            grid = QGridLayout(card)
            grid.setContentsMargins(18, 14, 18, 14)
            grid.setHorizontalSpacing(18)
            grid.setVerticalSpacing(10)
            grid.setColumnStretch(1, 1)
            row = 0
            if rating is not None:
                grid.addWidget(self._caption("Оценка"), row, 0)
                grid.addWidget(self._stars(int(rating or 0)), row, 1)
                row += 1
            for label, value in (fields or []):
                grid.addWidget(self._caption(label), row, 0, Qt.AlignTop)
                if isinstance(value, QWidget):
                    grid.addWidget(value, row, 1, Qt.AlignLeft)
                else:
                    v = QLabel(str(value) if value not in (None, "") else "—")
                    v.setObjectName("detailValue")
                    v.setWordWrap(True)
                    v.setTextInteractionFlags(Qt.TextSelectableByMouse)
                    grid.addWidget(v, row, 1)
                row += 1
            layout.addWidget(card)

        # ---------- Основной текст ----------
        if body is not None:
            if body_title:
                bt = QLabel(body_title)
                bt.setObjectName("sectionTitle")
                layout.addWidget(bt)
            text = QTextEdit()
            text.setObjectName("quoteBox")
            text.setReadOnly(True)
            text.setPlainText(body if (body or "").strip() else empty_text)
            layout.addWidget(text, stretch=1)
        else:
            layout.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton("Закрыть")
        close_btn.setMinimumWidth(110)
        close_btn.setDefault(True)
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    @staticmethod
    def _caption(text):
        lbl = QLabel(text)
        lbl.setObjectName("detailCaption")
        return lbl

    @staticmethod
    def _stars(rating):
        rating = max(0, min(5, rating))
        lbl = QLabel(
            f"<span style='color:{STAR_COLOR}; font-size:18px;'>{'★' * rating}</span>"
            f"<span style='color:#d5ddd9; font-size:18px;'>{'★' * (5 - rating)}</span>"
            f"&nbsp;&nbsp;<span style='color:{TEXT_MUTED};'>{rating} из 5</span>"
        )
        return lbl


# ================= СТАТУСЫ ЗАПИСЕЙ: ИКОНКИ И ПЛАШКИ =================
# статус → (иконка, цвет иконки, фон плашки, цвет текста плашки)
STATUS_STYLE = {
    "Выполнена": ("check", ACCENT, ACCENT_SOFT, ACCENT_PRESSED),
    "Ожидает": ("clock", INFO, INFO_SOFT, INFO),
    "Требует проверки": ("alert", WARNING, WARNING_SOFT, WARNING),
    "Неявка": ("noshow", DANGER, DANGER_SOFT, DANGER),
    "Отменена": ("cancel", TEXT_MUTED, BG_HOVER, TEXT_MUTED),
}
# отмена администратором выделяется красным — пациент должен её заметить
ADMIN_CANCEL_STYLE = ("cancel", DANGER, DANGER_SOFT, DANGER)
ADMIN_CANCEL_TEXT = "Отменена администратором"

_status_icon_cache = {}


def _status_style(status, by_admin=False):
    if status == "Отменена" and by_admin:
        return ADMIN_CANCEL_STYLE
    return STATUS_STYLE.get(status, ("dot", TEXT_MUTED, BG_HOVER, TEXT_MUTED))


def _svg_pixmap(svg, size, scale):
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(int(size * scale), int(size * scale))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    renderer.render(p, QRectF(0, 0, size * scale, size * scale))
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm


def status_icon(status, by_admin=False, size=16):
    """Иконка статуса для таблиц (QTableWidgetItem.setIcon)."""
    key = (status, bool(by_admin), size)
    if key not in _status_icon_cache:
        icon_key, color, _bg, _fg = _status_style(status, by_admin)
        svg = line_icon_svg(icon_key, color, stroke_width=2.2)
        icon = QIcon()
        for scale in (1, 2):
            pm = _svg_pixmap(svg, size, scale)
            # одинаковая картинка и для выделенной строки — иначе Qt
            # подкрашивает иконку цветом выделения
            icon.addPixmap(pm, QIcon.Normal)
            icon.addPixmap(pm, QIcon.Selected)
        _status_icon_cache[key] = icon
    return _status_icon_cache[key]


def status_color(status, by_admin=False):
    """Цвет текста статуса в таблицах."""
    return _status_style(status, by_admin)[1]


class StatusChip(QWidget):
    """Плашка статуса: скруглённый фон, иконка и текст."""

    PAD_X = 10
    ICON = 14
    GAP = 6
    HEIGHT = 26

    def __init__(self, status, by_admin=False, parent=None):
        super().__init__(parent)
        icon_key, icon_color, self._bg, self._fg = _status_style(status, by_admin)
        if status == "Отменена" and by_admin:
            self._text = ADMIN_CANCEL_TEXT
        else:
            self._text = status or "—"
        self._icon = QSvgRenderer(QByteArray(
            line_icon_svg(icon_key, icon_color, stroke_width=2.2).encode("utf-8")
        ))
        self._font = QFont(self.font())
        self._font.setPixelSize(12)
        self._font.setWeight(QFont.DemiBold)
        text_w = QFontMetrics(self._font).horizontalAdvance(self._text)
        self.setFixedSize(
            self.PAD_X * 2 + self.ICON + self.GAP + text_w + 2, self.HEIGHT
        )
        self.setToolTip(self._text)

    def text(self):
        return self._text

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self._bg))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)

        icon_y = (rect.height() - self.ICON) / 2
        self._icon.render(p, QRectF(self.PAD_X, icon_y, self.ICON, self.ICON))

        p.setFont(self._font)
        p.setPen(QColor(self._fg))
        text_x = self.PAD_X + self.ICON + self.GAP
        p.drawText(QRectF(text_x, 0, rect.width() - text_x, rect.height()),
                   Qt.AlignVCenter | Qt.AlignLeft, self._text)
        p.end()


def status_chip(status, by_admin=False):
    """Плашка статуса записи с иконкой (для окон деталей).
    by_admin=True — запись отменил администратор."""
    return StatusChip(status, by_admin)