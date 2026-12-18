import os
import sys
import traceback
from pathlib import Path
import logging
logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
os.chdir(Path(__file__).resolve().parent)

import psycopg2
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QHBoxLayout, QFrame, QCheckBox
)
from PyQt5.QtSvg import QSvgWidget, QSvgRenderer
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QPalette, QColor, QIcon, QPixmap, QPainter

from db import run_query, apply_no_show_safety_net
from security import hash_password, verify_password, needs_rehash
from patient_window import PatientWindow
from dentist_window import DentistWindow
from admin_window import AdminWindow
from register_dialog import PatientRegisterDialog
from style import STYLESHEET, ACCENT, TEXT_MAIN, BG_CARD
from ui_shell import make_field, show_warning, show_error, BrandBackground


def _find_user(sql, login, password, table):

    rows = run_query(sql, (login,))
    if not rows or not verify_password(password, rows[0]["password_hash"]):
        return None
    user = rows[0]
    if needs_rehash(user["password_hash"]):
        run_query(
            {'patients': 'UPDATE patients SET password_hash = %s WHERE id = %s', 'dentists': 'UPDATE dentists SET password_hash = %s WHERE id = %s', 'admins': 'UPDATE admins SET password_hash = %s WHERE id = %s'}[table],
            (hash_password(password), user["id"]), fetch=False, commit=True,
        )
    return user


LOGIN_W, LOGIN_H = 440, 624


class LoginWindow(QWidget):
    def __init__(self, display_mode="normal"):
        super().__init__()
        self.display_mode = display_mode
        self.setWindowTitle(
            "АИС «Учёт записи пациентов на приём в стоматологическую клинику»"
        )
        self.setObjectName("loginWindow")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedSize(LOGIN_W, LOGIN_H)
        self.opened_windows = []
        self._bg = BrandBackground()
        self._build_ui()

    def _build_ui(self):
        logo = QSvgWidget("logo.svg")
        logo.setFixedSize(116, 116)
        logo_row = QHBoxLayout()
        logo_row.addStretch()
        logo_row.addWidget(logo)
        logo_row.addStretch()

        title = QLabel("Стоматологическая клиника")
        title.setObjectName("pageTitle")
        title.setAlignment(Qt.AlignCenter)

        subtitle = QLabel("Вход в личный кабинет")
        subtitle.setObjectName("pageSubtitle")
        subtitle.setAlignment(Qt.AlignCenter)

        self.login_input = QLineEdit()
        self.login_input.setPlaceholderText("Введите логин")
        self.login_input.returnPressed.connect(self.handle_login)
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Введите пароль")
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.returnPressed.connect(self.handle_login)

        show_pwd = QCheckBox("Показать пароль")
        show_pwd.setCursor(Qt.PointingHandCursor)
        show_pwd.toggled.connect(
            lambda checked: self.password_input.setEchoMode(
                QLineEdit.Normal if checked else QLineEdit.Password
            )
        )

        login_btn = QPushButton("Войти")
        login_btn.setObjectName("primaryLarge")
        login_btn.setCursor(Qt.PointingHandCursor)
        login_btn.clicked.connect(self.handle_login)

        # Разделитель «или»
        or_row = QHBoxLayout()
        or_row.setSpacing(10)
        for _ in range(2):
            line = QFrame()
            line.setObjectName("divider")
            line.setFrameShape(QFrame.HLine)
            or_row.addWidget(line, stretch=1)
            if _ == 0:
                or_lbl = QLabel("или")
                or_lbl.setObjectName("mutedSmall")
                or_row.addWidget(or_lbl)

        register_btn = QPushButton("Регистрация пациента")
        register_btn.setObjectName("secondaryButton")
        register_btn.setCursor(Qt.PointingHandCursor)
        register_btn.clicked.connect(self.handle_register)

        layout = QVBoxLayout()
        layout.setContentsMargins(44, 30, 44, 22)
        layout.setSpacing(0)
        layout.addLayout(logo_row)
        layout.addSpacing(14)
        layout.addWidget(title)
        layout.addSpacing(4)
        layout.addWidget(subtitle)
        layout.addSpacing(26)
        layout.addWidget(make_field("Логин", self.login_input))
        layout.addSpacing(14)
        layout.addWidget(make_field("Пароль", self.password_input))
        layout.addSpacing(10)
        layout.addWidget(show_pwd)
        layout.addSpacing(20)
        layout.addWidget(login_btn)
        layout.addSpacing(14)
        layout.addLayout(or_row)
        layout.addSpacing(14)
        layout.addWidget(register_btn)
        layout.addStretch()
        self.setLayout(layout)

    def paintEvent(self, event):
        # фирменный фон: градиент, круги, узор из зубов, волна
        self._bg.paint(self)

    def handle_register(self):
        PatientRegisterDialog().exec_()

    def handle_login(self):
        login = self.login_input.text().strip()
        password = self.password_input.text()
        if not login or not password:
            show_warning(self, "Заполните логин и пароль.", title="Ошибка")
            return

        patient = _find_user(
            "SELECT * FROM patients WHERE login=%s AND is_deleted=FALSE",
            login, password, "patients")
        if patient:
            if patient["is_blocked"]:
                show_error(
                    self,
                    "Ваш аккаунт заблокирован администратором.",
                    title="Доступ закрыт",
                )
                return
            self._enter_system("patient", patient)
            return

        dentist = _find_user(
            """SELECT d.*,
                      s.name AS specialization,
                      c.name AS category
               FROM dentists d
               LEFT JOIN specializations s ON s.id = d.specialization_id
               LEFT JOIN dentist_categories c ON c.id = d.category_id
               WHERE d.login=%s AND d.is_deleted=FALSE""",
            login, password, "dentists")
        if dentist:
            self._enter_system("dentist", dentist)
            return

        admin = _find_user(
            "SELECT * FROM admins WHERE login=%s",
            login, password, "admins")
        if admin:
            self._enter_system("admin", admin)
            return

        show_error(self, "Неверный логин или пароль.", title="Ошибка входа")

    def _enter_system(self, role, user):
        apply_no_show_safety_net()
        if role == "patient":
            win = PatientWindow(user, on_logout=self._return_to_login)
        elif role == "dentist":
            win = DentistWindow(user, on_logout=self._return_to_login)
        else:
            win = AdminWindow(user, on_logout=self._return_to_login)
        self.opened_windows.append(win)
        if self.display_mode == "fullscreen":
            win.showFullScreen()
        elif self.display_mode == "maximized":
            win.showMaximized()
        else:
            win.show()

        self.hide()

    def _return_to_login(self):

        for w in self.opened_windows:
            w.close()
        self.opened_windows.clear()
        self.login_input.clear()
        self.password_input.clear()
        self.show()
        self.raise_()
        self.activateWindow()
        self.login_input.setFocus()


def _apply_app_look(app):
    """Единый вид на всех ОС: стиль Fusion + фирменная палитра."""
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    palette = app.palette()
    palette.setColor(QPalette.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.HighlightedText, QColor("white"))
    palette.setColor(QPalette.Base, QColor(BG_CARD))
    palette.setColor(QPalette.Text, QColor(TEXT_MAIN))
    palette.setColor(QPalette.WindowText, QColor(TEXT_MAIN))
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)


def _app_icon():
    """Иконка приложения из logo.svg: заголовок окна и панель задач."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.svg")
    icon = QIcon()
    renderer = QSvgRenderer(path)
    if not renderer.isValid():
        return icon
    for size in (16, 24, 32, 48, 64, 128, 256):
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        renderer.render(painter)
        painter.end()
        icon.addPixmap(pix)
    return icon


def _install_error_handler():
    """Перехват непредвиденных ошибок.

    В PyQt5 необработанное исключение внутри обработчика кнопки
    аварийно закрывает всё приложение. Здесь ошибка выводится в консоль
    и показывается пользователю, а программа продолжает работать."""
    def handler(exc_type, exc, tb):
        traceback.print_exception(exc_type, exc, tb)
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        if isinstance(exc, psycopg2.OperationalError):
            text = ("Нет соединения с базой данных.\n"
                    "Проверьте, что сервер PostgreSQL запущен, и повторите действие.")
        elif isinstance(exc, psycopg2.Error):
            text = f"База данных отклонила операцию:\n{exc}"
        else:
            text = f"Произошла непредвиденная ошибка:\n{exc}"
        try:
            show_error(QApplication.activeWindow(), text)
        except Exception:
            pass
    sys.excepthook = handler


if __name__ == "__main__":
    if sys.platform == "win32":
        # чтобы на панели задач Windows была иконка программы, а не Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "dental.clinic.app")
    app = QApplication(sys.argv)
    _install_error_handler()
    _apply_app_look(app)
    app.setWindowIcon(_app_icon())
    window = LoginWindow()
    window.show()
    sys.exit(app.exec_())