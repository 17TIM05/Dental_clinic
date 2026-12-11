-- =========================================================
-- Схема БД АИС «Учёт записи пациентов на приём
-- в стоматологическую клинику» (3НФ)
-- =========================================================

DROP TABLE IF EXISTS reviews CASCADE;
DROP TABLE IF EXISTS appointment_slots CASCADE;
DROP TABLE IF EXISTS appointments CASCADE;
DROP TABLE IF EXISTS timeslots CASCADE;
DROP TABLE IF EXISTS services CASCADE;
DROP TABLE IF EXISTS admins CASCADE;
DROP TABLE IF EXISTS patients CASCADE;
DROP TABLE IF EXISTS dentists CASCADE;
DROP TABLE IF EXISTS specializations CASCADE;
DROP TABLE IF EXISTS dentist_categories CASCADE;
DROP TABLE IF EXISTS appointment_statuses CASCADE;

-- ================= СПРАВОЧНИКИ (для 3НФ) =================

-- Специализации врачей
-- is_active — признак «используется»: специализация, на которую ссылается
-- история (удалённые врачи/услуги), не удаляется, а скрывается из списков.
CREATE TABLE specializations (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

-- Категории врачей (квалификационные)
CREATE TABLE dentist_categories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(50) NOT NULL UNIQUE,
    description TEXT
);

-- Статусы приёмов
CREATE TABLE appointment_statuses (
    id SERIAL PRIMARY KEY,
    name VARCHAR(30) NOT NULL UNIQUE,
    description TEXT
);

-- ================= ОСНОВНЫЕ ТАБЛИЦЫ =================

-- Пароли хранятся не открытым текстом, а в виде
--   pbkdf2_sha256$<итераций>$<соль>$<хеш>  (PBKDF2-HMAC-SHA256, своя соль
-- у каждого пароля; около 120 символов, поэтому password_hash VARCHAR(255)).
-- Старый формат (SHA-256, 64 символа) программа тоже принимает и при первом
-- входе пользователя сама заменяет на новый.
-- Врачи
CREATE TABLE dentists (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    phone VARCHAR(20),
    employee_number VARCHAR(20) UNIQUE,
    experience_years INTEGER DEFAULT 0,
    specialization_id INTEGER NOT NULL REFERENCES specializations(id),
    category_id INTEGER REFERENCES dentist_categories(id),
    login VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE
);

-- Пациенты
CREATE TABLE patients (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    phone VARCHAR(20),
    email VARCHAR(100),
    birth_date DATE,
    address VARCHAR(255),
    policy_number VARCHAR(50),
    login VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    is_blocked BOOLEAN NOT NULL DEFAULT FALSE,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE
);

-- Администраторы
CREATE TABLE admins (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    login VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL
);

-- Услуги
-- is_deleted — мягкое удаление: услуга, по которой есть записи, физически
-- не удаляется, а скрывается из списков выбора (история приёмов и отчёты
-- продолжают показывать её под прежним названием и ценой).
CREATE TABLE services (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    price NUMERIC(10, 2) NOT NULL,
    duration_minutes INTEGER NOT NULL,
    description TEXT,
    required_specialization_id INTEGER REFERENCES specializations(id),
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE
);

-- Слоты времени
CREATE TABLE timeslots (
    id SERIAL PRIMARY KEY,
    dentist_id INTEGER NOT NULL REFERENCES dentists(id) ON DELETE CASCADE,
    slot_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'свободен'
        CHECK (status IN ('свободен', 'занят'))
);

-- Записи на приём
-- price_at_moment — цена услуги, зафиксированная в момент оформления записи.
-- Это исторический атрибут, он НЕ зависит от текущего services.price
-- и не нарушает 3НФ.
-- cancelled_by_admin_id — фиксирует администратора, отменившего запись.
-- NULL = пациент отменил сам. Исторический факт, зависит только от PK,
-- не нарушает 3НФ.
-- slot_id — первый слот записи. Он НЕ уникален: после отмены записи слот
-- освобождается и на него можно записаться снова (старая отменённая
-- запись сохраняется в истории). Двойная запись на занятое время
-- исключается транзакцией с блокировкой слотов (db.book_appointment).
CREATE TABLE appointments (
    id SERIAL PRIMARY KEY,
    patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    dentist_id INTEGER NOT NULL REFERENCES dentists(id) ON DELETE CASCADE,
    service_id INTEGER NOT NULL REFERENCES services(id),
    slot_id INTEGER NOT NULL REFERENCES timeslots(id),
    status_id INTEGER NOT NULL REFERENCES appointment_statuses(id),
    price_at_moment NUMERIC(10, 2) NOT NULL CHECK (price_at_moment > 0),
    recommendation_text TEXT,
    recommendation_read BOOLEAN NOT NULL DEFAULT FALSE,
    next_visit_date DATE,
    cancelled_by_admin_id INTEGER REFERENCES admins(id),
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- Связь «запись — все занятые ею слоты»
CREATE TABLE appointment_slots (
    appointment_id INTEGER NOT NULL REFERENCES appointments(id) ON DELETE CASCADE,
    slot_id INTEGER NOT NULL REFERENCES timeslots(id) ON DELETE CASCADE,
    PRIMARY KEY (appointment_id, slot_id)
);

-- Отзывы о врачах
CREATE TABLE reviews (
    id SERIAL PRIMARY KEY,
    appointment_id INTEGER NOT NULL UNIQUE
        REFERENCES appointments(id) ON DELETE CASCADE,
    patient_id INTEGER NOT NULL
        REFERENCES patients(id) ON DELETE CASCADE,
    dentist_id INTEGER NOT NULL
        REFERENCES dentists(id) ON DELETE CASCADE,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT,
    is_anonymous BOOLEAN NOT NULL DEFAULT FALSE,
    is_read_by_dentist BOOLEAN NOT NULL DEFAULT FALSE,
    is_edited BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- ================= ИНДЕКСЫ =================
CREATE INDEX idx_timeslots_date ON timeslots(slot_date);
CREATE INDEX idx_timeslots_dentist_date ON timeslots(dentist_id, slot_date);
CREATE INDEX idx_appointments_status ON appointments(status_id);
CREATE INDEX idx_appointments_dentist ON appointments(dentist_id);
CREATE INDEX idx_appointments_patient ON appointments(patient_id);
CREATE INDEX idx_appointments_slot ON appointments(slot_id);
CREATE INDEX idx_appointments_cancelled_by ON appointments(cancelled_by_admin_id);
CREATE INDEX idx_reviews_dentist ON reviews(dentist_id);
CREATE INDEX idx_reviews_patient ON reviews(patient_id);
CREATE INDEX idx_reviews_unread ON reviews(is_read_by_dentist);
CREATE INDEX idx_dentists_deleted ON dentists(is_deleted);
CREATE INDEX idx_patients_deleted ON patients(is_deleted);
CREATE INDEX idx_dentists_spec ON dentists(specialization_id);
CREATE INDEX idx_dentists_cat ON dentists(category_id);
CREATE INDEX idx_services_spec ON services(required_specialization_id);
CREATE INDEX idx_services_deleted ON services(is_deleted);

-- =========================================================
-- ТРИГГЕРЫ для обеспечения целостности БД
-- =========================================================

-- 1. Проверка данных услуги
CREATE OR REPLACE FUNCTION check_service_data()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.price <= 0 THEN
        RAISE EXCEPTION 'Цена услуги должна быть положительной';
    END IF;
    IF NEW.duration_minutes < 5 OR NEW.duration_minutes > 480 THEN
        RAISE EXCEPTION 'Длительность услуги должна быть от 5 до 480 минут';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_service
    BEFORE INSERT OR UPDATE ON services
    FOR EACH ROW
    EXECUTE FUNCTION check_service_data();

-- 2. Проверка даты рождения пациента
CREATE OR REPLACE FUNCTION check_patient_birth_date()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.birth_date IS NOT NULL THEN
        IF NEW.birth_date > CURRENT_DATE THEN
            RAISE EXCEPTION 'Дата рождения не может быть в будущем';
        END IF;
        IF NEW.birth_date < DATE '1926-01-01' THEN
            RAISE EXCEPTION 'Дата рождения не может быть раньше 1926 года';
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_patient_birth_date
    BEFORE INSERT OR UPDATE ON patients
    FOR EACH ROW
    EXECUTE FUNCTION check_patient_birth_date();

-- 3. Проверка полиса ОМС (ровно 16 цифр)
CREATE OR REPLACE FUNCTION check_policy_number_format()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.policy_number IS NOT NULL
       AND TRIM(NEW.policy_number) <> '' THEN
        IF NEW.policy_number !~ '^[0-9]{16}$' THEN
            RAISE EXCEPTION 'Полис ОМС должен содержать ровно 16 цифр';
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_policy_number
    BEFORE INSERT OR UPDATE ON patients
    FOR EACH ROW
    EXECUTE FUNCTION check_policy_number_format();

-- 4. Запрет отзыва без завершённого приёма
CREATE OR REPLACE FUNCTION check_review_appointment_done()
RETURNS TRIGGER AS $$
DECLARE
    appt_status_name VARCHAR(30);
BEGIN
    SELECT s.name INTO appt_status_name
    FROM appointments a
    JOIN appointment_statuses s ON s.id = a.status_id
    WHERE a.id = NEW.appointment_id;

    IF appt_status_name IS NULL THEN
        RAISE EXCEPTION 'Запись с ID % не найдена', NEW.appointment_id;
    END IF;

    IF appt_status_name <> 'Выполнена' THEN
        RAISE EXCEPTION 'Отзыв можно оставить только по завершённому приёму (текущий статус: %)', appt_status_name;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_review_only_after_done
    BEFORE INSERT OR UPDATE ON reviews
    FOR EACH ROW
    EXECUTE FUNCTION check_review_appointment_done();

-- =========================================================
-- МИГРАЦИЯ / ИСПРАВЛЕНИЯ (копия migration_fix.sql)
-- При создании базы с нуля этот блок ничего не меняет: исправления
-- уже учтены в таблицах выше. Для УЖЕ РАБОТАЮЩЕЙ базы выполняйте
-- ТОЛЬКО этот блок (выделить в Query Tool и нажать F5) — запуск
-- всего файла удалит таблицы вместе с данными.
-- =========================================================

-- 1. Разрешить повторную запись на слот после отмены.
--    Раньше UNIQUE(slot_id) не давал записаться на время, которое
--    освободилось после отмены: вставка падала с ошибкой уникальности.
ALTER TABLE appointments DROP CONSTRAINT IF EXISTS appointments_slot_id_key;
CREATE INDEX IF NOT EXISTS idx_appointments_slot ON appointments(slot_id);

-- 2. Удалить «ночные» свободные слоты вне рабочих часов 08:00–20:00
--    (занятые и связанные с историей записей слоты не затрагиваются).
DELETE FROM timeslots t
WHERE t.status = 'свободен'
  AND (t.start_time < '08:00' OR t.end_time > '20:00' OR t.end_time = '00:00')
  AND NOT EXISTS (SELECT 1 FROM appointments a WHERE a.slot_id = t.id)
  AND NOT EXISTS (SELECT 1 FROM appointment_slots s WHERE s.slot_id = t.id);

-- 3. Мягкое удаление услуг: услуга, по которой есть записи, скрывается
--    (is_deleted=TRUE), а не удаляется — история и отчёты сохраняются.
ALTER TABLE services ADD COLUMN IF NOT EXISTS is_deleted BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS idx_services_deleted ON services(is_deleted);

-- 4. Скрытие использованных специализаций вместо физического удаления
--    (для УЖЕ РАБОТАЮЩЕЙ базы; существующие строки получают TRUE).
ALTER TABLE specializations ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

-- 6. Пароли с солью (PBKDF2): колонка password_hash должна вмещать
--    строку вида pbkdf2_sha256$200000$<соль>$<хеш> (около 120 символов).
--    Существующие пароли продолжают работать и при первом входе
--    пользователя автоматически заменяются на хеш с солью.
ALTER TABLE patients ALTER COLUMN password_hash TYPE VARCHAR(255);
ALTER TABLE dentists ALTER COLUMN password_hash TYPE VARCHAR(255);
ALTER TABLE admins   ALTER COLUMN password_hash TYPE VARCHAR(255);

-- 5. Проверка: одинаковые логины у разных ролей (результат должен быть пустым).
--    Если строки есть — переименуйте одну из учёток через «Сброс/удаление».
SELECT LOWER(login) AS login, STRING_AGG(role, ', ') AS roles, COUNT(*) AS cnt
FROM (
    SELECT login, 'пациент' AS role FROM patients
    UNION ALL SELECT login, 'врач' FROM dentists
    UNION ALL SELECT login, 'администратор' FROM admins
) u
GROUP BY LOWER(login)
HAVING COUNT(*) > 1;