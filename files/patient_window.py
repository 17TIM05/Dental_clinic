from datetime import date, datetime, timedelta

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QComboBox,
    QPushButton, QTableWidget, QTableWidgetItem, QFrame, QDialog,
    QDialogButtonBox, QTextEdit, QScrollArea, QCheckBox, QDateEdit,
    QButtonGroup, QSizePolicy, QFormLayout
)
from PyQt5.QtCore import Qt, pyqtSignal, QDate, QRectF
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath, QPen

from register_dialog import PatientEditDialog, ChangePasswordDialog, forgot_password_card
from db import (
    run_query, SLOT_STEP_MINUTES, WORK_DAY_START, WORK_DAY_END,
    fmt_date, fmt_dt, fmt_weekday_short, get_dentist_rating, fmt_money,
    book_appointment, cancel_appointment, BookingError,
)
from style import (
    configure_table, ACCENT, DANGER, WARNING, INFO, TEXT_MUTED,
    ACCENT_PRESSED, TEXT_MAIN, BORDER,
)
from ui_shell import (
    AppShell, make_page_container, make_search_input, make_field,
    debounce_search,
    make_chip, Avatar, DetailDialog, status_chip,
    show_info, show_warning, show_confirm, show_success, GreetingBanner,
    status_icon, ADMIN_CANCEL_TEXT,
)


MAX_COMMENT = 1000
NOTIFICATION_PREVIEW_LIMIT = 120

WEEKDAYS_FULL = ["Понедельник", "Вторник", "Среда", "Четверг",
                 "Пятница", "Суббота", "Воскресенье"]
MONTHS_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня",
              "июля", "августа", "сентября", "октября", "ноября", "декабря"]

# Части дня для группировки свободного времени (минуты от полуночи)
DAY_PARTS = (
    ("Утро", 0, 12 * 60),
    ("День", 12 * 60, 17 * 60),
    ("Вечер", 17 * 60, 24 * 60),
)

# Цвета статусов в таблице истории
STATUS_COLORS = {
    "Ожидает": INFO,
    "Выполнена": ACCENT,
    "Неявка": DANGER,
    "Отменена": TEXT_MUTED,
    "Требует проверки": WARNING,
}


def get_status_id(name):
    rows = run_query(
        "SELECT id FROM appointment_statuses WHERE name=%s", (name,)
    )
    return rows[0]["id"] if rows else None


def _norm(text):
    """Нормализация строки для поиска: регистр и «ё» не важны."""
    return (text or "").lower().replace("ё", "е").strip()


def _plural(n, one, few, many):
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def _to_minutes(hhmm):
    hh, mm = hhmm.split(":")[:2]
    return int(hh) * 60 + int(mm)


def _short_name(full_name):
    """«Иванов Пётр Сергеевич» → «Иванов П. С.»"""
    parts = (full_name or "").split()
    if len(parts) >= 2:
        return parts[0] + " " + " ".join(p[0] + "." for p in parts[1:])
    return full_name or ""


# ================= ВИДЖЕТ ЗВЁЗД =================
class ClickableStar(QLabel):
    clicked = pyqtSignal(int)
    hovered = pyqtSignal(int)
    left = pyqtSignal()

    def __init__(self, index):
        super().__init__("★")
        self.index = index
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName("starBig")
        self.setTextFormat(Qt.PlainText)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.index)

    def enterEvent(self, event):
        self.hovered.emit(self.index)

    def leaveEvent(self, event):
        self.left.emit()


class StarRatingWidget(QWidget):
    ratingChanged = pyqtSignal(int)

    def __init__(self, value=0):
        super().__init__()
        self._value = value
        self._hover = 0

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.stars = []
        for i in range(1, 6):
            star = ClickableStar(i)
            star.clicked.connect(self._set_value)
            star.hovered.connect(self._on_hover)
            star.left.connect(self._on_leave)
            self.stars.append(star)
            layout.addWidget(star)

        self.label = QLabel("")
        self.label.setObjectName("starLabel")
        layout.addWidget(self.label)
        layout.addStretch()

        self._refresh()

    def _set_value(self, idx):
        self._value = idx
        self._refresh()
        self.ratingChanged.emit(idx)

    def _on_hover(self, idx):
        self._hover = idx
        self._refresh()

    def _on_leave(self):
        self._hover = 0
        self._refresh()

    def _refresh(self):
        active = self._hover if self._hover > 0 else self._value
        for i, star in enumerate(self.stars, start=1):
            if i <= active:
                star.setStyleSheet("font-size: 34px; color: #f0a500;")
            else:
                star.setStyleSheet("font-size: 34px; color: #d0d0d0;")

        if self._value > 0:
            self.label.setText(f"{self._value} из 5")
        else:
            self.label.setText("Нажмите на звезду")

    def value(self):
        return self._value


# ================= ДИАЛОГ ПОЛНОГО ТЕКСТА =================
class FullTextDialog(QDialog):
    def __init__(self, title, text, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 400)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        lbl = QLabel(title)
        lbl.setObjectName("pageTitle")
        layout.addWidget(lbl)

        text_edit = QTextEdit()
        text_edit.setReadOnly(True)
        text_edit.setPlainText(text or "—")
        layout.addWidget(text_edit, stretch=1)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.button(QDialogButtonBox.Ok).setText("Закрыть")
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


# ================= ДИАЛОГ ДЕТАЛЕЙ ЗАПИСИ =================
class HistoryDetailDialog(DetailDialog):
    def __init__(self, row):
        fields = [
            ("Врач", row["dentist"]),
            ("Услуга", row["service"]),
            ("Дата и время", fmt_dt(row["slot_date"], row["start_time"])),
            ("Стоимость", fmt_money(row.get("price_at_moment"))),
            ("Статус", status_chip(
                row["status"],
                by_admin=bool(row.get("cancelled_by_admin_id")),
            )),
        ]
        # кто из администраторов отменил запись
        if row.get("cancelled_by_admin_id"):
            fields.append(("Отменил", row.get("cancelled_by_admin_name")
                           or "Администратор"))
        super().__init__(
            "Детали записи",
            fields=fields,
            body=row["recommendation_text"] or "",
            body_title="Рекомендация врача",
            empty_text="Рекомендаций нет",
        )


# ================= ПРОФИЛЬ ВРАЧА =================
class DentistProfileDialog(QDialog):
    def __init__(self, dentist_id):
        super().__init__()
        self.setWindowTitle("Профиль врача")
        self.resize(600, 600)

        dentist = run_query(
            """SELECT d.full_name, s.name AS specialization,
                      c.name AS category, d.experience_years, d.phone
               FROM dentists d
               LEFT JOIN specializations s ON s.id = d.specialization_id
               LEFT JOIN dentist_categories c ON c.id = d.category_id
               WHERE d.id = %s""",
            (dentist_id,),
        )
        if not dentist:
            self.reject()
            return
        d = dentist[0]
        avg, cnt = get_dentist_rating(dentist_id)

        reviews = run_query(
            """SELECT r.rating, r.comment, r.is_anonymous,
                      r.created_at, p.full_name AS patient_name
               FROM reviews r
               JOIN patients p ON p.id = r.patient_id
               WHERE r.dentist_id = %s
               ORDER BY r.created_at DESC""",
            (dentist_id,),
        )

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel(d["full_name"])
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        spec = QLabel(f"{d['specialization']} · {d['category'] or '—'}")
        spec.setObjectName("pageSubtitle")
        layout.addWidget(spec)

        rating_lbl = QLabel(f"⭐ {avg} / 5   ·   отзывов: {cnt}")
        rating_lbl.setStyleSheet(
            "font-size: 16px; font-weight: 700; color: #f0a500; padding: 4px 0;"
        )
        layout.addWidget(rating_lbl)

        info = QLabel(f"Стаж: {d['experience_years']} лет")
        info.setStyleSheet("color: #6b7a72; font-size: 12px;")
        layout.addWidget(info)

        layout.addWidget(self._divider())

        rev_title = QLabel(f"Отзывы пациентов ({cnt}):")
        rev_title.setObjectName("sectionTitle")
        layout.addWidget(rev_title)

        hint = QLabel("Одиночный клик по отзыву — открыть полный текст.")
        hint.setStyleSheet("color: #6b7a72; font-size: 12px;")
        layout.addWidget(hint)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        container = QWidget()
        cl = QVBoxLayout(container)
        cl.setSpacing(10)
        cl.setContentsMargins(0, 0, 0, 0)

        if not reviews:
            empty = QLabel("Пока нет отзывов")
            empty.setStyleSheet("color: #6b7a72; padding: 20px;")
            empty.setAlignment(Qt.AlignCenter)
            cl.addWidget(empty)
        else:
            for r in reviews:
                card = QFrame()
                card.setObjectName("card")
                card.setCursor(Qt.PointingHandCursor)
                ccl = QVBoxLayout(card)
                ccl.setSpacing(4)

                head = QHBoxLayout()
                name = r["patient_name"] if not r["is_anonymous"] else "Аноним"
                name_lbl = QLabel(name)
                f = QFont(); f.setBold(True)
                name_lbl.setFont(f)
                head.addWidget(name_lbl)
                head.addStretch()
                stars_lbl = QLabel("★" * r["rating"] + "☆" * (5 - r["rating"]))
                stars_lbl.setStyleSheet("color: #f0a500; font-size: 14px;")
                head.addWidget(stars_lbl)
                ccl.addLayout(head)

                date_str = (
                    r["created_at"].strftime("%d.%m.%Y %H:%M")
                    if r["created_at"] else ""
                )
                date_lbl = QLabel(date_str)
                date_lbl.setStyleSheet("color: #6b7a72; font-size: 11px;")
                ccl.addWidget(date_lbl)

                if r["comment"]:
                    full_comment = r["comment"]
                    display = (full_comment if len(full_comment) <= 120
                               else full_comment[:117] + "…")
                    cmt = QLabel(display)
                    cmt.setWordWrap(True)
                    cmt.setStyleSheet("font-size: 13px;")
                    ccl.addWidget(cmt)

                card.mousePressEvent = self._make_review_callback(
                    name=name,
                    rating=r["rating"],
                    date=date_str,
                    comment=r["comment"],
                )

                cl.addWidget(card)

        cl.addStretch()
        scroll.setWidget(container)
        layout.addWidget(scroll, stretch=1)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.button(QDialogButtonBox.Ok).setText("Закрыть")
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def _make_review_callback(self, name, rating, date, comment):
        def handler(_event):
            self._open_review(name, rating, date, comment)
        return handler

    def _open_review(self, name, rating, date, comment):
        DetailDialog(
            "Отзыв пациента",
            fields=[("Пациент", name), ("Дата", date)],
            rating=rating,
            body=comment or "",
            body_title="Текст отзыва",
            empty_text="Пациент поставил оценку без комментария.",
            parent=self,
        ).exec_()

    def _divider(self):
        line = QFrame()
        line.setObjectName("divider")
        line.setFrameShape(QFrame.HLine)
        return line


# ================= ДИАЛОГ ОСТАВИТЬ/РЕДАКТИРОВАТЬ ОТЗЫВ =================
class LeaveReviewDialog(QDialog):
    def __init__(self, dentist_name, service_name,
                 initial_rating=0, initial_comment="",
                 initial_anonymous=False, is_edit=False):
        super().__init__()
        self.setWindowTitle(
            "Редактирование отзыва" if is_edit else "Оставить отзыв"
        )
        self.resize(520, 460)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel(f"Врач: {dentist_name}")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        sub = QLabel(f"Услуга: {service_name}")
        sub.setObjectName("pageSubtitle")
        layout.addWidget(sub)

        if is_edit:
            warn = QLabel(
                "⚠ Внимание: отзыв можно редактировать только один раз. "
                "После сохранения изменения нельзя будет отменить."
            )
            warn.setWordWrap(True)
            warn.setStyleSheet(
                "background: #fff4d6; color: #8a6d1c; padding: 10px 14px; "
                "border-radius: 8px; font-size: 12px;"
            )
            layout.addWidget(warn)

        layout.addSpacing(6)
        layout.addWidget(QLabel("Оценка:"))

        self.rating_widget = StarRatingWidget(value=initial_rating)
        layout.addWidget(self.rating_widget)

        self.anon_cb = QCheckBox("Оставить анонимно")
        self.anon_cb.setChecked(initial_anonymous)
        layout.addWidget(self.anon_cb)

        layout.addWidget(
            QLabel(f"Комментарий (необязательно, до {MAX_COMMENT} символов):")
        )
        self.comment_edit = QTextEdit()
        self.comment_edit.setPlaceholderText(
            "Расскажите о приёме — это поможет другим пациентам"
        )
        self.comment_edit.setPlainText(initial_comment or "")
        layout.addWidget(self.comment_edit, stretch=1)

        self.counter = QLabel(f"0 / {MAX_COMMENT}")
        self.counter.setStyleSheet("color: #6b7a72; font-size: 11px;")
        layout.addWidget(self.counter)
        self.comment_edit.textChanged.connect(self._update_counter)
        self._update_counter()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok_text = "Сохранить изменения" if is_edit else "Отправить"
        buttons.button(QDialogButtonBox.Ok).setText(ok_text)
        buttons.button(QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _update_counter(self):
        n = len(self.comment_edit.toPlainText())
        self.counter.setText(f"{n} / {MAX_COMMENT}")
        if n > MAX_COMMENT:
            self.counter.setStyleSheet("color: #d1453c; font-size: 11px;")
        else:
            self.counter.setStyleSheet("color: #6b7a72; font-size: 11px;")

    def _validate_and_accept(self):
        if self.rating_widget.value() == 0:
            show_warning(self, "Поставьте оценку от 1 до 5 звёзд.")
            return
        if len(self.comment_edit.toPlainText()) > MAX_COMMENT:
            show_warning(
                self,
                f"Комментарий не должен превышать {MAX_COMMENT} символов."
            )
            return
        self.accept()

    def result_data(self):
        return {
            "rating": self.rating_widget.value(),
            "is_anonymous": self.anon_cb.isChecked(),
            "comment": self.comment_edit.toPlainText().strip(),
        }


# ================= УВЕДОМЛЕНИЯ =================
class NotificationsDialog(QDialog):
    def __init__(self, rows):
        super().__init__()
        self.setWindowTitle("Уведомления")
        self.resize(560, 480)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel("Уведомления")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        subtitle = QLabel("Рекомендации врачей и уведомления об отменах")
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(subtitle)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        container = QWidget()
        container_layout = QVBoxLayout(container)
        container_layout.setSpacing(10)
        container_layout.setContentsMargins(0, 0, 0, 0)

        for r in rows:
            card = QFrame()
            card.setObjectName("card")
            card_layout = QVBoxLayout(card)
            card_layout.setSpacing(6)

            head = QLabel(f"{r['dentist']} · {r['service']}")
            f = QFont(); f.setBold(True)
            head.setFont(f)
            card_layout.addWidget(head)

            date_lbl = QLabel(fmt_dt(r["slot_date"], r["start_time"]))
            date_lbl.setStyleSheet("color: #6b7a72; font-size: 12px;")
            card_layout.addWidget(date_lbl)

            # Отмена администратором или рекомендация врача
            if r.get("cancelled_by_admin_id"):
                admin_name = r.get("cancelled_by_admin_name") or "администратор"
                msg = QLabel(
                    f"⚠️ Ваша запись отменена администратором ({admin_name})."
                )
                msg.setWordWrap(True)
                msg.setStyleSheet(
                    "font-size: 13px; color: #d1453c; "
                    "background: #fdecea; padding: 8px 12px; border-radius: 6px;"
                )
                card_layout.addWidget(msg)
            else:
                full_text = r["recommendation_text"] or "—"
                is_long = len(full_text) > NOTIFICATION_PREVIEW_LIMIT

                if is_long:
                    preview = (full_text[:NOTIFICATION_PREVIEW_LIMIT].rstrip()
                               + "…")
                else:
                    preview = full_text

                msg = QLabel(preview)
                msg.setWordWrap(True)
                msg.setStyleSheet("font-size: 13px;")
                card_layout.addWidget(msg)

                if is_long:
                    hint = QLabel("Одиночный клик — открыть полный текст")
                    hint.setStyleSheet(
                        "color: #6b7a72; font-size: 11px; font-style: italic;"
                    )
                    card_layout.addWidget(hint)

                    card.setCursor(Qt.PointingHandCursor)
                    card.mousePressEvent = self._make_open_callback(
                        dentist=r["dentist"],
                        service=r["service"],
                        date_text=fmt_dt(r["slot_date"], r["start_time"]),
                        full_text=full_text,
                    )

            container_layout.addWidget(card)

        if not rows:
            empty = QLabel("Уведомлений нет")
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet("color: #6b7a72; padding: 30px;")
            container_layout.addWidget(empty)

        container_layout.addStretch()
        scroll.setWidget(container)
        layout.addWidget(scroll, stretch=1)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.button(QDialogButtonBox.Ok).setText("Закрыть")
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def _make_open_callback(self, dentist, service, date_text, full_text):
        def handler(_event):
            DetailDialog(
                "Рекомендация врача",
                fields=[("Врач", dentist), ("Услуга", service),
                        ("Дата и время", date_text)],
                body=full_text,
                body_title="Рекомендация",
                parent=self,
            ).exec_()
        return handler




# ================= ВИДЖЕТЫ ВЫБОРА ВРЕМЕНИ =================
class SlotChip(QPushButton):
    """Кнопка-«чип» с временем начала приёма."""

    def __init__(self, chain):
        super().__init__(chain["start"])
        self.chain = chain
        self.setObjectName("slotChip")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(f"{chain['start']} – {chain['end']}")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)


MONTHS_SHORT = ["янв", "фев", "мар", "апр", "мая", "июн",
                "июл", "авг", "сен", "окт", "ноя", "дек"]


class CalendarLeaf(QWidget):
    """Листок отрывного календаря: «ПТ / 17 / окт».
    Сегодняшний день — зелёная полоска и зелёное число."""

    W, H, BAND = 46, 54, 16

    def __init__(self, day, is_today, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.W, self.H)
        self._weekday = fmt_weekday_short(day).upper()
        self._day = str(day.day)
        self._month = MONTHS_SHORT[day.month - 1]
        self._today = is_today

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        body = QRectF(0.5, 0.5, self.W - 1, self.H - 2.5)

        # лёгкая тень снизу
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 18))
        p.drawRoundedRect(body.translated(0, 1.5), 8, 8)

        # сам листок
        path = QPainterPath()
        path.addRoundedRect(body, 8, 8)
        p.fillPath(path, QColor("#ffffff"))

        # цветная полоска сверху с днём недели и «дырочками»
        band_color = QColor(ACCENT if self._today else TEXT_MUTED)
        p.save()
        p.setClipPath(path)
        p.fillRect(QRectF(0, 0, self.W, self.BAND), band_color)
        p.restore()
        hole = QColor(255, 255, 255, 215)
        p.setBrush(hole)
        p.drawEllipse(QRectF(9 - 1.8, 8 - 1.8, 3.6, 3.6))
        p.drawEllipse(QRectF(self.W - 9 - 1.8, 8 - 1.8, 3.6, 3.6))

        p.setPen(QPen(QColor(BORDER), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        f = QFont(self.font())
        f.setPixelSize(9)
        f.setBold(True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.6)
        p.setFont(f)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(0, 0, self.W, self.BAND), Qt.AlignCenter, self._weekday)

        f = QFont(self.font())
        f.setPixelSize(19)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(ACCENT_PRESSED if self._today else TEXT_MAIN))
        p.drawText(QRectF(0, self.BAND, self.W, 22), Qt.AlignCenter, self._day)

        f = QFont(self.font())
        f.setPixelSize(10)
        p.setFont(f)
        p.setPen(QColor(TEXT_MUTED))
        p.drawText(QRectF(0, self.BAND + 21, self.W, 14), Qt.AlignCenter, self._month)
        p.end()


class DayColumn(QFrame):
    """Колонка одного дня: заголовок с датой и свободное время,
    сгруппированное по частям дня (утро / день / вечер)."""

    WIDTH = 184

    def __init__(self, day, chains, today, button_group, on_pick):
        super().__init__()
        self.setObjectName("dayColumn")
        self.setFixedWidth(self.WIDTH)

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # ---------- Заголовок дня ----------
        header = QFrame()
        header.setObjectName("dayHeader")
        header.setProperty("today", "true" if day == today else "false")
        header.setFixedHeight(86)       # одинаковая высота у всех дней
        hh = QHBoxLayout(header)
        hh.setContentsMargins(12, 12, 10, 12)
        hh.setSpacing(10)

        # листок календаря «ПТ / 17 / окт»
        hh.addWidget(CalendarLeaf(day, day == today), alignment=Qt.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        text_col.addStretch()
        wd = QLabel(WEEKDAYS_FULL[day.weekday()])
        wd.setStyleSheet(
            f"font-size: 13px; font-weight: 700; color: {TEXT_MAIN}; "
            f"background: transparent;"
        )
        wd.setToolTip(f"{day.day} {MONTHS_GEN[day.month - 1]}")
        text_col.addWidget(wd)

        n = len(chains)
        cnt = QLabel(f"{n} {_plural(n, 'вариант', 'варианта', 'вариантов')}")
        cnt.setObjectName("dayCount")
        text_col.addWidget(cnt)

        chip = None
        if day == today:
            chip = make_chip("Сегодня", "accent")
        elif day == today + timedelta(days=1):
            chip = make_chip("Завтра", "info")
        if chip is not None:
            text_col.addSpacing(2)
            text_col.addWidget(chip, alignment=Qt.AlignLeft)
        text_col.addStretch()
        hh.addLayout(text_col, stretch=1)
        v.addWidget(header)

        # ---------- Время ----------
        body = QWidget()
        body.setObjectName("clear")
        bv = QVBoxLayout(body)
        bv.setContentsMargins(12, 12, 12, 14)
        bv.setSpacing(8)

        for part_name, lo, hi in DAY_PARTS:
            items = [c for c in chains if lo <= _to_minutes(c["start"]) < hi]
            if not items:
                continue
            part_lbl = QLabel(part_name.upper())
            part_lbl.setObjectName("dayPart")
            bv.addWidget(part_lbl)

            grid = QGridLayout()
            grid.setHorizontalSpacing(6)
            grid.setVerticalSpacing(6)
            for i, chain in enumerate(items):
                chip = SlotChip(chain)
                button_group.addButton(chip)
                chip.clicked.connect(lambda _=False, ch=chain: on_pick(ch))
                grid.addWidget(chip, i // 2, i % 2)
            bv.addLayout(grid)
            bv.addSpacing(4)

        bv.addStretch()
        v.addWidget(body, stretch=1)


class DoctorResultRow(QFrame):
    """Строка найденного врача: аватар, ФИО, специализация, рейтинг."""

    def __init__(self, dentist, is_current, on_pick):
        super().__init__()
        self.setObjectName("resultRow")
        self.setProperty("current", "true" if is_current else "false")
        self.setAttribute(Qt.WA_Hover, True)
        self.setCursor(Qt.PointingHandCursor)
        self._dentist = dentist
        self._on_pick = on_pick

        h = QHBoxLayout(self)
        h.setContentsMargins(10, 8, 12, 8)
        h.setSpacing(12)
        h.addWidget(Avatar(dentist["full_name"], size=40))

        col = QVBoxLayout()
        col.setSpacing(1)
        name = QLabel(dentist["full_name"])
        name.setStyleSheet("font-weight: 700; font-size: 14px;")
        meta_parts = [dentist["specialization"] or "Стоматолог"]
        if dentist["category"]:
            meta_parts.append(dentist["category"])
        exp = dentist["experience_years"] or 0
        meta_parts.append(f"стаж {exp} {_plural(exp, 'год', 'года', 'лет')}")
        meta = QLabel("  ·  ".join(meta_parts))
        meta.setObjectName("pageSubtitle")
        col.addWidget(name)
        col.addWidget(meta)
        h.addLayout(col, stretch=1)

        cnt = int(dentist["reviews_count"] or 0)
        if cnt:
            avg = round(float(dentist["avg_rating"] or 0), 1)
            rating = QLabel(f"★ {avg}  ({cnt})")
        else:
            rating = QLabel("нет отзывов")
        rating.setObjectName("ratingInline")
        h.addWidget(rating)

        if is_current:
            h.addWidget(make_chip("Выбран", "accent"))
        else:
            btn = QPushButton("Выбрать")
            btn.setObjectName("secondaryButton")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda: self._on_pick(self._dentist))
            h.addWidget(btn)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._on_pick(self._dentist)
        super().mousePressEvent(event)


class ServicePickDialog(QDialog):
    """Выбор услуги, когда найденный врач оказывает несколько услуг."""

    def __init__(self, dentist, options, parent=None, current_index=-1):
        super().__init__(parent)
        self.selected_index = None
        self._current_index = current_index
        self.setWindowTitle("Выбор услуги")
        self.setMinimumWidth(560)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(Avatar(dentist["full_name"], size=48))
        col = QVBoxLayout()
        col.setSpacing(2)
        title = QLabel("Выберите услугу")
        title.setObjectName("pageTitle")
        title.setStyleSheet("font-size: 20px;")
        sub = QLabel(f"{dentist['full_name']} · {dentist['specialization'] or 'Стоматолог'}")
        sub.setObjectName("pageSubtitle")
        col.addWidget(title)
        col.addWidget(sub)
        head.addLayout(col, stretch=1)
        layout.addLayout(head)

        hint = QLabel("Врач оказывает несколько услуг — на какую хотите записаться?")
        hint.setObjectName("fieldCaption")
        layout.addWidget(hint)

        box = QWidget()
        box.setObjectName("clear")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(6)
        for index, name, duration, price in options:
            bl.addWidget(self._row(index, name, duration, price))
        bl.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(box)
        scroll.setMinimumHeight(min(68 * len(options) + 10, 380))
        layout.addWidget(scroll, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel = QPushButton("Отмена")
        cancel.setObjectName("secondaryButton")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        btn_row.addWidget(cancel)
        layout.addLayout(btn_row)

    def _row(self, index, name, duration, price):
        row = QFrame()
        row.setObjectName("resultRow")
        row.setAttribute(Qt.WA_Hover, True)
        row.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(row)
        h.setContentsMargins(14, 10, 12, 10)
        h.setSpacing(12)

        col = QVBoxLayout()
        col.setSpacing(2)
        n = QLabel(name)
        n.setStyleSheet("font-weight: 700; font-size: 14px;")
        col.addWidget(n)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        chips.addWidget(make_chip(f"⏱  {duration} мин", "neutral"))
        if index == self._current_index:
            chips.addWidget(make_chip("Выбрана сейчас", "accent"))
            row.setProperty("current", "true")
        chips.addStretch()
        col.addLayout(chips)
        h.addLayout(col, stretch=1)

        price_lbl = QLabel(fmt_money(price))
        price_lbl.setStyleSheet("font-weight: 700; font-size: 14px;")
        h.addWidget(price_lbl)

        btn = QPushButton("Выбрать")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda _=False, i=index: self._choose(i))
        h.addWidget(btn)

        def press(event, i=index):
            if event.button() == Qt.LeftButton:
                self._choose(i)
        row.mousePressEvent = press
        return row

    def _choose(self, index):
        self.selected_index = index
        self.accept()


# ================= ОКНО ПАЦИЕНТА =================
class PatientWindow(QWidget):
    def __init__(self, patient, on_logout=None):
        super().__init__()
        self.patient = patient
        self.setWindowTitle("Стоматологическая клиника — Личный кабинет")
        self.resize(1280, 820)

        # Состояние страницы записи
        self._dentists_cache = []      # врачи, подходящие под услугу
        self._dentist_info = {}        # id врача → строка из БД
        self._selected_chain = None    # выбранный вариант времени
        self._service_spec = {}        # id услуги → id специализации
        self._slot_group = None

        self.shell = AppShell(
            brand_title="СТОМАТОЛОГИЯ",
            user_full_name=patient["full_name"],
            user_role_label="Пациент",
            on_logout=on_logout or self.close,
            on_bell_clicked=self._open_notifications,
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.shell)

        self.shell.add_page("Запись на приём", self._build_booking_page())
        self.shell.add_page("История записей", self._build_history_page())
        self.shell.add_page("Мой профиль", self._build_profile_page())

        self._load_services()
        self._load_history()
        self._update_badge()

    # ================= ПРОФИЛЬ =================
    def _build_profile_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Мой профиль",
            "Ваши личные данные. Их можно изменить, а также сменить пароль."
        ))

        card = QFrame()
        card.setObjectName("card")
        form = QFormLayout(card)
        form.setContentsMargins(24, 20, 24, 22)
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(12)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.profile_values = {}
        for key, caption in (
            ("full_name", "ФИО"),
            ("phone", "Телефон"),
            ("email", "Email"),
            ("birth_date", "Дата рождения"),
            ("address", "Адрес"),
            ("policy_number", "Полис ОМС/ДМС"),
            ("login", "Логин"),
        ):
            cap = QLabel(caption)
            cap.setObjectName("pageSubtitle")
            val = QLabel("")
            val.setWordWrap(True)
            val.setTextInteractionFlags(Qt.TextSelectableByMouse)
            form.addRow(cap, val)
            self.profile_values[key] = val
        layout.addWidget(card)

        note = QLabel("Логин может изменить только администратор клиники.")
        note.setObjectName("pageSubtitle")
        layout.addWidget(note)

        btn_row = QHBoxLayout()
        edit_btn = QPushButton("Изменить данные")
        edit_btn.setCursor(Qt.PointingHandCursor)
        edit_btn.clicked.connect(self._edit_profile)
        pwd_btn = QPushButton("Сменить пароль")
        pwd_btn.setObjectName("secondaryButton")
        pwd_btn.setCursor(Qt.PointingHandCursor)
        pwd_btn.clicked.connect(self._change_password)
        btn_row.addWidget(edit_btn)
        btn_row.addWidget(pwd_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)
        layout.addSpacing(6)
        layout.addWidget(forgot_password_card())
        layout.addStretch()

        self._load_profile()
        return page

    def _load_profile(self):
        rows = run_query(
            """SELECT full_name, phone, email, birth_date, address,
                      policy_number, login
               FROM patients WHERE id = %s""",
            (self.patient["id"],),
        )
        if not rows:
            return
        r = rows[0]
        for key, lbl in self.profile_values.items():
            value = r[key]
            if key == "birth_date":
                value = fmt_date(value)
            lbl.setText(str(value) if value else "—")

    def _edit_profile(self):
        try:
            dialog = PatientEditDialog(self.patient["id"], self_mode=True,
                                       parent=self)
        except LookupError as e:
            show_warning(self, str(e))
            return
        if dialog.exec_() != QDialog.Accepted:
            return
        if dialog.saved_full_name:
            self.patient["full_name"] = dialog.saved_full_name
            self.shell.set_user_name(dialog.saved_full_name)
        self._load_profile()
        self._update_greeting()

    def _change_password(self):
        try:
            dialog = ChangePasswordDialog(self.patient["id"], parent=self)
        except LookupError as e:
            show_warning(self, str(e))
            return
        dialog.exec_()

    # ================= ЗАПИСЬ =================
    def _build_booking_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Запись на приём",
            "Выберите услугу, врача и удобное время"
        ))

        # Приветствие и ближайший приём (обновляется в _update_greeting)
        self.greeting = GreetingBanner()
        layout.addWidget(self.greeting)

        # ---------- Карточка фильтров ----------
        card = QFrame()
        card.setObjectName("card")
        grid = QGridLayout(card)
        grid.setContentsMargins(24, 20, 24, 20)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(16)

        self.service_combo = QComboBox()
        self.service_combo.setMinimumWidth(280)
        self.service_combo.currentIndexChanged.connect(self._load_dentists_for_service)

        self.dentist_combo = QComboBox()
        self.dentist_combo.setMinimumWidth(280)
        self.dentist_combo.currentIndexChanged.connect(self._load_free_slots)

        self.profile_btn = QPushButton("Профиль врача")
        self.profile_btn.setObjectName("secondaryButton")
        self.profile_btn.setCursor(Qt.PointingHandCursor)
        self.profile_btn.clicked.connect(self._open_dentist_profile)

        self.dentist_search = make_search_input("Фамилия или имя врача…")
        debounce_search(self.dentist_search, self._on_search_changed)

        # Галочка: искать среди всех врачей клиники, а не только
        # среди тех, кто оказывает выбранную услугу
        self.search_all_cb = QCheckBox("Среди всех врачей")
        self.search_all_cb.setCursor(Qt.PointingHandCursor)
        self.search_all_cb.setToolTip(
            "Искать врача по всем специализациям. При выборе врача "
            "услуга подберётся автоматически под его специализацию."
        )
        self.search_all_cb.toggled.connect(self._on_search_changed)

        search_row = QHBoxLayout()
        search_row.setSpacing(12)
        search_row.addWidget(self.dentist_search, stretch=1)
        search_row.addWidget(self.search_all_cb)

        self.date_to = QDateEdit(calendarPopup=True)
        self.date_to.setDisplayFormat("dd.MM.yyyy")
        self.date_to.setMinimumDate(QDate.currentDate())
        self.date_to.setDate(QDate.currentDate().addDays(14))
        self.date_to.setMinimumWidth(150)
        self.date_to.dateChanged.connect(self._load_free_slots)

        period_row = QHBoxLayout()
        period_row.setSpacing(8)
        period_row.addWidget(self.date_to)
        for caption, days in (("Неделя", 7), ("2 недели", 14), ("Месяц", 30)):
            btn = QPushButton(caption)
            btn.setObjectName("pillButton")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, d=days: self.date_to.setDate(
                QDate.currentDate().addDays(d)))
            period_row.addWidget(btn)
        period_row.addStretch()

        grid.addWidget(make_field("Услуга", self.service_combo), 0, 0)
        grid.addWidget(make_field("Врач", self.dentist_combo), 0, 1)
        grid.addWidget(self.profile_btn, 0, 2, Qt.AlignBottom)
        grid.addWidget(make_field("Поиск врача", search_row), 1, 0)
        grid.addWidget(make_field("Показать свободное время до", period_row), 1, 1, 1, 2)

        # Результаты поиска — карточки врачей друг под другом
        self.search_results = QFrame()
        self.search_results.setObjectName("searchResults")
        self.search_results_layout = QVBoxLayout(self.search_results)
        self.search_results_layout.setContentsMargins(6, 6, 6, 6)
        self.search_results_layout.setSpacing(2)
        self.search_results.hide()
        grid.addWidget(self.search_results, 2, 0, 1, 3)

        info_row = QHBoxLayout()
        info_row.setSpacing(8)
        self.duration_chip = make_chip("", "neutral")
        self.price_chip = make_chip("", "accent")
        info_row.addWidget(self.duration_chip)
        info_row.addWidget(self.price_chip)
        info_row.addStretch()
        grid.addLayout(info_row, 3, 0, 1, 3)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        layout.addWidget(card)

        # ---------- Карточка выбранного врача ----------
        self.doctor_card = QFrame()
        self.doctor_card.setObjectName("card")
        dc = QHBoxLayout(self.doctor_card)
        dc.setContentsMargins(20, 16, 24, 16)
        dc.setSpacing(16)

        self.doctor_avatar = Avatar("", size=56)
        dc.addWidget(self.doctor_avatar, alignment=Qt.AlignVCenter)

        doc_col = QVBoxLayout()
        doc_col.setSpacing(3)
        self.doctor_name = QLabel("")
        self.doctor_name.setObjectName("doctorName")
        self.doctor_meta = QLabel("")
        self.doctor_meta.setObjectName("pageSubtitle")
        self.doctor_rating = QLabel("")
        self.doctor_rating.setObjectName("ratingInline")
        doc_col.addWidget(self.doctor_name)
        doc_col.addWidget(self.doctor_meta)
        doc_col.addWidget(self.doctor_rating)
        dc.addLayout(doc_col, stretch=1)

        near_col = QVBoxLayout()
        near_col.setSpacing(3)
        near_caption = QLabel("Ближайший приём")
        near_caption.setObjectName("fieldCaption")
        near_caption.setAlignment(Qt.AlignRight)
        self.nearest_label = QLabel("—")
        self.nearest_label.setObjectName("nearestValue")
        self.nearest_label.setAlignment(Qt.AlignRight)
        near_col.addStretch()
        near_col.addWidget(near_caption)
        near_col.addWidget(self.nearest_label)
        near_col.addStretch()
        dc.addLayout(near_col)

        self.doctor_card.hide()
        layout.addWidget(self.doctor_card)

        # ---------- Свободное время: колонки по дням ----------
        head_row = QHBoxLayout()
        head_row.addWidget(self._section_title("Свободное время"))
        head_row.addStretch()
        self.slots_count_label = QLabel("")
        self.slots_count_label.setObjectName("pageSubtitle")
        head_row.addWidget(self.slots_count_label)
        layout.addLayout(head_row)

        self.slots_scroll = QScrollArea()
        self.slots_scroll.setObjectName("slotsScroll")
        self.slots_scroll.setWidgetResizable(True)
        self.slots_scroll.setFrameShape(QFrame.NoFrame)
        self.slots_scroll.setMinimumHeight(360)
        self.slots_container = QWidget()
        self.slots_container.setObjectName("slotsContainer")
        self.slots_row = QHBoxLayout(self.slots_container)
        self.slots_row.setContentsMargins(0, 0, 0, 6)
        self.slots_row.setSpacing(12)
        self.slots_scroll.setWidget(self.slots_container)
        layout.addWidget(self.slots_scroll, stretch=1)

        # ---------- Итог и кнопка записи ----------
        summary = QFrame()
        summary.setObjectName("summaryBar")
        sl = QHBoxLayout(summary)
        sl.setContentsMargins(20, 14, 16, 14)
        sl.setSpacing(16)

        sel_col = QVBoxLayout()
        sel_col.setSpacing(2)
        sel_caption = QLabel("Выбранное время")
        sel_caption.setObjectName("fieldCaption")
        self.selection_label = QLabel("")
        self.selection_label.setWordWrap(True)
        sel_col.addWidget(sel_caption)
        sel_col.addWidget(self.selection_label)
        sl.addLayout(sel_col, stretch=1)

        self.book_btn = QPushButton("Записаться на выбранное время")
        self.book_btn.setObjectName("primaryLarge")
        self.book_btn.setCursor(Qt.PointingHandCursor)
        self.book_btn.clicked.connect(self._book_slot)
        sl.addWidget(self.book_btn)
        layout.addWidget(summary)

        self._update_selection_label()
        return page

    def _build_history_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "История записей",
            "Двойной клик по строке — открыть рекомендацию. "
            "Для завершённых приёмов можно оставить отзыв."
        ))

        # Сортировка истории
        sort_row = QHBoxLayout()
        sort_row.setSpacing(10)
        sort_row.addWidget(QLabel("Сортировка:"))
        self.history_sort = QComboBox()
        self.history_sort.addItem(
            "По порядку оформления (сначала последние)", "created"
        )
        self.history_sort.addItem(
            "По дате приёма (сначала поздние)", "visit"
        )
        self.history_sort.setMinimumWidth(320)
        self.history_sort.currentIndexChanged.connect(self._load_history)
        sort_row.addWidget(self.history_sort)
        sort_row.addStretch()
        self.history_count_label = QLabel("")
        self.history_count_label.setObjectName("pageSubtitle")
        sort_row.addWidget(self.history_count_label)
        layout.addLayout(sort_row)

        # Колонка 6 «Оформлена» добавлена в конец, а на экране показана
        # сразу после даты приёма — номера остальных колонок не меняются
        self.history_table = QTableWidget(0, 7)
        self.history_table.setHorizontalHeaderLabels(
            ["Врач", "Услуга", "Дата приёма", "Статус", "Рекомендация",
             "id", "Оформлена"]
        )
        self.history_table.setColumnHidden(5, True)
        configure_table(self.history_table)
        self.history_table.horizontalHeader().moveSection(6, 3)
        self.history_table.setMinimumHeight(420)
        self.history_table.cellDoubleClicked.connect(self._open_history_detail)
        layout.addWidget(self.history_table)

        legend = QLabel(
            "☆ — можно оставить отзыв    ★ ✎ — отзыв можно изменить    "
            "★ — отзыв оставлен    ·    двойной клик по строке — подробности"
        )
        legend.setObjectName("pageSubtitle")
        legend.setWordWrap(True)
        layout.addWidget(legend)

        btn_row = QHBoxLayout()
        self.review_btn = QPushButton("Оставить отзыв о враче")
        self.review_btn.setCursor(Qt.PointingHandCursor)
        self.review_btn.clicked.connect(self._review_for_selected)
        cancel_btn = QPushButton("Отменить выбранную запись")
        cancel_btn.setObjectName("dangerButton")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self._cancel_appointment)
        btn_row.addWidget(self.review_btn)
        btn_row.addWidget(cancel_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)
        return page

    # ================= ДАННЫЕ =================
    def _load_services(self):
        services = run_query(
            """SELECT id, name, duration_minutes, price, required_specialization_id
               FROM services
               WHERE is_deleted = FALSE
               ORDER BY name"""
        )
        # услуга → требуемая специализация (нужно для поиска по всем врачам)
        self._service_spec = {
            s["id"]: s["required_specialization_id"] for s in services
        }
        self.service_combo.clear()
        for s in services:
            self.service_combo.addItem(
                s["name"], (s["id"], s["duration_minutes"], s["price"])
            )

    def _load_dentists_for_service(self):
        data = self.service_combo.currentData()
        if data is None:
            return
        service_id, duration, price = data
        self.duration_chip.setText(f"⏱  {duration} мин")
        price_text = f"{float(price):,.2f}".replace(",", " ")
        self.price_chip.setText(f"Стоимость: {price_text} руб.")

        dentists = run_query(
            """SELECT d.id, d.full_name, d.experience_years, d.specialization_id,
                      sp.name AS specialization,
                      c.name AS category,
                      COALESCE(AVG(r.rating), 0) AS avg_rating,
                      COUNT(r.id) AS reviews_count
               FROM dentists d
               JOIN services s ON s.required_specialization_id = d.specialization_id
               LEFT JOIN specializations sp ON sp.id = d.specialization_id
               LEFT JOIN dentist_categories c ON c.id = d.category_id
               LEFT JOIN reviews r ON r.dentist_id = d.id
               WHERE s.id = %s AND d.is_deleted = FALSE
               GROUP BY d.id, sp.name, c.name
               ORDER BY avg_rating DESC, d.full_name""",
            (service_id,),
        )
        self._dentists_cache = list(dentists)
        self._dentist_info = {d["id"]: d for d in dentists}
        self._apply_dentist_filter()
        self._render_search_results()

    def _load_all_dentists(self):
        """Все действующие врачи клиники — для поиска «Среди всех врачей»."""
        return run_query(
            """SELECT d.id, d.full_name, d.experience_years, d.specialization_id,
                      sp.name AS specialization,
                      c.name AS category,
                      COALESCE(AVG(r.rating), 0) AS avg_rating,
                      COUNT(r.id) AS reviews_count
               FROM dentists d
               LEFT JOIN specializations sp ON sp.id = d.specialization_id
               LEFT JOIN dentist_categories c ON c.id = d.category_id
               LEFT JOIN reviews r ON r.dentist_id = d.id
               WHERE d.is_deleted = FALSE
               GROUP BY d.id, sp.name, c.name
               ORDER BY d.full_name"""
        )

    def _search_all_mode(self):
        return self.search_all_cb.isChecked()

    def _apply_dentist_filter(self):
        """Заполняет список «Врач» врачами выбранной услуги.
        Без галочки «Среди всех врачей» список дополнительно фильтруется
        по строке поиска (регистр и «ё» не учитываются)."""
        query = "" if self._search_all_mode() else _norm(self.dentist_search.text())
        current_id = self.dentist_combo.currentData()

        self.dentist_combo.blockSignals(True)
        self.dentist_combo.clear()
        for d in self._dentists_cache:
            if query and query not in _norm(d["full_name"]):
                continue
            avg = round(float(d["avg_rating"] or 0), 1)
            cnt = d["reviews_count"]
            if cnt > 0:
                label = f"{d['full_name']}  ⭐ {avg} ({cnt})"
            else:
                label = f"{d['full_name']}  (нет отзывов)"
            self.dentist_combo.addItem(label, d["id"])
        if current_id is not None:
            idx = self.dentist_combo.findData(current_id)
            if idx >= 0:
                self.dentist_combo.setCurrentIndex(idx)
        self.dentist_combo.blockSignals(False)

        self._load_free_slots()

    # ---------- Поиск врача ----------
    def _on_search_changed(self, *_):
        self._apply_dentist_filter()
        self._render_search_results()

    def _clear_search_results(self):
        while self.search_results_layout.count():
            item = self.search_results_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _render_search_results(self):
        """Показывает найденных врачей карточками друг под другом."""
        self._clear_search_results()
        query = _norm(self.dentist_search.text())
        if not query:
            self.search_results.hide()
            return

        all_mode = self._search_all_mode()
        pool = self._load_all_dentists() if all_mode else self._dentists_cache
        matches = [
            d for d in pool
            if query in _norm(d["full_name"])
            or (all_mode and query in _norm(d["specialization"]))
        ]

        n = len(matches)
        if n:
            where = "во всей клинике" if all_mode else "по выбранной услуге"
            caption = (f"Найдено {n} {_plural(n, 'врач', 'врача', 'врачей')} "
                       f"{where} — нажмите, чтобы выбрать")
        elif all_mode:
            caption = "Врачи с таким ФИО или специализацией не найдены"
        else:
            caption = ("По выбранной услуге совпадений нет — отметьте "
                       "«Среди всех врачей», чтобы искать по всей клинике")
        cap = QLabel(caption)
        cap.setObjectName("fieldCaption")
        cap.setContentsMargins(8, 4, 8, 4)
        self.search_results_layout.addWidget(cap)

        current_id = self.dentist_combo.currentData()
        limit = 8
        for d in matches[:limit]:
            row = DoctorResultRow(d, d["id"] == current_id, self._pick_dentist)
            self.search_results_layout.addWidget(row)
        if n > limit:
            more = QLabel(f"…и ещё {n - limit} — уточните запрос")
            more.setObjectName("mutedSmall")
            more.setContentsMargins(8, 4, 8, 4)
            self.search_results_layout.addWidget(more)
        self.search_results.show()

    def _pick_dentist(self, dentist):
        """Выбор врача из результатов поиска.

        Если текущая услуга подходит врачу — она остаётся. Иначе пациент
        выбирает одну из услуг врача (по его специализации); если такая
        услуга одна, она подставляется сразу."""
        spec_id = dentist["specialization_id"]
        current = self.service_combo.currentData()
        current_fits = (current is not None
                        and self._service_spec.get(current[0]) == spec_id)
        service_index = None

        # Без галочки поиск идёт внутри выбранной услуги — её и оставляем.
        # При поиске по всей клинике, если у врача несколько услуг,
        # пациент выбирает нужную явно.
        if not current_fits or self._search_all_mode():
            options = []
            for i in range(self.service_combo.count()):
                data = self.service_combo.itemData(i)
                if data and self._service_spec.get(data[0]) == spec_id:
                    options.append((i, self.service_combo.itemText(i),
                                    data[1], data[2]))
            if not options:
                show_warning(
                    self,
                    f"Для врача «{dentist['full_name']}» пока нет услуг, "
                    "на которые можно записаться онлайн."
                )
                return
            if len(options) == 1:
                service_index = options[0][0]
            else:
                current_index = self.service_combo.currentIndex() if current_fits else -1
                dlg = ServicePickDialog(dentist, options, self, current_index)
                if dlg.exec_() != QDialog.Accepted or dlg.selected_index is None:
                    return
                service_index = dlg.selected_index

        # Очищаем поиск без промежуточных перезагрузок
        self.dentist_search.blockSignals(True)
        self.dentist_search.clear()
        self.dentist_search.blockSignals(False)
        self._render_search_results()

        if service_index is not None:
            # перезагрузит список врачей под выбранную услугу
            self.service_combo.setCurrentIndex(service_index)
        else:
            self._apply_dentist_filter()

        idx = self.dentist_combo.findData(dentist["id"])
        if idx >= 0 and idx != self.dentist_combo.currentIndex():
            self.dentist_combo.setCurrentIndex(idx)   # → _load_free_slots

    def _open_dentist_profile(self):
        dentist_id = self.dentist_combo.currentData()
        if dentist_id is None:
            show_warning(self, "Сначала выберите врача.")
            return
        DentistProfileDialog(dentist_id).exec_()

    # ---------- Отрисовка свободного времени ----------
    def _clear_slots(self):
        while self.slots_row.count():
            item = self.slots_row.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        if self._slot_group is not None:
            self._slot_group.deleteLater()
            self._slot_group = None

    def _show_slots_message(self, text):
        lbl = QLabel(text)
        lbl.setObjectName("emptyState")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setWordWrap(True)
        self.slots_row.addWidget(lbl, 1)

    def _load_free_slots(self):
        self._selected_chain = None
        self._clear_slots()
        self._update_selection_label()
        self.slots_count_label.setText("")

        dentist_id = self.dentist_combo.currentData()
        if dentist_id is None:
            self._update_doctor_card(None, None)
            search = self.dentist_search.text().strip()
            if search and self._dentists_cache:
                self._show_slots_message(
                    f"Среди врачей выбранной услуги нет «{search}».\n"
                    "Измените запрос или отметьте «Среди всех врачей»."
                )
            else:
                self._show_slots_message(
                    "Для выбранной услуги пока нет доступных врачей."
                )
            return
        service_data = self.service_combo.currentData()
        if service_data is None:
            return
        _, duration, _ = service_data

        date_to = self.date_to.date().toPyDate()
        slots = self._find_all_free_chains(dentist_id, duration, date_to)
        self._update_doctor_card(dentist_id, slots[0] if slots else None)

        if not slots:
            self._show_slots_message(
                f"У врача нет свободного времени до {fmt_date(date_to)}.\n"
                "Попробуйте выбрать более позднюю дату или другого врача."
            )
            return

        # Группировка по дням (порядок дат сохраняется)
        by_day = {}
        for chain in slots:
            by_day.setdefault(chain["date"], []).append(chain)

        self._slot_group = QButtonGroup(self)
        self._slot_group.setExclusive(True)
        today = date.today()
        for day, chains in by_day.items():
            column = DayColumn(day, chains, today, self._slot_group,
                               self._on_slot_picked)
            self.slots_row.addWidget(column, 0, Qt.AlignTop)
        self.slots_row.addStretch(1)

        n = len(slots)
        d = len(by_day)
        self.slots_count_label.setText(
            f"Найдено {n} {_plural(n, 'вариант', 'варианта', 'вариантов')} "
            f"в {d} {_plural(d, 'день', 'дня', 'дней')}"
        )

    def _update_doctor_card(self, dentist_id, first_chain):
        info = self._dentist_info.get(dentist_id) if dentist_id else None
        if not info:
            self.doctor_card.hide()
            return
        self.doctor_card.show()
        self.doctor_avatar.set_name(info["full_name"])
        self.doctor_name.setText(info["full_name"])

        meta = [info["specialization"] or "Стоматолог"]
        if info["category"]:
            meta.append(info["category"])
        exp = info["experience_years"] or 0
        meta.append(f"стаж {exp} {_plural(exp, 'год', 'года', 'лет')}")
        self.doctor_meta.setText("  ·  ".join(meta))

        cnt = int(info["reviews_count"] or 0)
        if cnt > 0:
            avg = round(float(info["avg_rating"] or 0), 1)
            self.doctor_rating.setText(
                f"★ {avg}   ·   {cnt} {_plural(cnt, 'отзыв', 'отзыва', 'отзывов')}"
            )
        else:
            self.doctor_rating.setText("Пока нет отзывов")

        if first_chain:
            d = first_chain["date"]
            self.nearest_label.setText(
                f"{fmt_weekday_short(d)}, {d.strftime('%d.%m')} в {first_chain['start']}"
            )
        else:
            self.nearest_label.setText("—")

    def _on_slot_picked(self, chain):
        self._selected_chain = chain
        self._update_selection_label()

    def _update_selection_label(self):
        chain = self._selected_chain
        if not chain:
            self.selection_label.setText(
                f"<span style='color:{TEXT_MUTED}'>Выберите удобное время "
                "в расписании выше</span>"
            )
            self.book_btn.setEnabled(False)
            return
        d = chain["date"]
        info = self._dentist_info.get(self.dentist_combo.currentData()) or {}
        service = self.service_combo.currentText()
        self.selection_label.setText(
            f"<b>{fmt_weekday_short(d)}, {fmt_date(d)} · "
            f"{chain['start']}–{chain['end']}</b>"
            f"&nbsp;&nbsp;<span style='color:{TEXT_MUTED}'>"
            f"{service} · {_short_name(info.get('full_name', ''))}</span>"
        )
        self.book_btn.setEnabled(True)

    def _find_all_free_chains(self, dentist_id, duration_minutes, date_to=None):
        needed = -(-duration_minutes // SLOT_STEP_MINUTES)
        query = """SELECT id, slot_date, start_time, end_time, status
                   FROM timeslots
                   WHERE dentist_id=%s
                     AND slot_date >= CURRENT_DATE
                     AND (slot_date > CURRENT_DATE OR start_time > LOCALTIME)
                     AND start_time >= %s AND end_time <= %s"""
        # Записаться можно только в рабочие часы клиники (08:00–20:00)
        params = [dentist_id, WORK_DAY_START, WORK_DAY_END]
        if date_to is not None:
            query += " AND slot_date <= %s"
            params.append(date_to)
        query += " ORDER BY slot_date, start_time"
        rows = run_query(query, tuple(params))

        # Подбор времени начала приёма:
        #  • услуга занимает needed подряд идущих свободных 15-мин слотов;
        #  • начало выравнивается по сетке врача (:00 и :30), чтобы время
        #    у пациента совпадало со строками расписания врача;
        #  • дополнительно предлагается начало сразу после занятого или
        #    отсутствующего слота — так короткие «окна» не теряются;
        #  • варианты могут пересекаться: после записи пересекающиеся
        #    варианты исчезнут сами, т.к. их слоты станут занятыми.
        result = []
        for i, row in enumerate(rows):
            if row["status"] != "свободен":
                continue
            prev = rows[i - 1] if i > 0 else None
            window_start = not (
                prev is not None
                and prev["status"] == "свободен"
                and prev["slot_date"] == row["slot_date"]
                and prev["end_time"] == row["start_time"]
            )
            if row["start_time"].minute % 30 != 0 and not window_start:
                continue

            chain = [row]
            j = i + 1
            while (len(chain) < needed and j < len(rows)
                   and rows[j]["status"] == "свободен"
                   and rows[j]["slot_date"] == rows[j-1]["slot_date"]
                   and rows[j]["start_time"] == rows[j-1]["end_time"]):
                chain.append(rows[j])
                j += 1
            if len(chain) == needed:
                result.append({
                    "date": chain[0]["slot_date"],
                    "start": str(chain[0]["start_time"])[:5],
                    "end": str(chain[-1]["end_time"])[:5],
                    "slot_ids": [c["id"] for c in chain],
                })
        return result

    def _book_slot(self):
        chain = self._selected_chain
        if not chain:
            show_warning(self, "Выберите время приёма в расписании.")
            return

        service_id = self.service_combo.currentData()[0]
        dentist_id = self.dentist_combo.currentData()

        # Запись выполняется одной транзакцией: слоты блокируются и
        # перепроверяются, цена фиксируется на момент оформления
        try:
            book_appointment(self.patient["id"], dentist_id, service_id,
                             chain["slot_ids"])
        except BookingError as e:
            show_warning(self, str(e), title="Запись не оформлена")
            self._load_free_slots()
            return

        info = self._dentist_info.get(dentist_id) or {}
        details = (
            f"{self.service_combo.currentText()}\n"
            f"Врач: {info.get('full_name', '')}\n"
            f"{fmt_weekday_short(chain['date'])}, {fmt_date(chain['date'])}, "
            f"{chain['start']}–{chain['end']}"
        )
        show_success(self, details, title="Вы записаны на приём")
        self._load_free_slots()
        self._load_history()
        self._update_badge()

    def _update_greeting(self):
        """«Добрый вечер, Алексей!» и ближайший предстоящий приём."""
        hour = datetime.now().hour
        if 5 <= hour < 12:
            hello = "Доброе утро"
        elif 12 <= hour < 18:
            hello = "Добрый день"
        elif 18 <= hour < 23:
            hello = "Добрый вечер"
        else:
            hello = "Доброй ночи"
        parts = (self.patient.get("full_name") or "").split()
        name = parts[1] if len(parts) > 1 else (parts[0] if parts else "")
        title = f"{hello}, {name}!" if name else f"{hello}!"

        rows = run_query(
            """SELECT t.slot_date, t.start_time,
                      s.name AS service, d.full_name AS dentist
               FROM appointments a
               JOIN timeslots t ON t.id = a.slot_id
               JOIN services s ON s.id = a.service_id
               JOIN dentists d ON d.id = a.dentist_id
               JOIN appointment_statuses st ON st.id = a.status_id
               WHERE a.patient_id = %s
                 AND st.name = 'Ожидает'
                 AND t.slot_date + t.start_time >= NOW()
               ORDER BY t.slot_date, t.start_time
               LIMIT 1""",
            (self.patient["id"],),
        )
        if rows:
            r = rows[0]
            today = date.today()
            if r["slot_date"] == today:
                day = "сегодня"
            elif r["slot_date"] == today + timedelta(days=1):
                day = "завтра"
            else:
                day = f"{fmt_weekday_short(r['slot_date'])}, {fmt_date(r['slot_date'])}"
            subtitle = (
                f"Ближайший приём: {day} в {r['start_time'].strftime('%H:%M')} — "
                f"{r['service']}, врач {r['dentist']}"
            )
        else:
            subtitle = ("Предстоящих приёмов нет. Выберите услугу, врача "
                        "и удобное время ниже.")
        self.greeting.set_texts(title, subtitle)

    def _load_history(self):
        self._update_greeting()
        # «created» — по порядку оформления записей (последние действия
        # сверху); «visit» — по дате и времени самого приёма
        by_visit = self.history_sort.currentData() == "visit"

        rows = run_query(
            """SELECT a.id, d.full_name AS dentist, d.id AS dentist_id,
                      a.created_at,
                      s.name AS service,
                      t.slot_date, t.start_time, st.name AS status,
                      a.price_at_moment,
                      a.recommendation_text, a.recommendation_read,
                      a.cancelled_by_admin_id,
                      adm.full_name AS cancelled_by_admin_name,
                      r.id AS review_id, r.rating AS review_rating,
                      r.comment AS review_comment,
                      r.is_anonymous AS review_anonymous,
                      r.is_edited AS review_edited
               FROM appointments a
               JOIN dentists d ON d.id = a.dentist_id
               JOIN services s ON s.id = a.service_id
               JOIN timeslots t ON t.id = a.slot_id
               JOIN appointment_statuses st ON st.id = a.status_id
               LEFT JOIN admins adm ON adm.id = a.cancelled_by_admin_id
               LEFT JOIN reviews r ON r.appointment_id = a.id
               WHERE a.patient_id = %s
               ORDER BY CASE WHEN %s THEN t.slot_date END DESC,
                        CASE WHEN %s THEN t.start_time END DESC,
                        CASE WHEN NOT %s THEN a.created_at END DESC, a.id DESC""",
            (self.patient["id"], by_visit, by_visit, by_visit),
        )
        self.history_table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            self.history_table.setItem(row, 0, QTableWidgetItem(r["dentist"]))
            self.history_table.setItem(row, 1, QTableWidgetItem(r["service"]))
            self.history_table.setItem(
                row, 2, QTableWidgetItem(fmt_dt(r["slot_date"], r["start_time"]))
            )
            # Короткий текст, чтобы помещался в колонку; полная подсказка —
            # во всплывающей подсказке, кто отменил — в окне деталей
            by_admin = bool(r.get("cancelled_by_admin_id"))
            status_text = r["status"]
            status_tip = r["status"]
            if r["status"] == "Отменена" and by_admin:
                status_text = ADMIN_CANCEL_TEXT
                status_tip = ADMIN_CANCEL_TEXT
                if r.get("cancelled_by_admin_name"):
                    status_tip += f": {r['cancelled_by_admin_name']}"
            elif r["status"] == "Выполнена":
                if r["review_id"]:
                    if r["review_edited"]:
                        status_text += "  ★"
                        status_tip = "Выполнена — отзыв оставлен"
                    else:
                        status_text += "  ★ ✎"
                        status_tip = "Выполнена — отзыв оставлен, его можно изменить один раз"
                else:
                    status_text += "  ☆"
                    status_tip = "Выполнена — можно оставить отзыв о враче"

            status_item = QTableWidgetItem(status_text)
            status_item.setData(1000, r["id"])
            status_item.setData(1001, r["dentist_id"])
            status_item.setData(1002, r["review_id"])
            status_item.setData(1003, r["review_rating"] or 0)
            status_item.setData(1004, r["review_comment"] or "")
            status_item.setData(1005, bool(r["review_anonymous"]))
            status_item.setData(1006, bool(r["review_edited"]))
            status_item.setData(1007, r["price_at_moment"])
            status_item.setIcon(status_icon(r["status"], by_admin))
            status_item.setToolTip(status_tip)
            color = DANGER if by_admin else STATUS_COLORS.get(r["status"])
            if color:
                status_item.setForeground(QColor(color))
                f = QFont(); f.setBold(True)
                status_item.setFont(f)
            self.history_table.setItem(row, 3, status_item)

            rec = r["recommendation_text"] or ""
            display = rec if len(rec) <= 80 else rec[:77] + "…"
            if rec and not r["recommendation_read"]:
                display = "★ " + display
            rec_item = QTableWidgetItem(display)
            rec_item.setData(1000, rec)
            self.history_table.setItem(row, 4, rec_item)
            self.history_table.setItem(row, 5, QTableWidgetItem(str(r["id"])))
            created = (r["created_at"].strftime("%d.%m.%Y %H:%M")
                       if r["created_at"] else "")
            created_item = QTableWidgetItem(created)
            created_item.setForeground(QColor(TEXT_MUTED))
            self.history_table.setItem(row, 6, created_item)

        n = len(rows)
        self.history_count_label.setText(
            f"Всего: {n} {_plural(n, 'запись', 'записи', 'записей')}" if n else ""
        )

    def _open_history_detail(self, row_index, _column):
        status_item = self.history_table.item(row_index, 3)
        if status_item is None:
            return
        appointment_id = status_item.data(1000)

        rows = run_query(
            """SELECT a.id, d.full_name AS dentist, s.name AS service,
                      t.slot_date, t.start_time, st.name AS status,
                      a.price_at_moment, a.cancelled_by_admin_id,
                      adm.full_name AS cancelled_by_admin_name,
                      a.recommendation_text, a.recommendation_read
               FROM appointments a
               JOIN dentists d ON d.id = a.dentist_id
               JOIN services s ON s.id = a.service_id
               JOIN timeslots t ON t.id = a.slot_id
               JOIN appointment_statuses st ON st.id = a.status_id
               LEFT JOIN admins adm ON adm.id = a.cancelled_by_admin_id
               WHERE a.id = %s""",
            (appointment_id,),
        )
        if not rows:
            return
        r = rows[0]

        if r["recommendation_text"] and not r["recommendation_read"]:
            run_query(
                "UPDATE appointments SET recommendation_read=TRUE WHERE id=%s",
                (appointment_id,), fetch=False, commit=True,
            )
            self._load_history()
            self._update_badge()

        HistoryDetailDialog(r).exec_()

    # ================= ОТЗЫВЫ =================
    def _review_for_selected(self):
        row = self.history_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите запись в истории.")
            return
        status_item = self.history_table.item(row, 3)
        appointment_id = status_item.data(1000)
        dentist_id = status_item.data(1001)
        review_id = status_item.data(1002)
        review_rating = status_item.data(1003)
        review_comment = status_item.data(1004)
        review_anonymous = status_item.data(1005)
        review_edited = status_item.data(1006)

        rows = run_query(
            """SELECT d.full_name AS dentist, s.name AS service, st.name AS status
               FROM appointments a
               JOIN dentists d ON d.id = a.dentist_id
               JOIN services s ON s.id = a.service_id
               JOIN appointment_statuses st ON st.id = a.status_id
               WHERE a.id = %s""",
            (appointment_id,),
        )
        if not rows:
            return
        r = rows[0]

        if r["status"] != "Выполнена":
            show_warning(self, "Отзыв можно оставить только по завершённому приёму.")
            return

        if review_id:
            if review_edited:
                show_info(
                    self,
                    "Этот отзыв уже был отредактирован. "
                    "Редактировать можно только один раз."
                )
                return

            dlg = LeaveReviewDialog(
                dentist_name=r["dentist"],
                service_name=r["service"],
                initial_rating=review_rating,
                initial_comment=review_comment,
                initial_anonymous=review_anonymous,
                is_edit=True,
            )
            if dlg.exec_() != QDialog.Accepted:
                return
            data = dlg.result_data()
            run_query(
                """UPDATE reviews
                   SET rating=%s, comment=%s, is_anonymous=%s,
                       is_edited=TRUE, is_read_by_dentist=FALSE
                   WHERE id=%s""",
                (data["rating"], data["comment"] or None,
                 data["is_anonymous"], review_id),
                fetch=False, commit=True,
            )
            show_info(self, "Отзыв обновлён. Редактирование больше недоступно.")
            self._load_history()
            return

        dlg = LeaveReviewDialog(
            dentist_name=r["dentist"],
            service_name=r["service"],
        )
        if dlg.exec_() != QDialog.Accepted:
            return
        data = dlg.result_data()

        run_query(
            """INSERT INTO reviews
               (appointment_id, patient_id, dentist_id, rating,
                comment, is_anonymous, is_read_by_dentist, is_edited)
               VALUES (%s, %s, %s, %s, %s, %s, FALSE, FALSE)""",
            (appointment_id, self.patient["id"], dentist_id,
             data["rating"], data["comment"] or None,
             data["is_anonymous"]),
            fetch=False, commit=True,
        )
        show_info(self, "Спасибо за отзыв! Он поможет другим пациентам.")
        self._load_history()

    def _open_notifications(self):
        rows = run_query(
            """SELECT a.id, d.full_name AS dentist, s.name AS service,
                      t.slot_date, t.start_time,
                      a.recommendation_text,
                      a.cancelled_by_admin_id,
                      adm.full_name AS cancelled_by_admin_name,
                      st.name AS status
               FROM appointments a
               JOIN dentists d ON d.id = a.dentist_id
               JOIN services s ON s.id = a.service_id
               JOIN timeslots t ON t.id = a.slot_id
               JOIN appointment_statuses st ON st.id = a.status_id
               LEFT JOIN admins adm ON adm.id = a.cancelled_by_admin_id
               WHERE a.patient_id = %s
                 AND a.recommendation_read = FALSE
                 AND (
                     a.recommendation_text IS NOT NULL
                     OR a.cancelled_by_admin_id IS NOT NULL
                 )
               ORDER BY t.slot_date DESC, t.start_time DESC""",
            (self.patient["id"],),
        )
        NotificationsDialog(rows).exec_()
        if rows:
            run_query(
                """UPDATE appointments SET recommendation_read=TRUE
                   WHERE patient_id=%s
                     AND recommendation_read=FALSE
                     AND (
                         recommendation_text IS NOT NULL
                         OR cancelled_by_admin_id IS NOT NULL
                     )""",
                (self.patient["id"],), fetch=False, commit=True,
            )
            self._load_history()
            self._update_badge()

    def _update_badge(self):
        cnt = run_query(
            """SELECT COUNT(*) AS cnt FROM appointments a
               JOIN appointment_statuses st ON st.id = a.status_id
               WHERE a.patient_id = %s
                 AND a.recommendation_read = FALSE
                 AND (
                     (a.recommendation_text IS NOT NULL AND st.name = 'Выполнена')
                     OR
                     (a.cancelled_by_admin_id IS NOT NULL AND st.name = 'Отменена')
                 )""",
            (self.patient["id"],),
        )[0]["cnt"]
        self.shell.set_badge(cnt)

    def _cancel_appointment(self):
        selected = self.history_table.currentRow()
        if selected < 0:
            show_warning(self, "Выберите запись.")
            return
        status_item = self.history_table.item(selected, 3)
        appointment_id = status_item.data(1000)
        current_status = self.history_table.item(selected, 3).text()
        if not current_status.startswith("Ожидает"):
            show_warning(self, "Отменить можно только предстоящую запись.")
            return
        if not show_confirm(self, "Отменить эту запись?"):
            return

        # Статус → «Отменена», слоты освобождаются (одной транзакцией)
        if not cancel_appointment(appointment_id):
            show_warning(
                self,
                "Запись уже нельзя отменить — её статус изменился "
                "(приём состоялся или запись отменена администратором)."
            )
            self._load_history()
            return

        show_info(self, "Запись отменена.")
        self._load_history()
        self._load_free_slots()

    # ================= ВСПОМОГАТЕЛЬНОЕ =================
    def _title(self, title, subtitle):
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 4); v.setSpacing(2)
        t = QLabel(title); t.setObjectName("pageTitle")
        s = QLabel(subtitle); s.setObjectName("pageSubtitle")
        v.addWidget(t); v.addWidget(s)
        return box

    def _section_title(self, text):
        lbl = QLabel(text); lbl.setObjectName("sectionTitle")
        return lbl