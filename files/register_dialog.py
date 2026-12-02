from datetime import date

from PyQt5.QtWidgets import (
    QDialog, QFormLayout, QLineEdit, QDateEdit, QPushButton,
    QLabel, QVBoxLayout, QHBoxLayout, QFrame, QWidget, QScrollArea,
)
from PyQt5.QtCore import QDate, Qt, QTimer, QRectF
from PyQt5.QtGui import QPainter, QColor
from PyQt5.QtSvg import QSvgWidget
from db import run_query, phone_taken
from security import hash_password, verify_password
from ui_shell import show_info, show_error, BrandBackground
from style import (DANGER, DANGER_SOFT, ACCENT, TEXT_MUTED, WARNING,
                   ACCENT_SOFT, ACCENT_SOFT_2)
from validators import (
    MAX_FULL_NAME, MAX_EMAIL, MAX_ADDRESS, MAX_LOGIN, MIN_PASSWORD,
    MAX_PASSWORD, MIN_BIRTH_DATE,
    validate_name, normalize_name,
    validate_phone, phone_digits, format_phone, normalize_phone,
    validate_email, normalize_email,
    validate_address, normalize_address,
    validate_policy, policy_digits,
    validate_login, validate_password, password_strength,
    validate_birth_date,
)


# ====================================================================
#  Проверка полей «на лету»
# ====================================================================
STATE_NEUTRAL, STATE_ERROR, STATE_OK = "neutral", "error", "ok"
STRENGTH_COLORS = {1: DANGER, 2: "#e07b39", 3: WARNING, 4: ACCENT}


class LiveField:
    """Следит за одним полем формы: пока значение неверно — поле красное,
    а под ним написано, что именно не так. Корректное поле подсвечивается
    зелёным. Пустые необязательные поля остаются нейтральными, а пустые
    обязательные краснеют только после ухода из поля или при отправке."""

    def __init__(self, widget, hint, get_text, check, required=True,
                 changed=(), finished=(), remote=None, ok_text="",
                 style_class="QLineEdit",
                 required_message="Обязательное поле."):
        self.widget = widget
        self.hint = hint
        self.get_text = get_text
        self.check = check
        self.required = required
        self.remote = remote
        self.ok_text = ok_text
        self.style_class = style_class
        self.required_message = required_message
        self.touched = False
        self._state = None
        self._remote_text = None
        self._remote_error = None
        self.current_value = None       # значение, уже лежащее в БД
        self.current_ok_text = ""

        # проверка в базе (логин занят? полис уже есть?) — после паузы
        # в наборе, чтобы не слать запрос на каждую букву
        self._timer = QTimer(widget)
        self._timer.setSingleShot(True)
        self._timer.setInterval(450)
        self._timer.timeout.connect(self._run_remote)

        for sig in changed:
            sig.connect(self._on_changed)
        for sig in finished:
            sig.connect(self._on_finished)
        self._apply(STATE_NEUTRAL)

    def set_current(self, value, ok_text=""):
        """Текущее значение записи (свой номер, свой полис): его не нужно
        проверять на занятость, и пока оно не изменено — «Проверяем…»
        не показывается."""
        self.current_value = value
        self.current_ok_text = ok_text
        self.refresh()

    def _is_current(self, text):
        return self.current_value is not None and text == self.current_value

    # ---- события ----
    def _on_changed(self, *_):
        if self.remote:
            self._timer.start()
        self.refresh()

    def _on_finished(self, *_):
        self.touched = True
        self.refresh()

    def _run_remote(self):
        text = self.get_text()
        if not text.strip() or self.check(text) or self._is_current(text):
            return
        try:
            err = self.remote(text)
        except Exception:
            err = None               # нет связи с БД — решит проверка при отправке
        self._remote_text = text
        self._remote_error = err
        self.refresh()

    # ---- итоговая проверка при отправке формы ----
    def error(self):
        """Текст ошибки или None (проверка в БД выполняется сразу)."""
        text = self.get_text()
        if not text.strip():
            return self.required_message if self.required else None
        err = self.check(text)
        if err:
            return err
        if self.remote and not self._is_current(text):
            try:
                err = self.remote(text)
            except Exception:
                err = None
            self._remote_text = text
            self._remote_error = err
            return err
        return None

    # ---- отображение ----
    def refresh(self, force=False):
        text = self.get_text()
        if not text.strip():
            if self.required and (self.touched or force):
                self._apply(STATE_ERROR, self.required_message)
            else:
                self._apply(STATE_NEUTRAL)
            return
        err = self.check(text)
        if err:
            self._apply(STATE_ERROR, err)
            return
        if self.remote and not self._is_current(text):
            if self._remote_text != text:
                self._apply(STATE_NEUTRAL, "Проверяем…", TEXT_MUTED)
                return
            if self._remote_error:
                self._apply(STATE_ERROR, self._remote_error)
                return
        ok = self.ok_text(text) if callable(self.ok_text) else self.ok_text
        if self._is_current(text) and self.current_ok_text:
            ok = self.current_ok_text
        color = None
        if isinstance(ok, tuple):
            ok, color = ok
        self._apply(STATE_OK, ok, color)

    def _stylesheet(self, state):
        cls = self.style_class
        if state == STATE_ERROR:
            return (
                f"{cls} {{ border: 1px solid {DANGER}; "
                f"background-color: {DANGER_SOFT}; }} "
                f"{cls}:hover {{ border: 1px solid {DANGER}; }} "
                f"{cls}:focus {{ border: 1px solid {DANGER}; }}"
            )
        if state == STATE_OK:
            return (
                f"{cls} {{ border: 1px solid {ACCENT}; }} "
                f"{cls}:hover {{ border: 1px solid {ACCENT}; }}"
            )
        return ""

    def _apply(self, state, message="", color=None):
        if state != self._state:
            self._state = state
            self.widget.setStyleSheet(self._stylesheet(state))
        if color is None:
            color = DANGER if state == STATE_ERROR else (
                ACCENT if state == STATE_OK else TEXT_MUTED)
        self.hint.setText(message)
        self.hint.setStyleSheet(
            f"color: {color}; font-size: 12px; padding-left: 2px; "
            f"background: transparent;"
        )
        self.hint.setVisible(bool(message))


class StrengthBar(QWidget):
    """Четыре сегмента — индикатор надёжности пароля."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._level = 0
        self.setFixedHeight(5)

    def set_level(self, level):
        self._level = level
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        gap = 4.0
        seg = (self.width() - 3 * gap) / 4.0
        p.setPen(Qt.NoPen)
        for i in range(4):
            if i < self._level:
                p.setBrush(QColor(STRENGTH_COLORS[self._level]))
            else:
                p.setBrush(QColor("#e3e9e6"))
            p.drawRoundedRect(QRectF(i * (seg + gap), 0, seg, 5), 2.5, 2.5)
        p.end()


# ====================================================================
#  Диалог регистрации
# ====================================================================
class PatientRegisterDialog(QDialog):
    """Самостоятельная регистрация пациента. Врачей регистрирует только
    администратор — это защищает систему от того, что кто угодно
    выдаст себя за врача и получит доступ к медицинским данным."""

    def __init__(self, admin_mode=False):
        super().__init__()
        # admin_mode: пациента заводит администратор (например, человек
        # пришёл в клинику и ещё не пользуется программой): те же поля и
        # те же проверки, меняются только надписи
        self._admin_mode = admin_mode
        self.setWindowTitle("Добавление пациента" if admin_mode
                            else "Регистрация пациента")
        self.resize(600, 760)
        self._bg = BrandBackground()   # тот же фон, что у окна входа
        self._birth_picked = False     # пользователь выбрал дату рождения
        self._phone_prev = ""
        self._build_ui()

    def paintEvent(self, event):
        self._bg.paint(self)

    # ---------- построение формы ----------
    @staticmethod
    def _section(text):
        lbl = QLabel(text)
        lbl.setObjectName("sectionTitle")
        return lbl

    @staticmethod
    def _label(text):
        lbl = QLabel(text)
        lbl.setStyleSheet("padding-top: 10px;")   # на уровень с полем ввода
        return lbl

    @staticmethod
    def _box(*widgets):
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

    def _build_ui(self):
        # ---------- Шапка диалога ----------
        logo = QSvgWidget("logo.svg")
        logo.setFixedSize(48, 48)
        title = QLabel("Добавление нового пациента" if self._admin_mode
                       else "Регистрация нового пациента")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Поля, отмеченные звёздочкой (*), обязательны. "
                          "Ошибки подсвечиваются сразу при вводе.")
        subtitle.setObjectName("pageSubtitle")
        subtitle.setWordWrap(True)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        head = QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(logo)
        head.addLayout(title_col, stretch=1)

        # ---------- Поля ввода ----------
        self.full_name = QLineEdit()
        self.full_name.setMaxLength(MAX_FULL_NAME)
        self.full_name.setPlaceholderText("Фамилия Имя Отчество")
        self.phone = QLineEdit()
        self.phone.setPlaceholderText("+7-9XX-XXX-XX-XX")
        self.email = QLineEdit()
        self.email.setMaxLength(MAX_EMAIL)
        self.email.setPlaceholderText("name@mail.ru (необязательно)")
        self.birth_date = QDateEdit(calendarPopup=True)
        self.birth_date.setDisplayFormat("dd.MM.yyyy")
        self.birth_date.setDate(QDate(2000, 1, 1))
        self.birth_date.setMinimumDate(
            QDate(MIN_BIRTH_DATE.year, MIN_BIRTH_DATE.month, MIN_BIRTH_DATE.day)
        )
        self.birth_date.setMaximumDate(QDate.currentDate())
        self.address = QLineEdit()
        self.address.setMaxLength(MAX_ADDRESS)
        self.address.setPlaceholderText("Город, улица, дом (необязательно)")
        self.policy_number = QLineEdit()
        self.policy_number.setPlaceholderText("16 цифр")
        self.login = QLineEdit()
        self.login.setMaxLength(MAX_LOGIN)
        self.login.setPlaceholderText("Латиница, цифры, «_» и «-»")
        self.password = QLineEdit()
        self.password.setMaxLength(MAX_PASSWORD)
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText(
            f"От {MIN_PASSWORD} до {MAX_PASSWORD} символов"
        )
        self.password_repeat = QLineEdit()
        self.password_repeat.setMaxLength(MAX_PASSWORD)
        self.password_repeat.setEchoMode(QLineEdit.Password)
        self.strength = StrengthBar()
        self.strength.hide()

        # ---------- Личные данные ----------
        personal = QFrame()
        personal.setObjectName("card")
        pform = QFormLayout(personal)
        pform.setContentsMargins(20, 16, 20, 18)
        pform.setHorizontalSpacing(16)
        pform.setVerticalSpacing(10)
        pform.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        pform.addRow(self._section("Личные данные"))

        box_name, hint_name = self._box(self.full_name)
        box_phone, hint_phone = self._box(self.phone)
        box_email, hint_email = self._box(self.email)
        box_birth, hint_birth = self._box(self.birth_date)
        box_addr, hint_addr = self._box(self.address)
        box_policy, hint_policy = self._box(self.policy_number)
        pform.addRow(self._label("ФИО *"), box_name)
        pform.addRow(self._label("Телефон *"), box_phone)
        pform.addRow(self._label("Email"), box_email)
        pform.addRow(self._label("Дата рождения *"), box_birth)
        pform.addRow(self._label("Адрес"), box_addr)
        pform.addRow(self._label("Полис ОМС/ДМС *"), box_policy)

        # ---------- Учётная запись ----------
        account = QFrame()
        account.setObjectName("card")
        aform = QFormLayout(account)
        aform.setContentsMargins(20, 16, 20, 18)
        aform.setHorizontalSpacing(16)
        aform.setVerticalSpacing(10)
        aform.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        aform.addRow(self._section("Данные для входа"))

        box_login, hint_login = self._box(self.login)
        box_pwd, hint_pwd = self._box(self.password, self.strength)
        box_rep, hint_rep = self._box(self.password_repeat)
        aform.addRow(self._label("Логин *"), box_login)
        aform.addRow(self._label("Пароль *"), box_pwd)
        aform.addRow(self._label("Повтор пароля *"), box_rep)

        # ---------- Проверка «на лету» ----------
        # дата рождения: «выбрана» — как только пользователь её тронул
        self.birth_date.dateChanged.connect(self._on_birth_changed)
        self.birth_date.editingFinished.connect(self._on_birth_changed)

        self.f_name = LiveField(
            self.full_name, hint_name, self.full_name.text, validate_name,
            changed=[self.full_name.textChanged],
            finished=[self.full_name.editingFinished],
            required_message="Введите ФИО.",
        )
        self.f_phone = LiveField(
            self.phone, hint_phone, self.phone.text, validate_phone,
            changed=[self.phone.textChanged],
            finished=[self.phone.editingFinished],
            remote=phone_taken,
            required_message="Введите номер телефона.",
        )
        self.f_email = LiveField(
            self.email, hint_email, self.email.text, validate_email,
            required=False,
            changed=[self.email.textChanged],
            finished=[self.email.editingFinished],
        )
        self.f_birth = LiveField(
            self.birth_date, hint_birth, self._birth_text, self._check_birth,
            changed=[self.birth_date.dateChanged],
            finished=[self.birth_date.editingFinished],
            style_class="QDateEdit",
            required_message="Укажите дату рождения.",
        )
        self.f_address = LiveField(
            self.address, hint_addr, self.address.text, validate_address,
            required=False,
            changed=[self.address.textChanged],
            finished=[self.address.editingFinished],
        )
        self.f_policy = LiveField(
            self.policy_number, hint_policy, self.policy_number.text,
            validate_policy,
            changed=[self.policy_number.textChanged],
            finished=[self.policy_number.editingFinished],
            remote=self._policy_taken,
            ok_text="Номер полиса введён корректно.",
            required_message="Введите номер полиса.",
        )
        self.f_login = LiveField(
            self.login, hint_login, self.login.text, validate_login,
            changed=[self.login.textChanged],
            finished=[self.login.editingFinished],
            remote=self._login_taken,
            ok_text="Логин свободен.",
            required_message="Введите логин.",
        )
        self.f_password = LiveField(
            self.password, hint_pwd, self.password.text,
            lambda t: validate_password(t, self.login.text()),
            changed=[self.password.textChanged],
            finished=[self.password.editingFinished],
            ok_text=self._password_ok_text,
            required_message="Введите пароль.",
        )
        self.f_repeat = LiveField(
            self.password_repeat, hint_rep, self.password_repeat.text,
            self._check_repeat,
            changed=[self.password_repeat.textChanged],
            finished=[self.password_repeat.editingFinished],
            ok_text="Пароли совпадают.",
            required_message="Повторите пароль.",
        )
        self.fields = [
            self.f_name, self.f_phone, self.f_email, self.f_birth,
            self.f_address, self.f_policy, self.f_login, self.f_password,
            self.f_repeat,
        ]

        # маски и очистка ввода
        self.phone.textEdited.connect(self._on_phone_edited)
        self.policy_number.textEdited.connect(self._on_policy_edited)
        self.full_name.editingFinished.connect(self._tidy_name)
        self.email.editingFinished.connect(self._tidy_email)
        self.address.editingFinished.connect(self._tidy_address)

        # зависимости между полями
        self.password.textChanged.connect(self._on_password_changed)
        self.login.textChanged.connect(lambda *_: self.f_password.refresh())

        # ---------- Кнопки ----------
        self.summary = QLabel("")
        self.summary.setStyleSheet(
            f"color: {DANGER}; font-size: 13px; font-weight: 600; "
            f"background: transparent;"
        )
        self.summary.setWordWrap(True)
        self.summary.hide()

        save_btn = QPushButton("Добавить пациента" if self._admin_mode
                               else "Зарегистрироваться")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._register)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("secondaryButton")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)

        btn_row = QHBoxLayout()
        btn_row.addWidget(self.summary, stretch=1)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)

        # карточки лежат в области прокрутки — форма стала выше из-за подсказок
        content = QWidget()
        content.setObjectName("clear")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 6, 0)
        cl.setSpacing(14)
        cl.addWidget(personal)
        cl.addWidget(account)
        cl.addStretch()

        scroll = QScrollArea()
        scroll.setObjectName("clear")
        scroll.viewport().setObjectName("clear")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(content)

        layout = QVBoxLayout()
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)
        layout.addLayout(head)
        layout.addWidget(scroll, stretch=1)
        layout.addLayout(btn_row)
        self.setLayout(layout)

    # ---------- обработчики полей ----------
    def _on_phone_edited(self, text):
        """Маска «+7-900-123-45-67»: буквы отбрасываются, 8 → +7."""
        digits = phone_digits(text)
        # стёрли только разделитель — удаляем и предыдущую цифру,
        # иначе маска вернёт его на место и курсор «застрянет»
        if len(text) < len(self._phone_prev) and \
                digits == phone_digits(self._phone_prev):
            digits = digits[:-1]
        formatted = format_phone(digits)
        self._phone_prev = formatted
        if formatted != text:
            self.phone.setText(formatted)

    def _on_policy_edited(self, text):
        """В поле полиса можно ввести только цифры, не более 16."""
        digits = policy_digits(text)
        if digits != text:
            self.policy_number.setText(digits)

    def _on_password_changed(self, text):
        err = validate_password(text, self.login.text())
        if not text or err:
            self.strength.set_level(0)
            self.strength.setVisible(bool(text))
        else:
            self.strength.set_level(password_strength(text)[0])
            self.strength.show()
        if self.password_repeat.text():
            self.f_repeat.refresh()

    @staticmethod
    def _password_ok_text(text):
        level, label = password_strength(text)
        return f"Надёжность пароля: {label}.", STRENGTH_COLORS[level]

    def _check_repeat(self, text):
        return None if text == self.password.text() else "Пароли не совпадают."

    def _tidy_name(self):
        text = self.full_name.text()
        if text and not validate_name(text):
            self.full_name.setText(normalize_name(text))

    def _tidy_email(self):
        text = self.email.text()
        if text and not validate_email(text):
            self.email.setText(normalize_email(text))

    def _tidy_address(self):
        text = self.address.text()
        if text:
            self.address.setText(normalize_address(text))

    # ---------- дата рождения ----------
    def _on_birth_changed(self, *_):
        self._birth_picked = True

    def _birth_text(self):
        return (self.birth_date.date().toString("yyyy-MM-dd")
                if self._birth_picked else "")

    def _check_birth(self, text):
        y, m, d = (int(x) for x in text.split("-"))
        return validate_birth_date(date(y, m, d))

    # ---------- проверки в базе данных ----------
    @staticmethod
    def _login_taken(login):
        # Логин должен быть уникален среди ВСЕХ ролей (пациенты, врачи,
        # администраторы) без учёта регистра. Иначе пациент мог бы занять
        # логин врача или «admin», и при входе система открыла бы не тот
        # кабинет (сначала проверяются пациенты).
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
    def _policy_taken(policy):
        # Удалённые учётные записи не мешают: человек может
        # зарегистрироваться заново со своим полисом
        rows = run_query(
            """SELECT id FROM patients
               WHERE policy_number=%s AND is_deleted=FALSE""",
            (policy,),
        )
        return ("Пациент с таким полисом ОМС уже зарегистрирован."
                if rows else None)

    # ---------- Основной метод регистрации ----------
    def _register(self):
        first_bad = None
        for f in self.fields:
            f.touched = True
            err = f.error()          # окончательная проверка (в т.ч. в БД)
            f.refresh(force=True)
            if err and first_bad is None:
                first_bad = f
        if first_bad is not None:
            self.summary.setText("Исправьте поля, выделенные красным.")
            self.summary.show()
            first_bad.widget.setFocus()
            return
        self.summary.hide()

        full_name = normalize_name(self.full_name.text())
        phone = normalize_phone(self.phone.text())
        email = normalize_email(self.email.text())
        address = normalize_address(self.address.text())
        policy = policy_digits(self.policy_number.text())
        login = self.login.text()
        password = self.password.text()
        password_hash = hash_password(password)

        try:
            run_query(
                """INSERT INTO patients (full_name, phone, email, birth_date, address,
                                          policy_number, login, password_hash)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (full_name, phone, email or None,
                 self.birth_date.date().toString("yyyy-MM-dd"),
                 address or None, policy, login, password_hash),
                fetch=False, commit=True,
            )
        except Exception as e:
            if getattr(e, "pgcode", None) == "23505":     # нарушение UNIQUE
                self.f_login.refresh(force=True)
                show_error(self, "Такой логин уже занят, выберите другой.")
            else:
                show_error(self, f"Не удалось зарегистрировать пациента:\n{e}")
            return

        if self._admin_mode:
            show_info(self, "Пациент добавлен. Сообщите ему логин и пароль "
                            "для входа в личный кабинет.")
        else:
            show_info(self, "Регистрация прошла успешно, теперь можно войти.")
        self.accept()


# ====================================================================
#  Редактирование данных пациента (администратор или сам пациент)
# ====================================================================
class PatientEditDialog(PatientRegisterDialog):
    """Изменение личных данных пациента: ФИО, телефон, email, дата
    рождения, адрес, полис ОМС. Проверки «на лету» те же, что в форме
    регистрации. Логин здесь не меняется (его меняет администратор),
    пароль меняется отдельным окном.

    Значения, которые не менялись, повторно не проверяются: в базе могут
    лежать данные, введённые до появления нынешних проверок, и открыть
    карточку с красными полями было бы неправильно.
    Номер полиса проверяется на уникальность среди других пациентов."""

    def __init__(self, patient_id, self_mode=False, parent=None):
        QDialog.__init__(self, parent)
        rows = run_query(
            """SELECT full_name, phone, email, birth_date, address,
                      policy_number, login
               FROM patients WHERE id = %s AND is_deleted = FALSE""",
            (patient_id,),
        )
        if not rows:
            raise LookupError("Пациент не найден или уже удалён.")
        r = rows[0]
        self.patient_id = patient_id
        self._self_mode = self_mode
        self._admin_mode = not self_mode
        self.saved_full_name = None
        self._orig = {
            "name": r["full_name"] or "",
            "phone": r["phone"] or "",
            "email": r["email"] or "",
            "birth": (r["birth_date"].strftime("%Y-%m-%d")
                      if r["birth_date"] else ""),
            "address": r["address"] or "",
            "policy": r["policy_number"] or "",
        }
        self._login = r["login"]
        self._birth_picked = bool(r["birth_date"])
        self._phone_prev = self._orig["phone"]
        self._bg = BrandBackground()
        self.setWindowTitle("Изменение данных" if self_mode
                            else "Редактирование пациента")
        self.resize(600, 640)
        self._build_ui()

    # ---------- форма ----------
    def _build_ui(self):
        o = self._orig
        logo = QSvgWidget("logo.svg")
        logo.setFixedSize(48, 48)
        title = QLabel("Изменение личных данных" if self._self_mode
                       else "Редактирование пациента")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Поля, отмеченные звёздочкой (*), обязательны. "
                          "Ошибки подсвечиваются сразу при вводе.")
        subtitle.setObjectName("pageSubtitle")
        subtitle.setWordWrap(True)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        head = QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(logo)
        head.addLayout(title_col, stretch=1)

        self.full_name = QLineEdit(o["name"])
        self.full_name.setMaxLength(MAX_FULL_NAME)
        self.phone = QLineEdit(o["phone"])
        self.phone.setPlaceholderText("+7-9XX-XXX-XX-XX")
        self.email = QLineEdit(o["email"])
        self.email.setMaxLength(MAX_EMAIL)
        self.email.setPlaceholderText("name@mail.ru (необязательно)")
        self.birth_date = QDateEdit(calendarPopup=True)
        self.birth_date.setDisplayFormat("dd.MM.yyyy")
        self.birth_date.setMinimumDate(
            QDate(MIN_BIRTH_DATE.year, MIN_BIRTH_DATE.month, MIN_BIRTH_DATE.day)
        )
        self.birth_date.setMaximumDate(QDate.currentDate())
        if o["birth"]:
            self.birth_date.setDate(QDate.fromString(o["birth"], "yyyy-MM-dd"))
        else:
            self.birth_date.setDate(QDate(2000, 1, 1))
        self.address = QLineEdit(o["address"])
        self.address.setMaxLength(MAX_ADDRESS)
        self.address.setPlaceholderText("Город, улица, дом (необязательно)")
        self.policy_number = QLineEdit(o["policy"])
        self.policy_number.setPlaceholderText("16 цифр")

        personal = QFrame()
        personal.setObjectName("card")
        pform = QFormLayout(personal)
        pform.setContentsMargins(20, 16, 20, 18)
        pform.setHorizontalSpacing(16)
        pform.setVerticalSpacing(10)
        pform.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        pform.addRow(self._section("Личные данные"))

        box_name, hint_name = self._box(self.full_name)
        box_phone, hint_phone = self._box(self.phone)
        box_email, hint_email = self._box(self.email)
        box_birth, hint_birth = self._box(self.birth_date)
        box_addr, hint_addr = self._box(self.address)
        box_policy, hint_policy = self._box(self.policy_number)
        pform.addRow(self._label("ФИО *"), box_name)
        pform.addRow(self._label("Телефон *"), box_phone)
        pform.addRow(self._label("Email"), box_email)
        pform.addRow(self._label("Дата рождения *"), box_birth)
        pform.addRow(self._label("Адрес"), box_addr)
        pform.addRow(self._label("Полис ОМС/ДМС *"), box_policy)

        # логин — только для сведения
        login_view = QLineEdit(self._login)
        login_view.setReadOnly(True)
        login_view.setStyleSheet("background-color: #f0f0f0; color: #6b7a72;")
        login_note = QLabel(
            "Логин может изменить только администратор клиники."
            if self._self_mode else
            "Логин меняется кнопкой «Сменить логин» на вкладке «Пользователи»."
        )
        login_note.setObjectName("pageSubtitle")
        login_note.setWordWrap(True)
        account = QFrame()
        account.setObjectName("card")
        aform = QFormLayout(account)
        aform.setContentsMargins(20, 16, 20, 18)
        aform.setHorizontalSpacing(16)
        aform.setVerticalSpacing(10)
        aform.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        aform.addRow(self._section("Данные для входа"))
        aform.addRow(self._label("Логин"), login_view)
        aform.addRow(QLabel(""), login_note)

        # ---------- Проверка «на лету» ----------
        def same_or(orig, check):
            return lambda t: None if t == orig else check(t)

        self.birth_date.dateChanged.connect(self._on_birth_changed)
        self.birth_date.editingFinished.connect(self._on_birth_changed)

        self.f_name = LiveField(
            self.full_name, hint_name, self.full_name.text,
            same_or(o["name"], validate_name),
            changed=[self.full_name.textChanged],
            finished=[self.full_name.editingFinished],
            required_message="Введите ФИО.",
        )
        self.f_phone = LiveField(
            self.phone, hint_phone, self.phone.text,
            same_or(o["phone"], validate_phone),
            changed=[self.phone.textChanged],
            finished=[self.phone.editingFinished],
            remote=lambda t: phone_taken(t, exclude_patient_id=self.patient_id),
            required_message="Введите номер телефона.",
        )
        self.f_phone.set_current(self.phone.text(), "Текущий номер телефона.")
        self.f_email = LiveField(
            self.email, hint_email, self.email.text,
            same_or(o["email"], validate_email), required=False,
            changed=[self.email.textChanged],
            finished=[self.email.editingFinished],
        )
        self.f_birth = LiveField(
            self.birth_date, hint_birth, self._birth_text,
            same_or(o["birth"], self._check_birth),
            changed=[self.birth_date.dateChanged],
            finished=[self.birth_date.editingFinished],
            style_class="QDateEdit",
            required_message="Укажите дату рождения.",
        )
        self.f_address = LiveField(
            self.address, hint_addr, self.address.text,
            same_or(o["address"], validate_address), required=False,
            changed=[self.address.textChanged],
            finished=[self.address.editingFinished],
        )
        self.f_policy = LiveField(
            self.policy_number, hint_policy, self.policy_number.text,
            same_or(o["policy"], validate_policy),
            changed=[self.policy_number.textChanged],
            finished=[self.policy_number.editingFinished],
            remote=self._policy_taken_by_other,
            ok_text=lambda t: ("Текущий номер полиса."
                               if t == o["policy"]
                               else "Номер полиса введён корректно."),
            required_message="Введите номер полиса.",
        )
        self.fields = [self.f_name, self.f_phone, self.f_email,
                       self.f_birth, self.f_address, self.f_policy]

        self.phone.textEdited.connect(self._on_phone_edited)
        self.policy_number.textEdited.connect(self._on_policy_edited)
        self.full_name.editingFinished.connect(self._tidy_name)
        self.email.editingFinished.connect(self._tidy_email)
        self.address.editingFinished.connect(self._tidy_address)

        # ---------- Кнопки ----------
        self.summary = QLabel("")
        self.summary.setStyleSheet(
            f"color: {DANGER}; font-size: 13px; font-weight: 600; "
            f"background: transparent;"
        )
        self.summary.setWordWrap(True)
        self.summary.hide()

        save_btn = QPushButton("Сохранить")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._save)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("secondaryButton")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        btn_row = QHBoxLayout()
        btn_row.addWidget(self.summary, stretch=1)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)

        content = QWidget()
        content.setObjectName("clear")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 6, 0)
        cl.setSpacing(14)
        cl.addWidget(personal)
        cl.addWidget(account)
        cl.addStretch()
        scroll = QScrollArea()
        scroll.setObjectName("clear")
        scroll.viewport().setObjectName("clear")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(content)

        layout = QVBoxLayout()
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)
        layout.addLayout(head)
        layout.addWidget(scroll, stretch=1)
        layout.addLayout(btn_row)
        self.setLayout(layout)

    # ---------- проверка полиса среди других пациентов ----------
    def _policy_taken_by_other(self, policy):
        rows = run_query(
            """SELECT id FROM patients
               WHERE policy_number = %s AND is_deleted = FALSE AND id <> %s""",
            (policy, self.patient_id),
        )
        return ("Пациент с таким полисом ОМС уже зарегистрирован."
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

        full_name = normalize_name(self.full_name.text())
        phone = normalize_phone(self.phone.text())
        email = normalize_email(self.email.text())
        address = normalize_address(self.address.text())
        policy = policy_digits(self.policy_number.text())
        birth = self.birth_date.date().toString("yyyy-MM-dd")

        o = self._orig
        if (full_name, phone, email, address, policy, birth) == (
                o["name"], o["phone"], o["email"], o["address"],
                o["policy"], o["birth"]):
            show_info(self, "Данные не изменялись.")
            self.reject()
            return

        try:
            rows = run_query(
                """UPDATE patients
                   SET full_name = %s, phone = %s, email = %s,
                       birth_date = %s, address = %s, policy_number = %s
                   WHERE id = %s AND is_deleted = FALSE
                   RETURNING id""",
                (full_name, phone, email or None, birth,
                 address or None, policy, self.patient_id),
                commit=True,
            )
        except Exception as e:
            show_error(self, f"Не удалось сохранить данные:\n{e}")
            return
        if not rows:
            show_error(self, "Пациент не найден или уже удалён.")
            return

        self.saved_full_name = full_name
        show_info(self, "Данные сохранены.")
        self.accept()


def forgot_password_card():
    """Мягкая подсказка: что делать, если текущий пароль забыт."""
    card = QFrame()
    card.setStyleSheet(
        f"QFrame {{ background: {ACCENT_SOFT}; border: 1px solid "
        f"{ACCENT_SOFT_2}; border-radius: 10px; }}"
        f"QLabel {{ background: transparent; border: none; }}"
    )
    row = QHBoxLayout(card)
    row.setContentsMargins(14, 10, 14, 10)
    text = QLabel("Забыли текущий пароль? Обратитесь к администратору "
                  "клиники для сброса.")
    text.setWordWrap(True)
    text.setStyleSheet("font-size: 12px; color: #3d4a43;")
    row.addWidget(text)
    return card


# ====================================================================
#  Смена пароля пациентом
# ====================================================================
class ChangePasswordDialog(QDialog):
    """Пациент меняет свой пароль: нужно ввести текущий, новый и
    повторить новый. Текущий пароль проверяется по базе «на лету»."""

    def __init__(self, patient_id, parent=None, table="patients"):
        super().__init__(parent)
        # имя таблицы берётся только из этого списка (не из ввода)
        self._table = {"patients": "patients", "dentists": "dentists"}[table]
        rows = run_query(
            f"SELECT login FROM {self._table} "
            f"WHERE id = %s AND is_deleted = FALSE",
            (patient_id,),
        )
        if not rows:
            raise LookupError("Пользователь не найден или уже удалён.")
        self.patient_id = patient_id
        self._login = rows[0]["login"]
        self.setWindowTitle("Смена пароля")
        self.resize(480, 580)

        title = QLabel("Смена пароля")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Введите текущий пароль и придумайте новый.")
        subtitle.setObjectName("pageSubtitle")
        subtitle.setWordWrap(True)

        self.current = QLineEdit()
        self.current.setEchoMode(QLineEdit.Password)
        self.current.setMaxLength(MAX_PASSWORD)
        self.new = QLineEdit()
        self.new.setEchoMode(QLineEdit.Password)
        self.new.setMaxLength(MAX_PASSWORD)
        self.new.setPlaceholderText(
            f"От {MIN_PASSWORD} до {MAX_PASSWORD} символов")
        self.repeat = QLineEdit()
        self.repeat.setEchoMode(QLineEdit.Password)
        self.repeat.setMaxLength(MAX_PASSWORD)
        self.strength = StrengthBar()
        self.strength.hide()

        box_cur, hint_cur = PatientRegisterDialog._box(self.current)
        box_new, hint_new = PatientRegisterDialog._box(self.new, self.strength)
        box_rep, hint_rep = PatientRegisterDialog._box(self.repeat)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        form.addRow(PatientRegisterDialog._label("Текущий пароль *"), box_cur)
        form.addRow(PatientRegisterDialog._label("Новый пароль *"), box_new)
        form.addRow(PatientRegisterDialog._label("Повтор пароля *"), box_rep)

        self.f_current = LiveField(
            self.current, hint_cur, self.current.text, lambda t: None,
            changed=[self.current.textChanged],
            finished=[self.current.editingFinished],
            remote=self._current_wrong,
            ok_text="Пароль верный.",
            required_message="Введите текущий пароль.",
        )
        self.f_new = LiveField(
            self.new, hint_new, self.new.text, self._check_new,
            changed=[self.new.textChanged],
            finished=[self.new.editingFinished],
            ok_text=lambda t: (
                f"Надёжность пароля: {password_strength(t)[1]}.",
                STRENGTH_COLORS[password_strength(t)[0]]),
            required_message="Введите новый пароль.",
        )
        self.f_repeat = LiveField(
            self.repeat, hint_rep, self.repeat.text,
            lambda t: None if t == self.new.text() else "Пароли не совпадают.",
            changed=[self.repeat.textChanged],
            finished=[self.repeat.editingFinished],
            ok_text="Пароли совпадают.",
            required_message="Повторите новый пароль.",
        )
        self.fields = [self.f_current, self.f_new, self.f_repeat]
        self.new.textChanged.connect(self._on_new_changed)
        self.current.textChanged.connect(lambda *_: self.f_new.refresh())

        self.summary = QLabel("")
        self.summary.setStyleSheet(
            f"color: {DANGER}; font-size: 13px; font-weight: 600; "
            f"background: transparent;"
        )
        self.summary.setWordWrap(True)
        self.summary.hide()

        save_btn = QPushButton("Сменить пароль")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._save)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("secondaryButton")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        btn_row = QHBoxLayout()
        btn_row.addWidget(self.summary, stretch=1)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(6)
        layout.addLayout(form)
        layout.addStretch()
        layout.addWidget(forgot_password_card())
        layout.addSpacing(4)
        layout.addLayout(btn_row)

    def _stored_hash(self):
        rows = run_query(
            f"""SELECT password_hash FROM {self._table}
               WHERE id = %s AND is_deleted = FALSE""",
            (self.patient_id,),
        )
        return rows[0]["password_hash"] if rows else None

    def _current_wrong(self, text):
        # хеш с солью сравнивается в программе, а не в SQL
        return (None if verify_password(text, self._stored_hash())
                else "Неверный текущий пароль.")

    def _check_new(self, text):
        err = validate_password(text, self._login)
        if err:
            return err
        if text == self.current.text():
            return "Новый пароль должен отличаться от текущего."
        return None

    def _on_new_changed(self, text):
        if not text or self._check_new(text):
            self.strength.set_level(0)
            self.strength.setVisible(bool(text))
        else:
            self.strength.set_level(password_strength(text)[0])
            self.strength.show()
        if self.repeat.text():
            self.f_repeat.refresh()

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

        stored = self._stored_hash()
        if not verify_password(self.current.text(), stored):
            show_error(self, "Пароль не изменён: проверьте текущий пароль.")
            return
        try:
            rows = run_query(
                f"""UPDATE {self._table} SET password_hash = %s
                   WHERE id = %s AND password_hash = %s AND is_deleted = FALSE
                   RETURNING id""",
                (hash_password(self.new.text()), self.patient_id, stored),
                commit=True,
            )
        except Exception as e:
            show_error(self, f"Не удалось сменить пароль:\n{e}")
            return
        if not rows:
            show_error(self, "Пароль не изменён: проверьте текущий пароль.")
            return
        show_info(self, "Пароль изменён.")
        self.accept()


# ====================================================================
#  Врач меняет свой телефон
# ====================================================================
class DentistPhoneDialog(QDialog):
    """Врач может изменить только телефон (остальное — у администратора)."""

    def __init__(self, dentist_id, parent=None):
        super().__init__(parent)
        rows = run_query(
            "SELECT phone FROM dentists WHERE id = %s AND is_deleted = FALSE",
            (dentist_id,),
        )
        if not rows:
            raise LookupError("Врач не найден или уже удалён.")
        self.dentist_id = dentist_id
        self._orig = rows[0]["phone"] or ""
        self._phone_prev = self._orig
        self.saved_phone = self._orig
        self.setWindowTitle("Изменение телефона")
        self.resize(460, 280)

        title = QLabel("Изменение телефона")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Остальные данные профиля меняет администратор.")
        subtitle.setObjectName("pageSubtitle")
        subtitle.setWordWrap(True)

        self.phone = QLineEdit(self._orig)
        self.phone.setPlaceholderText("+7-9XX-XXX-XX-XX")
        box, hint = PatientRegisterDialog._box(self.phone)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        form.addRow(PatientRegisterDialog._label("Телефон *"), box)

        orig = self._orig
        self.f_phone = LiveField(
            self.phone, hint, self.phone.text,
            lambda t: None if t == orig else validate_phone(t),
            changed=[self.phone.textChanged],
            finished=[self.phone.editingFinished],
            remote=lambda t: phone_taken(t, exclude_dentist_id=dentist_id),
            ok_text="Телефон указан верно.",
            required_message="Введите телефон.",
        )
        self.f_phone.set_current(orig, "Текущий номер телефона.")
        self.phone.textEdited.connect(self._on_phone_edited)

        self.summary = QLabel("")
        self.summary.setStyleSheet(
            f"color: {DANGER}; font-size: 13px; font-weight: 600; "
            f"background: transparent;")
        self.summary.setWordWrap(True)
        self.summary.hide()
        save_btn = QPushButton("Сохранить")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._save)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("secondaryButton")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        btn_row = QHBoxLayout()
        btn_row.addWidget(self.summary, stretch=1)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(6)
        layout.addLayout(form)
        layout.addStretch()
        layout.addLayout(btn_row)

    def _on_phone_edited(self, text):
        digits = phone_digits(text)
        if len(text) < len(self._phone_prev) and \
                digits == phone_digits(self._phone_prev):
            digits = digits[:-1]
        formatted = format_phone(digits)
        self._phone_prev = formatted
        if formatted != text:
            self.phone.setText(formatted)

    def _save(self):
        self.f_phone.touched = True
        err = self.f_phone.error()
        self.f_phone.refresh(force=True)
        if err:
            self.summary.setText("Исправьте поле, выделенное красным.")
            self.summary.show()
            self.phone.setFocus()
            return
        phone = (self._orig if self.phone.text() == self._orig
                 else normalize_phone(self.phone.text()))
        if phone == self._orig:
            show_info(self, "Данные не изменялись.")
            self.reject()
            return
        try:
            rows = run_query(
                """UPDATE dentists SET phone = %s
                   WHERE id = %s AND is_deleted = FALSE RETURNING id""",
                (phone, self.dentist_id), commit=True,
            )
        except Exception as e:
            show_error(self, f"Не удалось сохранить:\n{e}")
            return
        if not rows:
            show_error(self, "Врач не найден или уже удалён.")
            return
        self.saved_phone = phone
        show_info(self, "Телефон сохранён.")
        self.accept()