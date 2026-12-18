import re
from datetime import datetime, timedelta
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QDateEdit, QLineEdit, QFormLayout,
    QComboBox, QTimeEdit, QFrame, QHeaderView, QInputDialog,
    QDialog, QDialogButtonBox, QRadioButton, QCheckBox, QMessageBox,
    QTextEdit, QTabWidget, QSpinBox
)
from PyQt5.QtCore import Qt, QDate, QTime
from PyQt5.QtGui import QColor, QBrush, QFont

from security import hash_password
from db import (
    run_query, generate_slots_batch, SLOT_STEP_MINUTES,
    WORK_DAY_START, WORK_DAY_END, visible_minutes_range,
    cancel_appointment, find_deletable_free_slots,
    fmt_date, fmt_time, fmt_dt, fmt_weekday_short, fmt_money,
    phone_taken,
)
from pdf_export import (
    export_report_to_pdf, build_report_html, build_combined_html,
    html_revenue, html_popular, html_load,
)
from charts import (
    ReportDashboard, group_top, bucket_series,
    money_text, compact_money, pct_text,
)
from style import (
    configure_table, configure_schedule_grid,
    ACCENT, BG_CARD, STATUS_FREE, STATUS_BUSY, STATUS_PAST,
    DANGER, TEXT_MUTED, WARNING,
)
from ui_shell import (
    AppShell, make_page_container, make_search_input, debounce_search,
    DetailDialog, status_chip, PeriodSelector, HistoryPeriodSelector,
    status_icon, ADMIN_CANCEL_TEXT,
    show_info, show_warning, show_error, show_confirm,
    attach_empty_state,
)
from register_dialog import (
    LiveField, StrengthBar, STRENGTH_COLORS, STATE_NEUTRAL,
    PatientRegisterDialog, PatientEditDialog,
)
from validators import (
    MAX_LOGIN as V_MAX_LOGIN, MIN_PASSWORD as V_MIN_PASSWORD,
    MAX_PASSWORD as V_MAX_PASSWORD,
    validate_name, normalize_name,
    validate_phone, phone_digits, format_phone, normalize_phone,
    validate_login, validate_password, password_strength,
    validate_employee_number, normalize_employee_number,
    validate_experience_for_category, CATEGORY_MIN_EXPERIENCE,
)


def field_box(*widgets):
    """Поле + (необязательные доп. виджеты) + строка подсказки под ним."""
    box = QWidget()
    box.setObjectName("clear")
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(4)
    for w in widgets:
        v.addWidget(w)
    hint = QLabel("")
    hint.setWordWrap(True)
    hint.hide()
    v.addWidget(hint)
    return box, hint


def reset_live_field(f):
    """Вернуть поле проверки в исходное состояние (после отправки формы)."""
    f._timer.stop()
    f.touched = False
    f._remote_text = None
    f._remote_error = None
    f._apply(STATE_NEUTRAL)


MAX_NAME = 150
MAX_SPEC = 100
MAX_CATEGORY = 50
DELETED_PREFIX = "deleted_"   # префикс логина удалённых учётных записей
MAX_LOGIN = 50
MAX_SERVICE_NAME = 150
MAX_PHONE = 20
MAX_EMP_NUMBER = 20
MIN_LOGIN = 3
MIN_PASSWORD = 6
MAX_PASSWORD = 64
MAX_COMMENT = 1000
MAX_EXPERIENCE = 70

LOGIN_RE = re.compile(r"^[A-Za-z0-9_\-]+$")
NAME_RE = re.compile(r"^[А-Яа-яЁёA-Za-z\s\-]+$")
PHONE_RE = re.compile(r"^[+\d][\d\s\-()]{4,19}$")
EMP_NUMBER_RE = re.compile(r"^[A-Za-zА-Яа-я0-9\-]+$")


def get_status_id(name):
    rows = run_query(
        "SELECT id FROM appointment_statuses WHERE name=%s", (name,)
    )
    return rows[0]["id"] if rows else None


def _norm(text):
    """Нормализация строки для поиска: регистр и «ё» не важны."""
    return (text or "").lower().replace("ё", "е").strip()


def _matches(query, *values):
    """True, если запрос встречается хотя бы в одном из значений.
    Для телефонов дополнительно сравниваются только цифры."""
    if not query:
        return True
    q_digits = re.sub(r"\D", "", query)
    for v in values:
        if query in _norm(v):
            return True
        if len(q_digits) >= 3 and q_digits in re.sub(r"\D", "", v or ""):
            return True
    return False


_EXACT_QUERY_RE = re.compile(r"^(.+?)\s*\(([^()]+)\)$")


def _name_matches(query, full_name, emp_number):
    """Поиск врача по ФИО (регистр и «ё» не важны).
    Запрос вида «ФИО (табельный номер)» ищет точное совпадение — на случай
    полных тёзок."""
    m = _EXACT_QUERY_RE.match(query or "")
    if m:
        return (_norm(full_name) == m.group(1).strip()
                and _norm(emp_number) == m.group(2).strip())
    return _matches(query, full_name)


def _dentist_matches(query, row):
    return _name_matches(query, row.get("dentist_name") or row.get("dentist"),
                         row.get("dentist_emp"))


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


class NsiEditDialog(QDialog):
    def __init__(self, title, name_label, name_value="",
                 desc_value="", parent=None, name_readonly=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(480, 260)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        header = QLabel(title)
        header.setObjectName("pageTitle")
        layout.addWidget(header)

        form = QFormLayout()
        form.setSpacing(10)

        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(100)
        self.name_edit.setText(name_value)
        if name_readonly:
            self.name_edit.setReadOnly(True)
            self.name_edit.setStyleSheet(
                "background-color: #f0f0f0; color: #6b7a72;"
            )
        form.addRow(f"{name_label}:", self.name_edit)

        layout.addLayout(form)

        layout.addWidget(QLabel("Описание:"))
        self.desc_edit = QTextEdit()
        self.desc_edit.setPlainText(desc_value or "")
        self.desc_edit.setMaximumHeight(100)
        layout.addWidget(self.desc_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Сохранить")
        buttons.button(QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _validate(self):
        if not self.name_edit.text().strip():
            show_warning(self, "Введите название.")
            return
        self.accept()

    def result_data(self):
        return {
            "name": self.name_edit.text().strip(),
            "description": self.desc_edit.toPlainText().strip() or None,
        }


class ResetPasswordDialog(QDialog):
    def __init__(self, user_full_name, role):
        super().__init__()
        self.setWindowTitle("Сброс пароля")
        self.resize(440, 320)
        self._role = role

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel(f"Пользователь: {user_full_name}")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        role_lbl = QLabel(f"Роль: {role}")
        role_lbl.setObjectName("pageSubtitle")
        layout.addWidget(role_lbl)

        layout.addSpacing(8)

        self.rb_default = QRadioButton("Стандартный пароль")
        self.rb_custom = QRadioButton("Задать свой пароль")
        self.rb_default.setChecked(True)

        default_value = "doctor123" if role == "Врач" else "patient123"
        self.default_hint = QLabel(f"Будет установлен пароль: {default_value}")
        self.default_hint.setStyleSheet("color: #6b7a72; font-size: 12px;")

        layout.addWidget(self.rb_default)
        layout.addWidget(self.default_hint)
        layout.addWidget(self.rb_custom)

        self.custom_input = QLineEdit()
        self.custom_input.setPlaceholderText(
            f"Введите новый пароль (от {MIN_PASSWORD} до {MAX_PASSWORD} символов)"
        )
        self.custom_input.setEchoMode(QLineEdit.Password)
        self.custom_input.setMaxLength(MAX_PASSWORD)
        self.custom_input.setEnabled(False)
        layout.addWidget(self.custom_input)

        self.show_cb = QCheckBox("Показать пароль")
        self.show_cb.setEnabled(False)
        self.show_cb.toggled.connect(self._toggle_show)
        layout.addWidget(self.show_cb)

        self.rb_default.toggled.connect(self._on_mode_change)

        layout.addStretch()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Применить")
        buttons.button(QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_mode_change(self):
        custom = self.rb_custom.isChecked()
        self.custom_input.setEnabled(custom)
        self.show_cb.setEnabled(custom)
        self.default_hint.setVisible(not custom)
        if custom:
            self.custom_input.setFocus()

    def _toggle_show(self, checked):
        self.custom_input.setEchoMode(
            QLineEdit.Normal if checked else QLineEdit.Password
        )

    def _validate_and_accept(self):
        if self.rb_custom.isChecked():
            pwd = self.custom_input.text().strip()
            if len(pwd) < MIN_PASSWORD or len(pwd) > MAX_PASSWORD:
                show_warning(
                    self,
                    f"Пароль должен быть от {MIN_PASSWORD} до {MAX_PASSWORD} символов.",
                    title="Ошибка",
                )
                return
        self.accept()

    def result(self):
        if self.rb_custom.isChecked():
            return "custom", self.custom_input.text().strip()
        return "default", None


class EditDentistDialog(QDialog):
    """Редактирование данных врача (двойной клик по строке на вкладке
    «Врачи»). Правила полей те же, что в форме добавления врача; логин
    и пароль здесь не меняются — для них есть отдельные кнопки."""

    def __init__(self, dentist_id, admin_id=None, parent=None):
        super().__init__(parent)
        self.dentist_id = dentist_id
        self.admin_id = admin_id
        self.cancelled_count = 0        # сколько приёмов отменено при сохранении
        self._incompat_cache = {}
        rows = run_query(
            """SELECT id, full_name, phone, employee_number, experience_years,
                      specialization_id, category_id
               FROM dentists WHERE id = %s AND is_deleted = FALSE""",
            (dentist_id,),
        )
        if not rows:
            raise LookupError("Врач не найден или уже удалён.")
        self.orig = rows[0]

        self.setWindowTitle("Редактирование врача")
        self.resize(560, 600)
        self._build_ui()

    def _incompatible(self, spec_id):
        """Предстоящие приёмы врача (статус «Ожидает»), услуги которых
        требуют другую специализацию, чем spec_id. Совместимые приёмы
        при смене специализации остаются без изменений."""
        if spec_id not in self._incompat_cache:
            self._incompat_cache[spec_id] = run_query(
                """SELECT a.id, t.slot_date, t.start_time,
                          p.full_name AS patient, s.name AS service
                   FROM appointments a
                   JOIN appointment_statuses st ON st.id = a.status_id
                   JOIN services s ON s.id = a.service_id
                   JOIN patients p ON p.id = a.patient_id
                   JOIN timeslots t ON t.id = a.slot_id
                   WHERE a.dentist_id = %s AND st.name = 'Ожидает'
                     AND s.required_specialization_id IS NOT NULL
                     AND s.required_specialization_id <> %s
                   ORDER BY t.slot_date, t.start_time""",
                (self.dentist_id, spec_id),
            )
        return self._incompat_cache[spec_id]

    # ---------- построение формы ----------
    def _build_ui(self):
        o = self.orig
        self._orig_phone = normalize_phone(o["phone"]) if o["phone"] else ""
        self._orig_emp = o["employee_number"] or ""
        self._orig_exp = o["experience_years"] or 0

        title = QLabel("Редактирование врача")
        title.setObjectName("pageTitle")
        subtitle = QLabel(
            "Ошибки подсвечиваются сразу при вводе. Логин и пароль "
            "меняются на вкладке «Пользователи»."
        )
        subtitle.setObjectName("pageSubtitle")
        subtitle.setWordWrap(True)

        self.name_edit = QLineEdit(o["full_name"])
        self.name_edit.setMaxLength(MAX_NAME)
        self.name_edit.setPlaceholderText("Фамилия Имя Отчество")

        self.phone_edit = QLineEdit(self._orig_phone)
        self.phone_edit.setPlaceholderText("+7-9XX-XXX-XX-XX (необязательно)")
        self._phone_prev = self._orig_phone

        self.emp_edit = QLineEdit(self._orig_emp)
        self.emp_edit.setMaxLength(MAX_EMP_NUMBER)
        self.emp_edit.setPlaceholderText("D-016 (необязательно)")

        self.exp_spin = QSpinBox()
        self.exp_spin.setRange(0, MAX_EXPERIENCE)
        self.exp_spin.setSuffix(" лет")
        self.exp_spin.setValue(self._orig_exp)

        self.spec_combo = QComboBox()
        for r in run_query(
                "SELECT id, name FROM specializations "
                "WHERE is_active = TRUE OR id = %s ORDER BY name",
                (o["specialization_id"],)):
            self.spec_combo.addItem(r["name"], r["id"])
        self.spec_combo.setCurrentIndex(
            max(0, self.spec_combo.findData(o["specialization_id"])))

        self.cat_combo = QComboBox()
        self.cat_combo.addItem("— не указана —", None)
        for r in run_query("SELECT id, name FROM dentist_categories ORDER BY id"):
            self.cat_combo.addItem(r["name"], r["id"])
        self.cat_combo.setCurrentIndex(
            max(0, self.cat_combo.findData(o["category_id"])))

        box_name, hint_name = field_box(self.name_edit)
        box_phone, hint_phone = field_box(self.phone_edit)
        box_emp, hint_emp = field_box(self.emp_edit)
        box_exp, hint_exp = field_box(self.exp_spin)
        box_spec, hint_spec = field_box(self.spec_combo)
        box_cat, hint_cat = field_box(self.cat_combo)

        def lbl(text):
            w = QLabel(text)
            w.setStyleSheet("padding-top: 10px;")   # на уровень с полем
            return w

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        form.addRow(lbl("ФИО *"), box_name)
        form.addRow(lbl("Телефон"), box_phone)
        form.addRow(lbl("Табельный номер"), box_emp)
        form.addRow(lbl("Стаж"), box_exp)
        form.addRow(lbl("Специализация *"), box_spec)
        form.addRow(lbl("Категория"), box_cat)

        # ---------- Проверка «на лету» ----------
        # Значение, которое администратор не менял, повторно не проверяется:
        # врачи, внесённые до ужесточения правил (например, телефон
        # +7-900-111-11-11), не мешают исправить другие поля.
        self.f_name = LiveField(
            self.name_edit, hint_name, self.name_edit.text,
            lambda t: None if t == o["full_name"] else validate_name(t),
            changed=[self.name_edit.textChanged],
            finished=[self.name_edit.editingFinished],
            required_message="Введите ФИО врача.",
        )
        self.f_phone = LiveField(
            self.phone_edit, hint_phone, self.phone_edit.text,
            lambda t: None if t == self._orig_phone else validate_phone(t),
            required=False,
            changed=[self.phone_edit.textChanged],
            finished=[self.phone_edit.editingFinished],
            remote=lambda t: phone_taken(t, exclude_dentist_id=self.dentist_id),
        )
        self.f_phone.set_current(self._orig_phone, "Текущий номер телефона.")
        self.f_emp = LiveField(
            self.emp_edit, hint_emp, self.emp_edit.text,
            lambda t: None if t == self._orig_emp
            else validate_employee_number(t),
            required=False,
            changed=[self.emp_edit.textChanged],
            finished=[self.emp_edit.editingFinished],
            remote=self._employee_taken,
            ok_text=lambda t: ("Текущий табельный номер."
                               if t == self._orig_emp
                               else "Табельный номер свободен."),
        )
        # Текущий номер уже в базе — это он сам, поэтому проверять его
        # на занятость не нужно (иначе «Проверяем…» и «свободен» у своего).
        self._mark_emp_current()
        self.emp_edit.textChanged.connect(self._mark_emp_current)
        # стаж и категория проверяются вместе → следим за обоими полями
        self.f_exp = LiveField(
            self.exp_spin, hint_exp, lambda: str(self.exp_spin.value()),
            self._check_experience, required=False,
            changed=[self.exp_spin.valueChanged,
                     self.cat_combo.currentIndexChanged],
            style_class="QSpinBox",
        )
        self.f_cat = LiveField(
            self.cat_combo, hint_cat, self._category_text,
            self._check_experience, required=False,
            changed=[self.cat_combo.currentIndexChanged,
                     self.exp_spin.valueChanged],
            style_class="QComboBox",
        )
        self.f_spec = LiveField(
            self.spec_combo, hint_spec, self.spec_combo.currentText,
            lambda t: None,
            changed=[self.spec_combo.currentIndexChanged],
            ok_text=self._spec_hint,
            style_class="QComboBox",
            required_message="Выберите специализацию.",
        )
        self.fields = [self.f_name, self.f_phone, self.f_emp, self.f_exp,
                       self.f_cat, self.f_spec]

        # маски и очистка ввода
        self.phone_edit.textEdited.connect(self._on_phone_edited)
        self.name_edit.editingFinished.connect(self._tidy_name)
        self.emp_edit.editingFinished.connect(self._tidy_emp)

        for f in self.fields:
            f.refresh()

        self.summary = QLabel("")
        self.summary.setStyleSheet(
            f"color: {DANGER}; font-size: 13px; font-weight: 600; "
            "background: transparent;"
        )
        self.summary.setWordWrap(True)
        self.summary.hide()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Сохранить")
        buttons.button(QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addLayout(form)
        layout.addWidget(self.summary)
        layout.addStretch()
        layout.addWidget(buttons)

    # ---------- маски ----------
    def _on_phone_edited(self, text):
        digits = phone_digits(text)
        if len(text) < len(self._phone_prev) and \
                digits == phone_digits(self._phone_prev):
            digits = digits[:-1]
        formatted = format_phone(digits)
        self._phone_prev = formatted
        if formatted != text:
            self.phone_edit.setText(formatted)

    def _tidy_name(self):
        text = self.name_edit.text()
        if text and not validate_name(text):
            self.name_edit.setText(normalize_name(text))

    def _tidy_emp(self):
        text = self.emp_edit.text()
        if text and not validate_employee_number(text):
            self.emp_edit.setText(normalize_employee_number(text))

    # ---------- проверки ----------
    def _mark_emp_current(self, *_):
        """Если в поле снова текущий номер врача — считаем его проверенным."""
        if self.emp_edit.text() == self._orig_emp:
            self.f_emp._remote_text = self._orig_emp
            self.f_emp._remote_error = None
            self.f_emp.refresh()

    def _category_text(self):
        return (self.cat_combo.currentText()
                if self.cat_combo.currentData() is not None else "")

    def _check_experience(self, _text):
        # стаж и категория не менялись — оставляем как есть
        # (данные, внесённые до появления правила)
        if (self.exp_spin.value() == self._orig_exp
                and self.cat_combo.currentData() == self.orig["category_id"]):
            return None
        return validate_experience_for_category(
            self._category_text(), self.exp_spin.value())

    def _spec_hint(self, _text):
        """Не ошибка, а предупреждение: при смене специализации приёмы,
        чьи услуги ей не подходят, будут отменены (после подтверждения)."""
        spec_id = self.spec_combo.currentData()
        if spec_id == self.orig["specialization_id"]:
            return ""
        n = len(self._incompatible(spec_id))
        if not n:
            return ""
        return (f"Будет отменено предстоящих приёмов: {n} — их услуги не "
                "подходят новой специализации. Перед сохранением потребуется "
                "подтверждение.", WARNING)

    def _employee_taken(self, emp):
        rows = run_query(
            """SELECT 1 FROM dentists
               WHERE LOWER(employee_number) = LOWER(%s) AND id <> %s""",
            (emp, self.dentist_id),
        )
        return ("Врач с таким табельным номером уже существует."
                if rows else None)

    # ---------- сохранение ----------
    def _save(self):
        first_bad = None
        for f in self.fields:
            f.touched = True
            err = f.error()
            f.refresh(force=True)
            if err and first_bad is None:
                first_bad = f
        if first_bad is not None:
            self.summary.setText("Исправьте поля, выделенные красным.")
            self.summary.show()
            first_bad.widget.setFocus()
            return
        self.summary.hide()

        o = self.orig
        name = normalize_name(self.name_edit.text())
        phone = (normalize_phone(self.phone_edit.text())
                 if self.phone_edit.text().strip() else "")
        emp = normalize_employee_number(self.emp_edit.text())
        exp = self.exp_spin.value()
        spec_id = self.spec_combo.currentData()
        cat_id = self.cat_combo.currentData()

        if (name == o["full_name"] and phone == (o["phone"] or "")
                and emp == self._orig_emp and exp == self._orig_exp
                and spec_id == o["specialization_id"]
                and cat_id == o["category_id"]):
            show_info(self, "Данные не изменились.", title="Без изменений")
            self.reject()
            return

        spec_changed = spec_id != o["specialization_id"]
        to_cancel = self._incompatible(spec_id) if spec_changed else []
        if to_cancel:
            lines = [
                f"• {fmt_date(r['slot_date'])} {fmt_time(r['start_time'])} — "
                f"{r['patient']}, {r['service']}"
                for r in to_cancel[:8]
            ]
            if len(to_cancel) > 8:
                lines.append(f"… и ещё {len(to_cancel) - 8}")
            if not show_confirm(
                self,
                "При смене специализации будут ОТМЕНЕНЫ предстоящие приёмы "
                f"с несовместимыми услугами ({len(to_cancel)}), слоты "
                "освободятся, пациенты увидят отмену:\n\n"
                + "\n".join(lines) + "\n\nПродолжить?"
            ):
                return

        # Всё одним запросом (одна транзакция): врач ещё не удалён, при смене
        # специализации несовместимые приёмы отменяются, слоты освобождаются,
        # данные врача обновляются. Либо всё сразу, либо ничего.
        try:
            if spec_changed:
                rows = run_query(
                    """WITH cancel AS (
                           UPDATE appointments a
                           SET status_id = (SELECT id FROM appointment_statuses
                                            WHERE name = 'Отменена'),
                               cancelled_by_admin_id = %s
                           FROM services s, appointment_statuses st
                           WHERE a.dentist_id = %s AND s.id = a.service_id
                             AND st.id = a.status_id AND st.name = 'Ожидает'
                             AND s.required_specialization_id IS NOT NULL
                             AND s.required_specialization_id <> %s
                           RETURNING a.id
                       ), freed AS (
                           UPDATE timeslots SET status = 'свободен'
                           WHERE id IN (SELECT slot_id FROM appointment_slots
                                        WHERE appointment_id IN
                                              (SELECT id FROM cancel))
                           RETURNING id
                       ), unlinked AS (
                           DELETE FROM appointment_slots
                           WHERE appointment_id IN (SELECT id FROM cancel)
                           RETURNING appointment_id
                       )
                       UPDATE dentists
                       SET full_name = %s, phone = %s, employee_number = %s,
                           experience_years = %s, specialization_id = %s,
                           category_id = %s
                       WHERE id = %s AND is_deleted = FALSE
                       RETURNING id, (SELECT COUNT(*) FROM cancel) AS cancelled""",
                    (self.admin_id, self.dentist_id, spec_id,
                     name, phone or None, emp or None, exp, spec_id, cat_id,
                     self.dentist_id),
                    commit=True,
                )
            else:
                rows = run_query(
                    """UPDATE dentists
                       SET full_name = %s, phone = %s, employee_number = %s,
                           experience_years = %s, category_id = %s
                       WHERE id = %s AND is_deleted = FALSE
                       RETURNING id""",
                    (name, phone or None, emp or None, exp, cat_id,
                     self.dentist_id),
                    commit=True,
                )
        except Exception as e:
            if getattr(e, "pgcode", None) == "23505":     # нарушение UNIQUE
                self.f_emp.refresh(force=True)
                show_error(self, "Врач с таким табельным номером "
                                 "уже существует.")
            else:
                show_error(self, f"Не удалось сохранить данные:\n{e}")
            return

        if not rows:
            show_warning(self, "Врач уже удалён из системы. "
                               "Изменения не сохранены.")
            self.reject()
            return

        self.cancelled_count = int(rows[0].get("cancelled") or 0)
        self.accept()


class ChangeLoginDialog(QDialog):
    """Смена логина врача или пациента. Пароль не меняется: в базе
    хранится только его хеш, от логина он не зависит."""

    TABLES = {"Врач": "dentists", "Пациент": "patients"}

    def __init__(self, role, user_id, parent=None):
        super().__init__(parent)
        self.role = role
        self.user_id = user_id
        self.table = self.TABLES[role]
        rows = run_query(
            {'patients': 'SELECT full_name, login FROM patients WHERE id = %s AND is_deleted = FALSE', 'dentists': 'SELECT full_name, login FROM dentists WHERE id = %s AND is_deleted = FALSE'}[self.table],
            (user_id,),
        )
        if not rows:
            raise LookupError("Пользователь не найден или уже удалён.")
        self.user_name = rows[0]["full_name"]
        self.old_login = rows[0]["login"]
        self.new_login = None

        self.setWindowTitle("Смена логина")
        self.resize(480, 330)

        title = QLabel(f"Пользователь: {self.user_name}")
        title.setObjectName("pageTitle")
        role_lbl = QLabel(f"Роль: {role}")
        role_lbl.setObjectName("pageSubtitle")

        cur = QLineEdit(self.old_login)
        cur.setReadOnly(True)
        cur.setStyleSheet("background-color: #f0f0f0; color: #6b7a72;")

        self.login_edit = QLineEdit()
        self.login_edit.setMaxLength(V_MAX_LOGIN)
        self.login_edit.setPlaceholderText("Латиница, цифры, «_» и «-»")

        box_new, hint_new = field_box(self.login_edit)

        def lbl(text):
            w = QLabel(text)
            w.setStyleSheet("padding-top: 10px;")
            return w

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        form.addRow(lbl("Текущий логин"), cur)
        form.addRow(lbl("Новый логин *"), box_new)

        self.f_login = LiveField(
            self.login_edit, hint_new, self.login_edit.text,
            self._check_login,
            changed=[self.login_edit.textChanged],
            finished=[self.login_edit.editingFinished],
            remote=self._login_taken,
            ok_text="Логин свободен.",
            required_message="Введите новый логин.",
        )

        note = QLabel("Пароль не изменится. Сообщите пользователю новый "
                      "логин для входа.")
        note.setObjectName("pageSubtitle")
        note.setWordWrap(True)

        self.summary = QLabel("")
        self.summary.setStyleSheet(
            f"color: {DANGER}; font-size: 13px; font-weight: 600; "
            "background: transparent;"
        )
        self.summary.setWordWrap(True)
        self.summary.hide()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Сменить логин")
        buttons.button(QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(role_lbl)
        layout.addSpacing(6)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(self.summary)
        layout.addStretch()
        layout.addWidget(buttons)

    def _check_login(self, text):
        err = validate_login(text)
        if err:
            return err
        if text.lower() == self.old_login.lower():
            return "Это текущий логин пользователя — введите другой."
        return None

    def _login_taken(self, login):
        # Уникальность среди ВСЕХ ролей без учёта регистра; сама запись
        # из проверки исключается.
        rows = run_query(
            """SELECT 1 FROM patients WHERE LOWER(login) = LOWER(%s)
                                        AND NOT (%s = 'patients' AND id = %s)
               UNION ALL
               SELECT 1 FROM dentists WHERE LOWER(login) = LOWER(%s)
                                        AND NOT (%s = 'dentists' AND id = %s)
               UNION ALL
               SELECT 1 FROM admins   WHERE LOWER(login) = LOWER(%s)""",
            (login, self.table, self.user_id,
             login, self.table, self.user_id, login),
        )
        return "Такой логин уже занят, выберите другой." if rows else None

    def _save(self):
        self.f_login.touched = True
        err = self.f_login.error()
        self.f_login.refresh(force=True)
        if err:
            self.summary.setText("Исправьте поле, выделенное красным.")
            self.summary.show()
            self.login_edit.setFocus()
            return
        self.summary.hide()

        new_login = self.login_edit.text()
        try:
            rows = run_query(
                {'patients': 'UPDATE patients SET login = %s WHERE id = %s AND is_deleted = FALSE RETURNING id', 'dentists': 'UPDATE dentists SET login = %s WHERE id = %s AND is_deleted = FALSE RETURNING id'}[self.table],
                (new_login, self.user_id), commit=True,
            )
        except Exception as e:
            if getattr(e, "pgcode", None) == "23505":     # нарушение UNIQUE
                self.f_login.refresh(force=True)
                show_warning(self, "Такой логин уже занят, выберите другой.")
            else:
                show_error(self, f"Не удалось сменить логин:\n{e}")
            return
        if not rows:
            show_warning(self, "Пользователь уже удалён из системы. "
                               "Логин не изменён.")
            self.reject()
            return
        self.new_login = new_login
        self.accept()


class AdminWindow(QWidget):
    def __init__(self, admin, on_logout=None):
        super().__init__()
        self.admin = admin
        self.setWindowTitle("Стоматологическая клиника — Администратор")
        self.resize(1380, 820)

        self.shell = AppShell(
            brand_title="СТОМАТОЛОГИЯ",
            user_full_name=admin["full_name"],
            user_role_label="Администратор",
            on_logout=on_logout or self.close,
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.shell)

        self.shell.add_page("Пользователи", self._build_users_page())
        self.shell.add_page("Врачи", self._build_dentists_page())
        self.shell.add_page("Услуги", self._build_services_page())
        self.shell.add_page("Справочники", self._build_nsi_page())
        self.shell.add_page("Отзывы", self._build_reviews_page())
        self.shell.add_page("Завершённые посещения", self._build_completed_page())
        self.shell.add_page("Предстоящие посещения", self._build_upcoming_page())
        self.shell.add_page("Расписание", self._build_schedule_page())
        self.shell.add_page("Отчёты", self._build_reports_page())

    # ================= ОБНОВЛЕНИЕ ВСЕХ ВКЛАДОК =================
    def _refresh_all(self):
        """Обновляет все таблицы и выпадающие списки во всех вкладках."""
        try:
            self._load_users()
        except Exception:
            pass

        try:
            self._load_dentists()
        except Exception:
            pass

        try:
            self._load_dentist_list_for_schedule()
        except Exception:
            pass

        try:
            current_filter = self.reviews_dentist_filter.currentData()
            self.reviews_dentist_filter.blockSignals(True)
            self.reviews_dentist_filter.clear()
            self.reviews_dentist_filter.addItem("Все врачи", None)
            dentists = run_query(
                "SELECT id, full_name FROM dentists WHERE is_deleted=FALSE ORDER BY full_name"
            )
            for d in dentists:
                self.reviews_dentist_filter.addItem(d["full_name"], d["id"])
            idx = self.reviews_dentist_filter.findData(current_filter)
            if idx >= 0:
                self.reviews_dentist_filter.setCurrentIndex(idx)
            self.reviews_dentist_filter.blockSignals(False)
            self._load_reviews()
        except Exception:
            pass

        try:
            self._load_services()
        except Exception:
            pass

        try:
            self._load_nsi()
        except Exception:
            pass

    # ================= ПОЛЬЗОВАТЕЛИ =================
    def _build_users_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Пользователи",
            "Все зарегистрированные врачи и пациенты системы"
        ))

        filter_row = QHBoxLayout()
        filter_row.setSpacing(10)
        filter_row.addWidget(QLabel("Роль:"))
        self.users_role_filter = QComboBox()
        self.users_role_filter.addItems(["Все", "Врачи", "Пациенты"])
        self.users_role_filter.setMinimumWidth(150)
        self.users_role_filter.currentIndexChanged.connect(self._load_users)
        filter_row.addWidget(self.users_role_filter)
        filter_row.addSpacing(12)

        # Живой поиск по ФИО, логину и телефону
        self.users_search = make_search_input(
            "Поиск по ФИО, логину или телефону…"
        )
        self.users_search.setMinimumWidth(360)
        debounce_search(self.users_search, self._load_users)
        filter_row.addWidget(self.users_search, stretch=1)
        filter_row.addSpacing(12)

        self.users_count_label = QLabel("")
        self.users_count_label.setObjectName("pageSubtitle")
        filter_row.addWidget(self.users_count_label)
        layout.addLayout(filter_row)

        self.users_table = QTableWidget(0, 6)
        self.users_table.setHorizontalHeaderLabels(
            ["Роль", "ФИО", "Логин", "Телефон", "Статус", "id"]
        )
        self.users_table.setColumnHidden(5, True)
        configure_table(self.users_table)
        self.users_table.setMinimumHeight(400)
        layout.addWidget(self.users_table)

        btn_row = QHBoxLayout()
        add_patient_btn = QPushButton("Добавить пациента")
        add_patient_btn.clicked.connect(self._add_patient)
        edit_patient_btn = QPushButton("Редактировать пациента")
        edit_patient_btn.setObjectName("secondaryButton")
        edit_patient_btn.clicked.connect(self._edit_patient)
        reset_btn = QPushButton("Сбросить пароль")
        reset_btn.setObjectName("secondaryButton")
        reset_btn.clicked.connect(self._reset_user_password)
        login_btn = QPushButton("Сменить логин")
        login_btn.setObjectName("secondaryButton")
        login_btn.clicked.connect(self._change_user_login)
        block_btn = QPushButton("Заблокировать / разблокировать")
        block_btn.setObjectName("secondaryButton")
        block_btn.clicked.connect(self._toggle_block_user)
        delete_btn = QPushButton("Удалить из системы")
        delete_btn.setObjectName("dangerButton")
        delete_btn.clicked.connect(self._delete_user)
        btn_row.addWidget(add_patient_btn)
        btn_row.addWidget(edit_patient_btn)
        btn_row.addWidget(reset_btn)
        btn_row.addWidget(login_btn)
        btn_row.addWidget(block_btn)
        btn_row.addWidget(delete_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self._load_users()
        return page

    def _load_users(self):
        role_filter = self.users_role_filter.currentText()
        rows = []
        if role_filter in ("Все", "Врачи"):
            rows += run_query(
                """SELECT id, 'Врач' AS role, full_name, login,
                          phone, NULL::boolean AS is_blocked
                   FROM dentists
                   WHERE is_deleted = FALSE"""
            )
        if role_filter in ("Все", "Пациенты"):
            rows += run_query(
                """SELECT id, 'Пациент' AS role, full_name, login,
                          phone, is_blocked
                   FROM patients
                   WHERE is_deleted = FALSE"""
            )

        query = _norm(self.users_search.text())
        if query:
            rows = [r for r in rows
                    if _matches(query, r["full_name"], r["login"], r["phone"])]

        self.users_table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            self.users_table.setItem(row, 0, QTableWidgetItem(r["role"]))
            name_item = QTableWidgetItem(r["full_name"])
            f = QFont(); f.setWeight(QFont.DemiBold)
            name_item.setFont(f)
            self.users_table.setItem(row, 1, name_item)
            self.users_table.setItem(row, 2, QTableWidgetItem(r["login"]))
            self.users_table.setItem(row, 3, QTableWidgetItem(r["phone"] or ""))
            if r["role"] == "Пациент":
                status = "Заблокирован" if r["is_blocked"] else "Активен"
            else:
                status = "Активен"
            status_item = QTableWidgetItem(("● " + status))
            status_item.setForeground(
                QColor(DANGER if status == "Заблокирован" else ACCENT)
            )
            self.users_table.setItem(row, 4, status_item)
            self.users_table.setItem(row, 5, QTableWidgetItem(str(r["id"])))

        self.users_count_label.setText(f"Найдено: {len(rows)}")

    def _selected_user(self):
        row = self.users_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите пользователя в таблице.")
            return None
        role = self.users_table.item(row, 0).text()
        user_id = int(self.users_table.item(row, 5).text())
        return role, user_id

    def _add_patient(self):
        """Администратор заводит пациента: та же форма и те же проверки
        «на лету», что при самостоятельной регистрации."""
        dialog = PatientRegisterDialog(admin_mode=True)
        if dialog.exec_() == QDialog.Accepted:
            self._refresh_all()

    def _edit_patient(self):
        """Правка личных данных пациента (ФИО, телефон, email, дата
        рождения, адрес, полис). Логин меняется отдельной кнопкой,
        данные врачей — на вкладке «Врачи»."""
        result = self._selected_user()
        if result is None:
            return
        role, user_id = result
        if role != "Пациент":
            show_warning(self, "Данные врача редактируются на вкладке «Врачи».")
            return
        try:
            dialog = PatientEditDialog(user_id)
        except LookupError as e:
            show_warning(self, str(e))
            self._refresh_all()
            return
        if dialog.exec_() == QDialog.Accepted:
            self._refresh_all()

    def _reset_user_password(self):
        result = self._selected_user()
        if result is None:
            return
        role, user_id = result

        if role == "Врач":
            row = run_query("SELECT full_name FROM dentists WHERE id=%s", (user_id,))
        else:
            row = run_query("SELECT full_name FROM patients WHERE id=%s", (user_id,))
        if not row:
            return
        full_name = row[0]["full_name"]

        dialog = ResetPasswordDialog(full_name, role)
        if dialog.exec_() != QDialog.Accepted:
            return

        mode, custom_pwd = dialog.result()

        if mode == "default":
            default = "doctor123" if role == "Врач" else "patient123"
            pwd_to_hash = default
            msg = f"Пароль сброшен на стандартный: {default}"
        else:
            pwd_to_hash = custom_pwd
            msg = f"Установлен новый пароль: {custom_pwd}"

        pwd_hash = hash_password(pwd_to_hash)

        if role == "Врач":
            run_query("UPDATE dentists SET password_hash=%s WHERE id=%s",
                      (pwd_hash, user_id), fetch=False, commit=True)
        else:
            run_query("UPDATE patients SET password_hash=%s WHERE id=%s",
                      (pwd_hash, user_id), fetch=False, commit=True)

        show_info(self, msg)
        self._refresh_all()

    def _change_user_login(self):
        result = self._selected_user()
        if result is None:
            return
        role, user_id = result
        try:
            dialog = ChangeLoginDialog(role, user_id, self)
        except LookupError as e:
            show_warning(self, str(e))
            self._refresh_all()
            return
        if dialog.exec_() != QDialog.Accepted:
            return
        show_info(
            self,
            f"Логин изменён: {dialog.old_login} → {dialog.new_login}.\n"
            "Пароль остался прежним. Сообщите пользователю новый логин."
        )
        self._refresh_all()

    def _toggle_block_user(self):
        result = self._selected_user()
        if result is None:
            return
        role, user_id = result
        if role != "Пациент":
            show_warning(self, "Блокировать можно только пациентов.")
            return
        current = run_query(
            "SELECT is_blocked FROM patients WHERE id=%s", (user_id,)
        )[0]["is_blocked"]
        run_query(
            "UPDATE patients SET is_blocked=%s WHERE id=%s",
            (not current, user_id), fetch=False, commit=True,
        )
        show_info(self, "Статус пользователя изменён.")
        self._refresh_all()

    def _count_upcoming_appointments(self, role, user_id):
        """Считает предстоящие приёмы (статус «Ожидает»)."""
        if role == "Врач":
            row = run_query(
                """SELECT COUNT(*) AS cnt FROM appointments a
                   JOIN appointment_statuses st ON st.id = a.status_id
                   WHERE a.dentist_id = %s
                     AND st.name = 'Ожидает'""",
                (user_id,),
            )
        else:
            row = run_query(
                """SELECT COUNT(*) AS cnt FROM appointments a
                   JOIN appointment_statuses st ON st.id = a.status_id
                   WHERE a.patient_id = %s
                     AND st.name = 'Ожидает'""",
                (user_id,),
            )
        return row[0]["cnt"]

    def _cancel_upcoming_appointments(self, role, user_id):
        """Отменяет все предстоящие приёмы пользователя и освобождает слоты."""
        if role == "Врач":
            appts = run_query(
                """SELECT a.id FROM appointments a
                   JOIN appointment_statuses st ON st.id = a.status_id
                   WHERE a.dentist_id = %s AND st.name = 'Ожидает'""",
                (user_id,),
            )
        else:
            appts = run_query(
                """SELECT a.id FROM appointments a
                   JOIN appointment_statuses st ON st.id = a.status_id
                   WHERE a.patient_id = %s AND st.name = 'Ожидает'""",
                (user_id,),
            )

        for a in appts:
            cancel_appointment(a["id"], admin_id=self.admin["id"])

    def _delete_user(self):
        """Мягкое удаление: is_deleted=TRUE + переименование логина.
        Физически из БД НЕ удаляем, вся история сохраняется."""
        result = self._selected_user()
        if result is None:
            return
        role, user_id = result

        upcoming = self._count_upcoming_appointments(role, user_id)
        if upcoming > 0:
            if not show_confirm(
                self,
                f"У пользователя ({role}) есть {upcoming} предстоящих "
                "приёмов.\n\n"
                "При удалении эти приёмы будут ОТМЕНЕНЫ, а слоты "
                "освобождены. Пациенты не смогут прийти на приём.\n\n"
                "Продолжить удаление?"
            ):
                return

        if not show_confirm(
            self,
            f"Удалить пользователя ({role}) из системы?\n\n"
            "Пользователь не сможет войти в систему и исчезнет из списков. "
            "Вся история приёмов, отзывов, рекомендаций и финансовые "
            "данные сохранятся в базе данных."
        ):
            return

        # Приёмы отменяются только после окончательного подтверждения
        if upcoming > 0:
            self._cancel_upcoming_appointments(role, user_id)

        if role == "Врач":
            current = run_query(
                "SELECT login FROM dentists WHERE id=%s", (user_id,)
            )
            if not current:
                return
            old_login = current[0]["login"]
            new_login = f"deleted_{user_id}_{old_login}"[:50]
            # Логин и табельный номер освобождаются (получают служебный
            # префикс с id), чтобы их можно было выдать новому сотруднику —
            # в т.ч. этому же врачу при повторном приёме на работу.
            run_query(
                """UPDATE dentists
                   SET is_deleted = TRUE,
                       login = %s,
                       employee_number = CASE
                           WHEN employee_number IS NULL THEN NULL
                           ELSE LEFT('x' || id || '-' || employee_number, 20)
                       END
                   WHERE id = %s""",
                (new_login, user_id), fetch=False, commit=True,
            )
        else:
            current = run_query(
                "SELECT login FROM patients WHERE id=%s", (user_id,)
            )
            if not current:
                return
            old_login = current[0]["login"]
            new_login = f"deleted_{user_id}_{old_login}"[:50]
            run_query(
                "UPDATE patients SET is_deleted=TRUE, login=%s WHERE id=%s",
                (new_login, user_id), fetch=False, commit=True,
            )

        show_info(
            self,
            "Пользователь удалён из системы. "
            "Вся история и финансовые данные сохранены."
        )
        self._refresh_all()

    # ================= ВРАЧИ =================
    def _build_dentists_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title("Врачи", "Профили врачей клиники"))

        search_row = QHBoxLayout()
        search_row.setSpacing(12)
        self.dentists_search = make_search_input(
            "Поиск по ФИО, специализации или категории…"
        )
        self.dentists_search.setMinimumWidth(360)
        debounce_search(self.dentists_search, self._load_dentists)
        search_row.addWidget(self.dentists_search, stretch=1)
        self.dentists_count_label = QLabel("")
        self.dentists_count_label.setObjectName("pageSubtitle")
        search_row.addWidget(self.dentists_count_label)
        layout.addLayout(search_row)

        self.dentists_table = QTableWidget(0, 6)
        self.dentists_table.setHorizontalHeaderLabels(
            ["ФИО", "Специализация", "Категория", "Стаж, лет",
             "Рейтинг", "id"]
        )
        self.dentists_table.setColumnHidden(5, True)
        configure_table(self.dentists_table)
        self.dentists_table.setMinimumHeight(280)
        self.dentists_table.cellDoubleClicked.connect(
            lambda *_: self._edit_dentist())
        layout.addWidget(self.dentists_table)

        edit_row = QHBoxLayout()
        edit_btn = QPushButton("Редактировать врача")
        edit_btn.setObjectName("secondaryButton")
        edit_btn.clicked.connect(self._edit_dentist)
        edit_row.addWidget(edit_btn)
        edit_row.addStretch()
        layout.addLayout(edit_row)

        layout.addWidget(self._divider())
        layout.addWidget(self._subtitle("Добавить нового врача"))

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)

        self.new_dentist_name = QLineEdit()
        self.new_dentist_name.setMaxLength(MAX_NAME)
        self.new_dentist_name.setPlaceholderText("Фамилия Имя Отчество")

        self.new_dentist_phone = QLineEdit()
        self.new_dentist_phone.setPlaceholderText("+7-9XX-XXX-XX-XX (необязательно)")

        self.new_dentist_emp = QLineEdit()
        self.new_dentist_emp.setMaxLength(MAX_EMP_NUMBER)
        self.new_dentist_emp.setPlaceholderText("D-016 (необязательно)")

        self.new_dentist_experience = QSpinBox()
        self.new_dentist_experience.setMinimum(0)
        self.new_dentist_experience.setMaximum(MAX_EXPERIENCE)
        self.new_dentist_experience.setValue(0)
        self.new_dentist_experience.setSuffix(" лет")

        self.new_dentist_spec = QComboBox()
        self._reload_spec_combo(self.new_dentist_spec)

        self.new_dentist_category = QComboBox()
        self._reload_cat_combo(self.new_dentist_category)

        self.new_dentist_login = QLineEdit()
        self.new_dentist_login.setMaxLength(V_MAX_LOGIN)
        self.new_dentist_login.setPlaceholderText("Латиница, цифры, «_» и «-»")

        self.new_dentist_password = QLineEdit()
        self.new_dentist_password.setMaxLength(V_MAX_PASSWORD)
        self.new_dentist_password.setEchoMode(QLineEdit.Password)
        self.new_dentist_password.setPlaceholderText(
            f"От {V_MIN_PASSWORD} до {V_MAX_PASSWORD} символов"
        )
        self.new_dentist_strength = StrengthBar()
        self.new_dentist_strength.hide()

        self.new_dentist_show_pwd = QCheckBox("Показать пароль")
        self.new_dentist_show_pwd.toggled.connect(
            lambda checked: self.new_dentist_password.setEchoMode(
                QLineEdit.Normal if checked else QLineEdit.Password
            )
        )

        box_name, hint_name = field_box(self.new_dentist_name)
        box_phone, hint_phone = field_box(self.new_dentist_phone)
        box_emp, hint_emp = field_box(self.new_dentist_emp)
        box_exp, hint_exp = field_box(self.new_dentist_experience)
        box_spec, hint_spec = field_box(self.new_dentist_spec)
        box_cat, hint_cat = field_box(self.new_dentist_category)
        box_login, hint_login = field_box(self.new_dentist_login)
        box_pwd, hint_pwd = field_box(self.new_dentist_password,
                                      self.new_dentist_strength)

        def lbl(text):
            w = QLabel(text)
            w.setStyleSheet("padding-top: 10px;")   # на уровень с полем
            return w

        form.addRow(lbl("ФИО *"), box_name)
        form.addRow(lbl("Телефон"), box_phone)
        form.addRow(lbl("Табельный номер"), box_emp)
        form.addRow(lbl("Стаж"), box_exp)
        form.addRow(lbl("Специализация *"), box_spec)
        form.addRow(lbl("Категория"), box_cat)
        form.addRow(lbl("Логин для входа *"), box_login)
        form.addRow(lbl("Пароль *"), box_pwd)
        form.addRow("", self.new_dentist_show_pwd)
        layout.addLayout(form)

        # ---------- Проверка «на лету» (как при регистрации пациента) ----------
        self._dentist_exp_touched = False
        self.new_dentist_experience.valueChanged.connect(
            self._on_dentist_exp_changed)

        self.fd_name = LiveField(
            self.new_dentist_name, hint_name, self.new_dentist_name.text,
            validate_name,
            changed=[self.new_dentist_name.textChanged],
            finished=[self.new_dentist_name.editingFinished],
            required_message="Введите ФИО врача.",
        )
        self.fd_phone = LiveField(
            self.new_dentist_phone, hint_phone, self.new_dentist_phone.text,
            validate_phone, required=False,
            changed=[self.new_dentist_phone.textChanged],
            finished=[self.new_dentist_phone.editingFinished],
            remote=phone_taken,
        )
        self.fd_emp = LiveField(
            self.new_dentist_emp, hint_emp, self.new_dentist_emp.text,
            validate_employee_number, required=False,
            changed=[self.new_dentist_emp.textChanged],
            finished=[self.new_dentist_emp.editingFinished],
            remote=self._employee_taken,
            ok_text="Табельный номер свободен.",
        )
        self.fd_exp = LiveField(
            self.new_dentist_experience, hint_exp, self._dentist_exp_text,
            self._check_dentist_experience, required=False,
            changed=[self.new_dentist_experience.valueChanged,
                     self.new_dentist_category.currentIndexChanged],
            style_class="QSpinBox",
        )
        self.fd_spec = LiveField(
            self.new_dentist_spec, hint_spec, self._dentist_spec_text,
            lambda t: None,
            changed=[self.new_dentist_spec.currentIndexChanged],
            style_class="QComboBox",
            required_message="Выберите специализацию (при необходимости "
                             "сначала добавьте её в справочниках).",
        )
        self.fd_category = LiveField(
            self.new_dentist_category, hint_cat, self._dentist_category_text,
            self._check_dentist_experience, required=False,
            changed=[self.new_dentist_category.currentIndexChanged,
                     self.new_dentist_experience.valueChanged],
            style_class="QComboBox",
        )
        self.fd_login = LiveField(
            self.new_dentist_login, hint_login, self.new_dentist_login.text,
            validate_login,
            changed=[self.new_dentist_login.textChanged],
            finished=[self.new_dentist_login.editingFinished],
            remote=self._login_taken_any_role,
            ok_text="Логин свободен.",
            required_message="Введите логин.",
        )
        self.fd_password = LiveField(
            self.new_dentist_password, hint_pwd, self.new_dentist_password.text,
            lambda t: validate_password(t, self.new_dentist_login.text()),
            changed=[self.new_dentist_password.textChanged],
            finished=[self.new_dentist_password.editingFinished],
            ok_text=self._dentist_password_ok,
            required_message="Введите пароль.",
        )
        self.dentist_fields = [
            self.fd_name, self.fd_phone, self.fd_emp, self.fd_exp,
            self.fd_spec, self.fd_category, self.fd_login, self.fd_password,
        ]

        # маски и очистка ввода
        self._dentist_phone_prev = ""
        self.new_dentist_phone.textEdited.connect(self._on_dentist_phone_edited)
        self.new_dentist_name.editingFinished.connect(self._tidy_dentist_name)
        self.new_dentist_emp.editingFinished.connect(self._tidy_dentist_emp)
        self.new_dentist_password.textChanged.connect(
            self._on_dentist_password_changed)
        self.new_dentist_login.textChanged.connect(
            lambda *_: self.fd_password.refresh())

        self.dentist_summary = QLabel("")
        self.dentist_summary.setStyleSheet(
            f"color: {DANGER}; font-size: 13px; font-weight: 600; "
            "background: transparent;"
        )
        self.dentist_summary.setWordWrap(True)
        self.dentist_summary.hide()

        add_btn = QPushButton("Добавить врача")
        add_btn.clicked.connect(self._add_dentist)
        btn_row = QHBoxLayout()
        btn_row.addWidget(add_btn)
        btn_row.addWidget(self.dentist_summary, stretch=1)
        layout.addLayout(btn_row)
        layout.addStretch()

        self._load_dentists()
        return page

    def _edit_dentist(self):
        row = self.dentists_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите врача в таблице.")
            return
        dentist_id = int(self.dentists_table.item(row, 5).text())
        try:
            dialog = EditDentistDialog(dentist_id, self.admin["id"], self)
        except LookupError as e:
            show_warning(self, str(e))
            self._refresh_all()
            return
        if dialog.exec_() != QDialog.Accepted:
            return
        msg = "Данные врача обновлены."
        if dialog.cancelled_count:
            msg += (f"\nОтменено предстоящих приёмов: "
                    f"{dialog.cancelled_count}. Слоты освобождены.")
        show_info(self, msg)
        self._refresh_all()

    def _reload_spec_combo(self, combo):
        combo.clear()
        rows = run_query(
            "SELECT id, name FROM specializations "
            "WHERE is_active = TRUE ORDER BY name")
        for r in rows:
            combo.addItem(r["name"], r["id"])

    def _reload_cat_combo(self, combo):
        combo.clear()
        combo.addItem("— не указана —", None)
        rows = run_query("SELECT id, name FROM dentist_categories ORDER BY id")
        for r in rows:
            combo.addItem(r["name"], r["id"])

    def _load_dentists(self):
        rows = run_query(
            """SELECT d.id, d.full_name,
                      s.name AS specialization,
                      c.name AS category,
                      d.experience_years,
                      COALESCE(AVG(r.rating), 0) AS avg_rating,
                      COUNT(r.id) AS reviews_count
               FROM dentists d
               LEFT JOIN specializations s ON s.id = d.specialization_id
               LEFT JOIN dentist_categories c ON c.id = d.category_id
               LEFT JOIN reviews r ON r.dentist_id = d.id
               WHERE d.is_deleted = FALSE
               GROUP BY d.id, s.name, c.name
               ORDER BY d.full_name"""
        )
        query = _norm(self.dentists_search.text())
        if query:
            rows = [r for r in rows
                    if _matches(query, r["full_name"],
                                r["specialization"], r["category"])]
        self.dentists_count_label.setText(f"Найдено: {len(rows)}")

        self.dentists_table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            self.dentists_table.setItem(row, 0, QTableWidgetItem(r["full_name"]))
            self.dentists_table.setItem(row, 1, QTableWidgetItem(r["specialization"] or ""))
            self.dentists_table.setItem(row, 2, QTableWidgetItem(r["category"] or ""))
            self.dentists_table.setItem(row, 3, QTableWidgetItem(str(r["experience_years"])))

            avg = round(float(r["avg_rating"] or 0), 1)
            cnt = r["reviews_count"]
            rating_text = f"⭐ {avg} ({cnt})" if cnt > 0 else "—"
            rating_item = QTableWidgetItem(rating_text)
            if cnt > 0:
                rating_item.setForeground(QColor("#f0a500"))
            self.dentists_table.setItem(row, 4, rating_item)
            self.dentists_table.setItem(row, 5, QTableWidgetItem(str(r["id"])))

    # ---------- проверка формы врача ----------
    def _dentist_exp_text(self):
        # «стаж указан» — только после того, как его тронули
        return (str(self.new_dentist_experience.value())
                if self._dentist_exp_touched else "")

    def _dentist_spec_text(self):
        return (self.new_dentist_spec.currentText()
                if self.new_dentist_spec.currentData() is not None else "")

    def _dentist_category_text(self):
        return (self.new_dentist_category.currentText()
                if self.new_dentist_category.currentData() is not None else "")

    def _on_dentist_exp_changed(self, *_):
        self._dentist_exp_touched = True

    def _check_dentist_experience(self, _text):
        return validate_experience_for_category(
            self._dentist_category_text(),
            self.new_dentist_experience.value())

    def _on_dentist_phone_edited(self, text):
        """Маска «+7-900-123-45-67»: буквы отбрасываются, 8 → +7."""
        digits = phone_digits(text)
        if len(text) < len(self._dentist_phone_prev) and \
                digits == phone_digits(self._dentist_phone_prev):
            digits = digits[:-1]
        formatted = format_phone(digits)
        self._dentist_phone_prev = formatted
        if formatted != text:
            self.new_dentist_phone.setText(formatted)

    def _tidy_dentist_name(self):
        text = self.new_dentist_name.text()
        if text and not validate_name(text):
            self.new_dentist_name.setText(normalize_name(text))

    def _tidy_dentist_emp(self):
        text = self.new_dentist_emp.text()
        if text and not validate_employee_number(text):
            self.new_dentist_emp.setText(normalize_employee_number(text))

    def _on_dentist_password_changed(self, text):
        err = validate_password(text, self.new_dentist_login.text())
        if not text or err:
            self.new_dentist_strength.set_level(0)
            self.new_dentist_strength.setVisible(bool(text))
        else:
            self.new_dentist_strength.set_level(password_strength(text)[0])
            self.new_dentist_strength.show()

    @staticmethod
    def _dentist_password_ok(text):
        level, label = password_strength(text)
        return f"Надёжность пароля: {label}.", STRENGTH_COLORS[level]

    @staticmethod
    def _login_taken_any_role(login):
        # Логин уникален среди ВСЕХ ролей без учёта регистра — иначе при
        # входе откроется не тот кабинет.
        rows = run_query(
            """SELECT 1 FROM patients WHERE LOWER(login) = LOWER(%s)
               UNION ALL
               SELECT 1 FROM dentists WHERE LOWER(login) = LOWER(%s)
               UNION ALL
               SELECT 1 FROM admins   WHERE LOWER(login) = LOWER(%s)""",
            (login, login, login),
        )
        return "Такой логин уже занят, выберите другой." if rows else None

    @staticmethod
    def _employee_taken(emp):
        rows = run_query(
            "SELECT 1 FROM dentists WHERE LOWER(employee_number) = LOWER(%s)",
            (emp,),
        )
        return ("Врач с таким табельным номером уже существует."
                if rows else None)

    def _reset_dentist_form(self):
        self.new_dentist_name.clear()
        self.new_dentist_phone.clear()
        self.new_dentist_emp.clear()
        self.new_dentist_experience.setValue(0)
        self.new_dentist_category.setCurrentIndex(0)
        self.new_dentist_login.clear()
        self.new_dentist_password.clear()
        self.new_dentist_show_pwd.setChecked(False)
        self.new_dentist_strength.hide()
        self._dentist_exp_touched = False
        self._dentist_phone_prev = ""
        for f in self.dentist_fields:
            reset_live_field(f)
        self.dentist_summary.hide()

    def _add_dentist(self):
        # окончательная проверка всех полей (в т.ч. в базе данных)
        first_bad = None
        for f in self.dentist_fields:
            f.touched = True
            err = f.error()
            f.refresh(force=True)
            if err and first_bad is None:
                first_bad = f
        if first_bad is not None:
            self.dentist_summary.setText("Исправьте поля, выделенные красным.")
            self.dentist_summary.show()
            first_bad.widget.setFocus()
            return
        self.dentist_summary.hide()

        name = normalize_name(self.new_dentist_name.text())
        phone = normalize_phone(self.new_dentist_phone.text()) \
            if self.new_dentist_phone.text().strip() else ""
        emp = normalize_employee_number(self.new_dentist_emp.text())
        experience = self.new_dentist_experience.value()
        spec_id = self.new_dentist_spec.currentData()
        cat_id = self.new_dentist_category.currentData()
        login = self.new_dentist_login.text()
        password = self.new_dentist_password.text()
        pwd_hash = hash_password(password)

        try:
            run_query(
                """INSERT INTO dentists
                   (full_name, phone, employee_number, experience_years,
                    specialization_id, category_id, login, password_hash)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (name,
                 phone or None,
                 emp or None,
                 experience,
                 spec_id,
                 cat_id,
                 login,
                 pwd_hash),
                fetch=False, commit=True,
            )
        except Exception as e:
            if getattr(e, "pgcode", None) == "23505":     # нарушение UNIQUE
                self.fd_login.refresh(force=True)
                self.fd_emp.refresh(force=True)
                show_error(self, "Такой логин или табельный номер уже занят.")
            else:
                show_error(self, f"Не удалось добавить врача:\n{e}")
            return

        show_info(self, f"Врач «{name}» добавлен.")
        self._reset_dentist_form()
        self._refresh_all()

    # ================= УСЛУГИ =================
    def _build_services_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title("Услуги", "Справочник услуг клиники"))

        self.services_table = QTableWidget(0, 5)
        self.services_table.setHorizontalHeaderLabels(
            ["Название", "Цена, руб.", "Длительность, мин",
             "Специализация врача", "id"]
        )
        self.services_table.setColumnHidden(4, True)
        configure_table(self.services_table)
        self.services_table.setMinimumHeight(280)
        layout.addWidget(self.services_table)

        delete_service_btn = QPushButton("Удалить услугу")
        delete_service_btn.setObjectName("dangerButton")
        delete_service_btn.clicked.connect(self._delete_service)
        layout.addWidget(delete_service_btn)

        layout.addWidget(self._divider())
        layout.addWidget(self._subtitle("Добавить новую услугу"))

        form = QFormLayout()
        form.setSpacing(10)
        self.new_service_name = QLineEdit()
        self.new_service_name.setMaxLength(MAX_SERVICE_NAME)
        self.new_service_price = QLineEdit()
        self.new_service_duration = QLineEdit()
        self.new_service_spec = QComboBox()
        self._reload_spec_combo(self.new_service_spec)

        form.addRow("Название:", self.new_service_name)
        form.addRow("Цена:", self.new_service_price)
        form.addRow("Длительность (мин):", self.new_service_duration)
        form.addRow("Нужная специализация:", self.new_service_spec)
        layout.addLayout(form)

        add_btn = QPushButton("Добавить услугу")
        add_btn.clicked.connect(self._add_service)
        layout.addWidget(add_btn)

        self._load_services()
        return page

    def _load_services(self):
        rows = run_query(
            """SELECT s.id, s.name, s.price, s.duration_minutes,
                      sp.name AS specialization
               FROM services s
               LEFT JOIN specializations sp ON sp.id = s.required_specialization_id
               WHERE s.is_deleted = FALSE
               ORDER BY s.name"""
        )
        self.services_table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            self.services_table.setItem(row, 0, QTableWidgetItem(r["name"]))
            self.services_table.setItem(row, 1, QTableWidgetItem(str(r["price"])))
            self.services_table.setItem(row, 2, QTableWidgetItem(str(r["duration_minutes"])))
            self.services_table.setItem(row, 3, QTableWidgetItem(r["specialization"] or ""))
            self.services_table.setItem(row, 4, QTableWidgetItem(str(r["id"])))

    def _delete_service(self):
        """Удаление услуги.
        - записей по услуге не было совсем: физическое удаление;
        - записи есть: мягкое удаление (is_deleted=TRUE), предстоящие
          приёмы отменяются, история и отчёты сохраняются."""
        row = self.services_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите услугу.")
            return
        service_id = int(self.services_table.item(row, 4).text())
        name = self.services_table.item(row, 0).text()

        used = run_query(
            "SELECT COUNT(*) AS cnt FROM appointments WHERE service_id=%s",
            (service_id,),
        )[0]["cnt"]

        # Услуга ни разу не использовалась — удаляем физически
        if used == 0:
            if not show_confirm(self, f"Удалить услугу «{name}»?"):
                return
            run_query("DELETE FROM services WHERE id=%s", (service_id,),
                      fetch=False, commit=True)
            self._refresh_all()
            return

        upcoming = run_query(
            """SELECT a.id FROM appointments a
               JOIN appointment_statuses st ON st.id = a.status_id
               WHERE a.service_id = %s AND st.name = 'Ожидает'""",
            (service_id,),
        )
        if upcoming:
            if not show_confirm(
                self,
                f"По услуге «{name}» есть {len(upcoming)} предстоящих "
                "приёмов.\n\n"
                "При удалении эти приёмы будут ОТМЕНЕНЫ, а слоты "
                "освобождены. Пациенты не смогут прийти на приём.\n\n"
                "Продолжить удаление?"
            ):
                return

        if not show_confirm(
            self,
            f"Удалить услугу «{name}» из системы?\n\n"
            "Она исчезнет из списков выбора. Вся история приёмов и "
            "финансовые данные сохранятся в базе данных."
        ):
            return

        # Приёмы отменяются только после окончательного подтверждения
        for a in upcoming:
            cancel_appointment(a["id"], admin_id=self.admin["id"])

        run_query(
            "UPDATE services SET is_deleted=TRUE WHERE id=%s",
            (service_id,), fetch=False, commit=True,
        )
        show_info(
            self,
            "Услуга удалена из системы. "
            "Вся история и финансовые данные сохранены."
        )
        self._refresh_all()

    def _add_service(self):
        name = self.new_service_name.text().strip()
        price = self.new_service_price.text().strip()
        duration = self.new_service_duration.text().strip()
        spec_id = self.new_service_spec.currentData()

        if not name:
            show_warning(self, "Введите название услуги.")
            return
        if not price:
            show_warning(self, "Введите цену услуги.")
            return
        if not duration:
            show_warning(self, "Введите длительность услуги.")
            return
        if spec_id is None:
            show_warning(self, "Выберите требуемую специализацию врача.")
            return

        if len(name) < 2 or len(name) > MAX_SERVICE_NAME:
            show_warning(self, f"Название должно быть от 2 до {MAX_SERVICE_NAME} символов.")
            return

        try:
            price_val = float(price.replace(",", "."))
            duration_val = int(duration)
        except ValueError:
            show_error(self, "Цена и длительность должны быть числами.")
            return

        if price_val <= 0:
            show_warning(self, "Цена должна быть положительной.")
            return
        if duration_val < 5 or duration_val > 480:
            show_warning(self, "Длительность должна быть от 5 до 480 минут.")
            return

        try:
            run_query(
                """INSERT INTO services
                   (name, price, duration_minutes, required_specialization_id)
                   VALUES (%s, %s, %s, %s)""",
                (name, price_val, duration_val, spec_id),
                fetch=False, commit=True,
            )
        except Exception as e:
            show_error(self, f"Не удалось добавить услугу:\n{e}")
            return

        show_info(self, "Услуга добавлена.")
        self.new_service_name.clear()
        self.new_service_price.clear()
        self.new_service_duration.clear()
        self._refresh_all()

    # ================= СПРАВОЧНИКИ =================
    def _build_nsi_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Справочники",
            "Управление нормативно-справочной информацией системы"
        ))

        tabs = QTabWidget()
        tabs.setObjectName("nsiTabs")

        spec_tab = QWidget()
        spec_layout = QVBoxLayout(spec_tab)
        spec_layout.setContentsMargins(20, 20, 20, 20)
        spec_layout.setSpacing(12)

        spec_desc = QLabel(
            "Справочник специализаций стоматологов клиники. Используется "
            "при добавлении врача и при добавлении услуги (требуемая "
            "специализация для её выполнения)."
        )
        spec_desc.setWordWrap(True)
        spec_desc.setStyleSheet("color: #6b7a72; font-size: 13px;")
        spec_layout.addWidget(spec_desc)

        self.spec_table = QTableWidget(0, 2)
        self.spec_table.setHorizontalHeaderLabels(["Название", "Описание"])
        configure_table(self.spec_table)
        self.spec_table.setMinimumHeight(340)
        self.spec_table.cellDoubleClicked.connect(
            lambda r, c: self._edit_specialization()
        )
        spec_layout.addWidget(self.spec_table)

        spec_btns = QHBoxLayout()
        spec_add = QPushButton("Добавить")
        spec_add.clicked.connect(self._add_specialization)
        spec_edit = QPushButton("Редактировать")
        spec_edit.setObjectName("secondaryButton")
        spec_edit.clicked.connect(self._edit_specialization)
        spec_del = QPushButton("Удалить")
        spec_del.setObjectName("dangerButton")
        spec_del.clicked.connect(self._delete_specialization)
        spec_btns.addWidget(spec_add)
        spec_btns.addWidget(spec_edit)
        spec_btns.addWidget(spec_del)
        spec_btns.addStretch()
        spec_layout.addLayout(spec_btns)

        cat_tab = QWidget()
        cat_layout = QVBoxLayout(cat_tab)
        cat_layout.setContentsMargins(20, 20, 20, 20)
        cat_layout.setSpacing(12)

        cat_desc = QLabel(
            "Квалификационные категории врачей, присваиваемые по "
            "результатам аттестации. Используется в карточке врача и "
            "отображается пациентам при выборе специалиста."
        )
        cat_desc.setWordWrap(True)
        cat_desc.setStyleSheet("color: #6b7a72; font-size: 13px;")
        cat_layout.addWidget(cat_desc)

        self.cat_table = QTableWidget(0, 2)
        self.cat_table.setHorizontalHeaderLabels(["Название", "Описание"])
        configure_table(self.cat_table)
        self.cat_table.setMinimumHeight(260)
        self.cat_table.cellDoubleClicked.connect(
            lambda r, c: self._edit_category()
        )
        cat_layout.addWidget(self.cat_table)

        cat_btns = QHBoxLayout()
        cat_add = QPushButton("Добавить")
        cat_add.clicked.connect(self._add_category)
        cat_edit = QPushButton("Редактировать")
        cat_edit.setObjectName("secondaryButton")
        cat_edit.clicked.connect(self._edit_category)
        cat_del = QPushButton("Удалить")
        cat_del.setObjectName("dangerButton")
        cat_del.clicked.connect(self._delete_category)
        cat_btns.addWidget(cat_add)
        cat_btns.addWidget(cat_edit)
        cat_btns.addWidget(cat_del)
        cat_btns.addStretch()
        cat_layout.addLayout(cat_btns)

        status_tab = QWidget()
        status_layout = QVBoxLayout(status_tab)
        status_layout.setContentsMargins(20, 20, 20, 20)
        status_layout.setSpacing(12)

        status_desc = QLabel(
            "Возможные статусы записи на приём. Используется "
            "автоматически при создании записи, а также вручную врачами "
            "и пациентами."
        )
        status_desc.setWordWrap(True)
        status_desc.setStyleSheet("color: #6b7a72; font-size: 13px;")
        status_layout.addWidget(status_desc)

        self.status_table = QTableWidget(0, 2)
        self.status_table.setHorizontalHeaderLabels(["Название", "Описание"])
        configure_table(self.status_table)
        self.status_table.setMinimumHeight(280)
        self.status_table.cellDoubleClicked.connect(
            lambda r, c: self._edit_status()
        )
        status_layout.addWidget(self.status_table)

        status_btns = QHBoxLayout()
        st_edit = QPushButton("Редактировать описание")
        st_edit.clicked.connect(self._edit_status)
        status_btns.addWidget(st_edit)
        status_btns.addStretch()
        status_layout.addLayout(status_btns)

        tabs.addTab(spec_tab, "Специализации врачей")
        tabs.addTab(cat_tab, "Категории врачей")
        tabs.addTab(status_tab, "Статусы приёмов")

        layout.addWidget(tabs, stretch=1)

        self._load_nsi()
        return page

    def _load_nsi(self):
        specs = run_query(
            "SELECT id, name, description FROM specializations "
            "WHERE is_active = TRUE ORDER BY name"
        )
        self.spec_table.setRowCount(len(specs))
        for row, r in enumerate(specs):
            name_item = QTableWidgetItem(r["name"])
            name_item.setData(1000, r["id"])
            self.spec_table.setItem(row, 0, name_item)
            self.spec_table.setItem(row, 1, QTableWidgetItem(r["description"] or ""))

        cats = run_query(
            "SELECT id, name, description FROM dentist_categories ORDER BY id"
        )
        self.cat_table.setRowCount(len(cats))
        for row, r in enumerate(cats):
            name_item = QTableWidgetItem(r["name"])
            name_item.setData(1000, r["id"])
            self.cat_table.setItem(row, 0, name_item)
            self.cat_table.setItem(row, 1, QTableWidgetItem(r["description"] or ""))

        stats = run_query(
            "SELECT id, name, description FROM appointment_statuses ORDER BY id"
        )
        self.status_table.setRowCount(len(stats))
        for row, r in enumerate(stats):
            name_item = QTableWidgetItem(r["name"])
            name_item.setData(1000, r["id"])
            self.status_table.setItem(row, 0, name_item)
            self.status_table.setItem(row, 1, QTableWidgetItem(r["description"] or ""))

    def _add_specialization(self):
        dlg = NsiEditDialog("Новая специализация", "Название", parent=self)
        if dlg.exec_() != QDialog.Accepted:
            return
        data = dlg.result_data()
        name = data["name"]
        if len(name) > MAX_SPEC:
            show_warning(self, f"Название не длиннее {MAX_SPEC} символов.")
            return
        same = run_query(
            "SELECT id, is_active FROM specializations "
            "WHERE LOWER(name)=LOWER(%s)", (name,))
        if same and same[0]["is_active"]:
            show_warning(self, "Такая специализация уже существует.")
            return
        if same:
            # название принадлежит ранее скрытой специализации — возвращаем её
            run_query(
                """UPDATE specializations
                   SET name=%s, description=COALESCE(%s, description),
                       is_active=TRUE
                   WHERE id=%s""",
                (name, data["description"], same[0]["id"]),
                fetch=False, commit=True,
            )
            msg = ("Специализация с таким названием была скрыта ранее — "
                   "она возвращена в списки.")
        else:
            run_query(
                "INSERT INTO specializations (name, description) "
                "VALUES (%s, %s)",
                (name, data["description"]), fetch=False, commit=True,
            )
            msg = "Специализация добавлена."
        self._refresh_all()
        self._reload_spec_combo(self.new_dentist_spec)
        self._reload_spec_combo(self.new_service_spec)
        show_info(self, msg)

    def _edit_specialization(self):
        row = self.spec_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите специализацию.")
            return
        sid = self.spec_table.item(row, 0).data(1000)
        old_name = self.spec_table.item(row, 0).text()
        old_desc = self.spec_table.item(row, 1).text()

        dlg = NsiEditDialog(
            "Редактирование специализации", "Название",
            name_value=old_name, desc_value=old_desc, parent=self,
        )
        if dlg.exec_() != QDialog.Accepted:
            return
        data = dlg.result_data()
        name = data["name"]
        if len(name) > MAX_SPEC:
            show_warning(self, f"Название не длиннее {MAX_SPEC} символов.")
            return
        same = run_query(
            "SELECT is_active FROM specializations "
            "WHERE LOWER(name)=LOWER(%s) AND id<>%s", (name, sid))
        if same:
            if same[0]["is_active"]:
                show_warning(self, "Такая специализация уже существует.")
            else:
                show_warning(
                    self,
                    "Это название принадлежит ранее скрытой специализации. "
                    "Чтобы вернуть её, добавьте специализацию с таким "
                    "названием кнопкой «Добавить».")
            return
        if name != old_name:
            cnt = run_query(
                """SELECT
                     (SELECT COUNT(*) FROM dentists
                       WHERE specialization_id=%s AND is_deleted=FALSE) AS d,
                     (SELECT COUNT(*) FROM services
                       WHERE required_specialization_id=%s
                         AND is_deleted=FALSE) AS s""",
                (sid, sid),
            )[0]
            if cnt["d"] or cnt["s"]:
                if not show_confirm(
                    self,
                    f"Название «{old_name}» изменится на «{name}» у врачей: "
                    f"{cnt['d']} и услуг: {cnt['s']}, а также в истории "
                    "приёмов и отчётах.\n\nЕсли специализация другая по "
                    "смыслу, лучше создать новую.\n\nПродолжить?"
                ):
                    return
        run_query(
            "UPDATE specializations SET name=%s, description=%s WHERE id=%s",
            (name, data["description"], sid), fetch=False, commit=True,
        )
        self._refresh_all()
        self._reload_spec_combo(self.new_dentist_spec)
        self._reload_spec_combo(self.new_service_spec)
        show_info(self, "Специализация обновлена.")

    def _delete_specialization(self):
        row = self.spec_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите специализацию.")
            return
        sid = self.spec_table.item(row, 0).data(1000)
        name = self.spec_table.item(row, 0).text()

        used = run_query(
            """SELECT
                 (SELECT COUNT(*) FROM dentists
                   WHERE specialization_id=%s AND is_deleted=FALSE) AS d,
                 (SELECT COUNT(*) FROM services
                   WHERE required_specialization_id=%s
                     AND is_deleted=FALSE) AS s,
                 (SELECT COUNT(*) FROM dentists
                   WHERE specialization_id=%s) AS d_all,
                 (SELECT COUNT(*) FROM services
                   WHERE required_specialization_id=%s) AS s_all""",
            (sid, sid, sid, sid),
        )[0]
        if used["d"] or used["s"]:
            text = (f"Нельзя удалить специализацию «{name}»: она назначена "
                    f"действующим врачам: {used['d']} и услугам: {used['s']}.")
            if used["d"]:
                text += ("\n\nВрачам сначала поменяйте специализацию: "
                         "вкладка «Врачи» → «Редактировать врача».")
            if used["s"]:
                text += ("\n\nУслуги не редактируются: чтобы освободить "
                         "специализацию, удалите эти услуги на вкладке "
                         "«Услуги».")
            show_warning(self, text)
            return
        if used["d_all"] or used["s_all"]:
            # Ссылаются только удалённые врачи/услуги (история): строку
            # стирать нельзя — специализация скрывается из списков выбора.
            if not show_confirm(
                self,
                f"Специализация «{name}» использовалась (удалённые врачи: "
                f"{used['d_all']}, удалённые услуги: {used['s_all']}), "
                "поэтому физически её удалить нельзя.\n\n"
                "Она будет скрыта из списков выбора, а история приёмов и "
                "отчёты не изменятся.\n\nСкрыть специализацию?"
            ):
                return
            run_query("UPDATE specializations SET is_active=FALSE WHERE id=%s",
                      (sid,), fetch=False, commit=True)
            self._refresh_all()
            self._reload_spec_combo(self.new_dentist_spec)
            self._reload_spec_combo(self.new_service_spec)
            show_info(self, "Специализация скрыта из списков. "
                            "История сохранена.")
            return
        if not show_confirm(self, f"Удалить специализацию «{name}»?"):
            return
        run_query("DELETE FROM specializations WHERE id=%s", (sid,),
                  fetch=False, commit=True)
        self._refresh_all()
        self._reload_spec_combo(self.new_dentist_spec)
        self._reload_spec_combo(self.new_service_spec)
        show_info(self, "Специализация удалена.")

    def _add_category(self):
        dlg = NsiEditDialog("Новая категория врачей", "Название", parent=self)
        if dlg.exec_() != QDialog.Accepted:
            return
        data = dlg.result_data()
        if len(data["name"]) > MAX_CATEGORY:
            show_warning(self, f"Название не длиннее {MAX_CATEGORY} символов.")
            return
        if run_query("SELECT 1 FROM dentist_categories WHERE LOWER(name)=LOWER(%s)",
                     (data["name"],)):
            show_warning(self, "Такая категория уже существует.")
            return
        run_query(
            "INSERT INTO dentist_categories (name, description) VALUES (%s, %s)",
            (data["name"], data["description"]), fetch=False, commit=True,
        )
        self._refresh_all()
        self._reload_cat_combo(self.new_dentist_category)
        show_info(self, "Категория добавлена.")

    def _edit_category(self):
        row = self.cat_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите категорию.")
            return
        cid = self.cat_table.item(row, 0).data(1000)
        old_name = self.cat_table.item(row, 0).text()
        old_desc = self.cat_table.item(row, 1).text()

        dlg = NsiEditDialog(
            "Редактирование категории", "Название",
            name_value=old_name, desc_value=old_desc, parent=self,
        )
        if dlg.exec_() != QDialog.Accepted:
            return
        data = dlg.result_data()
        if len(data["name"]) > MAX_CATEGORY:
            show_warning(self, f"Название не длиннее {MAX_CATEGORY} символов.")
            return
        if run_query(
            "SELECT 1 FROM dentist_categories WHERE LOWER(name)=LOWER(%s) AND id<>%s",
            (data["name"], cid),
        ):
            show_warning(self, "Такая категория уже существует.")
            return
        if data["name"] != old_name:
            n = run_query(
                """SELECT COUNT(*) AS c FROM dentists
                   WHERE category_id=%s AND is_deleted=FALSE""", (cid,)
            )[0]["c"]
            is_standard = old_name.strip().lower() in CATEGORY_MIN_EXPERIENCE
            if n or is_standard:
                text = ""
                if n:
                    text += (f"Название «{old_name}» изменится на "
                             f"«{data['name']}» у врачей: {n}, а также в "
                             "истории и отчётах.\n\n")
                if is_standard:
                    text += ("Внимание: для этой категории программа проверяет "
                             "минимальный стаж по её названию. После "
                             "переименования такая проверка для неё работать "
                             "не будет.\n\n")
                if not show_confirm(self, text + "Продолжить?"):
                    return
        run_query(
            "UPDATE dentist_categories SET name=%s, description=%s WHERE id=%s",
            (data["name"], data["description"], cid), fetch=False, commit=True,
        )
        self._refresh_all()
        self._reload_cat_combo(self.new_dentist_category)
        show_info(self, "Категория обновлена.")

    def _delete_category(self):
        row = self.cat_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите категорию.")
            return
        cid = self.cat_table.item(row, 0).data(1000)
        name = self.cat_table.item(row, 0).text()
        used = run_query(
            """SELECT
                 (SELECT COUNT(*) FROM dentists
                   WHERE category_id=%s AND is_deleted=FALSE) AS active,
                 (SELECT COUNT(*) FROM dentists
                   WHERE category_id=%s) AS total""",
            (cid, cid),
        )[0]
        if used["active"]:
            show_warning(
                self,
                f"Нельзя удалить категорию «{name}»: она назначена "
                f"действующим врачам: {used['active']}.\n\n"
                "Сначала поменяйте им категорию: вкладка «Врачи» → "
                "«Редактировать врача» (можно выбрать «— не указана —»)."
            )
            return
        if used["total"]:
            show_warning(
                self,
                f"Категория «{name}» сохранена в истории (удалённые врачи: "
                f"{used['total']}), поэтому удалить её нельзя.\n\n"
                "Её можно переименовать."
            )
            return
        if not show_confirm(self, f"Удалить категорию «{name}»?"):
            return
        run_query("DELETE FROM dentist_categories WHERE id=%s", (cid,),
                  fetch=False, commit=True)
        self._refresh_all()
        self._reload_cat_combo(self.new_dentist_category)
        show_info(self, "Категория удалена.")

    def _edit_status(self):
        row = self.status_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите статус.")
            return
        sid = self.status_table.item(row, 0).data(1000)
        old_name = self.status_table.item(row, 0).text()
        old_desc = self.status_table.item(row, 1).text()

        dlg = NsiEditDialog(
            "Редактирование статуса", "Название",
            name_value=old_name, desc_value=old_desc, parent=self,
            name_readonly=True,
        )
        if dlg.exec_() != QDialog.Accepted:
            return
        data = dlg.result_data()
        run_query(
            "UPDATE appointment_statuses SET description=%s WHERE id=%s",
            (data["description"], sid), fetch=False, commit=True,
        )
        self._refresh_all()
        show_info(self, "Описание статуса обновлено.")

    def _make_dentist_search_row(self, layout, handler, count_label=None):
        """Строка «поиск врача на лету» над фильтрами вкладки."""
        search = make_search_input("Поиск врача по ФИО…")
        search.setMinimumWidth(320)
        debounce_search(search, handler)
        row = QHBoxLayout()
        row.addWidget(search, stretch=1)
        if count_label is not None:
            row.addSpacing(12)
            row.addWidget(count_label)
        layout.addLayout(row)
        return search

    # ================= ОТЗЫВЫ =================
    def _build_reviews_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Отзывы о врачах",
            "Просмотр и модерация отзывов. Двойной клик — полный текст."
        ))

        self.reviews_search = self._make_dentist_search_row(
            layout, self._load_reviews)

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("Врач:"))
        self.reviews_dentist_filter = QComboBox()
        self.reviews_dentist_filter.addItem("Все врачи", None)
        dentists = run_query(
            "SELECT id, full_name FROM dentists WHERE is_deleted=FALSE ORDER BY full_name"
        )
        for d in dentists:
            self.reviews_dentist_filter.addItem(d["full_name"], d["id"])
        self.reviews_dentist_filter.currentIndexChanged.connect(self._load_reviews)
        filter_row.addWidget(self.reviews_dentist_filter)

        filter_row.addSpacing(20)
        filter_row.addWidget(QLabel("Оценка:"))
        self.reviews_rating_filter = QComboBox()
        self.reviews_rating_filter.addItems(["Все", "5", "4", "3", "2", "1"])
        self.reviews_rating_filter.currentIndexChanged.connect(self._load_reviews)
        filter_row.addWidget(self.reviews_rating_filter)

        filter_row.addSpacing(20)
        filter_row.addWidget(QLabel("Период:"))
        self.reviews_period = HistoryPeriodSelector()
        self.reviews_period.changed.connect(self._load_reviews)
        filter_row.addWidget(self.reviews_period)
        filter_row.addStretch()
        layout.addLayout(filter_row)

        self.reviews_table = QTableWidget(0, 7)
        self.reviews_table.setHorizontalHeaderLabels(
            ["Дата", "Врач", "Пациент", "Оценка", "Комментарий",
             "Аноним", "id"]
        )
        self.reviews_table.setColumnHidden(6, True)
        configure_table(self.reviews_table)
        self.reviews_table.setMinimumHeight(400)
        self.reviews_table.cellDoubleClicked.connect(self._open_review_detail)
        layout.addWidget(self.reviews_table)

        btn_row = QHBoxLayout()
        delete_btn = QPushButton("Удалить выбранный отзыв")
        delete_btn.setObjectName("dangerButton")
        delete_btn.clicked.connect(self._delete_review)
        clear_dentist_btn = QPushButton("Очистить все отзывы врача")
        clear_dentist_btn.setObjectName("dangerButton")
        clear_dentist_btn.clicked.connect(self._clear_dentist_reviews)
        btn_row.addWidget(delete_btn)
        btn_row.addWidget(clear_dentist_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self.reviews_summary_label = QLabel("")
        self.reviews_summary_label.setObjectName("pageSubtitle")
        layout.addWidget(self.reviews_summary_label)

        self._load_reviews()
        return page

    def _load_reviews(self):
        dentist_id = self.reviews_dentist_filter.currentData()
        rating = self.reviews_rating_filter.currentText()

        where = []
        params = []
        if dentist_id is not None:
            where.append("r.dentist_id = %s")
            params.append(dentist_id)
        if rating != "Все":
            where.append("r.rating = %s")
            params.append(int(rating))

        start, end = self.reviews_period.bounds()
        if start is not None:
            where.append("r.created_at::date >= %s")
            params.append(start)
            where.append("r.created_at::date <= %s")
            params.append(end)

        where_sql = ("WHERE " + " AND ".join(where)) if where else ""

        rows = run_query(
            f"""SELECT r.id, r.rating, r.comment, r.is_anonymous,
                       r.created_at,
                       d.full_name AS dentist_name,
                       d.employee_number AS dentist_emp,
                       p.full_name AS patient_name
                FROM reviews r
                JOIN dentists d ON d.id = r.dentist_id
                JOIN patients p ON p.id = r.patient_id
                {where_sql}
                ORDER BY r.created_at DESC""",
            tuple(params),
        )
        # поиск врача на лету — поверх выбранных врача, оценки и периода
        query = _norm(self.reviews_search.text())
        if query:
            rows = [r for r in rows if _dentist_matches(query, r)]
        self.reviews_table.setRowCount(len(rows))
        total_sum = 0
        for row, r in enumerate(rows):
            date_str = (r["created_at"].strftime("%d.%m.%Y %H:%M")
                        if r["created_at"] else "")
            self.reviews_table.setItem(row, 0, QTableWidgetItem(date_str))
            self.reviews_table.setItem(row, 1, QTableWidgetItem(r["dentist_name"]))
            name = "Аноним" if r["is_anonymous"] else r["patient_name"]
            self.reviews_table.setItem(row, 2, QTableWidgetItem(name))

            stars_item = QTableWidgetItem(
                "★" * r["rating"] + "☆" * (5 - r["rating"])
            )
            stars_item.setForeground(QColor("#f0a500"))
            f = QFont(); f.setBold(True)
            stars_item.setFont(f)
            self.reviews_table.setItem(row, 3, stars_item)

            comment = r["comment"] or ""
            display = comment if len(comment) <= 80 else comment[:77] + "…"
            comment_item = QTableWidgetItem(display)
            comment_item.setData(1000, comment)
            self.reviews_table.setItem(row, 4, comment_item)

            self.reviews_table.setItem(
                row, 5, QTableWidgetItem("да" if r["is_anonymous"] else "нет")
            )
            self.reviews_table.setItem(row, 6, QTableWidgetItem(str(r["id"])))
            total_sum += r["rating"]

        if rows:
            avg = total_sum / len(rows)
            self.reviews_summary_label.setText(
                f"Всего отзывов: {len(rows)}   ·   Средняя оценка: ⭐ {avg:.1f}"
                f"   ·   {self.reviews_period.description()}"
            )
        else:
            self.reviews_summary_label.setText(
                f"Отзывов нет ({self.reviews_period.description()})")

    def _open_review_detail(self, row_index, _column):
        comment_item = self.reviews_table.item(row_index, 4)
        if comment_item is None:
            return
        text = comment_item.data(1000) or comment_item.text()
        dentist = self.reviews_table.item(row_index, 1).text()
        patient = self.reviews_table.item(row_index, 2).text()
        rating = self.reviews_table.item(row_index, 3).text()
        date = self.reviews_table.item(row_index, 0).text()

        DetailDialog(
            "Отзыв о враче",
            fields=[("Врач", dentist), ("Пациент", patient), ("Дата", date)],
            rating=rating.count("★"),
            body=text or "",
            body_title="Текст отзыва",
            empty_text="Пациент поставил оценку без комментария.",
            parent=self,
        ).exec_()

    def _delete_review(self):
        row = self.reviews_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите отзыв.")
            return
        review_id = int(self.reviews_table.item(row, 6).text())
        if not show_confirm(self, "Удалить этот отзыв?"):
            return
        run_query("DELETE FROM reviews WHERE id=%s", (review_id,),
                  fetch=False, commit=True)
        show_info(self, "Отзыв удалён.")
        self._refresh_all()

    def _clear_dentist_reviews(self):
        dentist_id = self.reviews_dentist_filter.currentData()
        if dentist_id is None:
            show_warning(self, "Сначала выберите врача в фильтре.")
            return
        rows = run_query(
            "SELECT COUNT(*) AS cnt FROM reviews WHERE dentist_id=%s",
            (dentist_id,),
        )
        cnt = rows[0]["cnt"]
        if cnt == 0:
            show_info(self, "У этого врача отзывов нет.")
            return
        if not show_confirm(self, f"Удалить ВСЕ {cnt} отзывов этого врача?"):
            return
        run_query("DELETE FROM reviews WHERE dentist_id=%s", (dentist_id,),
                  fetch=False, commit=True)
        show_info(self, f"Удалено отзывов: {cnt}.")
        self._refresh_all()

    # ================= ЗАВЕРШЁННЫЕ ПОСЕЩЕНИЯ =================
    def _build_completed_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Завершённые посещения",
            "Все приёмы, по которым принято итоговое решение."
        ))

        self.completed_search = self._make_dentist_search_row(
            layout, self._load_completed_visits)

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("Статус:"))
        self.completed_status_filter = QComboBox()
        self.completed_status_filter.addItem("Все", None)
        statuses = run_query(
            "SELECT id, name FROM appointment_statuses ORDER BY id"
        )
        for s in statuses:
            self.completed_status_filter.addItem(s["name"], s["id"])
        self.completed_status_filter.currentIndexChanged.connect(
            self._load_completed_visits
        )
        filter_row.addWidget(self.completed_status_filter)

        filter_row.addSpacing(20)
        filter_row.addWidget(QLabel("Период:"))
        self.completed_period = HistoryPeriodSelector()
        self.completed_period.changed.connect(self._load_completed_visits)
        filter_row.addWidget(self.completed_period)
        filter_row.addStretch()
        self.completed_count_label = QLabel("")
        self.completed_count_label.setObjectName("pageSubtitle")
        filter_row.addWidget(self.completed_count_label)
        layout.addLayout(filter_row)

        self.completed_table = QTableWidget(0, 6)
        self.completed_table.setHorizontalHeaderLabels(
            ["Дата и время", "Пациент", "Врач", "Услуга", "Статус", "Рекомендация"]
        )
        configure_table(self.completed_table)
        self.completed_table.setMinimumHeight(420)
        self.completed_table.cellDoubleClicked.connect(
            lambda r, c: self._show_completed_detail(r)
        )
        self.completed_table.itemSelectionChanged.connect(
            self._update_pending_buttons
        )

        # Предупреждение: записи «Требует проверки» у удалённых врачей —
        # отметить их больше некому, решение принимает администратор.
        self.orphan_pending_label = QLabel()
        self.orphan_pending_label.setWordWrap(True)
        self.orphan_pending_label.setStyleSheet(
            "color: #b58a32; font-weight: 600;"
        )
        self.orphan_pending_label.hide()
        layout.addWidget(self.orphan_pending_label)

        layout.addWidget(self.completed_table)

        btn_row = QHBoxLayout()
        self.pending_done_btn = QPushButton("Подтвердить приём")
        self.pending_done_btn.clicked.connect(
            lambda: self._admin_resolve_pending("Выполнена")
        )
        self.pending_noshow_btn = QPushButton("Отметить неявку")
        self.pending_noshow_btn.setObjectName("secondaryButton")
        self.pending_noshow_btn.clicked.connect(
            lambda: self._admin_resolve_pending("Неявка")
        )
        self.pending_delete_btn = QPushButton("Удалить запись")
        self.pending_delete_btn.setObjectName("dangerButton")
        self.pending_delete_btn.clicked.connect(self._admin_delete_pending)
        for b in (self.pending_done_btn, self.pending_noshow_btn,
                  self.pending_delete_btn):
            b.setCursor(Qt.PointingHandCursor)
            b.setEnabled(False)
            btn_row.addWidget(b)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        hint = QLabel(
            "Двойной клик по строке — открыть детали и рекомендацию.\n"
            "Кнопки решения доступны для записей «Требует проверки» "
            "у удалённых врачей."
        )
        hint.setObjectName("pageSubtitle")
        layout.addWidget(hint)

        self._load_completed_visits()
        return page

    def _selected_orphan_pending(self):
        """Выбранная запись «Требует проверки» у удалённого врача
        или None, если выбрано что-то другое."""
        row = self.completed_table.currentRow()
        if row < 0 or not self.completed_table.selectedItems():
            return None
        status_item = self.completed_table.item(row, 4)
        dentist_item = self.completed_table.item(row, 2)
        if status_item is None or dentist_item is None:
            return None
        if status_item.text() != "Требует проверки":
            return None
        if not dentist_item.data(1000):      # врач не удалён — решает он сам
            return None
        return {
            "id": status_item.data(1000),
            "when": self.completed_table.item(row, 0).text(),
            "patient": self.completed_table.item(row, 1).text(),
            "dentist": dentist_item.text(),
            "service": self.completed_table.item(row, 3).text(),
        }

    def _update_pending_buttons(self):
        enabled = self._selected_orphan_pending() is not None
        for b in (self.pending_done_btn, self.pending_noshow_btn,
                  self.pending_delete_btn):
            b.setEnabled(enabled)

    def _admin_resolve_pending(self, new_status_name):
        appt = self._selected_orphan_pending()
        if appt is None:
            show_warning(
                self,
                "Выберите запись со статусом «Требует проверки» у удалённого врача."
            )
            return

        action = ("подтвердить, что приём состоялся"
                  if new_status_name == "Выполнена"
                  else "отметить неявку пациента")
        if not show_confirm(
            self,
            f"Врач удалён, поэтому исход приёма отмечает администратор.\n\n"
            f"Пациент: {appt['patient']}\n"
            f"Врач: {appt['dentist']}\n"
            f"Услуга: {appt['service']}\n"
            f"Дата и время: {appt['when']}\n\n"
            f"Действительно {action}?"
        ):
            return

        # Меняем статус, только если запись всё ещё ждёт решения.
        updated = run_query(
            """UPDATE appointments
               SET status_id = (SELECT id FROM appointment_statuses
                                WHERE name = %s)
               WHERE id = %s
                 AND status_id = (SELECT id FROM appointment_statuses
                                  WHERE name = 'Требует проверки')
               RETURNING id""",
            (new_status_name, appt["id"]),
            fetch=True, commit=True,
        )
        if not updated:
            show_warning(self, "Статус записи уже изменился. Список обновлён.")
        else:
            show_info(self, f"Статус записи изменён на «{new_status_name}».")
        self._load_completed_visits()

    def _admin_delete_pending(self):
        appt = self._selected_orphan_pending()
        if appt is None:
            show_warning(
                self,
                "Выберите запись со статусом «Требует проверки» у удалённого врача."
            )
            return

        if not show_confirm(
            self,
            f"Удалить запись без возможности восстановления?\n\n"
            f"Пациент: {appt['patient']}\n"
            f"Врач: {appt['dentist']}\n"
            f"Услуга: {appt['service']}\n"
            f"Дата и время: {appt['when']}\n\n"
            f"Запись исчезнет из истории пациента и не попадёт в отчёты."
        ):
            return

        # Одним запросом: удаляем запись (связи с слотами удалятся каскадом)
        # и освобождаем её слоты. Все части CTE видят данные до удаления,
        # поэтому список слотов берётся корректно.
        deleted = run_query(
            """WITH del AS (
                   DELETE FROM appointments
                   WHERE id = %s
                     AND status_id = (SELECT id FROM appointment_statuses
                                      WHERE name = 'Требует проверки')
                   RETURNING id
               ),
               freed AS (
                   UPDATE timeslots
                   SET status = 'свободен'
                   WHERE id IN (SELECT aps.slot_id
                                FROM appointment_slots aps
                                JOIN del ON del.id = aps.appointment_id)
                   RETURNING id
               )
               SELECT id FROM del""",
            (appt["id"],),
            fetch=True, commit=True,
        )
        if not deleted:
            show_warning(self, "Статус записи уже изменился. Список обновлён.")
        else:
            show_info(self, "Запись удалена.")
        self._load_completed_visits()

    def _load_completed_visits(self):
        status_id = self.completed_status_filter.currentData()

        if status_id is None:
            where = ["st.name IN ('Выполнена', 'Неявка', 'Отменена', "
                     "'Требует проверки')"]
            params = []
        else:
            where = ["a.status_id = %s"]
            params = [status_id]

        # период: по дате приёма
        start, end = self.completed_period.bounds()
        if start is not None:
            where.append("t.slot_date >= %s")
            where.append("t.slot_date <= %s")
            params += [start, end]
        where_sql = " AND ".join(where)

        rows = run_query(
            f"""SELECT a.id, p.full_name AS patient, d.full_name AS dentist,
                       d.employee_number AS dentist_emp,
                       d.is_deleted AS dentist_deleted,
                       a.cancelled_by_admin_id,
                       s.name AS service, st.name AS status,
                       a.price_at_moment, a.recommendation_text,
                       t.slot_date, t.start_time
                FROM appointments a
                JOIN patients p ON p.id = a.patient_id
                JOIN dentists d ON d.id = a.dentist_id
                JOIN services s ON s.id = a.service_id
                JOIN timeslots t ON t.id = a.slot_id
                JOIN appointment_statuses st ON st.id = a.status_id
                WHERE {where_sql}
                ORDER BY t.slot_date DESC, t.start_time DESC""",
            tuple(params),
        )
        # поиск врача на лету — поверх статуса и периода
        query = _norm(self.completed_search.text())
        if query:
            rows = [r for r in rows if _dentist_matches(query, r)]
        self.completed_count_label.setText(
            f"Найдено: {len(rows)} · {self.completed_period.description()}")
        self.completed_table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            self.completed_table.setItem(
                row, 0, QTableWidgetItem(fmt_dt(r["slot_date"], r["start_time"]))
            )
            self.completed_table.setItem(row, 1, QTableWidgetItem(r["patient"]))
            dentist_item = QTableWidgetItem(r["dentist"])
            # признак «врач удалён» — для кнопок решения по записи
            dentist_item.setData(1000, bool(r["dentist_deleted"]))
            self.completed_table.setItem(row, 2, dentist_item)
            self.completed_table.setItem(row, 3, QTableWidgetItem(r["service"]))

            by_admin = bool(r["cancelled_by_admin_id"])
            status_item = QTableWidgetItem(
                ADMIN_CANCEL_TEXT if r["status"] == "Отменена" and by_admin
                else r["status"]
            )
            status_item.setData(1000, r["id"])
            status_item.setIcon(status_icon(r["status"], by_admin))
            if r["status"] == "Отменена" and by_admin:
                status_item.setForeground(QColor("#d1453c"))
            elif r["status"] == "Выполнена":
                status_item.setForeground(QColor("#2f9e64"))
            elif r["status"] == "Неявка":
                status_item.setForeground(QColor("#d1453c"))
            elif r["status"] == "Отменена":
                status_item.setForeground(QColor("#6b7a72"))
            elif r["status"] == "Требует проверки":
                status_item.setForeground(QColor("#b58a32"))
            f = QFont(); f.setBold(True)
            status_item.setFont(f)
            self.completed_table.setItem(row, 4, status_item)

            rec = r["recommendation_text"] or ""
            display = rec if len(rec) <= 80 else rec[:77] + "…"
            rec_item = QTableWidgetItem(display)
            rec_item.setData(1000, rec)
            self.completed_table.setItem(row, 5, rec_item)

        orphan_cnt = run_query(
            """SELECT COUNT(*) AS cnt
               FROM appointments a
               JOIN dentists d ON d.id = a.dentist_id
               JOIN appointment_statuses st ON st.id = a.status_id
               WHERE st.name = 'Требует проверки' AND d.is_deleted = TRUE"""
        )[0]["cnt"]
        if orphan_cnt:
            self.orphan_pending_label.setText(
                f"⚠ Записей «Требует проверки» у удалённых врачей: {orphan_cnt}. "
                f"Отметить их некому — подтвердите приём, отметьте неявку "
                f"или удалите запись."
            )
            self.orphan_pending_label.show()
        else:
            self.orphan_pending_label.hide()
        self._update_pending_buttons()

    def _show_completed_detail(self, row_index):
        status_item = self.completed_table.item(row_index, 4)
        if status_item is None:
            return
        appointment_id = status_item.data(1000)
        rows = run_query(
            """SELECT a.id, p.full_name AS patient, p.phone,
                      d.full_name AS dentist, s.name AS service,
                      st.name AS status, a.price_at_moment,
                      a.recommendation_text, a.cancelled_by_admin_id,
                      adm.full_name AS cancelled_by_admin_name,
                      t.slot_date, t.start_time
               FROM appointments a
               JOIN patients p ON p.id = a.patient_id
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
        fields = [
            ("Пациент", r["patient"]),
            ("Телефон", r["phone"] or "—"),
            ("Врач", r["dentist"]),
            ("Услуга", r["service"]),
            ("Стоимость", fmt_money(r["price_at_moment"])),
            ("Дата и время", fmt_dt(r["slot_date"], r["start_time"])),
            ("Статус", status_chip(
                r["status"], by_admin=bool(r["cancelled_by_admin_id"])
            )),
        ]
        # кто из администраторов отменил запись
        if r["cancelled_by_admin_id"]:
            fields.append(("Отменил", r["cancelled_by_admin_name"]
                           or "Администратор"))
        DetailDialog(
            "Детали посещения",
            fields=fields,
            body=r["recommendation_text"] if r["recommendation_text"] else None,
            body_title="Рекомендация врача",
            parent=self,
        ).exec_()

    # ================= ПРЕДСТОЯЩИЕ ПОСЕЩЕНИЯ =================
    def _build_upcoming_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Предстоящие посещения",
            "Все записи со статусом «Ожидает»"
        ))

        self.upcoming_count_label = QLabel("")
        self.upcoming_count_label.setObjectName("pageSubtitle")
        self.upcoming_search = self._make_dentist_search_row(
            layout, self._load_upcoming_visits, self.upcoming_count_label)

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("Период:"))
        self.upcoming_period_filter = QComboBox()
        self.upcoming_period_filter.addItems(
            ["Сегодня", "Неделя", "2 недели", "Месяц", "Все будущие"]
        )
        self.upcoming_period_filter.currentIndexChanged.connect(
            self._load_upcoming_visits
        )
        filter_row.addWidget(self.upcoming_period_filter)
        filter_row.addStretch()
        layout.addLayout(filter_row)

        self.upcoming_all_table = QTableWidget(0, 6)
        self.upcoming_all_table.setHorizontalHeaderLabels(
            ["Дата и время", "Пациент", "Врач", "Услуга", "Телефон", "id"]
        )
        self.upcoming_all_table.setColumnHidden(5, True)
        configure_table(self.upcoming_all_table)
        self.upcoming_all_table.setMinimumHeight(420)
        # Пустой экран (как у врача): показывается, когда на выбранный
        # период нет ни одной записи
        self._upcoming_empty = attach_empty_state(
            self.upcoming_all_table, "clock", "Предстоящих приёмов нет"
        )
        layout.addWidget(self.upcoming_all_table)

        btn_row = QHBoxLayout()
        cancel_appt_btn = QPushButton("Отменить выбранную запись")
        cancel_appt_btn.setObjectName("dangerButton")
        cancel_appt_btn.clicked.connect(self._admin_cancel_appointment)
        btn_row.addWidget(cancel_appt_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        hint = QLabel("Выберите запись в таблице и нажмите «Отменить выбранную запись».")
        hint.setObjectName("pageSubtitle")
        layout.addWidget(hint)

        self._load_upcoming_visits()
        return page

    def _admin_cancel_appointment(self):
        row = self.upcoming_all_table.currentRow()
        if row < 0:
            show_warning(self, "Выберите запись в таблице.")
            return

        appointment_id = int(self.upcoming_all_table.item(row, 5).text())
        patient = self.upcoming_all_table.item(row, 1).text()
        dentist = self.upcoming_all_table.item(row, 2).text()
        service = self.upcoming_all_table.item(row, 3).text()
        when = self.upcoming_all_table.item(row, 0).text()

        if not show_confirm(
            self,
            f"Отменить запись?\n\n"
            f"Пациент: {patient}\n"
            f"Врач: {dentist}\n"
            f"Услуга: {service}\n"
            f"Дата и время: {when}\n\n"
            f"Пациент получит уведомление об отмене."
        ):
            return

        if not cancel_appointment(appointment_id, admin_id=self.admin["id"]):
            show_warning(
                self,
                "Запись уже нельзя отменить — её статус изменился "
                "(например, пациент отменил её сам)."
            )
            self._load_upcoming_visits()
            return

        show_info(self, "Запись отменена. Пациент увидит уведомление в личном кабинете.")
        self._load_upcoming_visits()
        self._reload_admin_schedule()

    def _load_upcoming_visits(self):
        period = self.upcoming_period_filter.currentText()

        if period == "Сегодня":
            where_date = "t.slot_date = CURRENT_DATE"
        elif period == "Неделя":
            where_date = "t.slot_date BETWEEN CURRENT_DATE AND CURRENT_DATE + 7"
        elif period == "2 недели":
            where_date = "t.slot_date BETWEEN CURRENT_DATE AND CURRENT_DATE + 14"
        elif period == "Месяц":
            where_date = "t.slot_date BETWEEN CURRENT_DATE AND CURRENT_DATE + 30"
        else:
            where_date = "t.slot_date >= CURRENT_DATE"

        rows = run_query(
            f"""SELECT a.id, p.full_name AS patient, p.phone,
                       d.full_name AS dentist, d.employee_number AS dentist_emp,
                       s.name AS service,
                       t.slot_date, t.start_time
                FROM appointments a
                JOIN patients p ON p.id = a.patient_id
                JOIN dentists d ON d.id = a.dentist_id
                JOIN services s ON s.id = a.service_id
                JOIN timeslots t ON t.id = a.slot_id
                JOIN appointment_statuses st ON st.id = a.status_id
                WHERE st.name = 'Ожидает'
                  AND {where_date}
                ORDER BY t.slot_date, t.start_time""",
            (),
        )
        # поиск врача на лету — поверх выбранного периода
        query = _norm(self.upcoming_search.text())
        if query:
            rows = [r for r in rows if _dentist_matches(query, r)]
            self._upcoming_empty.set_text(
                "Ничего не найдено",
                "Измените запрос или выберите другой период.")
        else:
            self._upcoming_empty.set_text("Предстоящих приёмов нет")
        self.upcoming_count_label.setText(f"Найдено: {len(rows)}")
        self.upcoming_all_table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            self.upcoming_all_table.setItem(
                row, 0, QTableWidgetItem(fmt_dt(r["slot_date"], r["start_time"]))
            )
            self.upcoming_all_table.setItem(row, 1, QTableWidgetItem(r["patient"]))
            self.upcoming_all_table.setItem(row, 2, QTableWidgetItem(r["dentist"]))
            self.upcoming_all_table.setItem(row, 3, QTableWidgetItem(r["service"]))
            self.upcoming_all_table.setItem(row, 4, QTableWidgetItem(r["phone"] or ""))
            self.upcoming_all_table.setItem(row, 5, QTableWidgetItem(str(r["id"])))

    # ================= РАСПИСАНИЕ =================
    def _build_schedule_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Расписание врачей",
            "Показаны все слоты врача из базы (08:00–20:00); «Время приёма "
            "с / до» — для генерации новой сетки"
        ))

        ctrl_card = QFrame()
        ctrl_card.setObjectName("card")
        ctrl_layout = QVBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(20, 14, 20, 14)
        ctrl_layout.setSpacing(12)

        self.sched_dentist_combo = QComboBox()
        self.sched_dentist_combo.setMinimumWidth(260)
        self.sched_dentist_combo.currentIndexChanged.connect(self._reload_admin_schedule)

        # Период: готовые варианты (сегодня … 4 недели) или свой «с … по»
        self.period_selector = PeriodSelector(default_index=1)
        self.period_selector.changed.connect(self._reload_admin_schedule)

        self.start_time = QTimeEdit(QTime(9, 0))
        self.start_time.setDisplayFormat("HH:mm")
        self.end_time = QTimeEdit(QTime(18, 0))
        self.end_time.setDisplayFormat("HH:mm")
        # Рабочие часы клиники: генерировать слоты можно только в них
        for te in (self.start_time, self.end_time):
            te.setMinimumTime(QTime.fromString(WORK_DAY_START, "HH:mm"))
            te.setMaximumTime(QTime.fromString(WORK_DAY_END, "HH:mm"))

        generate_btn = QPushButton("Сгенерировать сетку")
        generate_btn.clicked.connect(self._generate_admin_slots)

        row1 = QHBoxLayout()
        row1.setSpacing(10)
        row1.addWidget(QLabel("Врач:"))
        row1.addWidget(self.sched_dentist_combo)
        row1.addSpacing(12)
        row1.addWidget(QLabel("Период:"))
        row1.addWidget(self.period_selector)
        row1.addSpacing(12)
        # поиск врача на лету: сужает список врачей слева
        self.sched_search = make_search_input("Поиск врача по ФИО…")
        self.sched_search.setMinimumWidth(240)
        debounce_search(self.sched_search, self._filter_schedule_dentists)
        row1.addWidget(self.sched_search, stretch=1)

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

        # Подсказка-предупреждение, если у врача нет слотов на выбранный период
        self.empty_hint = QLabel("")
        self.empty_hint.setObjectName("notification")
        self.empty_hint.hide()
        layout.addWidget(self.empty_hint)

        self.admin_schedule_table = QTableWidget()
        configure_schedule_grid(self.admin_schedule_table)
        self.admin_schedule_table.setMinimumHeight(520)
        self.admin_schedule_table.cellClicked.connect(self._on_admin_cell_clicked)
        layout.addWidget(self.admin_schedule_table)

        hint = QLabel(
            "Клик по свободной ячейке в будущем — удалить этот блок слотов. "
            "Клик по занятой — посмотреть детали."
        )
        hint.setObjectName("pageSubtitle")
        layout.addWidget(hint)

        self._load_dentist_list_for_schedule()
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

    def _load_dentist_list_for_schedule(self):
        self._sched_dentists = run_query(
            "SELECT id, full_name, employee_number FROM dentists "
            "WHERE is_deleted=FALSE ORDER BY full_name, id"
        )
        self._filter_schedule_dentists(force_reload=True)

    def _filter_schedule_dentists(self, force_reload=False):
        """Список врачей слева сужается по ФИО из поиска; выбранный врач
        сохраняется, если подходит под запрос, иначе берётся первый найденный."""
        query = _norm(self.sched_search.text())
        keep = self.sched_dentist_combo.currentData()
        self.sched_dentist_combo.blockSignals(True)
        self.sched_dentist_combo.clear()
        for d in self._sched_dentists:
            if _name_matches(query, d["full_name"], d["employee_number"]):
                self.sched_dentist_combo.addItem(d["full_name"], d["id"])
        idx = self.sched_dentist_combo.findData(keep)
        self.sched_dentist_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.sched_dentist_combo.blockSignals(False)

        current = self.sched_dentist_combo.currentData()
        if current is None:
            self.admin_schedule_table.setRowCount(0)
            self.admin_schedule_table.setColumnCount(0)
            self.empty_hint.setText("Врач не найден. Измените запрос.")
            self.empty_hint.show()
        elif force_reload or current != keep:
            self._reload_admin_schedule()

    def _period_days(self):
        return self.period_selector.date_range()[1]

    def _generate_admin_slots(self):
        dentist_id = self.sched_dentist_combo.currentData()
        if dentist_id is None:
            show_warning(self, "Выберите врача.")
            return
        period_start, days = self.period_selector.date_range()
        start_str = self.start_time.time().toString("HH:mm")
        end_str = self.end_time.time().toString("HH:mm")
        today = period_start  # первый день выбранного периода

        if self.start_time.time() >= self.end_time.time():
            show_warning(self, "Время начала должно быть раньше времени окончания.")
            return

        created = generate_slots_batch(
            dentist_id, today, days, start_str, end_str, skip_weekends=False
        )
        show_info(self, f"Создано новых слотов: {created}")
        self._reload_admin_schedule()

    def _reload_admin_schedule(self):
        dentist_id = self.sched_dentist_combo.currentData()
        if dentist_id is None:
            return
        period_start, days = self.period_selector.date_range()
        # Текст показываем только на период ≤ 1 недели.
        # На больших периодах — только цвет.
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
                      p.full_name AS patient
               FROM timeslots t
               LEFT JOIN appointment_slots aps ON aps.slot_id = t.id
               LEFT JOIN appointments a ON a.id = aps.appointment_id
               LEFT JOIN patients p ON p.id = a.patient_id
               WHERE t.dentist_id=%s AND t.slot_date BETWEEN %s AND %s
               ORDER BY t.slot_date, t.start_time""",
            (dentist_id, min_d, max_d),
        )

        # Строки сетки — по фактическим слотам из БД (в рабочих часах),
        # а не только по полям «С / До», которые задают время генерации.
        start_min, end_min = visible_minutes_range(slots, start_min, end_min)
        rows_30 = []
        cur = start_min
        while cur + 30 <= end_min:
            rows_30.append(cur)
            cur += 30

        # Подсказка, если слотов нет вообще
        if not slots:
            self.empty_hint.setText(
                "⚠ У этого врача нет слотов на выбранный период. "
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

        self.admin_schedule_table.clear()
        self.admin_schedule_table.setRowCount(len(rows_30))
        self.admin_schedule_table.setColumnCount(len(dates) + 1)

        headers = ["Время"] + [
            f"{fmt_weekday_short(d)}\n{d.strftime('%d.%m')}" for d in dates
        ]
        self.admin_schedule_table.setHorizontalHeaderLabels(headers)
        self.admin_schedule_table.verticalHeader().setVisible(False)
        self.admin_schedule_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeToContents
        )
        for c in range(1, len(dates) + 1):
            self.admin_schedule_table.horizontalHeader().setSectionResizeMode(
                c, QHeaderView.Stretch
            )

        now = datetime.now()
        today_date = now.date()

        for r_idx, m in enumerate(rows_30):
            hh = m // 60; mm = m % 60
            time_str = f"{hh:02d}:{mm:02d}"

            time_item = QTableWidgetItem(time_str)
            time_item.setData(Qt.BackgroundRole, QBrush(QColor(BG_CARD)))
            f = QFont(); f.setBold(True)
            time_item.setFont(f)
            time_item.setTextAlignment(Qt.AlignCenter)
            self.admin_schedule_table.setItem(r_idx, 0, time_item)

            for c_idx, d in enumerate(dates):
                slot1 = slot_map.get((d, m))
                slot2 = slot_map.get((d, m + 15))
                text, bg, appt_id = self._describe_cell(
                    d, m, today_date, now, slot1, slot2, show_text
                )
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                # Фон выставляем ВСЕГДА — теперь стиль его не затирает.
                item.setData(Qt.BackgroundRole, QBrush(QColor(bg)))
                if appt_id is not None:
                    item.setData(1000, appt_id)
                self.admin_schedule_table.setItem(r_idx, c_idx + 1, item)

    def _describe_cell(self, d, m, today_date, now, slot1, slot2,
                        show_text=True):
        """Возвращает (text, bg_color, appointment_id).
        Если show_text=False — text пустой, но bg_color всё равно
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
                text = self._short_name(busy.get("patient")) if show_text else ""
                return (text, STATUS_BUSY, busy.get("appointment_id"))
            return ("—" if show_text else "", STATUS_PAST, None)
        if busy:
            text = self._short_name(busy.get("patient")) if show_text else ""
            return (text, STATUS_BUSY, busy.get("appointment_id"))
        return ("Свободно" if show_text else "", STATUS_FREE, None)

    @staticmethod
    def _short_name(name):
        if not name:
            return "Занято"
        parts = name.split()
        if len(parts) >= 2:
            return " ".join(p[0] + "." for p in parts[1:]) + " " + parts[0]
        return name

    def _on_admin_cell_clicked(self, row, col):
        if col == 0:
            return
        item = self.admin_schedule_table.item(row, col)
        if item is None:
            return
        bg = item.background().color().name()
        if bg.lower() == STATUS_BUSY.lower():
            self._show_appointment_details(item.data(1000))
        elif bg.lower() == STATUS_FREE.lower():
            self._admin_offer_delete(row, col)

    def _show_appointment_details(self, appointment_id):
        if not appointment_id:
            return
        rows = run_query(
            """SELECT a.id, p.full_name AS patient, p.phone, s.name AS service,
                      st.name AS status, a.price_at_moment,
                      a.recommendation_text,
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
                ("Стоимость", fmt_money(r["price_at_moment"])),
                ("Дата", fmt_date(r["slot_date"])),
                ("Начало", fmt_time(r["start_time"])),
                ("Статус", status_chip(r["status"])),
            ],
            body=r["recommendation_text"] if r["recommendation_text"] else None,
            body_title="Рекомендация врача",
            parent=self,
        ).exec_()

    def _admin_offer_delete(self, row, col):
        dentist_id = self.sched_dentist_combo.currentData()
        date_col = col - 1
        period_start, days = self.period_selector.date_range()
        today = period_start  # первый день выбранного периода
        dates = [today + timedelta(days=i) for i in range(days)]
        d = dates[date_col]
        time_item = self.admin_schedule_table.item(row, 0)
        hh, mm = map(int, time_item.text().split(":"))

        second = (datetime(2000, 1, 1, hh, mm)
                  + timedelta(minutes=15)).strftime("%H:%M")
        slots, deletable, has_busy, has_referenced = find_deletable_free_slots(
            dentist_id, d, (f"{hh:02d}:{mm:02d}", second)
        )
        if not slots or has_busy:
            show_warning(self, "Свободные слоты не найдены или один из них занят.")
            return
        if not deletable:
            show_warning(
                self,
                "Эти слоты связаны с историей отменённой записи, поэтому "
                "удалить их нельзя. Они остаются доступными для записи."
            )
            return
        if not show_confirm(self, f"Удалить свободные слоты в {time_item.text()}?"):
            return
        for s in deletable:
            run_query("DELETE FROM timeslots WHERE id=%s", (s["id"],),
                      fetch=False, commit=True)
        if has_referenced:
            show_info(self, "Часть слотов связана с историей отменённой "
                            "записи и оставлена в расписании.")
        self._reload_admin_schedule()

    # ================= ОТЧЁТЫ =================
    def _build_reports_page(self):
        page, layout = make_page_container()
        layout.addWidget(self._title(
            "Отчёты",
            "Аналитика по доходу, услугам и загрузке врачей"
        ))

        card = QFrame()
        card.setObjectName("card")
        card_layout = QHBoxLayout(card)
        card_layout.setContentsMargins(20, 14, 20, 14)
        card_layout.setSpacing(10)

        self.date_from = QDateEdit(calendarPopup=True)
        self.date_from.setDisplayFormat("dd.MM.yyyy")
        self.date_from.setDate(QDate.currentDate().addMonths(-1))
        self.date_to = QDateEdit(calendarPopup=True)
        self.date_to.setDisplayFormat("dd.MM.yyyy")
        self.date_to.setDate(QDate.currentDate())

        card_layout.addWidget(QLabel("Период с:"))
        card_layout.addWidget(self.date_from)
        card_layout.addWidget(QLabel("по:"))
        card_layout.addWidget(self.date_to)
        card_layout.addStretch()
        layout.addWidget(card)

        btn_row = QHBoxLayout()
        revenue_btn = QPushButton("Доход за период")
        revenue_btn.setObjectName("secondaryButton")
        revenue_btn.clicked.connect(self._show_revenue_report)
        popular_btn = QPushButton("Популярные услуги")
        popular_btn.setObjectName("secondaryButton")
        popular_btn.clicked.connect(self._show_popular_services_report)
        load_btn = QPushButton("Загрузка врачей")
        load_btn.setObjectName("secondaryButton")
        load_btn.clicked.connect(self._show_dentist_load_report)
        pdf_btn = QPushButton("Экспорт в PDF")
        pdf_btn.setObjectName("secondaryButton")
        pdf_btn.clicked.connect(self._export_report_to_pdf)
        # Кнопки отчётов: зелёной подсвечивается та, что показана сейчас
        self.report_buttons = {
            "revenue": revenue_btn,
            "popular": popular_btn,
            "load": load_btn,
        }
        for b in (revenue_btn, popular_btn, load_btn, pdf_btn):
            btn_row.addWidget(b)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        # Сначала аналитика и графики (перестраиваются при смене периода)
        self.chart_panel = ReportDashboard()
        layout.addWidget(self.chart_panel)

        # Затем подробные данные отчёта — таблица
        layout.addWidget(self._divider())
        layout.addWidget(self._subtitle("Подробные данные отчёта"))

        self.total_label = QLabel("")
        self.total_label.setObjectName("pageSubtitle")
        layout.addWidget(self.total_label)

        self.report_table = QTableWidget(0, 3)
        configure_table(self.report_table)
        self.report_table.setMinimumHeight(380)
        self.report_table.cellClicked.connect(self._on_report_row_clicked)
        layout.addWidget(self.report_table)

        self._current_report = None
        self._report_runner = None      # какой отчёт показан сейчас
        self.date_from.dateChanged.connect(self._on_report_period_changed)
        self.date_to.dateChanged.connect(self._on_report_period_changed)
        return page

    def _set_active_report(self, kind):
        """Зелёным подсвечивается кнопка выбранного отчёта,
        остальные становятся обычными (белыми)."""
        for key, btn in self.report_buttons.items():
            btn.setObjectName("" if key == kind else "secondaryButton")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.update()

    def _on_report_row_clicked(self, row, _col):
        """Клик по строке таблицы выбирает услугу/врача в графиках."""
        item = self.report_table.item(row, 0)
        if item is not None:
            self.chart_panel.select_item(item.text())

    def _on_report_period_changed(self, *_):
        """Смена периода: если отчёт уже открыт — пересобираем таблицу
        и график за новый период (без предупреждений при неверных датах)."""
        if self._report_runner is None:
            return
        date_from, date_to = self._period()
        if date_from > date_to:
            self.chart_panel.show_message(
                "Дата «с» не может быть позже даты «по» — "
                "исправьте период, чтобы построить график."
            )
            return
        self._report_runner()

    def _draw_report_chart(self, kind, rows):
        """Строит аналитику и графики над таблицей отчёта.
        На таблицу и PDF-отчёты не влияет."""
        if not rows:
            self.chart_panel.show_message(
                "ℹ За выбранный период нет завершённых приёмов — "
                "графики не строятся."
            )
            return
        try:
            self._build_report_dashboard(kind)
        except Exception as e:      # график не должен ломать сам отчёт
            self.chart_panel.show_message(
                f"Не удалось построить графики: {e}"
            )

    def _build_report_dashboard(self, kind):
        date_from, date_to = self._period()
        # Одна выборка: завершённые приёмы по дням в разрезе услуг и врачей.
        # Из неё считаются все показатели и ряды для графиков.
        raw = run_query(
            """SELECT t.slot_date AS day,
                      s.id AS sid, s.name AS service,
                      d.id AS did, d.full_name AS doctor,
                      COUNT(*) AS visits,
                      SUM(a.price_at_moment) AS revenue
               FROM appointments a
               JOIN services s ON s.id = a.service_id
               JOIN dentists d ON d.id = a.dentist_id
               JOIN timeslots t ON t.id = a.slot_id
               JOIN appointment_statuses st ON st.id = a.status_id
               WHERE st.name = 'Выполнена'
                 AND t.slot_date BETWEEN %s AND %s
               GROUP BY t.slot_date, s.id, s.name, d.id, d.full_name""",
            (date_from, date_to),
        )

        d_from = datetime.strptime(date_from, "%Y-%m-%d").date()
        d_to = datetime.strptime(date_to, "%Y-%m-%d").date()
        period = f"Период: {self._period_text()}"

        def group(key_fields, field):
            """{ключ: сумма поля} по сырым строкам."""
            out = {}
            for r in raw:
                key = tuple(r[k] for k in key_fields)
                out[key] = out.get(key, 0.0) + float(r[field])
            return out

        def pairs(by_key, names):
            """[(название, значение)] из {(id, название): значение}."""
            return [(key[1], v) for key, v in by_key.items()]

        visits_by_service = group(("sid", "service"), "visits")
        revenue_by_service = group(("sid", "service"), "revenue")
        visits_by_doctor = group(("did", "doctor"), "visits")
        revenue_by_doctor = group(("did", "doctor"), "revenue")

        visits_total = int(sum(visits_by_service.values()))
        revenue_total = sum(revenue_by_service.values())
        avg_check = revenue_total / visits_total if visits_total else 0.0

        def series(field, name_field=None, name=None):
            """Ряд по датам: все приёмы либо только выбранной услуги/врача."""
            by_date = {}
            for r in raw:
                if name_field and r[name_field] != name:
                    continue
                by_date[r["day"]] = by_date.get(r["day"], 0.0) + float(r[field])
            return bucket_series(by_date, d_from, d_to)

        def to_int(v):
            return str(int(v))

        def visits_fmt(v):
            return f"{int(v)} приёмов"

        days_count = max((d_to - d_from).days + 1, 1)

        if kind == "revenue":
            points, step = series("revenue")
            top_key = max(revenue_by_service, key=revenue_by_service.get)
            top_share = revenue_by_service[top_key] / revenue_total * 100
            kpis = [
                ("Доход за период", money_text(revenue_total),
                 "по завершённым приёмам", False, True),
                ("Завершённых приёмов", str(visits_total),
                 f"в среднем {visits_total / days_count:.1f} в день"
                 .replace(".", ","), False, False),
                ("Средний чек", money_text(avg_check),
                 "на один приём", False, False),
                ("Лидер по доходу", top_key[1],
                 f"{pct_text(top_share)} от общего дохода", True, False),
            ]

            def provider(label):
                pts, st = series("revenue", "service", label)
                return dict(
                    title=f"Динамика дохода: {label}",
                    subtitle=f"{period} · {st} · по выбранной услуге",
                    points=pts,
                )

            trend = dict(
                title="Динамика дохода", subtitle=f"{period} · {step}",
                points=points, fmt=money_text, axis_fmt=compact_money,
                integer=False, provider=provider,
            )
            rank = dict(
                title="Доход по услугам",
                subtitle="Нажмите на услугу — график динамики покажет только её",
                items=group_top(pairs(revenue_by_service, None)),
                fmt=money_text,
            )
            share = dict(
                title="Вклад врачей в доход",
                subtitle="Доля каждого врача в общем доходе",
                items=group_top(pairs(revenue_by_doctor, None)),
                fmt=compact_money, caption="доход, руб.",
            )

        elif kind == "popular":
            points, step = series("visits")
            top_key = max(visits_by_service, key=visits_by_service.get)
            top_visits = int(visits_by_service[top_key])
            kpis = [
                ("Завершённых приёмов", str(visits_total),
                 "за выбранный период", False, True),
                ("Услуг оказано", str(len(visits_by_service)),
                 "разных наименований", False, False),
                ("Самая востребованная", top_key[1],
                 f"{top_visits} приёмов", True, False),
                ("Доля лидера", pct_text(top_visits / visits_total * 100),
                 "от всех приёмов", False, False),
            ]

            def provider(label):
                pts, st = series("visits", "service", label)
                return dict(
                    title=f"Динамика приёмов: {label}",
                    subtitle=f"{period} · {st} · по выбранной услуге",
                    points=pts,
                )

            trend = dict(
                title="Динамика приёмов", subtitle=f"{period} · {step}",
                points=points, fmt=visits_fmt, axis_fmt=to_int,
                integer=True, provider=provider,
            )
            rank = dict(
                title="Популярность услуг",
                subtitle="Нажмите на услугу — график динамики покажет только её",
                items=group_top(pairs(visits_by_service, None)),
                fmt=to_int,
            )
            share = dict(
                title="Доля услуг в доходе",
                subtitle="Какую часть выручки приносит каждая услуга",
                items=group_top(pairs(revenue_by_service, None)),
                fmt=compact_money, caption="доход, руб.",
            )

        else:   # load — загрузка врачей
            points, step = series("visits")
            top_key = max(visits_by_doctor, key=visits_by_doctor.get)
            kpis = [
                ("Завершённых приёмов", str(visits_total),
                 "у всех врачей", False, True),
                ("Врачей принимало", str(len(visits_by_doctor)),
                 "с завершёнными приёмами", False, False),
                ("Самый загруженный", top_key[1],
                 f"{int(visits_by_doctor[top_key])} приёмов", True, False),
                ("В среднем на врача",
                 f"{visits_total / len(visits_by_doctor):.1f}"
                 .replace(".", ","), "приёмов за период", False, False),
            ]

            def provider(label):
                pts, st = series("visits", "doctor", label)
                return dict(
                    title=f"Динамика приёмов: {label}",
                    subtitle=f"{period} · {st} · по выбранному врачу",
                    points=pts,
                )

            trend = dict(
                title="Динамика приёмов", subtitle=f"{period} · {step}",
                points=points, fmt=visits_fmt, axis_fmt=to_int,
                integer=True, provider=provider,
            )
            rank = dict(
                title="Загрузка врачей",
                subtitle="Нажмите на врача — график динамики покажет только его",
                items=group_top(pairs(visits_by_doctor, None)),
                fmt=to_int,
            )
            share = dict(
                title="Распределение нагрузки",
                subtitle="Доля каждого врача в общем числе приёмов",
                items=group_top(pairs(visits_by_doctor, None)),
                fmt=to_int, caption="приёмов",
            )

        self.chart_panel.show_report(kpis, trend, rank, share)

    def _period(self):
        return (self.date_from.date().toString("yyyy-MM-dd"),
                self.date_to.date().toString("yyyy-MM-dd"))

    def _period_text(self):
        return (
            f"{self.date_from.date().toString('dd.MM.yyyy')} — "
            f"{self.date_to.date().toString('dd.MM.yyyy')}"
        )

    def _show_revenue_report(self):
        date_from, date_to = self._period()
        if date_from > date_to:
            show_warning(self, "Дата 'с' не может быть позже даты 'по'.")
            return
        self._set_active_report("revenue")
        rows = run_query(
            """SELECT s.name AS service, SUM(a.price_at_moment) AS total
               FROM appointments a
               JOIN services s ON s.id = a.service_id
               JOIN timeslots t ON t.id = a.slot_id
               JOIN appointment_statuses st ON st.id = a.status_id
               WHERE st.name = 'Выполнена'
                 AND t.slot_date BETWEEN %s AND %s
               GROUP BY s.id, s.name
               ORDER BY total DESC""",
            (date_from, date_to),
        )
        self.report_table.setColumnCount(2)
        self.report_table.setHorizontalHeaderLabels(["Услуга", "Доход, руб."])
        self.report_table.setRowCount(len(rows))
        total = 0
        for row, r in enumerate(rows):
            self.report_table.setItem(row, 0, QTableWidgetItem(r["service"]))
            self.report_table.setItem(row, 1, QTableWidgetItem(str(r["total"])))
            total += float(r["total"])
        self.total_label.setText(f"Суммарный доход за период: {total:.2f} руб.")
        self._current_report = {
            "title": "Доход за период",
            "body": html_revenue(rows),
        }
        self._report_runner = self._show_revenue_report
        self._draw_report_chart("revenue", rows)

    def _show_popular_services_report(self):
        date_from, date_to = self._period()
        if date_from > date_to:
            show_warning(self, "Дата 'с' не может быть позже даты 'по'.")
            return
        self._set_active_report("popular")
        rows = run_query(
            """SELECT s.name AS service, COUNT(*) AS cnt
               FROM appointments a
               JOIN services s ON s.id = a.service_id
               JOIN timeslots t ON t.id = a.slot_id
               JOIN appointment_statuses st ON st.id = a.status_id
               WHERE st.name = 'Выполнена'
                 AND t.slot_date BETWEEN %s AND %s
               GROUP BY s.id, s.name
               ORDER BY cnt DESC""",
            (date_from, date_to),
        )
        self.report_table.setColumnCount(2)
        self.report_table.setHorizontalHeaderLabels(["Услуга", "Приёмов"])
        self.report_table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            self.report_table.setItem(row, 0, QTableWidgetItem(r["service"]))
            self.report_table.setItem(row, 1, QTableWidgetItem(str(r["cnt"])))

        if rows:
            top = rows[0]
            self.total_label.setText(
                f"Самая востребованная услуга за период: "
                f"{top['service']} ({top['cnt']} приёмов)"
            )
        else:
            self.total_label.setText("")
        self._current_report = {
            "title": "Популярные услуги",
            "body": html_popular(rows),
        }
        self._report_runner = self._show_popular_services_report
        self._draw_report_chart("popular", rows)

    def _show_dentist_load_report(self):
        date_from, date_to = self._period()
        if date_from > date_to:
            show_warning(self, "Дата 'с' не может быть позже даты 'по'.")
            return
        self._set_active_report("load")
        rows = run_query(
            """SELECT d.full_name AS dentist, COUNT(*) AS cnt
               FROM appointments a
               JOIN dentists d ON d.id = a.dentist_id
               JOIN timeslots t ON t.id = a.slot_id
               JOIN appointment_statuses st ON st.id = a.status_id
               WHERE st.name = 'Выполнена'
                 AND t.slot_date BETWEEN %s AND %s
               GROUP BY d.id, d.full_name
               ORDER BY cnt DESC""",
            (date_from, date_to),
        )
        self.report_table.setColumnCount(2)
        self.report_table.setHorizontalHeaderLabels(
            ["Врач", "Завершённых приёмов"]
        )
        self.report_table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            self.report_table.setItem(row, 0, QTableWidgetItem(r["dentist"]))
            self.report_table.setItem(row, 1, QTableWidgetItem(str(r["cnt"])))

        if rows:
            top = rows[0]
            self.total_label.setText(
                f"Самый загруженный врач за период: "
                f"{top['dentist']} ({top['cnt']} приёмов)"
            )
        else:
            self.total_label.setText("")
        self._current_report = {
            "title": "Загрузка врачей",
            "body": html_load(rows),
        }
        self._report_runner = self._show_dentist_load_report
        self._draw_report_chart("load", rows)

    def _export_report_to_pdf(self):
        options = [
            "Текущий отчёт (что на экране)",
            "Отчёт по доходам",
            "Отчёт по популярным услугам",
            "Отчёт по загрузке врачей",
            "Все три отчёта",
        ]
        choice, ok = QInputDialog.getItem(
            self, "Экспорт в PDF", "Что сохранить:", options, 0, False
        )
        if not ok:
            return

        period_text = self._period_text()
        admin_name = self.admin["full_name"]
        date_from, date_to = self._period()
        if date_from > date_to:
            show_warning(self, "Дата 'с' не может быть позже даты 'по'.")
            return

        if choice == "Текущий отчёт (что на экране)":
            if not self._current_report:
                show_warning(self, "Сначала сформируйте отчёт.")
                return
            html = build_report_html(
                self._current_report["title"], period_text,
                admin_name, self._current_report["body"]
            )
            default = f"report_{datetime.now():%Y%m%d_%H%M}.pdf"
            if export_report_to_pdf(html, default, parent=self):
                show_info(self, "Отчёт сохранён в PDF.")
            return

        reports = []

        if choice in ("Отчёт по доходам", "Все три отчёта"):
            rows = run_query(
                """SELECT s.name AS service, SUM(a.price_at_moment) AS total
                   FROM appointments a
                   JOIN services s ON s.id = a.service_id
                   JOIN timeslots t ON t.id = a.slot_id
                   JOIN appointment_statuses st ON st.id = a.status_id
                   WHERE st.name = 'Выполнена'
                     AND t.slot_date BETWEEN %s AND %s
                   GROUP BY s.id, s.name
                   ORDER BY total DESC""",
                (date_from, date_to),
            )
            reports.append({
                "title": "Доход за период",
                "body": html_revenue(rows),
            })

        if choice in ("Отчёт по популярным услугам", "Все три отчёта"):
            rows = run_query(
                """SELECT s.name AS service, COUNT(*) AS cnt
                   FROM appointments a
                   JOIN services s ON s.id = a.service_id
                   JOIN timeslots t ON t.id = a.slot_id
                   JOIN appointment_statuses st ON st.id = a.status_id
                   WHERE st.name = 'Выполнена'
                     AND t.slot_date BETWEEN %s AND %s
                   GROUP BY s.id, s.name
                   ORDER BY cnt DESC""",
                (date_from, date_to),
            )
            reports.append({
                "title": "Популярные услуги",
                "body": html_popular(rows),
            })

        if choice in ("Отчёт по загрузке врачей", "Все три отчёта"):
            rows = run_query(
                """SELECT d.full_name AS dentist, COUNT(*) AS cnt
                   FROM appointments a
                   JOIN dentists d ON d.id = a.dentist_id
                   JOIN timeslots t ON t.id = a.slot_id
                   JOIN appointment_statuses st ON st.id = a.status_id
                   WHERE st.name = 'Выполнена'
                     AND t.slot_date BETWEEN %s AND %s
                   GROUP BY d.id, d.full_name
                   ORDER BY cnt DESC""",
                (date_from, date_to),
            )
            reports.append({
                "title": "Загрузка врачей",
                "body": html_load(rows),
            })

        if not reports:
            show_warning(self, "Не удалось сформировать ни одного отчёта.")
            return

        if len(reports) == 1:
            html = build_report_html(
                reports[0]["title"], period_text, admin_name, reports[0]["body"]
            )
        else:
            html = build_combined_html(reports, period_text, admin_name)

        default = f"report_{datetime.now():%Y%m%d_%H%M}.pdf"
        if export_report_to_pdf(html, default, parent=self):
            show_info(self, f"Отчётов сохранено в PDF: {len(reports)}.")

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

    def _subtitle(self, text):
        lbl = QLabel(text); lbl.setObjectName("sectionTitle")
        return lbl

    def _divider(self):
        line = QFrame()
        line.setObjectName("divider")
        line.setFrameShape(QFrame.HLine)
        return line