from datetime import datetime, timedelta
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QDialog, QDialogButtonBox, QDateEdit, QTimeEdit,
    QCheckBox, QFrame, QComboBox, QTextEdit, QHeaderView, QScrollArea,
    QFormLayout
)
from PyQt5.QtCore import Qt, QDate, QTime
from PyQt5.QtGui import QColor, QBrush, QFont

from db import (
    run_query, generate_slots_batch, SLOT_STEP_MINUTES,
    WORK_DAY_START, WORK_DAY_END, visible_minutes_range,
    find_deletable_free_slots,
    fmt_date, fmt_time, fmt_dt, fmt_weekday_short,
    get_dentist_rating,
)
from register_dialog import (
    DentistPhoneDialog, ChangePasswordDialog,
)
from style import (
    configure_table, configure_schedule_grid,
    STATUS_FREE, STATUS_BUSY, STATUS_PAST,
    ACCENT, BG_CARD, BORDER, TEXT_MUTED,
)
from ui_shell import (
    AppShell, make_page_container, DetailDialog, status_chip,
    PeriodSelector, status_icon, status_color,
    show_toast, set_button_icon, attach_empty_state,
    show_info, show_warning, show_confirm,
)


MAX_RECOMMENDATION = 2000
NOTIFICATION_PREVIEW_LIMIT = 120

def get_status_id(name):
    rows = run_query(
        "SELECT id FROM appointment_statuses WHERE name=%s", (name,)
    )
    return rows[0]["id"] if rows else None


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


# ================= ДИАЛОГ ОТМЕТКИ ПРИЁМА =================
class CompleteAppointmentDialog(QDialog):
    def __init__(self, patient_name, service_name, existing_recommendation=""):
        super().__init__()
        self.setWindowTitle("Отметка о приёме")
        self.resize(480, 360)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addWidget(QLabel(f"Пациент: {patient_name}"))
        layout.addWidget(QLabel(f"Услуга: {service_name}"))
        layout.addSpacing(6)

        self.arrived_cb = QCheckBox("Пациент явился на приём")
        self.arrived_cb.setChecked(True)
        layout.addWidget(self.arrived_cb)

        layout.addWidget(QLabel(f"Рекомендации пациенту (до {MAX_RECOMMENDATION} символов):"))
        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText(
            "Например: рекомендована повторная чистка через 6 месяцев"
        )
        self.text_edit.setPlainText(existing_recommendation or "")
        layout.addWidget(self.text_edit)

        self.counter = QLabel(f"0 / {MAX_RECOMMENDATION}")
        self.counter.setStyleSheet("color: #6b7a72; font-size: 11px;")
        layout.addWidget(self.counter)
        self.text_edit.textChanged.connect(self._update_counter)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Сохранить")
        buttons.button(QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._update_counter()

    def _update_counter(self):
        n = len(self.text_edit.toPlainText())
        self.counter.setText(f"{n} / {MAX_RECOMMENDATION}")
        if n > MAX_RECOMMENDATION:
            self.counter.setStyleSheet("color: #d1453c; font-size: 11px;")
        else:
            self.counter.setStyleSheet("color: #6b7a72; font-size: 11px;")

    def _validate_and_accept(self):
        if len(self.text_edit.toPlainText()) > MAX_RECOMMENDATION:
            show_warning(
                self,
                f"Рекомендация не должна превышать {MAX_RECOMMENDATION} символов."
            )
            return
        self.accept()

    def result_data(self):
        return {
            "arrived": self.arrived_cb.isChecked(),
            "recommendation": self.text_edit.toPlainText().strip(),
        }


# ================= ДИАЛОГ УВЕДОМЛЕНИЙ =================
class DentistNotificationsDialog(QDialog):
    def __init__(self, pending_count, new_reviews):
        super().__init__()
        self.setWindowTitle("Уведомления")
        self.resize(560, 520)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel("Уведомления")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        if pending_count > 0:
            card1 = QFrame()
            card1.setObjectName("card")
            c1 = QVBoxLayout(card1)
            lbl1 = QLabel(f"⚠ {pending_count} записей требуют вашего решения")
            f = QFont(); f.setBold(True)
            lbl1.setFont(f)
            lbl1.setStyleSheet("color: #b58a32;")
            c1.addWidget(lbl1)
            hint = QLabel("Откройте раздел «Требует проверки» для отметки исхода")
            hint.setStyleSheet("color: #6b7a72; font-size: 12px;")
            c1.addWidget(hint)
            layout.addWidget(card1)

        if new_reviews:
            rev_title = QLabel(f"⭐ Новые отзывы ({len(new_reviews)}):")
            rev_title.setObjectName("sectionTitle")
            layout.addWidget(rev_title)

            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            container = QWidget()
            cl = QVBoxLayout(container)
            cl.setSpacing(10)
            cl.setContentsMargins(0, 0, 0, 0)

            for r in new_reviews:
                card = QFrame()
                card.setObjectName("card")
                ccl = QVBoxLayout(card)
                ccl.setSpacing(4)

                name = "Аноним" if r["is_anonymous"] else r["patient_name"]
                head = QHBoxLayout()
                name_lbl = QLabel(name)
                f = QFont(); f.setBold(True)
                name_lbl.setFont(f)
                head.addWidget(name_lbl)
                head.addStretch()
                stars = QLabel("★" * r["rating"] + "☆" * (5 - r["rating"]))
                stars.setStyleSheet("color: #f0a500; font-size: 14px;")
                head.addWidget(stars)
                ccl.addLayout(head)

                date_text = (
                    r["created_at"].strftime("%d.%m.%Y %H:%M")
                    if r["created_at"] else ""
                )
                date_lbl = QLabel(date_text)
                date_lbl.setStyleSheet("color: #6b7a72; font-size: 11px;")
                ccl.addWidget(date_lbl)

                if r["comment"]:
                    full_comment = r["comment"]
                    is_long = len(full_comment) > NOTIFICATION_PREVIEW_LIMIT
                    if is_long:
                        preview = (full_comment[:NOTIFICATION_PREVIEW_LIMIT]
                                   .rstrip() + "…")
                    else:
                        preview = full_comment

                    cmt = QLabel(preview)
                    cmt.setWordWrap(True)
                    cmt.setStyleSheet("font-size: 13px;")
                    ccl.addWidget(cmt)

                    if is_long:
                        hint = QLabel("Одиночный клик — открыть полный отзыв")
                        hint.setStyleSheet(
                            "color: #6b7a72; font-size: 11px; font-style: italic;"
                        )
                        ccl.addWidget(hint)

                        card.setCursor(Qt.PointingHandCursor)
                        card.mousePressEvent = self._make_review_callback(
                            name=name,
                            rating=r["rating"],
                            date_text=date_text,
                            full_comment=full_comment,
                        )

                cl.addWidget(card)

            cl.addStretch()
            scroll.setWidget(container)
            layout.addWidget(scroll, stretch=1)

        if pending_count == 0 and not new_reviews:
            empty = QLabel("Уведомлений нет")
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet("color: #6b7a72; padding: 40px;")
            layout.addWidget(empty)
            layout.addStretch()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.button(QDialogButtonBox.Ok).setText("Закрыть")
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def _make_review_callback(self, name, rating, date_text, full_comment):
        def handler(_event):
            DetailDialog(
                "Отзыв пациента",
                fields=[("Пациент", name), ("Дата", date_text)],
                rating=rating,
                body=full_comment,
                body_title="Текст отзыва",
                parent=self,
            ).exec_()
        return handler


# ================= ОКНО ВРАЧА =================
class DentistWindow(QWidget):
    def __init__(self, dentist, on_logout=None):
        super().__init__()
        self.dentist = dentist
        self.setWindowTitle("Стоматологическая клиника — Кабинет врача")
        self.resize(1380, 800)

        # Подгружаем справочные данные из БД (3НФ)
        info = run_query(
            """SELECT d.id, d.full_name, s.name AS specialization, c.name AS category
               FROM dentists d
               LEFT JOIN specializations s ON s.id = d.specialization_id
               LEFT JOIN dentist_categories c ON c.id = d.category_id
               WHERE d.id = %s""",
            (dentist["id"],),
        )[0]
        self.spec_name = info["specialization"] or "Стоматолог"

        avg, cnt = get_dentist_rating(dentist["id"])
        rating_suffix = f"  ⭐ {avg} ({cnt})" if cnt > 0 else ""

        self.shell = AppShell(
            brand_title="СТОМАТОЛОГИЯ",
            user_full_name=dentist["full_name"],
            user_role_label=self.spec_name + rating_suffix,
            on_logout=on_logout or self.close,
            on_bell_clicked=self._open_notifications,
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.shell)

        self.shell.add_page("Записи на сегодня", self._build_today_page())
        self.shell.add_page("Предстоящие", self._build_upcoming_page())
        self.shell.add_page("Требует проверки", self._build_pending_page())
        self.shell.add_page("История", self._build_history_page())
        self.shell.add_page("Расписание", self._build_schedule_page())
        self.shell.add_page("Отзывы", self._build_reviews_page())
        self.shell.add_page("Мой профиль", self._build_profile_page())

        self._reload_all()

    # ================= МОЙ ПРОФИЛЬ =================
    def _build_profile_page(self):
        page, layout = make_page_container()
        title = QLabel("Мой профиль")
        title.setObjectName("pageTitle")
        sub = QLabel("Ваши данные в клинике")
        sub.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(sub)

        card = QFrame()
        card.setObjectName("card")
        form = QFormLayout(card)
        form.setContentsMargins(24, 20, 24, 20)
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(10)
        self.profile_values = {}
        for key, caption in (
            ("full_name", "ФИО"),
            ("specialization", "Специализация"),
            ("category", "Категория"),
            ("experience_years", "Стаж (лет)"),
            ("employee_number", "Табельный номер"),
            ("login", "Логин"),
            ("phone", "Телефон"),
        ):
            cap = QLabel(caption)
            cap.setObjectName("pageSubtitle")
            val = QLabel("")
            val.setWordWrap(True)
            val.setTextInteractionFlags(Qt.TextSelectableByMouse)
            form.addRow(cap, val)
            self.profile_values[key] = val
        layout.addWidget(card)

        note = QLabel(
            "Чтобы изменить ФИО, специализацию, категорию, стаж, "
            "табельный номер или логин, обратитесь к администратору клиники.")
        note.setObjectName("pageSubtitle")
        note.setWordWrap(True)
        layout.addWidget(note)

        btn_row = QHBoxLayout()
        phone_btn = QPushButton("Изменить телефон")
        phone_btn.setCursor(Qt.PointingHandCursor)
        phone_btn.clicked.connect(self._edit_phone)
        pwd_btn = QPushButton("Сменить пароль")
        pwd_btn.setObjectName("secondaryButton")
        pwd_btn.setCursor(Qt.PointingHandCursor)
        pwd_btn.clicked.connect(self._change_password)
        btn_row.addWidget(phone_btn)
        btn_row.addWidget(pwd_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)
        layout.addStretch()
        self._load_profile()
        return page

    def _load_profile(self):
        rows = run_query(
            """SELECT d.full_name, s.name AS specialization,
                      c.name AS category, d.experience_years,
                      d.employee_number, d.login, d.phone
               FROM dentists d
               LEFT JOIN specializations s ON s.id = d.specialization_id
               LEFT JOIN dentist_categories c ON c.id = d.category_id
               WHERE d.id = %s""",
            (self.dentist["id"],),
        )
        if not rows:
            return
        r = rows[0]
        for key, lbl in self.profile_values.items():
            v = r[key]
            lbl.setText(str(v) if v not in (None, "") else "—")

    def _edit_phone(self):
        try:
            dialog = DentistPhoneDialog(self.dentist["id"], parent=self)
        except LookupError as e:
            show_warning(self, str(e))
            return
        if dialog.exec_() == QDialog.Accepted:
            self._load_profile()

    def _change_password(self):
        try:
            dialog = ChangePasswordDialog(self.dentist["id"], parent=self,
                                          table="dentists")
        except LookupError as e:
            show_warning(self, str(e))
            return
        dialog.exec_()

    def _open_notifications(self):
        pending_status = get_status_id("Требует проверки")
        pending = run_query(
            "SELECT COUNT(*) AS cnt FROM appointments WHERE dentist_id=%s AND status_id=%s",
            (self.dentist["id"], pending_status),
        )[0]["cnt"]

        new_reviews = run_query(
            """SELECT r.id, r.rating, r.comment, r.is_anonymous,
                      r.created_at, p.full_name AS patient_name
               FROM reviews r
               JOIN patients p ON p.id = r.patient_id
               WHERE r.dentist_id=%s AND r.is_read_by_dentist=FALSE
               ORDER BY r.created_at DESC""",
            (self.dentist["id"],),
        )

        DentistNotificationsDialog(pending, new_reviews).exec_()

        if new_reviews:
            run_query(
                """UPDATE reviews SET is_read_by_dentist=TRUE
                   WHERE dentist_id=%s AND is_read_by_dentist=FALSE""",
                (self.dentist["id"],), fetch=False, commit=True,
            )
            self._reload_all()

    # ================= ОТЗЫВЫ =================
    def _build_reviews_page(self):
        page, layout = make_page_container()
        avg, cnt = get_dentist_rating(self.dentist["id"])
        layout.addWidget(self._title(
            "Отзывы пациентов",
            f"Средний рейтинг: ⭐ {avg} / 5   ·   Всего отзывов: {cnt}   ·   "
            "Двойной клик — полный текст"
        ))

        self.reviews_table = QTableWidget(0, 5)
        self.reviews_table.setHorizontalHeaderLabels(
            ["Дата", "Пациент", "Оценка", "Комментарий", "id"]
        )
        self.reviews_table.setColumnHidden(4, True)
        configure_table(self.reviews_table)
        attach_empty_state(self.reviews_table, "star", "Отзывов пока нет",
                           "Здесь появятся отзывы пациентов")
        self.reviews_table.setMinimumHeight(450)
        self.reviews_table.cellDoubleClicked.connect(self._open_review_detail)
        layout.addWidget(self.reviews_table)

        self._load_reviews()
        return page

    def _load_reviews(self):
        rows = run_query(
            """SELECT r.id, r.rating, r.comment, r.is_anonymous,
                      r.created_at, p.full_name AS patient_name
               FROM reviews r
               JOIN patients p ON p.id = r.patient_id
               WHERE r.dentist_id=%s
               ORDER BY r.created_at DESC""",
            (self.dentist["id"],),
        )
        self.reviews_table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            date_str = (r["created_at"].strftime("%d.%m.%Y %H:%M")
                        if r["created_at"] else "")
            self.reviews_table.setItem(row, 0, QTableWidgetItem(date_str))

            name = "Аноним" if r["is_anonymous"] else r["patient_name"]
            self.reviews_table.setItem(row, 1, QTableWidgetItem(name))

            stars_item = QTableWidgetItem("★" * r["rating"] + "☆" * (5 - r["rating"]))
            stars_item.setForeground(QColor("#f0a500"))
            f = QFont(); f.setBold(True)
            stars_item.setFont(f)
            self.reviews_table.setItem(row, 2, stars_item)

            comment = r["comment"] or ""
            display = comment if len(comment) <= 80 else comment[:77] + "…"
            cmt_item = QTableWidgetItem(display)
            cmt_item.setData(1000, comment)
            self.reviews_table.setItem(row, 3, cmt_item)
            self.reviews_table.setItem(row, 4, QTableWidgetItem(str(r["id"])))

    def _open_review_detail(self, row_index, _column):
        item = self.reviews_table.item(row_index, 3)
        if item is None:
            return
        text = item.data(1000) or item.text()
        date = self.reviews_table.item(row_index, 0).text()
        patient = self.reviews_table.item(row_index, 1).text()
        rating = self.reviews_table.item(row_index, 2).text()

        DetailDialog(
            "Отзыв пациента",
            fields=[("Пациент", patient), ("Дата", date)],
            rating=rating.count("★"),
            body=text or "",
            body_title="Текст отзыва",
            empty_text="Пациент поставил оценку без комментария.",
            parent=self,
        ).exec_()

    # ================= ЗАПИСИ НА СЕГОДНЯ =================
    def _build_today_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Записи на сегодня",
            "Записи на текущий день. Если время приёма уже прошло — подтвердите исход."
        ))

        self.today_notice = QLabel("")
        self.today_notice.setObjectName("notification")
        self.today_notice.hide()
        layout.addWidget(self.today_notice)

        self.today_table = QTableWidget(0, 6)
        self.today_table.setHorizontalHeaderLabels(
            ["Время", "Пациент", "Телефон", "Услуга", "Статус", "id"]
        )
        self.today_table.setColumnHidden(5, True)
        configure_table(self.today_table)
        attach_empty_state(self.today_table, "calendar_today", "На сегодня приёмов нет",
                           "Свободное время видно на вкладке «Расписание»")
        layout.addWidget(self.today_table)

        btn_row = QHBoxLayout()
        complete_btn = QPushButton("Отметить приём")
        complete_btn.clicked.connect(self._open_complete_dialog)
        btn_row.addWidget(complete_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)
        return page

    def _load_today(self):
        now = datetime.now()
        now_minutes = now.hour * 60 + now.minute
        waiting_status = get_status_id("Ожидает")

        rows = run_query(
            """SELECT a.id, p.full_name AS patient, p.phone, s.name AS service,
                      t.slot_date, t.start_time, t.end_time
               FROM appointments a
               JOIN patients p ON p.id = a.patient_id
               JOIN services s ON s.id = a.service_id
               JOIN timeslots t ON t.id = a.slot_id
               WHERE a.dentist_id = %s AND a.status_id = %s
                 AND t.slot_date = CURRENT_DATE
               ORDER BY t.start_time""",
            (self.dentist["id"], waiting_status),
        )

        self.today_table.setRowCount(len(rows))
        overdue_count = 0

        for row, r in enumerate(rows):
            start_str = str(r["start_time"])[:5]
            hh, mm = map(int, start_str.split(":"))
            slot_minutes = hh * 60 + mm
            is_overdue = slot_minutes < now_minutes

            self.today_table.setItem(row, 0, QTableWidgetItem(start_str))
            self.today_table.setItem(row, 1, QTableWidgetItem(r["patient"]))
            self.today_table.setItem(row, 2, QTableWidgetItem(r["phone"] or ""))
            self.today_table.setItem(row, 3, QTableWidgetItem(r["service"]))

            if is_overdue:
                status_item = QTableWidgetItem("⚠ Не забудьте подтвердить")
                status_item.setForeground(QColor("#b53a32"))
                f = QFont(); f.setBold(True)
                status_item.setFont(f)
                overdue_count += 1
            else:
                status_item = QTableWidgetItem("Ожидает")

            self.today_table.setItem(row, 4, status_item)
            self.today_table.setItem(row, 5, QTableWidgetItem(str(r["id"])))

        if overdue_count > 0:
            self.today_notice.setText(
                f"⚠ У вас {overdue_count} записей, по которым нужно "
                f"подтвердить исход приёма."
            )
            self.today_notice.show()
        else:
            self.today_notice.hide()

    # ================= ПРЕДСТОЯЩИЕ =================
    def _build_upcoming_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Предстоящие записи",
            "Записи на будущие дни"
        ))
        self.upcoming_table = QTableWidget(0, 5)
        self.upcoming_table.setHorizontalHeaderLabels(
            ["Дата", "Время", "Пациент", "Услуга", "Телефон"]
        )
        configure_table(self.upcoming_table)
        attach_empty_state(self.upcoming_table, "clock", "Предстоящих приёмов нет",
                           "")
        layout.addWidget(self.upcoming_table)
        return page

    def _load_upcoming(self):
        waiting_status = get_status_id("Ожидает")
        rows = run_query(
            """SELECT a.id, p.full_name AS patient, p.phone, s.name AS service,
                      t.slot_date, t.start_time
               FROM appointments a
               JOIN patients p ON p.id = a.patient_id
               JOIN services s ON s.id = a.service_id
               JOIN timeslots t ON t.id = a.slot_id
               WHERE a.dentist_id = %s AND a.status_id = %s
                 AND t.slot_date > CURRENT_DATE
               ORDER BY t.slot_date, t.start_time""",
            (self.dentist["id"], waiting_status),
        )
        self.upcoming_table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            self.upcoming_table.setItem(row, 0, QTableWidgetItem(fmt_date(r["slot_date"])))
            self.upcoming_table.setItem(row, 1, QTableWidgetItem(fmt_time(r["start_time"])))
            self.upcoming_table.setItem(row, 2, QTableWidgetItem(r["patient"]))
            self.upcoming_table.setItem(row, 3, QTableWidgetItem(r["service"]))
            self.upcoming_table.setItem(row, 4, QTableWidgetItem(r["phone"] or ""))

    # ================= ТРЕБУЕТ ПРОВЕРКИ =================
    def _build_pending_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Требует проверки",
            "Записи, по которым не отмечен исход в день приёма"
        ))
        self.pending_table = QTableWidget(0, 5)
        self.pending_table.setHorizontalHeaderLabels(
            ["Дата", "Время", "Пациент", "Услуга", "id"]
        )
        self.pending_table.setColumnHidden(4, True)
        configure_table(self.pending_table)
        attach_empty_state(self.pending_table, "check", "Всё отмечено",
                           "Нет приёмов, по которым нужно отметить исход")
        layout.addWidget(self.pending_table)

        resolve_btn = QPushButton("Отметить исход")
        resolve_btn.clicked.connect(self._open_complete_dialog_from_pending)
        layout.addWidget(resolve_btn)
        return page

    def _load_pending(self):
        pending_status = get_status_id("Требует проверки")
        rows = run_query(
            """SELECT a.id, p.full_name AS patient, s.name AS service,
                      t.slot_date, t.start_time
               FROM appointments a
               JOIN patients p ON p.id = a.patient_id
               JOIN services s ON s.id = a.service_id
               JOIN timeslots t ON t.id = a.slot_id
               WHERE a.dentist_id = %s AND a.status_id = %s
               ORDER BY t.slot_date, t.start_time""",
            (self.dentist["id"], pending_status),
        )
        self.pending_table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            self.pending_table.setItem(row, 0, QTableWidgetItem(fmt_date(r["slot_date"])))
            self.pending_table.setItem(row, 1, QTableWidgetItem(fmt_time(r["start_time"])))
            self.pending_table.setItem(row, 2, QTableWidgetItem(r["patient"]))
            self.pending_table.setItem(row, 3, QTableWidgetItem(r["service"]))
            self.pending_table.setItem(row, 4, QTableWidgetItem(str(r["id"])))

    # ================= ИСТОРИЯ =================
    def _build_history_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "История приёмов",
            "Двойной клик по строке — открыть и отредактировать рекомендацию"
        ))
        self.history_table = QTableWidget(0, 6)
        self.history_table.setHorizontalHeaderLabels(
            ["Дата/время", "Пациент", "Услуга", "Статус", "Рекомендация", "id"]
        )
        self.history_table.setColumnHidden(5, True)
        configure_table(self.history_table)
        attach_empty_state(self.history_table, "history", "История приёмов пуста",
                           "")
        self.history_table.cellDoubleClicked.connect(self._open_history_detail)
        layout.addWidget(self.history_table)

        btn_row = QHBoxLayout()
        edit_btn = QPushButton("Открыть / изменить рекомендацию")
        edit_btn.clicked.connect(self._open_history_dialog_from_selection)
        btn_row.addWidget(edit_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)
        return page

    def _load_history(self):
        rows = run_query(
            """SELECT a.id, p.full_name AS patient, s.name AS service,
                      t.slot_date, t.start_time, st.name AS status,
                      a.recommendation_text
               FROM appointments a
               JOIN patients p ON p.id = a.patient_id
               JOIN services s ON s.id = a.service_id
               JOIN timeslots t ON t.id = a.slot_id
               JOIN appointment_statuses st ON st.id = a.status_id
               WHERE a.dentist_id = %s
                 AND st.name IN ('Выполнена', 'Неявка')
               ORDER BY t.slot_date DESC, t.start_time DESC""",
            (self.dentist["id"],),
        )
        self.history_table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            self.history_table.setItem(
                row, 0, QTableWidgetItem(fmt_dt(r["slot_date"], r["start_time"]))
            )
            self.history_table.setItem(row, 1, QTableWidgetItem(r["patient"]))
            self.history_table.setItem(row, 2, QTableWidgetItem(r["service"]))
            status_item = QTableWidgetItem(r["status"])
            status_item.setIcon(status_icon(r["status"]))
            status_item.setForeground(QColor(status_color(r["status"])))
            bold = QFont(); bold.setBold(True)
            status_item.setFont(bold)
            self.history_table.setItem(row, 3, status_item)

            rec = r["recommendation_text"] or ""
            display = rec if len(rec) <= 80 else rec[:77] + "…"
            rec_item = QTableWidgetItem(display)
            rec_item.setData(1000, rec)
            self.history_table.setItem(row, 4, rec_item)
            self.history_table.setItem(row, 5, QTableWidgetItem(str(r["id"])))

    def _open_history_dialog_from_selection(self):
        row = self.history_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите запись.")
            return
        self._open_history_dialog(row)

    def _open_history_detail(self, row_index, _column):
        self._open_history_dialog(row_index)

    def _open_history_dialog(self, row):
        appointment_id = int(self.history_table.item(row, 5).text())
        rows = run_query(
            """SELECT a.id, p.full_name AS patient, s.name AS service,
                      t.slot_date, t.start_time, st.name AS status,
                      a.recommendation_text
               FROM appointments a
               JOIN patients p ON p.id = a.patient_id
               JOIN services s ON s.id = a.service_id
               JOIN timeslots t ON t.id = a.slot_id
               JOIN appointment_statuses st ON st.id = a.status_id
               WHERE a.id = %s""",
            (appointment_id,),
        )
        if not rows:
            return
        r = rows[0]

        dialog = CompleteAppointmentDialog(
            patient_name=r["patient"],
            service_name=r["service"],
            existing_recommendation=r["recommendation_text"] or "",
        )
        if dialog.exec_() != QDialog.Accepted:
            return
        data = dialog.result_data()

        if r["status"] == "Неявка" and data["arrived"]:
            new_status_id = get_status_id("Выполнена")
        elif r["status"] == "Выполнена" and not data["arrived"]:
            if run_query("SELECT 1 FROM reviews WHERE appointment_id=%s",
                         (appointment_id,)):
                show_warning(
                    self,
                    "По этому приёму пациент уже оставил отзыв, поэтому "
                    "отметить неявку нельзя."
                )
                return
            new_status_id = get_status_id("Неявка")
        else:
            new_status_id = None

        if new_status_id is not None:
            run_query(
                """UPDATE appointments
                   SET status_id=%s, recommendation_text=%s, recommendation_read=FALSE
                   WHERE id=%s""",
                (new_status_id, data["recommendation"] or None, appointment_id),
                fetch=False, commit=True,
            )
        else:
            run_query(
                """UPDATE appointments
                   SET recommendation_text=%s, recommendation_read=FALSE
                   WHERE id=%s""",
                (data["recommendation"] or None, appointment_id),
                fetch=False, commit=True,
            )
        show_toast(self, "Рекомендация сохранена.")
        self._reload_all()

    # ================= РАСПИСАНИЕ =================
    def _build_schedule_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Расписание",
            "Сетка шагом 15 минут, отображение по 30 минут. Показаны все слоты из базы "
            "(08:00–20:00); «Время приёма с / до» — для генерации новой сетки."
        ))

        ctrl_card = QFrame()
        ctrl_card.setObjectName("card")
        ctrl_layout = QVBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(20, 14, 20, 14)
        ctrl_layout.setSpacing(12)

        # Период: готовые варианты (сегодня … 4 недели) или свой «с … по»
        self.period_selector = PeriodSelector(default_index=1)
        self.period_selector.changed.connect(self._reload_schedule)

        self.start_time = QTimeEdit(QTime(9, 0))
        self.start_time.setDisplayFormat("HH:mm")
        self.end_time = QTimeEdit(QTime(18, 0))
        self.end_time.setDisplayFormat("HH:mm")
        # Рабочие часы клиники: генерировать слоты можно только в них
        for te in (self.start_time, self.end_time):
            te.setMinimumTime(QTime.fromString(WORK_DAY_START, "HH:mm"))
            te.setMaximumTime(QTime.fromString(WORK_DAY_END, "HH:mm"))

        generate_btn = QPushButton("Сгенерировать сетку")
        set_button_icon(generate_btn, "grid_plus", "#ffffff")
        generate_btn.clicked.connect(self._generate_slots_btn)

        row1 = QHBoxLayout()
        row1.setSpacing(10)
        row1.addWidget(QLabel("Период:"))
        row1.addWidget(self.period_selector)
        row1.addStretch()

        row2 = QHBoxLayout()
        row2.setSpacing(10)
        row2.addWidget(QLabel("Время приёма с:"))
        row2.addWidget(self.start_time)
        row2.addWidget(QLabel("до:"))
        row2.addWidget(self.end_time)
        row2.addSpacing(8)
        row2.addWidget(generate_btn)
        row2.addStretch()

        ctrl_layout.addLayout(row1)
        ctrl_layout.addLayout(row2)
        layout.addWidget(ctrl_card)

        legend = QHBoxLayout()
        legend.addWidget(self._legend_chip(STATUS_FREE, "Свободно"))
        legend.addWidget(self._legend_chip(STATUS_BUSY, "Занято"))
        legend.addWidget(self._legend_chip(STATUS_PAST, "Прошло"))
        legend.addStretch()
        layout.addLayout(legend)

        self.empty_hint = QLabel("")
        self.empty_hint.setObjectName("notification")
        self.empty_hint.hide()
        layout.addWidget(self.empty_hint)

        self.schedule_table = QTableWidget()
        configure_schedule_grid(self.schedule_table)
        self.schedule_table.setMinimumHeight(520)
        self.schedule_table.cellClicked.connect(self._on_cell_clicked)
        layout.addWidget(self.schedule_table)

        hint = QLabel(
            "Клик по свободной ячейке в будущем — удалить блок слотов. "
            "Клик по занятой — детали."
        )
        hint.setObjectName("pageSubtitle")
        layout.addWidget(hint)

        self._reload_schedule()
        return page

    def _legend_chip(self, color, label):
        chip = QFrame()
        chip.setStyleSheet(
            f"background-color: {color}; border-radius: 6px; padding: 4px 10px;"
        )
        chip_layout = QHBoxLayout(chip)
        chip_layout.setContentsMargins(10, 4, 10, 4)
        lbl = QLabel(label)
        lbl.setStyleSheet(
            "background: transparent; font-size: 12px; font-weight: 600;"
        )
        chip_layout.addWidget(lbl)
        return chip

    def _period_days(self):
        return self.period_selector.date_range()[1]

    def _generate_slots_btn(self):
        if self.start_time.time() >= self.end_time.time():
            show_warning(self, "Время начала должно быть раньше времени окончания.")
            return
        period_start, days = self.period_selector.date_range()
        start_str = self.start_time.time().toString("HH:mm")
        end_str = self.end_time.time().toString("HH:mm")
        today = period_start  # первый день выбранного периода

        created = generate_slots_batch(
            self.dentist["id"], today, days, start_str, end_str, skip_weekends=False
        )
        show_toast(self, f"Создано новых слотов: {created}")
        self._reload_schedule()

    def _reload_schedule(self):
        period_start, days = self.period_selector.date_range()
        # Текст только для периода ≤ 1 недели, дальше — только цвет.
        show_text = days <= 7

        today = period_start  # первый день выбранного периода
        dates = [today + timedelta(days=i) for i in range(days)]

        start_min = self.start_time.time().hour() * 60 + self.start_time.time().minute()
        end_min = self.end_time.time().hour() * 60 + self.end_time.time().minute()
        rows_30 = []
        cur = start_min
        while cur + 30 <= end_min:
            rows_30.append(cur)
            cur += 30

        min_d = min(dates); max_d = max(dates)
        slots = run_query(
            """SELECT t.id, t.slot_date, t.start_time, t.end_time, t.status,
                      aps.appointment_id,
                      p.full_name AS patient, s.name AS service
               FROM timeslots t
               LEFT JOIN appointment_slots aps ON aps.slot_id = t.id
               LEFT JOIN appointments a ON a.id = aps.appointment_id
               LEFT JOIN patients p ON p.id = a.patient_id
               LEFT JOIN services s ON s.id = a.service_id
               WHERE t.dentist_id=%s AND t.slot_date BETWEEN %s AND %s
               ORDER BY t.slot_date, t.start_time""",
            (self.dentist["id"], min_d, max_d),
        )

        # Строки сетки — по фактическим слотам из БД (в рабочих часах),
        # а не только по полям «С / До», которые задают время генерации.
        start_min, end_min = visible_minutes_range(slots, start_min, end_min)
        rows_30 = []
        cur = start_min
        while cur + 30 <= end_min:
            rows_30.append(cur)
            cur += 30

        if not slots:
            self.empty_hint.setText(
                "⚠ У вас нет слотов на выбранный период. "
                "Нажмите «Сгенерировать сетку»."
            )
            self.empty_hint.show()
        else:
            self.empty_hint.hide()

        slot_map = {}
        for s in slots:
            key = (s["slot_date"],
                   s["start_time"].hour * 60 + s["start_time"].minute)
            slot_map[key] = s

        self.schedule_table.clear()
        self.schedule_table.setRowCount(len(rows_30))
        self.schedule_table.setColumnCount(len(dates) + 1)

        headers = ["Время"] + [
            f"{fmt_weekday_short(d)}\n{d.strftime('%d.%m')}" for d in dates
        ]
        self.schedule_table.setHorizontalHeaderLabels(headers)
        self.schedule_table.verticalHeader().setVisible(False)
        self.schedule_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeToContents
        )
        for c in range(1, len(dates) + 1):
            self.schedule_table.horizontalHeader().setSectionResizeMode(
                c, QHeaderView.Stretch
            )

        now = datetime.now()
        today_date = now.date()

        for r_idx, m in enumerate(rows_30):
            hh = m // 60; mm = m % 60
            time_str = f"{hh:02d}:{mm:02d}"

            time_item = QTableWidgetItem(time_str)
            time_item.setData(Qt.BackgroundRole, QBrush(QColor(BG_CARD)))
            font = QFont(); font.setBold(True)
            time_item.setFont(font)
            time_item.setTextAlignment(Qt.AlignCenter)
            self.schedule_table.setItem(r_idx, 0, time_item)

            for c_idx, d in enumerate(dates):
                slot1 = slot_map.get((d, m))
                slot2 = slot_map.get((d, m + 15))
                cell_text, bg, appt_id = self._describe_cell(
                    d, m, today_date, now, slot1, slot2, show_text
                )
                item = QTableWidgetItem(cell_text)
                item.setTextAlignment(Qt.AlignCenter)
                item.setData(Qt.BackgroundRole, QBrush(QColor(bg)))
                if appt_id is not None:
                    item.setData(1000, appt_id)
                self.schedule_table.setItem(r_idx, c_idx + 1, item)

    def _describe_cell(self, d, m, today_date, now, slot1, slot2,
                        show_text=True):
        """Возвращает (text, bg_color, appointment_id).
        show_text=False — text пустой, но цвет фона всё равно
        выставляется (ячейка будет окрашена)."""
        if slot1 is None and slot2 is None:
            return "", BG_CARD, None
        # Строка = 30 минут = два 15-минутных слота. Если занят хотя бы
        # один (запись может начинаться в :15 или :45), ячейка — «занято».
        busy = next((s for s in (slot1, slot2)
                     if s and s["status"] == "занят"), None)
        if d < today_date or (d == today_date
                               and (m + 15) <= (now.hour * 60 + now.minute)):
            if busy:
                text = self._appt_text(busy) if show_text else ""
                return (text, STATUS_BUSY, busy.get("appointment_id"))
            return ("—" if show_text else "", STATUS_PAST, None)
        if busy:
            text = self._appt_text(busy) if show_text else ""
            return (text, STATUS_BUSY, busy.get("appointment_id"))
        return ("Свободно" if show_text else "", STATUS_FREE, None)

    def _appt_text(self, slot):
        name = slot.get("patient") or ""
        parts = name.split()
        if len(parts) >= 2:
            return " ".join(p[0] + "." for p in parts[1:]) + " " + parts[0]
        return name if name else "Занято"

    def _on_cell_clicked(self, row, col):
        if col == 0:
            return
        item = self.schedule_table.item(row, col)
        if item is None:
            return
        bg = item.background().color().name()
        if bg.lower() == STATUS_BUSY.lower():
            self._show_appointment_details(item.data(1000))
        elif bg.lower() == STATUS_FREE.lower():
            self._offer_delete_slot(row, col)

    def _show_appointment_details(self, appointment_id):
        if not appointment_id:
            return
        rows = run_query(
            """SELECT a.id, p.full_name AS patient, p.phone, s.name AS service,
                      st.name AS status, a.recommendation_text,
                      t.slot_date, t.start_time
               FROM appointments a
               JOIN patients p ON p.id = a.patient_id
               JOIN services s ON s.id = a.service_id
               JOIN timeslots t ON t.id = a.slot_id
               JOIN appointment_statuses st ON st.id = a.status_id
               WHERE a.id = %s""",
            (appointment_id,),
        )
        if not rows:
            return
        r = rows[0]
        DetailDialog(
            "Детали записи",
            fields=[
                ("Пациент", r["patient"]),
                ("Телефон", r["phone"] or "—"),
                ("Услуга", r["service"]),
                ("Дата", fmt_date(r["slot_date"])),
                ("Начало", fmt_time(r["start_time"])),
                ("Статус", status_chip(r["status"])),
            ],
            body=r["recommendation_text"] if r["recommendation_text"] else None,
            body_title="Рекомендация",
            parent=self,
        ).exec_()

    def _offer_delete_slot(self, row, col):
        date_col = col - 1
        period_start, days = self.period_selector.date_range()
        today = period_start  # первый день выбранного периода
        dates = [today + timedelta(days=i) for i in range(days)]
        d = dates[date_col]
        time_item = self.schedule_table.item(row, 0)
        hh, mm = map(int, time_item.text().split(":"))

        second = (datetime(2000, 1, 1, hh, mm)
                  + timedelta(minutes=15)).strftime("%H:%M")
        slots, deletable, has_busy, has_referenced = find_deletable_free_slots(
            self.dentist["id"], d, (f"{hh:02d}:{mm:02d}", second)
        )
        if not slots:
            return
        if has_busy:
            show_warning(self, "Занятые слоты удалить нельзя.")
            return
        if not deletable:
            show_warning(
                self,
                "Эти слоты связаны с историей отменённой записи, поэтому "
                "удалить их нельзя. Они остаются доступными для записи."
            )
            return
        if not show_confirm(
            self,
            f"Удалить свободные слоты в {time_item.text()} ({fmt_date(d)})?"
        ):
            return
        for s in deletable:
            run_query("DELETE FROM timeslots WHERE id=%s", (s["id"],),
                      fetch=False, commit=True)
        if has_referenced:
            show_info(self, "Часть слотов связана с историей отменённой "
                            "записи и оставлена в расписании.")
        self._reload_schedule()

    # ================= ЗАГРУЗКА =================
    def _reload_all(self):
        self._load_today()
        self._load_upcoming()
        self._load_pending()
        self._load_history()
        self._load_reviews()
        self._reload_schedule()
        self._update_badge()

    def _update_badge(self):
        pending_status = get_status_id("Требует проверки")
        pending = run_query(
            "SELECT COUNT(*) AS cnt FROM appointments WHERE dentist_id=%s AND status_id=%s",
            (self.dentist["id"], pending_status),
        )[0]["cnt"]
        reviews = run_query(
            "SELECT COUNT(*) AS cnt FROM reviews WHERE dentist_id=%s AND is_read_by_dentist=FALSE",
            (self.dentist["id"],),
        )[0]["cnt"]
        total = int(pending) + int(reviews)
        self.shell.set_badge(total)

    # ================= ДЕЙСТВИЯ =================
    def _open_complete_dialog(self):
        row = self.today_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите запись.")
            return
        appointment_id = int(self.today_table.item(row, 5).text())
        patient_name = self.today_table.item(row, 1).text()
        service_name = self.today_table.item(row, 3).text()
        self._show_complete_dialog(appointment_id, patient_name, service_name)

    def _open_complete_dialog_from_pending(self):
        row = self.pending_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите запись.")
            return
        appointment_id = int(self.pending_table.item(row, 4).text())
        patient_name = self.pending_table.item(row, 2).text()
        service_name = self.pending_table.item(row, 3).text()
        self._show_complete_dialog(appointment_id, patient_name, service_name)

    def _show_complete_dialog(self, appointment_id, patient_name, service_name):
        dialog = CompleteAppointmentDialog(patient_name, service_name)
        if dialog.exec_() != QDialog.Accepted:
            return
        data = dialog.result_data()
        new_status_name = "Выполнена" if data["arrived"] else "Неявка"
        new_status_id = get_status_id(new_status_name)

        # Отмечаем только запись, которая всё ещё ждёт решения врача:
        # если пациент или администратор успели её отменить, слоты уже
        # освобождены, и ставить «Выполнена» нельзя.
        updated = run_query(
            """UPDATE appointments
               SET status_id=%s, recommendation_text=%s, recommendation_read=FALSE
               WHERE id=%s
                 AND status_id IN (
                     SELECT id FROM appointment_statuses
                     WHERE name IN ('Ожидает', 'Требует проверки'))
               RETURNING id""",
            (new_status_id, data["recommendation"] or None, appointment_id),
            fetch=True, commit=True,
        )
        if not updated:
            show_warning(
                self,
                "Эта запись уже отменена или отмечена ранее — "
                "список обновлён."
            )
            self._reload_all()
            return
        show_toast(self, "Приём отмечен.")
        self._reload_all()

    # ================= ВСПОМОГАТЕЛЬНОЕ =================
    def _title(self, title, subtitle):
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 4)
        v.setSpacing(2)
        t = QLabel(title); t.setObjectName("pageTitle")
        s = QLabel(subtitle); s.setObjectName("pageSubtitle")
        v.addWidget(t); v.addWidget(s)
        return box