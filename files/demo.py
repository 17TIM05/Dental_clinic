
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

    login = m.LoginWindow(display_mode="fullscreen" if MAIN_FULLSCREEN else "maximized")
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