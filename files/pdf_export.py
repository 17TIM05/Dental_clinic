"""
Экспорт отчётов в PDF. Многостраничная версия через QPainter.

Оформление отчёта:
  • шапка с логотипом клиники, номером и датой отчёта;
  • блок реквизитов (период, кто сформировал, когда);
  • методика расчёта и сводные показатели;
  • таблица с порядковыми номерами, долей в процентах и строкой «Итого»;
  • блок подписи ответственного лица;
  • на каждой странице — колонтитул с номером страницы.
"""
from datetime import datetime
from html import escape

from PyQt5.QtPrintSupport import QPrinter
from PyQt5.QtGui import (
    QTextDocument, QPainter, QAbstractTextDocumentLayout, QImage, QFont,
    QColor, QPen,
)
from PyQt5.QtWidgets import QFileDialog
from PyQt5.QtCore import QRectF, QSizeF, QUrl, Qt
from PyQt5.QtSvg import QSvgRenderer


CLINIC_NAME = "Стоматологическая клиника «Дентал»"
SYSTEM_NAME = "АИС «Учёт записи пациентов на приём в стоматологическую клинику»"
LOGO_RESOURCE = "dental-logo"

ACCENT = "#2f9e64"
ACCENT_DARK = "#1f6b44"
ACCENT_SOFT = "#e8f5ee"
ZEBRA = "#f7faf8"
BORDER = "#d5e0da"
MUTED = "#6b7a72"

FOOTER_HEIGHT = 34   # высота колонтитула внизу страницы, px


_BASE_CSS = f"""
    body {{ font-family: "Segoe UI", Arial, sans-serif; color: #1a1d1f;
           font-size: 13px; }}
    .clinic {{ font-size: 18px; font-weight: 700; color: {ACCENT_DARK}; }}
    .clinic-sub {{ font-size: 11px; color: {MUTED}; }}
    .doc-label {{ font-size: 11px; font-weight: 700; color: {MUTED};
                 letter-spacing: 2px; }}
    .doc-no {{ font-size: 15px; font-weight: 700; color: #1a1d1f; }}
    h2 {{ font-size: 21px; margin: 18px 0 10px 0; color: #1a1d1f; }}
    .meta-k {{ color: {MUTED}; font-size: 12px; }}
    .meta-v {{ font-size: 12px; font-weight: 600; }}
    .note {{ color: {MUTED}; font-size: 11px; margin: 10px 0 0 0; }}
    .kpi-v {{ font-size: 18px; font-weight: 700; color: {ACCENT_DARK}; }}
    .kpi-k {{ font-size: 11px; color: {MUTED}; }}
    table.data {{ border-collapse: collapse; margin-top: 16px; }}
    table.data th {{ background-color: {ACCENT}; color: white; font-size: 12px;
                    font-weight: 700; padding: 9px 8px; text-align: left;
                    border: 1px solid {ACCENT}; }}
    table.data td {{ padding: 8px 8px; font-size: 12px;
                    border: 1px solid {BORDER}; }}
    .num {{ text-align: right; }}
    .idx {{ color: {MUTED}; text-align: center; }}
    .total-row {{ font-weight: 700; }}
    .conclusion {{ font-weight: 700; margin-top: 16px; font-size: 13px;
                  color: {ACCENT_DARK}; }}
    .empty {{ color: {MUTED}; font-size: 13px; margin-top: 18px; }}
    .sign {{ font-size: 12px; color: #1a1d1f; }}
    .sign-cap {{ font-size: 11px; color: {MUTED}; }}
"""


# ================= ФОРМАТИРОВАНИЕ =================
def _fmt_date(d):
    if d is None:
        return ""
    try:
        return d.strftime("%d.%m.%Y")
    except AttributeError:
        return str(d)


def _money(value):
    """4500 → «4 500,00»"""
    return f"{float(value):,.2f}".replace(",", " ").replace(".", ",")


def _int(value):
    return f"{int(value):,}".replace(",", " ")


def _pct(part, whole):
    if not whole:
        return "0,0 %"
    return f"{part * 100.0 / whole:.1f} %".replace(".", ",")


# ================= ЭКСПОРТ =================
def _logo_image(size=128):
    """Логотип клиники (logo.svg) в виде картинки для отчёта."""
    renderer = QSvgRenderer("logo.svg")
    if not renderer.isValid():
        return None
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter)
    painter.end()
    return image


def export_report_to_pdf(html_body, default_name, parent=None):
    path, _ = QFileDialog.getSaveFileName(
        parent, "Сохранить отчёт в PDF", default_name, "PDF (*.pdf)"
    )
    if not path:
        return False
    if not path.lower().endswith(".pdf"):
        path += ".pdf"

    try:
        printer = QPrinter(QPrinter.ScreenResolution)
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(path)
        printer.setPageSize(QPrinter.A4)
        printer.setOrientation(QPrinter.Portrait)
        printer.setPageMargins(15, 15, 15, 12, QPrinter.Millimeter)

        logo = _logo_image()
        page_rect = printer.pageRect(QPrinter.DevicePixel)
        page_width = page_rect.width()
        # Нижняя часть страницы отводится под колонтитул
        content_height = page_rect.height() - FOOTER_HEIGHT

        def make_doc(html):
            d = QTextDocument()
            d.setDefaultFont(QFont("Segoe UI", 10))
            if logo is not None:
                d.addResource(QTextDocument.ImageResource,
                              QUrl(LOGO_RESOURCE), logo)
            d.setHtml(html)
            d.setDocumentMargin(0)
            d.setPageSize(QSizeF(page_width, content_height))
            return d

        # 1-й проход: проверяем, не разрывается ли «хвост» отчёта
        # (последние строки, «Итого», подпись) между страницами
        plan = _plan_tail_breaks(make_doc(html_body), content_height)
        doc = make_doc(_resolve_tail_breaks(html_body, plan))
        page_count = max(1, doc.pageCount())

        generated = datetime.now().strftime("%d.%m.%Y %H:%M")
        footer_font = QFont("Segoe UI", 8)

        painter = QPainter()
        if not painter.begin(printer):
            return False

        try:
            layout = doc.documentLayout()
            for page in range(page_count):
                if page > 0:
                    printer.newPage()

                painter.save()
                painter.translate(0, -page * content_height)
                ctx = QAbstractTextDocumentLayout.PaintContext()
                ctx.clip = QRectF(0, page * content_height,
                                  page_width, content_height)
                layout.draw(painter, ctx)
                painter.restore()

                # ---------- Колонтитул ----------
                y = content_height + 10
                painter.setPen(QPen(QColor(BORDER), 1))
                painter.drawLine(0, int(y), int(page_width), int(y))
                painter.setFont(footer_font)
                painter.setPen(QColor(MUTED))
                text_rect = QRectF(0, y + 4, page_width, FOOTER_HEIGHT - 14)
                painter.drawText(
                    text_rect, Qt.AlignLeft | Qt.AlignVCenter,
                    f"{CLINIC_NAME}  ·  сформировано {generated}"
                )
                painter.drawText(
                    text_rect, Qt.AlignRight | Qt.AlignVCenter,
                    f"Страница {page + 1} из {page_count}"
                )
        finally:
            painter.end()

        return True
    except Exception as e:
        print(f"PDF export error: {e}")
        return False


# ================= СБОРКА ДОКУМЕНТА =================
def _doc_number(suffix=None):
    number = datetime.now().strftime("%Y%m%d-%H%M")
    return f"{number}-{suffix}" if suffix else number


def _header_html(title, period_text, admin_name, doc_no, now):
    return f"""
        <table width="100%" cellspacing="0" cellpadding="0">
          <tr>
            <td width="66" valign="middle">
              <img src="{LOGO_RESOURCE}" width="56" height="56">
            </td>
            <td valign="middle">
              <span class="clinic">{escape(CLINIC_NAME)}</span><br>
              <span class="clinic-sub">{escape(SYSTEM_NAME)}</span>
            </td>
            <td align="right" valign="middle" width="150">
              <span class="doc-label">ОТЧЁТ</span><br>
              <span class="doc-no">№ {doc_no}</span><br>
              <span class="clinic-sub">от {now[:10]}</span>
            </td>
          </tr>
        </table>
        <table width="100%" cellspacing="0" cellpadding="0" style="margin-top: 10px;">
          <tr><td bgcolor="{ACCENT}" style="font-size: 2px;">&nbsp;</td></tr>
        </table>

        <h2>{escape(title)}</h2>

        <table width="100%" cellspacing="0" cellpadding="7" bgcolor="{ZEBRA}">
          <tr>
            <td width="28%"><span class="meta-k">Отчётный период</span></td>
            <td><span class="meta-v">{escape(period_text)}</span></td>
          </tr>
          <tr>
            <td><span class="meta-k">Сформировал</span></td>
            <td><span class="meta-v">{escape(admin_name)}, администратор</span></td>
          </tr>
          <tr>
            <td><span class="meta-k">Дата и время формирования</span></td>
            <td><span class="meta-v">{now}</span></td>
          </tr>
        </table>
    """


def _signature_html(admin_name):
    return f"""
        <table width="100%" cellspacing="0" cellpadding="0" style="margin-top: 46px;">
          <tr>
            <td width="55%" valign="top">
              <span class="sign-cap">Ответственное лицо</span><br><br>
              <span class="sign">______________________ / {escape(admin_name)} /</span>
            </td>
            <td width="45%" align="right" valign="top">
              <span class="sign-cap">Дата</span><br><br>
              <span class="sign">«____» ________________ 20____ г.</span>
            </td>
          </tr>
        </table>
    """


# Метки «хвоста» отчёта (последние строки таблицы + «Итого» + подпись).
# При экспорте по ним определяется, не разрывается ли хвост между страницами.
_MARK_START = "§§TAIL-START§§"
_MARK_END = "§§TAIL-END§§"
_MARK_START_HTML = ('<p style="margin:0; font-size:1px; color:#ffffff;">'
                    + _MARK_START + "</p>")
_MARK_END_HTML = ('<p style="margin:0; font-size:1px; color:#ffffff;">'
                  + _MARK_END + "</p>")
_BREAK_HTML = ('<p style="margin:0; font-size:1px; color:#ffffff; '
               'page-break-before: always;">&nbsp;</p>')


def _with_signature(body_html, admin_name, keep_rows=3):
    """Тело отчёта + подпись. Последняя таблица делится на две: основную и
    «хвост» (keep_rows строк данных, «Итого», пояснение и подпись). Между
    ними и после подписи ставятся невидимые метки: при экспорте в PDF
    по ним проверяется, умещается ли хвост на одной странице, и если нет —
    он целиком переносится на новую страницу (с повтором шапки таблицы),
    чтобы подпись не оставалась одна. Короткие таблицы не меняются."""
    sign = _signature_html(admin_name)
    start = body_html.rfind('<table class="data"')
    if start < 0:
        return body_html + sign
    end = body_html.find("</table>", start)
    if end < 0:
        return body_html + sign
    table = body_html[start:end]
    after = body_html[end + len("</table>"):]
    row_starts = []
    pos = 0
    while True:
        pos = table.find("<tr", pos)
        if pos < 0:
            break
        row_starts.append(pos)
        pos += 3
    # шапка + не менее (keep_rows + «Итого») строк данных
    if len(row_starts) < keep_rows + 3:
        return body_html + sign
    split = row_starts[-(keep_rows + 1)]            # keep_rows строк + «Итого»
    open_tag = table[:table.find(">") + 1]
    header_row = table[row_starts[0]:row_starts[1]]
    head_part = body_html[:start] + table[:split] + "</table>"
    tail_table = open_tag + header_row + table[split:] + "</table>"
    return (head_part + _MARK_START_HTML + tail_table + after + sign
            + _MARK_END_HTML)


def _plan_tail_breaks(doc, content_height):
    """Для каждого хвоста: True, если он разрывается между страницами."""
    layout = doc.documentLayout()
    starts, ends = [], []
    block = doc.begin()
    while block.isValid():
        text = block.text().strip()
        if text == _MARK_START:
            starts.append(layout.blockBoundingRect(block).top())
        elif text == _MARK_END:
            ends.append(layout.blockBoundingRect(block).top())
        block = block.next()
    if len(starts) != len(ends):
        return []
    return [int(s // content_height) != int(e // content_height)
            for s, e in zip(starts, ends)]


def _resolve_tail_breaks(html, plan):
    """Убирает метки; перед разорванным хвостом вставляет разрыв страницы."""
    parts = html.split(_MARK_START_HTML)
    out = parts[0]
    for i, part in enumerate(parts[1:]):
        out += (_BREAK_HTML if i < len(plan) and plan[i] else "") + part
    return out.replace(_MARK_END_HTML, "")


def build_report_html(title, period_text, admin_name, body_html,
                      with_header=True):
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    header = ""
    if with_header:
        header = _header_html(title, period_text, admin_name,
                              _doc_number(), now)
    return f"""
    <html>
    <head><style>{_BASE_CSS}</style></head>
    <body>
        {header}
        {_with_signature(body_html, admin_name)}
    </body>
    </html>
    """


def build_combined_html(reports, period_text, admin_name):
    """Склеивает несколько отчётов с разрывом страниц."""
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    parts = []
    for i, r in enumerate(reports):
        style = 'style="page-break-before: always;"' if i > 0 else ''
        parts.append(f"""
            <div {style}>
                {_header_html(r['title'], period_text, admin_name,
                              _doc_number(i + 1), now)}
                {_with_signature(r['body'], admin_name)}
            </div>
        """)
    return f"""
    <html>
    <head><style>{_BASE_CSS}</style></head>
    <body>{''.join(parts)}</body>
    </html>
    """


# ================= ЧАСТИ ОТЧЁТОВ =================
def _note(text):
    return f"<p class='note'>{escape(text)}</p>"


def _kpis(items):
    """Ряд сводных показателей: [(значение, подпись), ...]."""
    cells = []
    for i, (value, caption) in enumerate(items):
        gap = '<td width="2%"></td>' if i > 0 else ""
        cells.append(
            f'{gap}<td bgcolor="{ACCENT_SOFT}" valign="top">'
            f'<span class="kpi-v">{escape(str(value))}</span><br>'
            f'<span class="kpi-k">{escape(caption)}</span></td>'
        )
    return (
        '<table width="100%" cellspacing="0" cellpadding="10" '
        'style="margin-top: 14px;"><tr>' + "".join(cells) + "</tr></table>"
    )


def _data_table(headers, rows, total_row=None):
    """headers: [(текст, css-класс, ширина%)]; rows: списки ячеек (уже экранированы)."""
    head = "".join(
        f'<th width="{w}%" class="{cls}">{escape(t)}</th>' for t, cls, w in headers
    )
    body = []
    for i, cells in enumerate(rows):
        bg = f' bgcolor="{ZEBRA}"' if i % 2 else ""
        tds = "".join(
            f'<td class="{headers[j][1]}">{c}</td>' for j, c in enumerate(cells)
        )
        body.append(f"<tr{bg}>{tds}</tr>")
    if total_row:
        tds = "".join(
            f'<td class="{headers[j][1]}"><b>{c}</b></td>'
            for j, c in enumerate(total_row)
        )
        body.append(f'<tr bgcolor="{ACCENT_SOFT}" class="total-row">{tds}</tr>')
    return (
        '<table class="data" width="100%" cellspacing="0">'
        f"<tr>{head}</tr>{''.join(body)}</table>"
    )


def _empty():
    return "<p class='empty'>За выбранный период данных нет.</p>"


def html_revenue(rows):
    body = _note(
        "Учитываются только приёмы со статусом «Выполнена» с датой приёма "
        "в отчётном периоде. Стоимость берётся по цене, зафиксированной "
        "в момент оформления записи."
    )
    if not rows:
        return body + _empty()

    total = sum(float(r["total"]) for r in rows)
    body += _kpis([
        (f"{_money(total)} руб.", "Суммарный доход за период"),
        (_int(len(rows)), "Услуг, принёсших доход"),
        (f"{_money(total / len(rows))} руб.", "Средний доход на услугу"),
    ])
    table_rows = [
        [str(i), escape(str(r["service"])), _money(r["total"]),
         _pct(float(r["total"]), total)]
        for i, r in enumerate(rows, start=1)
    ]
    body += _data_table(
        [("№", "idx", 7), ("Услуга", "", 55), ("Доход, руб.", "num", 22),
         ("Доля", "num", 16)],
        table_rows,
        total_row=["", "Итого", _money(total), "100,0 %"],
    )
    body += (f"<p class='conclusion'>Суммарный доход за период: "
             f"{_money(total)} руб.</p>")
    return body


def html_popular(rows):
    body = _note(
        "Учитываются приёмы со статусом «Выполнена» с датой приёма "
        "в отчётном периоде. По каждой услуге считается число оказанных приёмов."
    )
    if not rows:
        return body + _empty()

    total = sum(int(r["cnt"]) for r in rows)
    top = rows[0]
    body += _kpis([
        (_int(len(rows)), "Оказанных услуг (видов)"),
        (str(top["service"]), "Самая востребованная услуга"),
        (_int(top["cnt"]), "Приёмов у лидера"),
    ])
    table_rows = [
        [str(i), escape(str(r["service"])), _int(r["cnt"]),
         _pct(int(r["cnt"]), total)]
        for i, r in enumerate(rows, start=1)
    ]
    body += _data_table(
        [("№", "idx", 7), ("Услуга", "", 58), ("Приёмов", "num", 18),
         ("Доля", "num", 17)],
        table_rows,
        total_row=["", "Итого", _int(total), "100,0 %"],
    )
    body += (f"<p class='conclusion'>Самая востребованная услуга за период: "
             f"{escape(str(top['service']))} ({_int(top['cnt'])} приёмов)</p>")
    return body


def html_load(rows):
    body = _note(
        "Учитываются приёмы со статусом «Выполнена» с датой приёма "
        "в отчётном периоде."
    )
    if not rows:
        return body + _empty()

    total = sum(int(r["cnt"]) for r in rows)
    top = rows[0]
    avg = f"{total / len(rows):.1f}".replace(".", ",")
    body += _kpis([
        (_int(total), "Завершённых приёмов"),
        (_int(len(rows)), "Врачей с приёмами"),
        (avg, "Приёмов в среднем на врача"),
    ])
    table_rows = [
        [str(i), escape(str(r["dentist"])), _int(r["cnt"]),
         _pct(int(r["cnt"]), total)]
        for i, r in enumerate(rows, start=1)
    ]
    body += _data_table(
        [("№", "idx", 7), ("Врач", "", 58), ("Приёмов", "num", 18),
         ("Доля", "num", 17)],
        table_rows,
        total_row=["", "Итого", _int(total), "100,0 %"],
    )
    body += (f"<p class='conclusion'>Самый загруженный врач за период: "
             f"{escape(str(top['dentist']))} ({_int(top['cnt'])} приёмов)</p>")
    return body