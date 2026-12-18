-- Только для новой пустой БД.
BEGIN;
-- =========================================================
-- Схема БД АИС «Учёт записи пациентов на приём
-- в стоматологическую клинику» (3НФ)
-- =========================================================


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

CREATE OR REPLACE PROCEDURE cancel_clinic_appointment(
    IN p_appointment_id integer, IN p_admin_id integer, INOUT p_cancelled boolean)
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE appointments SET status_id = (SELECT id FROM appointment_statuses WHERE name = 'Отменена'),
        cancelled_by_admin_id = p_admin_id
    WHERE id = p_appointment_id AND status_id = (SELECT id FROM appointment_statuses WHERE name = 'Ожидает');
    p_cancelled := FOUND;
    IF NOT p_cancelled THEN RETURN; END IF;
    UPDATE timeslots SET status = 'свободен'
    WHERE id IN (SELECT slot_id FROM appointment_slots WHERE appointment_id = p_appointment_id);
    DELETE FROM appointment_slots WHERE appointment_id = p_appointment_id;
END;
$$;
COMMIT;
