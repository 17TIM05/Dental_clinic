"""
Графики и аналитическая панель для вкладки «Отчёты» администратора.

Всё рисуется средствами самого PyQt5 (QPainter) — устанавливать
дополнительные библиотеки (matplotlib и т.п.) не нужно.
На сохранение отчётов в PDF этот модуль никак не влияет.

Состав панели ReportDashboard:
  • карточки-показатели (KPI);
  • график динамики (линия с областью) по дням / неделям / месяцам;
  • рейтинг в виде столбцов;
  • кольцевая диаграмма долей с легендой.
Все графики анимируются при перестроении и подсказывают значения
при наведении мыши.
"""
import math
from datetime import timedelta

from PyQt5.QtWidgets import QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel
from PyQt5.QtCore import (
    Qt, QRectF, QPointF, QVariantAnimation, QEasingCurve, pyqtSignal,
)
from PyQt5.QtGui import (
    QPainter, QColor, QPen, QFont, QFontMetrics, QBrush,
    QLinearGradient, QPainterPath,
)

from style import (
    BG_CARD, BORDER, GRID_LINE, ACCENT, ACCENT_SOFT, ACCENT_SOFT_2,
    ACCENT_PRESSED, TEXT_MAIN, TEXT_MUTED, TEXT_SUBTLE,
)

# ---------------------------------------------------------------------------
# Цвета и константы
# ---------------------------------------------------------------------------
PALETTE = [
    "#2f9e64", "#2b6cb0", "#f0a500", "#d1453c",
    "#7c5cbf", "#14a3a8", "#e07b39", "#c2527a",
]
OTHER_COLOR = "#b9c4be"      # серый для группы «Прочие»
TRACK_COLOR = "#eef3f0"      # светлая «дорожка» под столбцом
ACCENT_LIGHT = "#6fcf97"     # светлый край градиента столбца
MAX_ITEMS = 8                # сколько позиций рисуем, остальные → «Прочие»
OTHER_PREFIX = "Прочие ("


# ---------------------------------------------------------------------------
# Вспомогательные функции
# ---------------------------------------------------------------------------
def _tw(fm, text):
    """Ширина текста (совместимо с разными версиями Qt)."""
    if hasattr(fm, "horizontalAdvance"):
        return fm.horizontalAdvance(text)
    return fm.width(text)


def _is_other(label):
    return label.startswith(OTHER_PREFIX)


def money_text(value):
    """12345.5 -> '12 346 руб.'"""
    return f"{value:,.0f} руб.".replace(",", " ")


def compact_money(value):
    """Короткая подпись для оси: 12 500 -> '12,5 тыс.', 1 200 000 -> '1,2 млн'."""
    v = abs(value)
    if v >= 1_000_000:
        s = f"{value / 1_000_000:.1f}".rstrip("0").rstrip(".")
        return s.replace(".", ",") + " млн"
    if v >= 1_000:
        s = f"{value / 1_000:.1f}".rstrip("0").rstrip(".")
        return s.replace(".", ",") + " тыс."
    return f"{value:.0f}"


def pct_text(value):
    """34.56 -> '34,6%'"""
    return f"{value:.1f}".replace(".", ",") + "%"


def group_top(items, limit=MAX_ITEMS):
    """Сортирует позиции по убыванию значения; если их больше limit —
    хвост объединяется в одну позицию «Прочие (N)»."""
    items = sorted(items, key=lambda x: x[1], reverse=True)
    if len(items) <= limit:
        return items
    head = items[:limit - 1]
    rest = items[limit - 1:]
    return head + [(f"{OTHER_PREFIX}{len(rest)})", sum(v for _, v in rest))]


def bucket_series(by_date, d_from, d_to):
    """Раскладывает значения по датам в ряд точек для графика динамики.

    by_date — словарь {date: значение}. Период до 45 дней показывается по
    дням, до ~6 месяцев — по неделям, дольше — по месяцам.
    Возвращает (точки, подпись_шага); точка = (короткая_подпись,
    полная_подпись, значение)."""
    days = (d_to - d_from).days + 1
    points = []
    if days <= 45:
        d = d_from
        while d <= d_to:
            points.append((d.strftime("%d.%m"), d.strftime("%d.%m.%Y"),
                           float(by_date.get(d, 0))))
            d += timedelta(days=1)
        return points, "по дням"

    if days <= 190:
        start = d_from
        while start <= d_to:
            end = min(start + timedelta(days=6), d_to)
            total = 0.0
            d = start
            while d <= end:
                total += float(by_date.get(d, 0))
                d += timedelta(days=1)
            points.append((
                start.strftime("%d.%m"),
                f"{start.strftime('%d.%m')} – {end.strftime('%d.%m.%Y')}",
                total,
            ))
            start = end + timedelta(days=1)
        return points, "по неделям"

    months = {}
    order = []
    d = d_from
    while d <= d_to:
        key = (d.year, d.month)
        if key not in months:
            months[key] = 0.0
            order.append(key)
        months[key] += float(by_date.get(d, 0))
        d += timedelta(days=1)
    for (y, m) in order:
        points.append((f"{m:02d}.{y}", f"{m:02d}.{y}", months[(y, m)]))
    return points, "по месяцам"


def _nice_scale(max_value, integer, ticks=4):
    """Подбирает «круглый» шаг оси Y. Возвращает (шаг, число_делений)."""
    if max_value <= 0:
        return 1.0, 1
    raw = max_value / ticks
    mag = 10 ** math.floor(math.log10(raw))
    step = mag * 10
    for m in (1, 2, 2.5, 5, 10):
        if m * mag * ticks >= max_value - 1e-9:
            step = m * mag
            break
    if integer:
        step = max(1.0, math.ceil(step))
    n = max(1, int(math.ceil(max_value / step - 1e-9)))
    return step, n


# ---------------------------------------------------------------------------
# База: график с плавным появлением
# ---------------------------------------------------------------------------
class _AnimatedChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._progress = 1.0
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(700)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def _on_anim(self, value):
        self._progress = float(value)
        self.update()

    def replay(self):
        self._anim.stop()
        self._progress = 0.0
        self._anim.start()


# ---------------------------------------------------------------------------
# График динамики (линия + область)
# ---------------------------------------------------------------------------
class LineChart(_AnimatedChart):
    PAD_L, PAD_R, PAD_T, PAD_B = 64, 24, 20, 38

    def __init__(self, parent=None):
        super().__init__(parent)
        self._points = []
        self._fmt = str
        self._axis_fmt = str
        self._integer = False
        self._hover = -1
        self.setMouseTracking(True)
        self.setMinimumHeight(290)

    def set_data(self, points, fmt, axis_fmt, integer=False):
        self._points = list(points)
        self._fmt = fmt
        self._axis_fmt = axis_fmt
        self._integer = integer
        self._hover = -1
        self.replay()

    # -- события мыши --
    def mouseMoveEvent(self, event):
        n = len(self._points)
        if n == 0:
            return
        plot_w = max(50, self.width() - self.PAD_L - self.PAD_R)
        if n == 1:
            idx = 0
        else:
            idx = int(round((event.x() - self.PAD_L) / (plot_w / (n - 1))))
            idx = max(0, min(n - 1, idx))
        if idx != self._hover:
            self._hover = idx
            self.update()

    def leaveEvent(self, event):
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    # -- отрисовка --
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(BG_CARD))
        n = len(self._points)
        if n == 0:
            p.end()
            return

        w, h = self.width(), self.height()
        left = self.PAD_L
        top = self.PAD_T
        plot_w = max(50, w - self.PAD_L - self.PAD_R)
        plot_h = max(60, h - self.PAD_T - self.PAD_B)
        base_y = top + plot_h

        values = [pt[2] for pt in self._points]
        step, ticks = _nice_scale(max(values), self._integer)
        y_max = step * ticks

        def px(i):
            if n == 1:
                return left + plot_w / 2.0
            return left + plot_w * i / (n - 1)

        def py(v):
            return top + plot_h * (1.0 - (v / y_max if y_max else 0))

        font = QFont(self.font())
        font.setPointSize(9)
        p.setFont(font)
        fm = QFontMetrics(font)

        # сетка и подписи оси Y
        for k in range(ticks + 1):
            val = step * k
            y = py(val)
            pen = QPen(QColor(BORDER if k == 0 else GRID_LINE))
            pen.setWidthF(1.0)
            p.setPen(pen)
            p.drawLine(QPointF(left, y), QPointF(left + plot_w, y))
            p.setPen(QColor(TEXT_SUBTLE))
            p.drawText(QRectF(0, y - 9, left - 10, 18),
                       Qt.AlignVCenter | Qt.AlignRight, self._axis_fmt(val))

        # подписи оси X (не чаще, чем позволяет ширина)
        min_gap = 58.0
        step_x = plot_w / (n - 1) if n > 1 else plot_w
        every = max(1, int(math.ceil(min_gap / max(step_x, 1.0))))
        p.setPen(QColor(TEXT_MUTED))
        for i in range(0, n, every):
            label = self._points[i][0]
            lw = _tw(fm, label) + 8
            x = px(i)
            rect = QRectF(x - lw / 2.0, base_y + 8, lw, 18)
            if rect.left() < 0:
                rect.moveLeft(0)
            if rect.right() > w:
                rect.moveRight(w)
            p.drawText(rect, Qt.AlignCenter, label)

        # область и линия (появляются слева направо)
        p.save()
        p.setClipRect(QRectF(0, 0, left + plot_w * self._progress + 8, h))

        coords = [QPointF(px(i), py(values[i])) for i in range(n)]
        if n > 1:
            area = QPainterPath()
            area.moveTo(coords[0].x(), base_y)
            for c in coords:
                area.lineTo(c)
            area.lineTo(coords[-1].x(), base_y)
            area.closeSubpath()
            grad = QLinearGradient(0, top, 0, base_y)
            grad.setColorAt(0.0, QColor(47, 158, 100, 95))
            grad.setColorAt(1.0, QColor(47, 158, 100, 6))
            p.fillPath(area, QBrush(grad))

            line = QPainterPath()
            line.moveTo(coords[0])
            for c in coords[1:]:
                line.lineTo(c)
            pen = QPen(QColor(ACCENT))
            pen.setWidthF(2.6)
            pen.setJoinStyle(Qt.RoundJoin)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(line)

        # маркеры точек
        if n <= 40:
            pen = QPen(QColor(ACCENT))
            pen.setWidthF(2.0)
            p.setPen(pen)
            p.setBrush(QColor(BG_CARD))
            for c in coords:
                p.drawEllipse(c, 3.6, 3.6)
        p.restore()

        # наведение: вертикаль, крупный маркер, всплывающая подсказка
        if 0 <= self._hover < n:
            c = coords[self._hover]
            pen = QPen(QColor(ACCENT_SOFT_2))
            pen.setWidthF(1.2)
            pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.drawLine(QPointF(c.x(), top), QPointF(c.x(), base_y))
            p.setPen(QPen(QColor(BG_CARD), 2.0))
            p.setBrush(QColor(ACCENT))
            p.drawEllipse(c, 6.0, 6.0)

            title = self._points[self._hover][1]
            value = self._fmt(values[self._hover])
            bold = QFont(font)
            bold.setBold(True)
            bold.setPointSize(10)
            fm_b = QFontMetrics(bold)
            box_w = max(_tw(fm, title), _tw(fm_b, value)) + 24
            box_h = 46
            bx = c.x() + 14
            if bx + box_w > w - 4:
                bx = c.x() - 14 - box_w
            by = max(top, min(c.y() - box_h - 8, base_y - box_h))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(TEXT_MAIN))
            p.drawRoundedRect(QRectF(bx, by, box_w, box_h), 8, 8)
            p.setFont(font)
            p.setPen(QColor("#c9d3ce"))
            p.drawText(QRectF(bx, by + 6, box_w, 16), Qt.AlignCenter, title)
            p.setFont(bold)
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(bx, by + 22, box_w, 20), Qt.AlignCenter, value)
        p.end()


# ---------------------------------------------------------------------------
# Рейтинг: горизонтальные столбцы
# ---------------------------------------------------------------------------
class BarChart(_AnimatedChart):
    ROW_H = 40
    BAR_H = 16

    # строка выбрана (название) или выбор снят (пустая строка)
    selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []
        self._fmt = str
        self._hover = -1
        self._selected = ""
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

    def set_data(self, items, fmt):
        self._items = list(items)
        self._fmt = fmt
        self._hover = -1
        # выбор сохраняется, если такая строка есть и в новых данных
        if self._selected not in [label for label, _ in self._items]:
            self._selected = ""
        self.setMinimumHeight(len(self._items) * self.ROW_H + 10)
        self.replay()

    def selected_label(self):
        return self._selected

    def has_label(self, label):
        return any(l == label and not _is_other(l) for l, _ in self._items)

    def select(self, label):
        """Выбирает строку (повторный вызов с тем же названием снимает выбор)."""
        if not label or _is_other(label):
            return
        self._selected = "" if label == self._selected else label
        self.update()
        self.selected.emit(self._selected)

    def mousePressEvent(self, event):
        idx = self._row_at(event.y())
        if idx >= 0:
            self.select(self._items[idx][0])

    def _row_at(self, y):
        idx = int((y - 4) // self.ROW_H)
        return idx if 0 <= idx < len(self._items) else -1

    def mouseMoveEvent(self, event):
        idx = self._row_at(event.y())
        if idx != self._hover:
            self._hover = idx
            if idx >= 0:
                label, value = self._items[idx]
                total = sum(v for _, v in self._items) or 1
                self.setToolTip(
                    f"{label}\n{self._fmt(value)} · "
                    f"{pct_text(value / total * 100)}"
                )
            else:
                self.setToolTip("")
            self.update()

    def leaveEvent(self, event):
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(BG_CARD))
        if not self._items:
            p.end()
            return

        font = QFont(self.font())
        font.setPointSize(10)
        fm = QFontMetrics(font)
        bold = QFont(font)
        bold.setBold(True)
        fm_b = QFontMetrics(bold)
        small = QFont(font)
        small.setPointSize(9)
        fm_s = QFontMetrics(small)

        w = self.width()
        total = sum(v for _, v in self._items) or 1
        max_value = max(v for _, v in self._items) or 1
        value_texts = [self._fmt(v) for _, v in self._items]

        rank_w = 30
        label_w = min(
            max(_tw(fm, label) for label, _ in self._items) + 10,
            int(w * 0.36),
        )
        value_w = max(_tw(fm_b, t) for t in value_texts) + 8
        pct_w = _tw(fm_s, "100,0%") + 6
        left = rank_w + label_w + 8
        track_w = max(40.0, w - left - value_w - pct_w - 22)

        for i, (label, value) in enumerate(self._items):
            y = 4 + i * self.ROW_H
            row = QRectF(0, y, w, self.ROW_H - 2)

            is_selected = bool(self._selected) and label == self._selected
            # при выбранной строке остальные приглушаются
            p.setOpacity(0.45 if (self._selected and not is_selected) else 1.0)

            if is_selected:
                p.setPen(QPen(QColor(ACCENT_SOFT_2), 1.2))
                p.setBrush(QColor(ACCENT_SOFT))
                p.drawRoundedRect(row.adjusted(0.6, 0.6, -0.6, -0.6), 8, 8)
            elif i == self._hover:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#f5faf7"))
                p.drawRoundedRect(row, 8, 8)

            # номер места
            badge = QRectF(4, y + (self.ROW_H - 2 - 22) / 2.0, 22, 22)
            p.setPen(Qt.NoPen)
            top3 = i == 0 and not _is_other(label)
            p.setBrush(QColor(ACCENT if top3 else TRACK_COLOR))
            p.drawRoundedRect(badge, 7, 7)
            p.setFont(small)
            p.setPen(QColor("#ffffff" if top3 else TEXT_MUTED))
            p.drawText(badge, Qt.AlignCenter,
                       "·" if _is_other(label) else str(i + 1))

            # название
            p.setFont(font)
            p.setPen(QColor(TEXT_MAIN))
            p.drawText(
                QRectF(rank_w, y, label_w, self.ROW_H - 2),
                Qt.AlignVCenter | Qt.AlignLeft,
                fm.elidedText(label, Qt.ElideRight, int(label_w - 6)),
            )

            # дорожка + столбец с градиентом
            bar_y = y + (self.ROW_H - 2 - self.BAR_H) / 2.0
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(TRACK_COLOR))
            p.drawRoundedRect(QRectF(left, bar_y, track_w, self.BAR_H), 8, 8)

            bar_w = max(8.0, track_w * (value / max_value) * self._progress)
            if _is_other(label):
                p.setBrush(QColor(OTHER_COLOR))
            else:
                g = QLinearGradient(left, 0, left + track_w, 0)
                g.setColorAt(0.0, QColor(ACCENT_LIGHT))
                g.setColorAt(1.0, QColor(ACCENT))
                p.setBrush(QBrush(g))
            p.drawRoundedRect(QRectF(left, bar_y, bar_w, self.BAR_H), 8, 8)

            # значение и доля
            vx = left + track_w + 10
            p.setFont(bold)
            p.setPen(QColor(TEXT_MAIN))
            p.drawText(QRectF(vx, y, value_w, self.ROW_H - 2),
                       Qt.AlignVCenter | Qt.AlignLeft, value_texts[i])
            p.setFont(small)
            p.setPen(QColor(TEXT_MUTED))
            p.drawText(QRectF(vx + value_w, y, pct_w, self.ROW_H - 2),
                       Qt.AlignVCenter | Qt.AlignRight,
                       pct_text(value / total * 100))
            p.setOpacity(1.0)
        p.end()


# ---------------------------------------------------------------------------
# Кольцевая диаграмма долей
# ---------------------------------------------------------------------------
class DonutChart(_AnimatedChart):
    LEGEND_ROW_H = 28
    RING_MAX = 190

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []
        self._fmt = str
        self._caption = ""

    def set_data(self, items, fmt, center_caption=""):
        self._items = list(items)
        self._fmt = fmt
        self._caption = center_caption
        self.setMinimumHeight(
            self.RING_MAX + 28 + len(self._items) * self.LEGEND_ROW_H + 8
        )
        self.replay()

    @staticmethod
    def _color(index, label):
        if _is_other(label):
            return QColor(OTHER_COLOR)
        return QColor(PALETTE[index % len(PALETTE)])

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(BG_CARD))
        total = sum(v for _, v in self._items)
        if not self._items or total <= 0:
            p.end()
            return

        w = self.width()
        side = max(110, min(self.RING_MAX, w - 40))
        ring = side * 0.17
        rect = QRectF((w - side) / 2.0, 6, side, side)
        arc_rect = rect.adjusted(ring / 2, ring / 2, -ring / 2, -ring / 2)

        # фоновое кольцо
        pen = QPen(QColor(TRACK_COLOR))
        pen.setWidthF(ring)
        pen.setCapStyle(Qt.FlatCap)
        p.setPen(pen)
        p.drawArc(arc_rect, 0, 360 * 16)

        # сектора: старт сверху, по часовой стрелке, с анимацией
        start = 90 * 16
        multiple = len(self._items) > 1
        for i, (label, value) in enumerate(self._items):
            full_span = -int(round(value / total * 360 * 16))
            span = int(full_span * self._progress)
            draw_span = span + 20 if (multiple and span < -40) else span
            pen.setColor(self._color(i, label))
            p.setPen(pen)
            p.drawArc(arc_rect, start, draw_span)
            start += full_span

        # текст в центре
        big = QFont(self.font())
        big.setPointSize(16)
        big.setBold(True)
        p.setFont(big)
        p.setPen(QColor(TEXT_MAIN))
        p.drawText(rect.adjusted(0, -12, 0, -12), Qt.AlignCenter,
                   self._fmt(total))
        if self._caption:
            sm = QFont(self.font())
            sm.setPointSize(9)
            p.setFont(sm)
            p.setPen(QColor(TEXT_MUTED))
            p.drawText(rect.adjusted(0, 26, 0, 26), Qt.AlignCenter,
                       self._caption)

        # легенда под кольцом
        font = QFont(self.font())
        font.setPointSize(10)
        fm = QFontMetrics(font)
        right_texts = []
        for _, value in self._items:
            right_texts.append(
                f"{self._fmt(value)}  ·  {pct_text(value / total * 100)}"
            )
        right_w = max(_tw(fm, t) for t in right_texts) + 6
        lx = 6
        label_w = max(50, w - right_w - lx - 34)
        y0 = rect.bottom() + 20
        p.setFont(font)
        for i, (label, _value) in enumerate(self._items):
            y = y0 + i * self.LEGEND_ROW_H
            p.setPen(Qt.NoPen)
            p.setBrush(self._color(i, label))
            p.drawRoundedRect(QRectF(lx, y + 8, 12, 12), 3, 3)
            p.setPen(QColor(TEXT_MAIN))
            p.drawText(
                QRectF(lx + 22, y, label_w, self.LEGEND_ROW_H),
                Qt.AlignVCenter | Qt.AlignLeft,
                fm.elidedText(label, Qt.ElideRight, int(label_w - 4)),
            )
            p.setPen(QColor(TEXT_MUTED))
            p.drawText(
                QRectF(w - right_w - 4, y, right_w, self.LEGEND_ROW_H),
                Qt.AlignVCenter | Qt.AlignRight, right_texts[i],
            )
        p.end()


# ---------------------------------------------------------------------------
# Карточки
# ---------------------------------------------------------------------------
class KpiCard(QFrame):
    """Карточка-показатель: подпись, крупное значение, пояснение."""

    def __init__(self, caption, value, hint="", is_text=False,
                 accent=False, parent=None):
        super().__init__(parent)
        self.setObjectName("kpiCard")
        bg = ACCENT_SOFT if accent else BG_CARD
        border = ACCENT_SOFT_2 if accent else BORDER
        self.setStyleSheet(
            f"QFrame#kpiCard {{ background-color: {bg}; "
            f"border: 1px solid {border}; border-radius: 14px; }}"
        )
        self.setMinimumHeight(98)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(3)

        cap = QLabel(caption)
        cap.setStyleSheet(
            f"color: {TEXT_MUTED}; font-size: 12px; font-weight: 600;"
        )
        val = QLabel(value)
        val.setWordWrap(True)
        size = 15 if is_text else 22
        color = ACCENT_PRESSED if accent else TEXT_MAIN
        val.setStyleSheet(
            f"color: {color}; font-size: {size}px; font-weight: 700;"
        )
        lay.addWidget(cap)
        lay.addWidget(val)
        if hint:
            h = QLabel(hint)
            h.setWordWrap(True)
            h.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 12px;")
            lay.addWidget(h)
        lay.addStretch()


class ChartCard(QFrame):
    """Белая карточка: заголовок, пояснение и график."""

    def __init__(self, chart, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(4)
        self._title = QLabel("")
        self._title.setObjectName("sectionTitle")
        self._subtitle = QLabel("")
        self._subtitle.setObjectName("pageSubtitle")
        self.chart = chart
        lay.addWidget(self._title)
        lay.addWidget(self._subtitle)
        lay.addSpacing(6)
        lay.addWidget(chart)

    def set_header(self, title, subtitle):
        self._title.setText(title)
        self._subtitle.setText(subtitle)


# ---------------------------------------------------------------------------
# Панель отчёта целиком
# ---------------------------------------------------------------------------
class ReportDashboard(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)

        self._message = QLabel("")
        self._message.setObjectName("notification")
        self._message.setWordWrap(True)
        root.addWidget(self._message)

        self._content = QWidget()
        self._content.setObjectName("clear")
        cl = QVBoxLayout(self._content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(16)

        self._kpi_host = QWidget()
        self._kpi_host.setObjectName("clear")
        self._kpi_row = QHBoxLayout(self._kpi_host)
        self._kpi_row.setContentsMargins(0, 0, 0, 0)
        self._kpi_row.setSpacing(14)
        cl.addWidget(self._kpi_host)

        self._trend_card = ChartCard(LineChart())
        cl.addWidget(self._trend_card)

        bottom = QHBoxLayout()
        bottom.setSpacing(16)
        self._rank_card = ChartCard(BarChart())
        self._share_card = ChartCard(DonutChart())
        bottom.addWidget(self._rank_card, 3, Qt.AlignTop)
        bottom.addWidget(self._share_card, 2, Qt.AlignTop)
        cl.addLayout(bottom)
        self._trend_default = None
        self._provider = None
        self._rank_card.chart.selected.connect(self._apply_trend)

        root.addWidget(self._content)
        self.show_message(
            "Нажмите на один из отчётов выше — здесь появится аналитика "
            "и графики за выбранный период."
        )

    def show_message(self, text):
        """Плашка вместо графиков (нет данных / подсказка)."""
        self._content.hide()
        self._message.setText(text)
        self._message.show()

    def _set_kpis(self, kpis):
        while self._kpi_row.count():
            item = self._kpi_row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        for caption, value, hint, is_text, accent in kpis:
            self._kpi_row.addWidget(
                KpiCard(caption, value, hint, is_text, accent), 1
            )

    def show_report(self, kpis, trend, rank, share):
        """kpis  — список (подпись, значение, пояснение, это_текст, акцент);
        trend — dict(title, subtitle, points, fmt, axis_fmt, integer,
                     provider); provider(название) -> dict(title, subtitle,
                     points) — динамика по выбранной услуге/врачу;
        rank  — dict(title, subtitle, items, fmt);
        share — dict(title, subtitle, items, fmt, caption)."""
        self._message.hide()
        self._set_kpis(kpis)

        self._trend_default = trend
        self._provider = trend.get("provider")

        self._rank_card.set_header(rank["title"], rank["subtitle"])
        self._rank_card.chart.set_data(rank["items"], rank["fmt"])

        self._share_card.set_header(share["title"], share["subtitle"])
        self._share_card.chart.set_data(
            share["items"], share["fmt"], share.get("caption", "")
        )
        # график динамики: общий или по выбранной (сохранённой) строке
        self._apply_trend(self._rank_card.chart.selected_label())
        self._content.show()

    def _apply_trend(self, label):
        """Перестраивает график динамики: общий (label пуст) или
        по выбранной услуге / выбранному врачу."""
        base = self._trend_default
        if base is None:
            return
        data = base
        if label and self._provider is not None:
            data = self._provider(label)
        self._trend_card.set_header(data["title"], data["subtitle"])
        self._trend_card.chart.set_data(
            data["points"], base["fmt"], base["axis_fmt"],
            base.get("integer", False),
        )

    def select_item(self, label):
        """Выбор строки извне (например, клик по строке таблицы отчёта)."""
        if self._content.isHidden():
            return
        chart = self._rank_card.chart
        if chart.has_label(label):
            chart.select(label)