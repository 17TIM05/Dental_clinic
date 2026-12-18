
from datetime import datetime, timedelta
import os
import logging
from pathlib import Path
from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import RealDictCursor, execute_values

load_dotenv(Path(__file__).resolve().parent.parent / '.env', override=False)
logger = logging.getLogger(__name__)


def connection_config():
    password = os.getenv('DB_PASSWORD')
    if not password:
        raise psycopg2.OperationalError('Укажите DB_PASSWORD в локальном файле .env')
    return dict(host=os.getenv('DB_HOST', 'localhost'),
                port=os.getenv('DB_PORT', '5432'),
                dbname=os.getenv('DB_NAME', 'dental_clinic'),
                user=os.getenv('DB_USER', 'postgres'), password=password,
                connect_timeout=5)

SLOT_STEP_MINUTES = 15

# Рабочие часы клиники: раньше 08:00 и позже 20:00 слоты не создаются,
# и пациент не может на это время записаться.
WORK_DAY_START = "08:00"
WORK_DAY_END = "20:00"


def get_connection():
    return psycopg2.connect(**connection_config(), cursor_factory=RealDictCursor)


def run_query(query, params=None, fetch=True, commit=False):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(query, params or ())
            result = cur.fetchall() if fetch else None
            if commit:
                conn.commit()
            return result
    except psycopg2.Error as exc:
        conn.rollback()
        logger.warning('Database operation failed: SQLSTATE=%s', exc.pgcode)
        raise
    except Exception:
        conn.rollback()
        logger.error('Unexpected query processing failure')
        raise
    finally:
        conn.close()


def fmt_date(d):
    if d is None:
        return ""
    try:
        return d.strftime("%d.%m.%Y")
    except AttributeError:
        return str(d)


def fmt_time(t):
    if t is None:
        return ""
    try:
        return t.strftime("%H:%M")
    except AttributeError:
        return str(t)[:5]


def fmt_dt(d, t):
    return f"{fmt_date(d)} {fmt_time(t)}".strip()


WEEKDAYS_RU = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


def fmt_weekday_short(d):
    try:
        return WEEKDAYS_RU[d.weekday()]
    except (AttributeError, IndexError):
        return ""


def apply_no_show_safety_net():
    """Автоматически переводит прошедшие записи со статусом 'Ожидает'
    в статус 'Требует проверки'. Использует справочник статусов (3НФ)."""
    run_query(
        """
        UPDATE appointments a
        SET status_id = (
            SELECT id FROM appointment_statuses WHERE name = 'Требует проверки'
        )
        FROM timeslots t
        WHERE a.slot_id = t.id
          AND t.slot_date < CURRENT_DATE
          AND a.status_id = (
              SELECT id FROM appointment_statuses WHERE name = 'Ожидает'
          );
        """,
        fetch=False, commit=True,
    )


def _minutes(t):
    return t.hour * 60 + t.minute


def visible_minutes_range(slots, start_min, end_min):
    """Диапазон строк сетки расписания (в минутах от полуночи).

    Сетка строится по фактическим слотам из БД: если в базе есть слоты
    раньше «С» или позже «До», диапазон расширяется, чтобы врач и
    администратор видели ровно те слоты, на которые может записаться
    пациент. Всё ограничено рабочими часами клиники и выровнено по 30 мин."""
    work_start = _minutes(datetime.strptime(WORK_DAY_START, "%H:%M"))
    work_end = _minutes(datetime.strptime(WORK_DAY_END, "%H:%M"))
    lo, hi = start_min, end_min
    for s in slots:
        st = _minutes(s["start_time"])
        en = _minutes(s["end_time"]) or 24 * 60   # 00:00 = конец суток
        if st >= work_start and en <= work_end:
            lo = min(lo, st)
            hi = max(hi, en)
    lo = max(work_start, lo - lo % 30)
    hi = min(work_end, hi + (-hi) % 30)
    return lo, hi


def generate_slots_batch(dentist_id, start_date, days_count,
                          start_time_str, end_time_str,
                          skip_weekends=True):
    start_t = datetime.strptime(start_time_str, "%H:%M")
    end_t = datetime.strptime(end_time_str, "%H:%M")
    # Ограничиваем сетку рабочими часами клиники
    start_t = max(start_t, datetime.strptime(WORK_DAY_START, "%H:%M"))
    end_t = min(end_t, datetime.strptime(WORK_DAY_END, "%H:%M"))
    if start_t >= end_t:
        return 0

    dates = []
    for i in range(days_count):
        d = start_date + timedelta(days=i)
        if skip_weekends and d.weekday() >= 5:
            continue
        dates.append(d)
    if not dates:
        return 0

    time_list = []
    cur = start_t
    while cur + timedelta(minutes=SLOT_STEP_MINUTES) <= end_t:
        time_list.append(cur.strftime("%H:%M"))
        cur += timedelta(minutes=SLOT_STEP_MINUTES)

    conn = get_connection()
    try:
        with conn.cursor() as cur_:
            min_date = min(dates); max_date = max(dates)
            cur_.execute(
                """SELECT slot_date, start_time FROM timeslots
                   WHERE dentist_id=%s AND slot_date BETWEEN %s AND %s""",
                (dentist_id, min_date, max_date),
            )
            existing = set()
            for row in cur_.fetchall():
                existing.add((row["slot_date"], str(row["start_time"])[:5]))

        to_insert = []
        for d in dates:
            for t_str in time_list:
                if (d, t_str) in existing:
                    continue
                t_obj = datetime.strptime(t_str, "%H:%M")
                t_end = (t_obj + timedelta(minutes=SLOT_STEP_MINUTES)).strftime("%H:%M")
                to_insert.append((dentist_id, d, t_str, t_end, "свободен"))

        if not to_insert:
            return 0

        with conn.cursor() as cur_:
            execute_values(
                cur_,
                """INSERT INTO timeslots
                   (dentist_id, slot_date, start_time, end_time, status)
                   VALUES %s""",
                to_insert,
            )
        conn.commit()
        return len(to_insert)
    finally:
        conn.close()


def get_dentist_rating(dentist_id):
    """Возвращает (avg_rating, reviews_count)."""
    row = run_query(
        """SELECT COALESCE(AVG(rating), 0) AS avg_rating, COUNT(*) AS cnt
           FROM reviews WHERE dentist_id=%s""",
        (dentist_id,),
    )[0]
    avg = float(row["avg_rating"] or 0)
    return round(avg, 1), int(row["cnt"])


def get_dentists_with_ratings():
    """Возвращает список врачей с рейтингом и числом отзывов (со справочниками)."""
    return run_query(
        """SELECT d.id, d.full_name,
                  s.name AS specialization,
                  c.name AS category,
                  d.experience_years, d.phone,
                  COALESCE(AVG(r.rating), 0) AS avg_rating,
                  COUNT(r.id) AS reviews_count
           FROM dentists d
           LEFT JOIN specializations s ON s.id = d.specialization_id
           LEFT JOIN dentist_categories c ON c.id = d.category_id
           LEFT JOIN reviews r ON r.dentist_id = d.id
           GROUP BY d.id, s.name, c.name
           ORDER BY d.full_name"""
    )

# =========================================================
# АТОМАРНЫЕ ОПЕРАЦИИ С ЗАПИСЯМИ
# Все шаги выполняются в одной транзакции: либо запись/отмена проходит
# целиком, либо база остаётся без изменений. Это исключает двойную
# запись на одно время (два пациента нажали «Записаться» одновременно)
# и «полузаписи», если соединение оборвалось посередине.
# =========================================================
class BookingError(Exception):
    """Запись невозможна по понятной пользователю причине."""


def _status_id(cur, name):
    cur.execute("SELECT id FROM appointment_statuses WHERE name=%s", (name,))
    row = cur.fetchone()
    return row["id"] if row else None


def book_appointment(patient_id, dentist_id, service_id, slot_ids):
    """Оформляет запись на цепочку слотов. Возвращает id записи
    или выбрасывает BookingError с текстом для пользователя."""
    slot_ids = list(slot_ids)
    if not slot_ids or len(set(slot_ids)) != len(slot_ids):
        raise BookingError("Выберите корректное время приёма.")
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM patients WHERE id=%s AND NOT is_deleted AND NOT is_blocked FOR UPDATE", (patient_id,))
            if not cur.fetchone():
                raise BookingError("Учётная запись пациента недоступна.")
            cur.execute(
                "SELECT price FROM services WHERE id=%s AND is_deleted=FALSE",
                (service_id,),
            )
            service = cur.fetchone()
            if not service:
                raise BookingError(
                    "Эта услуга больше недоступна. Обновите страницу записи."
                )

            cur.execute(
                "SELECT 1 FROM dentists WHERE id=%s AND is_deleted=FALSE",
                (dentist_id,),
            )
            if not cur.fetchone():
                raise BookingError(
                    "Врач больше не ведёт приём. Выберите другого врача."
                )

            # Блокируем слоты до конца транзакции и проверяем, что все
            # они по-прежнему свободны и ещё не наступили
            cur.execute(
                """SELECT id, slot_date, start_time, end_time
                   FROM timeslots
                   WHERE id = ANY(%s) AND dentist_id = %s
                     AND status = 'свободен'
                     AND (slot_date > CURRENT_DATE
                          OR (slot_date = CURRENT_DATE AND start_time > LOCALTIME))
                   ORDER BY start_time
                   FOR UPDATE""",
                (slot_ids, dentist_id),
            )
            locked = cur.fetchall()
            if len(locked) != len(slot_ids):
                raise BookingError(
                    "Это время только что заняли или оно уже прошло.\n"
                    "Выберите, пожалуйста, другое время."
                )

            waiting_id = _status_id(cur, "Ожидает")

            # Пациент не может быть записан на одно и то же время дважды
            # (например, к двум разным врачам)
            cur.execute(
                """SELECT 1
                   FROM appointments a
                   JOIN appointment_slots aps ON aps.appointment_id = a.id
                   JOIN timeslots t ON t.id = aps.slot_id
                   WHERE a.patient_id = %s AND a.status_id = %s
                     AND t.slot_date = %s
                     AND t.start_time < %s AND t.end_time > %s
                   LIMIT 1""",
                (patient_id, waiting_id, locked[0]["slot_date"],
                 locked[-1]["end_time"], locked[0]["start_time"]),
            )
            if cur.fetchone():
                raise BookingError(
                    "У вас уже есть запись, пересекающаяся с этим временем."
                )

            cur.execute(
                """INSERT INTO appointments
                   (patient_id, dentist_id, service_id, slot_id,
                    status_id, price_at_moment)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   RETURNING id""",
                (patient_id, dentist_id, service_id, slot_ids[0],
                 waiting_id, service["price"]),
            )
            appointment_id = cur.fetchone()["id"]

            cur.execute(
                "UPDATE timeslots SET status='занят' WHERE id = ANY(%s)",
                (slot_ids,),
            )
            execute_values(
                cur,
                """INSERT INTO appointment_slots (appointment_id, slot_id)
                   VALUES %s ON CONFLICT DO NOTHING""",
                [(appointment_id, s) for s in slot_ids],
            )
        conn.commit()
        return appointment_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cancel_appointment(appointment_id, admin_id=None):
    """Отменяет запись со статусом «Ожидает» и освобождает её слоты.
    admin_id — кто отменил (None = пациент сам).
    Возвращает False, если запись уже не в статусе «Ожидает»."""
    rows = run_query("CALL cancel_clinic_appointment(%s, %s, %s)",
                     (appointment_id, admin_id, False), commit=True)
    return bool(rows[0]['p_cancelled'])


def find_deletable_free_slots(dentist_id, slot_date, start_times):
    """Слоты для удаления по клику на свободную ячейку расписания.
    Возвращает (все_слоты, можно_удалить, есть_занятые, есть_связанные_с_историей).
    Слот, на который ссылается отменённая запись (appointments.slot_id),
    удалить нельзя: это нарушило бы внешний ключ и историю записей."""
    rows = run_query(
        """SELECT t.id, t.status,
                  EXISTS (SELECT 1 FROM appointments a
                          WHERE a.slot_id = t.id) AS referenced
           FROM timeslots t
           WHERE t.dentist_id = %s AND t.slot_date = %s
             AND t.start_time IN %s""",
        (dentist_id, slot_date, tuple(start_times)),
    )
    has_busy = any(r["status"] == "занят" for r in rows)
    has_referenced = any(r["referenced"] for r in rows)
    deletable = [r for r in rows
                 if r["status"] != "занят" and not r["referenced"]]
    return rows, deletable, has_busy, has_referenced


def fmt_money(value):
    """4500 → «4 500,00 руб.»"""
    if value is None:
        return "—"
    return f"{float(value):,.2f}".replace(",", " ").replace(".", ",") + " руб."


PHONE_TAKEN_MESSAGE = "Этот номер телефона уже используется другим человеком."


def phone_taken(phone, exclude_patient_id=None, exclude_dentist_id=None):
    """Телефон личный: он не должен совпадать ни с номером другого пациента,
    ни с номером врача (удалённые учётные записи не учитываются).
    Сравниваются только цифры, поэтому +7-901-234-56-78, 89012345678 и
    +7 (901) 234-56-78 — один и тот же номер, даже если в БД он записан
    в другом виде. Свою запись можно исключить.
    Возвращает текст ошибки или None."""
    from validators import normalize_phone
    digits = "".join(ch for ch in normalize_phone(phone) if ch.isdigit())
    if len(digits) == 11 and digits[0] == "8":
        digits = "7" + digits[1:]
    rows = run_query(
        """SELECT 1 FROM patients
           WHERE is_deleted = FALSE AND id <> %s
             AND regexp_replace(
                   regexp_replace(COALESCE(phone, ''), '\\D', '', 'g'),
                   '^8', '7') = %s
           UNION ALL
           SELECT 1 FROM dentists
           WHERE is_deleted = FALSE AND id <> %s
             AND regexp_replace(
                   regexp_replace(COALESCE(phone, ''), '\\D', '', 'g'),
                   '^8', '7') = %s""",
        (exclude_patient_id or 0, digits, exclude_dentist_id or 0, digits),
    )
    return PHONE_TAKEN_MESSAGE if rows else None