"""Запуск программы для записи демонстрации.

Что делает (сама программа не меняется):
  * на весь экран открывается чистое белое окно-подложка (закрывает панель задач и рабочий стол);
  * поверх него показывается обычное окно входа;
  * после входа главное окно сразу открывается на весь экран (размер менять не нужно);
  * когда закрыты все окна программы, подложка закрывается сама.
Запуск:  python demo.py      Аварийный выход: Alt+F4 на окне программы.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication, QWidget

import main as m

MAIN_FULLSCREEN = True   # True - главное окно без рамки на весь экран; False - обычное развёрнутое окно


class Backdrop(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("background: #ffffff;")
        self.setCursor(Qt.ArrowCursor)


_orig_enter = m.LoginWindow._enter_system


def _enter_system(self, role, user):
    _orig_enter(self, role, user)
    for w in self.opened_windows:
        w.showFullScreen() if MAIN_FULLSCREEN else w.showMaximized()


m.LoginWindow._enter_system = _enter_system


if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("dental.clinic.app")
    app = QApplication(sys.argv)
    m._install_error_handler()
    m._apply_app_look(app)
    app.setWindowIcon(m._app_icon())

    backdrop = Backdrop()
    backdrop.showFullScreen()

    login = m.LoginWindow()
    login.show()
    login.raise_()
    login.activateWindow()

    def _watch():
        if not any(w.isVisible() and w is not backdrop for w in app.topLevelWidgets()):
            app.quit()

    timer = QTimer()
    timer.timeout.connect(_watch)
    timer.start(500)
    sys.exit(app.exec_())