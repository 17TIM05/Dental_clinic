-- =========================================================
-- Расширенные тестовые данные (3НФ)
-- Пароли (хранятся как PBKDF2-HMAC-SHA256 с индивидуальной солью):
--   admin     / admin123
--   <врачи>   / doctor123
--   <пациенты>/ patient123
-- =========================================================

-- ================= СПРАВОЧНИКИ =================
INSERT INTO specializations (name, description) VALUES
('Стоматолог-терапевт',     'Лечение кариеса, пульпита, каналов'),
('Стоматолог-хирург',       'Удаление зубов, операции'),
('Стоматолог-ортодонт',     'Исправление прикуса, брекеты'),
('Стоматолог-ортопед',      'Протезирование, коронки'),
('Стоматолог-пародонтолог', 'Лечение дёсен'),
('Детский стоматолог',      'Лечение детей'),
('Стоматолог-гигиенист',    'Чистки, отбеливание'),
('Стоматолог-имплантолог',  'Имплантация'),
('Стоматолог-эндодонтист',  'Лечение каналов');

INSERT INTO dentist_categories (name, description) VALUES
('Вторая категория', 'Присваивается врачам со стажем от 3 лет'),
('Первая категория', 'Присваивается врачам со стажем от 7 лет'),
('Высшая категория', 'Присваивается врачам со стажем от 10 лет');

INSERT INTO appointment_statuses (name, description) VALUES
('Ожидает',          'Пациент записан, приём ещё не состоялся'),
('Выполнена',        'Врач подтвердил, что пациент пришёл на приём'),
('Неявка',           'Пациент не пришёл в назначенное время'),
('Отменена',         'Запись отменена пациентом до начала приёма'),
('Требует проверки', 'День приёма прошёл, врач не отметил исход');

-- ================= ВРАЧИ (15) =================
INSERT INTO dentists (full_name, phone, employee_number, experience_years,
                       specialization_id, category_id, login, password_hash) VALUES
('Иванов Пётр Сергеевич',       '+7-903-214-67-18', 'D-001',  8,
 (SELECT id FROM specializations WHERE name='Стоматолог-терапевт'),
 (SELECT id FROM dentist_categories WHERE name='Первая категория'), 'ivanov',
 'pbkdf2_sha256$200000$f96521ae46ce90177b505c7f149e26fc$a3310bb240c9e832e0dbd8a3c96fd3cfcaa7d52921c9b4150a62e39df10ad4be'),
('Петрова Анна Игоревна',       '+7-903-325-48-71', 'D-002', 12,
 (SELECT id FROM specializations WHERE name='Стоматолог-хирург'),
 (SELECT id FROM dentist_categories WHERE name='Высшая категория'), 'petrova',
 'pbkdf2_sha256$200000$2b718f6133bcc99c650810b07c4906a9$cb515e6e93a3d3d705b3380cb3ce66be5d6b3d0727efafaf372e77f329127ff3'),
('Сидоров Илья Викторович',     '+7-903-436-59-02', 'D-003',  4,
 (SELECT id FROM specializations WHERE name='Стоматолог-ортодонт'),
 (SELECT id FROM dentist_categories WHERE name='Вторая категория'), 'sidorov',
 'pbkdf2_sha256$200000$0de5ccda957138450f63f0703bdc4afc$41c39808709d5bec3085a2a79789407b73d10658cc95879b24d1656b797f35b1'),
('Кузнецова Мария Александровна','+7-903-547-60-83', 'D-004', 15,
 (SELECT id FROM specializations WHERE name='Стоматолог-терапевт'),
 (SELECT id FROM dentist_categories WHERE name='Высшая категория'), 'kuznetsova',
 'pbkdf2_sha256$200000$c6b435f0abea6166c8bf6599ad4c1654$b31a07560554c16dfe7ee9875f76076d7c483174f39a80cc0b4176469e24cee8'),
('Смирнов Дмитрий Олегович',    '+7-903-658-71-24', 'D-005',  9,
 (SELECT id FROM specializations WHERE name='Стоматолог-хирург'),
 (SELECT id FROM dentist_categories WHERE name='Первая категория'), 'smirnov_d',
 'pbkdf2_sha256$200000$ee2197c8c4e44044222f73bb1bfedee3$bc93a94b975f1943932c2b6cacae4891d2276fbafc64cd7abbd7a92447fcebe4'),
('Орлова Елена Викторовна',     '+7-903-769-82-35', 'D-006', 14,
 (SELECT id FROM specializations WHERE name='Стоматолог-ортопед'),
 (SELECT id FROM dentist_categories WHERE name='Высшая категория'), 'orlova',
 'pbkdf2_sha256$200000$c4fd78a2a8dee20a4684628f345da7b1$60f14b127cf4830fca5c01c858af97c8a7db19be850ebe31ae9ba97551c1aa87'),
('Волков Андрей Николаевич',    '+7-903-870-93-46', 'D-007',  7,
 (SELECT id FROM specializations WHERE name='Стоматолог-пародонтолог'),
 (SELECT id FROM dentist_categories WHERE name='Первая категория'), 'volkov',
 'pbkdf2_sha256$200000$79c18ebc9e3661c93c229f99d3392478$6dc9d252cacce95eda5c06f8a37532fdde1ea47a73f2fdf0ff8f1b07f01d4fa8'),
('Морозова Ольга Дмитриевна',   '+7-903-981-04-57', 'D-008', 11,
 (SELECT id FROM specializations WHERE name='Детский стоматолог'),
 (SELECT id FROM dentist_categories WHERE name='Высшая категория'), 'morozova',
 'pbkdf2_sha256$200000$3fbe27ebb004829942754cca2fd37366$7563f6ce637aad078710b1c26eb51b458c224d43eeba9fc7b9ab718f2d64a312'),
('Никитин Сергей Павлович',     '+7-904-192-15-68', 'D-009',  3,
 (SELECT id FROM specializations WHERE name='Стоматолог-гигиенист'),
 (SELECT id FROM dentist_categories WHERE name='Вторая категория'), 'nikitin',
 'pbkdf2_sha256$200000$5a096b3f416f11835d3cd74a08c825d9$b3c3b32d4391179453cf1af1e51b4beacd5d3e400c3afa9df1a819faa7c98840'),
('Захарова Наталья Игоревна',   '+7-904-203-26-79', 'D-010', 13,
 (SELECT id FROM specializations WHERE name='Стоматолог-имплантолог'),
 (SELECT id FROM dentist_categories WHERE name='Высшая категория'), 'zakharova',
 'pbkdf2_sha256$200000$6c7ccf03ae79a54986a122ccb7225a27$0aa8c8beeb9b86e2bc2a2b916196757d62c8fd89114be87863cc59c570018327'),
('Павлов Артём Романович',      '+7-904-314-37-80', 'D-011',  6,
 (SELECT id FROM specializations WHERE name='Стоматолог-эндодонтист'),
 (SELECT id FROM dentist_categories WHERE name='Первая категория'), 'pavlov',
 'pbkdf2_sha256$200000$d92c18400731c51cbbf275114540b3ab$94b5df0ff85a2c869bd6e0c0806bef5ca9d849d62482925e9ecc95dbe8e8bb6c'),
('Романова Светлана Алексеевна','+7-904-425-48-91', 'D-012',  4,
 (SELECT id FROM specializations WHERE name='Стоматолог-терапевт'),
 (SELECT id FROM dentist_categories WHERE name='Вторая категория'), 'romanova',
 'pbkdf2_sha256$200000$fd9445396eecc4deb00e1e8dca4ef98b$f1de900bf7cf473b56d9e27e84532c55ab103a68b5b93e888401949aa72ba7d6'),
('Богданов Кирилл Егорович',    '+7-904-536-59-12', 'D-013', 10,
 (SELECT id FROM specializations WHERE name='Стоматолог-ортопед'),
 (SELECT id FROM dentist_categories WHERE name='Первая категория'), 'bogdanov',
 'pbkdf2_sha256$200000$a3b541eb0377b3a0d2c84ebd768db2a1$0c35a251ee40d849252ca9e41cb521663f83e6774ea7aaba3bea0bc956dd0a59'),
('Лебедева Анна Максимовна',    '+7-904-647-60-23', 'D-014', 16,
 (SELECT id FROM specializations WHERE name='Стоматолог-ортодонт'),
 (SELECT id FROM dentist_categories WHERE name='Высшая категория'), 'lebedeva',
 'pbkdf2_sha256$200000$23fd54ce4b746905685fb39e506d9c26$96066518b54948df5ed3f251aee7894a5fcc9c75c613b070c110557952e909c2'),
('Гусев Максим Владимирович',   '+7-904-758-71-34', 'D-015',  5,
 (SELECT id FROM specializations WHERE name='Стоматолог-хирург'),
 (SELECT id FROM dentist_categories WHERE name='Вторая категория'), 'gusev',
 'pbkdf2_sha256$200000$2f7d7ed533cfab2a33462e108846cd3b$7e88c2f6929b8d777b3c9685b0743cf943b263b398e8ffe9668e56188412b705');

-- ================= УСЛУГИ (25) =================
INSERT INTO services (name, price, duration_minutes, description, required_specialization_id) VALUES
('Лечение кариеса',                4500.00, 45, 'Лечение кариеса с пломбированием',              (SELECT id FROM specializations WHERE name='Стоматолог-терапевт')),
('Пломбирование',                  3500.00, 30, 'Установка пломбы',                              (SELECT id FROM specializations WHERE name='Стоматолог-терапевт')),
('Лечение пульпита',               7000.00, 60, 'Лечение воспаления пульпы зуба',                (SELECT id FROM specializations WHERE name='Стоматолог-терапевт')),
('Лечение периодонтита',           8000.00, 75, 'Лечение воспаления тканей вокруг зуба',         (SELECT id FROM specializations WHERE name='Стоматолог-терапевт')),
('Рентген-снимок',                  800.00, 15, 'Диагностический снимок одного зуба',            (SELECT id FROM specializations WHERE name='Стоматолог-терапевт')),
('Удаление зуба',                  3000.00, 30, 'Простое удаление зуба',                         (SELECT id FROM specializations WHERE name='Стоматолог-хирург')),
('Удаление зуба мудрости',         8000.00, 60, 'Сложное удаление зуба мудрости',                (SELECT id FROM specializations WHERE name='Стоматолог-хирург')),
('Вскрытие абсцесса',              5500.00, 45, 'Хирургическое вскрытие гнойника',               (SELECT id FROM specializations WHERE name='Стоматолог-хирург')),
('Имплантация',                   35000.00, 90, 'Установка импланта',                            (SELECT id FROM specializations WHERE name='Стоматолог-имплантолог')),
('Костная пластика',              25000.00, 90, 'Наращивание костной ткани',                     (SELECT id FROM specializations WHERE name='Стоматолог-имплантолог')),
('Синус-лифтинг',                 30000.00, 90, 'Поднятие дна гайморовой пазухи',                (SELECT id FROM specializations WHERE name='Стоматолог-имплантолог')),
('Установка брекетов',            60000.00, 60, 'Установка брекет-системы',                      (SELECT id FROM specializations WHERE name='Стоматолог-ортодонт')),
('Исправление прикуса',           30000.00, 45, 'Установка съёмных пластинок',                   (SELECT id FROM specializations WHERE name='Стоматолог-ортодонт')),
('Ретейнеры',                     10000.00, 30, 'Установка ретейнера после брекетов',            (SELECT id FROM specializations WHERE name='Стоматолог-ортодонт')),
('Снятие брекетов',                5000.00, 30, 'Снятие брекет-системы',                         (SELECT id FROM specializations WHERE name='Стоматолог-ортодонт')),
('Установка коронки',             15000.00, 60, 'Металлокерамическая коронка',                   (SELECT id FROM specializations WHERE name='Стоматолог-ортопед')),
('Протезирование мостовидное',    40000.00, 90, 'Мостовидный протез',                            (SELECT id FROM specializations WHERE name='Стоматолог-ортопед')),
('Съёмный протез',                25000.00, 60, 'Съёмный протез',                                (SELECT id FROM specializations WHERE name='Стоматолог-ортопед')),
('Виниры',                        25000.00, 60, 'Керамические виниры',                           (SELECT id FROM specializations WHERE name='Стоматолог-ортопед')),
('Лечение дёсен',                  5000.00, 45, 'Лечение заболеваний пародонта',                 (SELECT id FROM specializations WHERE name='Стоматолог-пародонтолог')),
('Гингивопластика',               15000.00, 60, 'Коррекция формы десны',                         (SELECT id FROM specializations WHERE name='Стоматолог-пародонтолог')),
('Профессиональная чистка',        3500.00, 30, 'Ультразвуковая чистка зубов',                   (SELECT id FROM specializations WHERE name='Стоматолог-гигиенист')),
('Чистка Air Flow',                4000.00, 30, 'Чистка зубов Air Flow',                         (SELECT id FROM specializations WHERE name='Стоматолог-гигиенист')),
('Отбеливание зубов',             12000.00, 60, 'Кабинетное отбеливание',                        (SELECT id FROM specializations WHERE name='Стоматолог-гигиенист')),
('Лечение каналов',                9000.00, 90, 'Эндодонтическое лечение',                       (SELECT id FROM specializations WHERE name='Стоматолог-эндодонтист'));

-- ================= ПАЦИЕНТЫ =================
INSERT INTO patients (full_name, phone, email, birth_date, address, policy_number, login, password_hash) VALUES
('Сидорова Мария Павловна',       '+7-905-169-24-57', 'sidorova@mail.ru', '1990-05-14',
 'г. Москва, ул. Мира, д. 5',       '1234567890123456', 'sidorova',
 'pbkdf2_sha256$200000$b48f1f0a595c4ddecd93a0c80711c0c4$894df84a80228866f9b10d8f539c7fa931d03b9746f85deabd0697a8281a4803'),
('Смирнов Алексей Дмитриевич',    '+7-905-270-35-68', 'smirnov@mail.ru',  '1985-11-02',
 'г. Москва, ул. Победы, д. 12',    '6543210987654321', 'smirnov',
 'pbkdf2_sha256$200000$7aed569fce7b7a1b55f684320c3bb929$fb18bc1244f3eb1e933fe40680860b3b855d212fb672b59175cbc163b441bf63'),
('Иванова Ольга Сергеевна',       '+7-905-381-46-79', 'ivanova@mail.ru',  '1995-03-22',
 'г. Москва, ул. Ленина, д. 8',     '1111222233334444', 'ivanova_o',
 'pbkdf2_sha256$200000$078bdc5384eed74a63f62e90a6948405$5d2a1baf39b0a4584de0a02ef63b8072f74ac7b83d0dba4ca12364a856d67061'),
('Козлов Никита Андреевич',       '+7-905-492-57-80', 'kozlov@mail.ru',   '1978-09-15',
 'г. Москва, пр. Мира, д. 30',      '5555666677778888', 'kozlov',
 'pbkdf2_sha256$200000$77bab6571506eeb08e4bee62980fc933$ca13a855f90eae3a414cd806f2d390aab3450d0c6f1b507025bb60cc3f2912f2');

-- ================= АДМИН =================
INSERT INTO admins (full_name, login, password_hash) VALUES
('Кузнецова Елена Викторовна', 'admin',
 'pbkdf2_sha256$200000$029a7dd428f55a33fdaf0498ed05abed$e038aeeb2a900a4147999838d45481628975a7d183e704009939b3371eebca65');

-- ================= СЛОТЫ =================
INSERT INTO timeslots (dentist_id, slot_date, start_time, end_time, status) VALUES
(1, CURRENT_DATE, '09:00','09:15','свободен'),
(1, CURRENT_DATE, '09:15','09:30','свободен'),
(1, CURRENT_DATE, '09:30','09:45','свободен'),
(1, CURRENT_DATE, '09:45','10:00','свободен'),
(1, CURRENT_DATE, '10:00','10:15','свободен'),
(1, CURRENT_DATE, '10:15','10:30','свободен'),
(1, CURRENT_DATE, '10:30','10:45','свободен'),
(1, CURRENT_DATE, '10:45','11:00','свободен'),
(1, CURRENT_DATE, '11:00','11:15','свободен'),
(1, CURRENT_DATE, '11:15','11:30','свободен'),
(1, CURRENT_DATE, '11:30','11:45','свободен'),
(1, CURRENT_DATE, '11:45','12:00','свободен'),
(1, CURRENT_DATE, '12:00','12:15','свободен'),
(1, CURRENT_DATE, '12:15','12:30','свободен'),
(1, CURRENT_DATE, '12:30','12:45','свободен'),
(1, CURRENT_DATE, '12:45','13:00','свободен');

INSERT INTO timeslots (dentist_id, slot_date, start_time, end_time, status) VALUES
(2, CURRENT_DATE, '11:00','11:15','свободен'),
(2, CURRENT_DATE, '11:15','11:30','свободен'),
(2, CURRENT_DATE, '11:30','11:45','свободен'),
(2, CURRENT_DATE, '11:45','12:00','свободен'),
(2, CURRENT_DATE, '12:00','12:15','свободен'),
(2, CURRENT_DATE, '12:15','12:30','свободен'),
(2, CURRENT_DATE, '12:30','12:45','свободен'),
(2, CURRENT_DATE, '12:45','13:00','свободен'),
(2, CURRENT_DATE, '13:00','13:15','свободен'),
(2, CURRENT_DATE, '13:15','13:30','свободен'),
(2, CURRENT_DATE, '13:30','13:45','свободен'),
(2, CURRENT_DATE, '13:45','14:00','свободен'),
(2, CURRENT_DATE, '14:00','14:15','свободен'),
(2, CURRENT_DATE, '14:15','14:30','свободен'),
(2, CURRENT_DATE, '14:30','14:45','свободен'),
(2, CURRENT_DATE, '14:45','15:00','свободен');

INSERT INTO timeslots (dentist_id, slot_date, start_time, end_time, status) VALUES
(3, CURRENT_DATE + 1, '14:00','14:15','свободен'),
(3, CURRENT_DATE + 1, '14:15','14:30','свободен'),
(3, CURRENT_DATE + 1, '14:30','14:45','свободен'),
(3, CURRENT_DATE + 1, '14:45','15:00','свободен'),
(3, CURRENT_DATE + 1, '15:00','15:15','свободен'),
(3, CURRENT_DATE + 1, '15:15','15:30','свободен'),
(3, CURRENT_DATE + 1, '15:30','15:45','свободен'),
(3, CURRENT_DATE + 1, '15:45','16:00','свободен'),
(3, CURRENT_DATE + 1, '16:00','16:15','свободен'),
(3, CURRENT_DATE + 1, '16:15','16:30','свободен'),
(3, CURRENT_DATE + 1, '16:30','16:45','свободен'),
(3, CURRENT_DATE + 1, '16:45','17:00','свободен');

INSERT INTO timeslots (dentist_id, slot_date, start_time, end_time, status) VALUES
(4, CURRENT_DATE + 1, '09:00','09:15','свободен'),
(4, CURRENT_DATE + 1, '09:15','09:30','свободен'),
(4, CURRENT_DATE + 1, '09:30','09:45','свободен'),
(4, CURRENT_DATE + 1, '09:45','10:00','свободен'),
(4, CURRENT_DATE + 1, '10:00','10:15','свободен'),
(4, CURRENT_DATE + 1, '10:15','10:30','свободен'),
(4, CURRENT_DATE + 1, '10:30','10:45','свободен'),
(4, CURRENT_DATE + 1, '10:45','11:00','свободен'),
(4, CURRENT_DATE + 1, '11:00','11:15','свободен'),
(4, CURRENT_DATE + 1, '11:15','11:30','свободен'),
(4, CURRENT_DATE + 1, '11:30','11:45','свободен'),
(4, CURRENT_DATE + 1, '11:45','12:00','свободен');

INSERT INTO timeslots (dentist_id, slot_date, start_time, end_time, status) VALUES
(10, CURRENT_DATE + 2, '10:00','10:15','свободен'),
(10, CURRENT_DATE + 2, '10:15','10:30','свободен'),
(10, CURRENT_DATE + 2, '10:30','10:45','свободен'),
(10, CURRENT_DATE + 2, '10:45','11:00','свободен'),
(10, CURRENT_DATE + 2, '11:00','11:15','свободен'),
(10, CURRENT_DATE + 2, '11:15','11:30','свободен'),
(10, CURRENT_DATE + 2, '11:30','11:45','свободен'),
(10, CURRENT_DATE + 2, '11:45','12:00','свободен'),
(10, CURRENT_DATE + 2, '12:00','12:15','свободен'),
(10, CURRENT_DATE + 2, '12:15','12:30','свободен'),
(10, CURRENT_DATE + 2, '12:30','12:45','свободен'),
(10, CURRENT_DATE + 2, '12:45','13:00','свободен');

-- ================= ПРИМЕР ЗАВЕРШЁННОГО ПРИЁМА =================
INSERT INTO timeslots (dentist_id, slot_date, start_time, end_time, status) VALUES
(1, CURRENT_DATE - 1, '09:00','09:15','занят'),
(1, CURRENT_DATE - 1, '09:15','09:30','занят'),
(1, CURRENT_DATE - 1, '09:30','09:45','занят');

INSERT INTO appointments (patient_id, dentist_id, service_id, slot_id, status_id,
                           price_at_moment, recommendation_text, next_visit_date)
VALUES (1, 1, 1,
        (SELECT id FROM timeslots
         WHERE slot_date = CURRENT_DATE - 1 AND dentist_id = 1 AND start_time = '09:00'),
        (SELECT id FROM appointment_statuses WHERE name = 'Выполнена'),
        4500.00,
        'Рекомендована повторная чистка через 6 месяцев',
        CURRENT_DATE + 180);

-- слоты этого приёма (связь «запись — занятые ею слоты»)
INSERT INTO appointment_slots (appointment_id, slot_id)
SELECT a.id, t.id
FROM appointments a
JOIN timeslots t ON t.dentist_id = 1 AND t.slot_date = CURRENT_DATE - 1
                AND t.start_time IN ('09:00','09:15','09:30')
WHERE a.patient_id = 1 AND a.dentist_id = 1
  AND a.slot_id = (SELECT id FROM timeslots
                   WHERE slot_date = CURRENT_DATE - 1 AND dentist_id = 1
                     AND start_time = '09:00');


-- =========================================================
-- ДОПОЛНИТЕЛЬНЫЕ ДАННЫЕ: 14 врачей, 32 пациента, расписание на
-- 2 месяца, ~400 записей разных статусов, рекомендации и отзывы.
-- Пароли: новые врачи — doctor123, новые пациенты — patient123.
-- (Часть данных случайная: при каждом создании базы записи
-- получаются немного разными.)
-- =========================================================
DO $$
DECLARE
    st_wait  int; st_done int; st_noshow int; st_cancel int; st_check int;
    admin_ids int[];
    new_ids   int[] := '{}';
    cancelled_ids int[] := '{}';
    pid int; did int; sid int; dur int; need int; price numeric;
    dt date; start_t time; slot_ids int[]; first_slot int; appt int;
    stat int; r double precision; i int;
    TARGET constant int := 520;      -- сколько попыток создать записи
    recs text[] := ARRAY[
      'Рекомендуется не есть и не пить в течение двух часов после процедуры.',
      'Соблюдайте гигиену полости рта, используйте мягкую зубную щётку.',
      'Избегайте горячей и твёрдой пищи в течение суток.',
      'Показаться на контрольный осмотр через 6 месяцев.',
      'Полоскание тёплым раствором соли 3 раза в день в течение 3 дней.',
      'При появлении боли или отёка обратитесь в клинику.',
      'Рекомендована профессиональная чистка раз в полгода.',
      'Не курить и не употреблять красящие продукты 24 часа.'];
    c5 text[] := ARRAY['Отличный врач, всё объяснила и сделала безболезненно!',
      'Очень доволен, всё быстро и аккуратно.','Спасибо за внимательное отношение, рекомендую.',
      'Профессионал своего дела, приду ещё.','Всё прошло отлично, без боли и очередей.'];
    c4 text[] := ARRAY['Хороший врач, немного ждал начала приёма.','В целом всё хорошо, спасибо.',
      'Качественно, но дороговато.','Приём прошёл спокойно, остался доволен.'];
    c3 text[] := ARRAY['Нормально, но хотелось бы больше пояснений.','Приём затянулся, результат устраивает.',
      'Средне: долго ждал в очереди.'];
    c2 text[] := ARRAY['Остались вопросы по лечению, объяснили поверхностно.','Ожидал большего внимания.'];
    c1 text[] := ARRAY['Остался недоволен, пришлось ждать и результат не устроил.'];
BEGIN
    SELECT id INTO st_wait   FROM appointment_statuses WHERE name = 'Ожидает';
    SELECT id INTO st_done   FROM appointment_statuses WHERE name = 'Выполнена';
    SELECT id INTO st_noshow FROM appointment_statuses WHERE name = 'Неявка';
    SELECT id INTO st_cancel FROM appointment_statuses WHERE name = 'Отменена';
    SELECT id INTO st_check  FROM appointment_statuses WHERE name = 'Требует проверки';
    SELECT array_agg(id) INTO admin_ids FROM admins;

    -- ------------------------------------------------------------- ВРАЧИ
    -- специализации раздаются по кругу среди действующих (is_active)
    INSERT INTO dentists (full_name, phone, employee_number, experience_years,
                          specialization_id, category_id, login, password_hash)
    SELECT v.fn, v.ph, v.emp, v.ex, s.id,
           (SELECT c.id FROM dentist_categories c WHERE c.name =
              CASE WHEN v.ex >= 10 THEN 'Высшая категория'
                   WHEN v.ex >= 7  THEN 'Первая категория'
                   WHEN v.ex >= 3  THEN 'Вторая категория' END),
           v.lg, v.hh
    FROM (VALUES
      (1,'Фёдоров Алексей Михайлович','+7-912-418-36-02','D-101', 9,'fedorov_am','pbkdf2_sha256$200000$3b6d1e04b49b75369cec490d6dea7ab3$bfa76f094444c08aaaec5122bdd1c5a9afde65fa2ea027bf0ffdc2f3e09942f9'),
      (2,'Белова Татьяна Сергеевна',   '+7-913-527-41-86','D-102',13,'belova_ts','pbkdf2_sha256$200000$64731f6e5537d2afe66565096c324d9b$08c483a5d07cfbfb464f9607f6b163c73c5151ed6637e53c7091de3eb2a45cdb'),
      (3,'Григорьев Роман Данилович',  '+7-914-632-70-19','D-103', 5,'grigoriev_rd','pbkdf2_sha256$200000$a6abb352454f305c53ecdd2fb3405b46$c22e7e9b545136e203e2a873f9886660349dc744581d91315db8c913c8fcf397'),
      (4,'Соколова Ирина Павловна',    '+7-915-745-28-63','D-104',11,'sokolova_ip','pbkdf2_sha256$200000$a5dda33b7f5a8b4f11170a1607ae729c$279699020bc4770c08dcd5529ed4b14578fffd1d6875702b57338d0b57f4421f'),
      (5,'Тихонов Владимир Игоревич',  '+7-916-853-94-27','D-105', 8,'tikhonov_vi','pbkdf2_sha256$200000$ddb80d37b80252ad6fd181987af242da$320f86e68116d23a657faf175edd23b9369678f4750d2c86b058aef3bfb7162f'),
      (6,'Макарова Юлия Андреевна',    '+7-917-961-35-48','D-106', 4,'makarova_ya','pbkdf2_sha256$200000$e2862ef03719fea91a7ce2d637adecdb$e1b2775ba08c23bc9e543cc684da92ee3608ac805a6393d0f76153e0937bf3a6'),
      (7,'Андреев Денис Олегович',     '+7-918-274-59-31','D-107',15,'andreev_do','pbkdf2_sha256$200000$c1513c0c6d40e04cbb499f4c1b85361d$c53b4473c0f04bba50146ca61c853d9b4e4c380a4545f26bd14b4066bb925a2c'),
      (8,'Жукова Екатерина Львовна',   '+7-919-386-42-75','D-108', 6,'zhukova_el','pbkdf2_sha256$200000$9003b41f15b5b63e5fe62c3d14f0e6ed$6abe56aa31b1452f553a1539c3f8bacbfa59a2aa0f788862c59f63f269dfa142'),
      (9,'Комаров Игорь Валерьевич',   '+7-920-497-18-64','D-109',12,'komarov_iv','pbkdf2_sha256$200000$98c84c7975284687c7b9ad893b735d96$161d608c39332c737f7d9a2d9bcd4c85925d07d32f67510f93575d514f74320e'),
      (10,'Лаптева Анастасия Романовна','+7-921-508-73-29','D-110', 3,'lapteva_ar','pbkdf2_sha256$200000$744b34f7d5e05fe61aa567333d0e0e83$364909d0830c82ac36f543ecd43beafd127f3e2366e84bb6100cf152c4d3908c'),
      (11,'Назаров Павел Евгеньевич',  '+7-922-619-84-57','D-111',10,'nazarov_pe','pbkdf2_sha256$200000$7e21b6c9f20bbba5a6e64873bbd02e98$af62b266b4b7845ec19b4ece3e7c30cc2ded5ea5d503ac52f1d9bff7df5a22c1'),
      (12,'Субботина Виктория Ильинична','+7-923-720-95-16','D-112',7,'subbotina_vi','pbkdf2_sha256$200000$ac3a99f7353f73d3f97c2654a5edbbce$c6bb95b7a68a4c06dca4e642f1bdc0404460695a9caa757a1d1932d2e02d3d89'),
      (13,'Ермаков Станислав Артёмович','+7-924-831-06-42','D-113',16,'ermakov_sa','pbkdf2_sha256$200000$d35624a44ced40c35249cf6a42de4d6a$2e838582ee6cce598b123e6bfb59b5a8199a139e51cc6272b0de6665794300f8'),
      (14,'Дмитриева Полина Георгиевна','+7-925-942-17-83','D-114',5,'dmitrieva_pg','pbkdf2_sha256$200000$7d293c2be8928e4d397618f88ee251e8$d74673164c2884d0572ffe6d41679a044eb2868ca247df766b06a13c4b31af4b')
    ) AS v(n, fn, ph, emp, ex, lg, hh)
    JOIN (SELECT id, row_number() OVER (ORDER BY id) AS rn
          FROM specializations WHERE is_active) s
      ON s.rn = ((v.n - 1) % (SELECT count(*) FROM specializations WHERE is_active)) + 1
    ON CONFLICT DO NOTHING;

    -- ---------------------------------------------------------- ПАЦИЕНТЫ
    INSERT INTO patients (full_name, phone, email, birth_date, address,
                          policy_number, login, password_hash)
    SELECT * FROM (VALUES
      ('Алексеева Дарья Витальевна','+7-926-110-24-37','alekseeva.d@mail.ru',DATE '1993-02-11','г. Москва, ул. Тверская, д. 14, кв. 22','2847391056284719','alekseeva_dv','pbkdf2_sha256$200000$842975c4825ea575447dff25bd8127b2$0a7834a912840dbfc8b9bce42839922483db0dc9bef672c52d714b2601cd7592'),
      ('Борисов Олег Николаевич','+7-927-221-35-48','borisov.o@yandex.ru',DATE '1971-07-23','г. Москва, ул. Арбат, д. 7, кв. 41','3958402167395820','borisov_on','pbkdf2_sha256$200000$41f8246aae3611b5e213f16d29a8c6a5$eca62a034bb0cfcef9881bd37dcf6745d69b594a0218428b41ed0b3e9f4bed4c'),
      ('Васильева Нина Петровна','+7-928-332-46-59','vasilieva.n@mail.ru',DATE '1958-12-05','г. Москва, ул. Садовая, д. 3, кв. 9','4069513278406931','vasilieva_np','pbkdf2_sha256$200000$cff13532d34f4a324b24c4992ca018c2$ec28c29acc2b4dcd0b1258de677658e6bf244b13fcd224d7e42009c0a7f76ca1'),
      ('Галкин Евгений Сергеевич','+7-929-443-57-61','galkin.e@gmail.com',DATE '1989-04-30','г. Москва, ул. Новая, д. 18, кв. 57','5170624389517042','galkin_es','pbkdf2_sha256$200000$4bf6ed8772f6253c1b3218b24bed7fb6$ffd029b47a0665d25076f46534e170bcbf36947f19e736d0fdd7f81e6632872f'),
      ('Дроздова Алина Игоревна','+7-930-554-68-72','drozdova.a@mail.ru',DATE '2001-09-17','г. Москва, ул. Лесная, д. 2, кв. 13','6281735490628153','drozdova_ai','pbkdf2_sha256$200000$0e58e64c7a4a0c97771479a005a80f1d$b7dd2f4bec371eaa55a34bd72f20de2b3d02b566dbf1daca5358d51251ce1f6d'),
      ('Егоров Максим Андреевич','+7-931-665-79-83','egorov.m@yandex.ru',DATE '1996-01-08','г. Москва, ул. Речная, д. 11, кв. 34','7392846501739264','egorov_ma','pbkdf2_sha256$200000$cd80e02dbeeff391d97b914276440b65$5a47a7d633b0ac4c1d7c509070d6c21cde80c5fd8ec5c8d106e7b7b292df7159'),
      ('Захарченко Лидия Фёдоровна','+7-932-776-81-94','zakharchenko.l@mail.ru',DATE '1949-06-19','г. Москва, пр. Мира, д. 44, кв. 6','8403957612840375','zakharchenko_lf','pbkdf2_sha256$200000$6f59417a4ab25fcbe823fc6d9f6e2f2e$37ebd7b97ed7dec18d05f6954cf3514a4e4558ade3a1001df9e32c8b269a5f98'),
      ('Исаев Тимур Рашидович','+7-933-887-92-15','isaev.t@gmail.com',DATE '1984-10-27','г. Москва, ул. Заводская, д. 9, кв. 71','9514068723951486','isaev_tr','pbkdf2_sha256$200000$d150b96e2a29d2900549f36e5cd0d1c0$0b57eb89b76eba63115d9e4f573035763f221ed4f4ed63e6a3e4d05ff49ff3cc'),
      ('Короткова Вера Алексеевна','+7-934-998-13-26','korotkova.v@mail.ru',DATE '1975-03-14','г. Москва, ул. Школьная, д. 5, кв. 28','1625179834062597','korotkova_va','pbkdf2_sha256$200000$689a4b223d10cf2bc6eb14081e940d5b$8f2db967d28af9f5b24554fe010c1a62f0779f1e4ad27d84d735dfb798f0a03e'),
      ('Лукин Артём Денисович','+7-935-109-24-37','lukin.a@yandex.ru',DATE '2004-08-02','г. Москва, ул. Парковая, д. 16, кв. 80','2736280945173608','lukin_ad','pbkdf2_sha256$200000$9fc302da8675457c753083cd3bd83a54$c9243f23e1842e8e4da4de9748c22cf78a890701a086f823812f9a8b77efc008'),
      ('Мельникова Софья Романовна','+7-936-210-35-48','melnikova.s@mail.ru',DATE '1999-11-21','г. Москва, ул. Весенняя, д. 8, кв. 15','3847391056284719','melnikova_sr','pbkdf2_sha256$200000$d2f96fc35765776062c504af37ff63db$9a5b6d210e5ec75e6019f59377a4f299f396ef484036f6cbc56794e531f82487'),
      ('Николаев Руслан Эдуардович','+7-937-321-46-59','nikolaev.r@gmail.com',DATE '1968-05-09','г. Москва, ул. Южная, д. 21, кв. 3','4958402167395820','nikolaev_re','pbkdf2_sha256$200000$4e0a761ac27987946fc9427ca30d069e$fe29ca699dee24a71dd9c8b1a32404be719a6f7f04ecee43262437eda6e60593'),
      ('Орехова Валентина Ивановна','+7-938-432-57-61','orekhova.v@mail.ru',DATE '1952-02-26','г. Москва, ул. Центральная, д. 1, кв. 12','5069513278406931','orekhova_vi','pbkdf2_sha256$200000$552d75235906441b8784f3b1be9cbb03$afb8753749ee1b387b57953e54e9ae161661e264937b35f57b6e306c8cc936a5'),
      ('Прохоров Глеб Станиславович','+7-939-543-68-72','prokhorov.g@yandex.ru',DATE '1991-09-04','г. Москва, ул. Северная, д. 27, кв. 49','6170624389517042','prokhorov_gs','pbkdf2_sha256$200000$6ebf29794a80a83b8931024e342eea09$7977ea38ac3d0be50be70fbb895c2e2c61258714724db92d1bdac6c6be3d6d62'),
      ('Румянцева Кира Дмитриевна','+7-940-654-79-83','rumiantseva.k@mail.ru',DATE '2008-12-13','г. Москва, ул. Озёрная, д. 6, кв. 18','7281735490628153','rumiantseva_kd','pbkdf2_sha256$200000$5c015ab4a628292688ef8767b8ec5dee$0b22284f97c1bdd0b772e551dfaa8fb4cdff206bc811b42957d8b1e26ef8a159'),
      ('Соболев Игорь Леонидович','+7-941-765-81-94','sobolev.i@gmail.com',DATE '1980-07-31','г. Москва, ул. Мирная, д. 33, кв. 62','8392846501739264','sobolev_il','pbkdf2_sha256$200000$d9e06eb48756701b8629fe363419366b$7ec2f783215936f4fde8ece21db5af9892b954f34242c326fafce6b2392328a6'),
      ('Титова Анна Валерьевна','+7-942-876-92-15','titova.a@mail.ru',DATE '1987-04-18','г. Москва, ул. Звёздная, д. 12, кв. 7','9403957612840375','titova_av','pbkdf2_sha256$200000$e7d8bde26c483f0ef3739e3bdffe1561$6f619d5dc767b8f622d603fbc1a8345d19c7c05263c36a2f915b9cc8835d4c55'),
      ('Ушаков Матвей Павлович','+7-943-987-13-26','ushakov.m@yandex.ru',DATE '2012-10-06','г. Москва, ул. Цветочная, д. 4, кв. 25','1514068723951486','ushakov_mp','pbkdf2_sha256$200000$0666511fc8e0551ffa5c842bf28ab3ab$94b0d66b17d5eb37aac85f8beb8ff092e18cc7e22f5ac6b30386eaf9d8e812eb'),
      ('Филиппова Ольга Борисовна','+7-944-198-24-37','filippova.o@mail.ru',DATE '1963-01-29','г. Москва, ул. Береговая, д. 19, кв. 38','2625179834062597','filippova_ob','pbkdf2_sha256$200000$1aee70a932b74f1ecfdef841a84d07fe$41e40a2157a43306d20ed61f01ba8d5fe16271556b39f3921e4055f9fb956bcb'),
      ('Харитонов Даниил Олегович','+7-945-209-35-48','kharitonov.d@gmail.com',DATE '1998-06-15','г. Москва, ул. Полевая, д. 10, кв. 54','3736280945173608','kharitonov_do','pbkdf2_sha256$200000$f6ed19c8b8da859affce75f8a7c41663$f659203a7cd7825d538e9912041d46ebb1cb65b338676c83c96ba27e5a71c085'),
      ('Цветкова Марина Анатольевна','+7-946-310-46-59','tsvetkova.m@mail.ru',DATE '1977-11-03','г. Москва, ул. Лугова, д. 23, кв. 16','4847391056284719','tsvetkova_ma','pbkdf2_sha256$200000$4fccb4abe9b90fb907c0d47cfdbef884$98972746898b965e4c7b4839ad7efe21147603b791cc687d447197bdffae2ee5'),
      ('Чернов Антон Викторович','+7-947-421-57-61','chernov.a@yandex.ru',DATE '1994-08-24','г. Москва, ул. Горная, д. 15, кв. 43','5958402167395820','chernov_av','pbkdf2_sha256$200000$df07784060cb1f873b6505d56f48798d$126d47588aa50a4ce1ce215059a4d2a3643bb01516d3e4207dc098a12e903d30'),
      ('Шестакова Людмила Георгиевна','+7-948-532-68-72','shestakova.l@mail.ru',DATE '1955-03-07','г. Москва, ул. Нагорная, д. 8, кв. 20','6069513278406931','shestakova_lg','pbkdf2_sha256$200000$8a25f03c19e240d2f1e4118dccbe2961$51e535008356b089e7d0f2ed8bbcbbf12fd3f96f307d2f06d153e9c9878ae2b2'),
      ('Щербаков Владислав Юрьевич','+7-949-643-79-83','scherbakov.v@gmail.com',DATE '2000-12-28','г. Москва, ул. Садовая, д. 30, кв. 66','7170624389517042','scherbakov_vy','pbkdf2_sha256$200000$5de8532b08b720cbd9f8086412974937$b7c76d4e419fe5490c251c46bb99bf624120a458d9047de2fe2ac645889ed10f'),
      ('Яковлева Елизавета Михайловна','+7-950-754-81-94','yakovleva.e@mail.ru',DATE '2006-05-12','г. Москва, ул. Лесная, д. 17, кв. 31','8281735490628153','yakovleva_em','pbkdf2_sha256$200000$fbb727713f53a4589942f43b57906c8b$7f4887ba8c7c3205128e25adf4ccfd7f5d6ec12e82a9b1d969dcf7050ef9a797'),
      ('Абрамов Кирилл Тимофеевич','+7-951-865-92-15','abramov.k@yandex.ru',DATE '1973-09-20','г. Москва, ул. Мира, д. 52, кв. 9','9392846501739264','abramov_kt','pbkdf2_sha256$200000$35fbd75b50b7c4d5971d5768659d3172$e90a3370a0d7f94c6b34f5c6544ebaef26235ebc635118ff05df8c9fab51898b'),
      ('Блинова Яна Константиновна','+7-952-976-13-26','blinova.y@mail.ru',DATE '1990-02-16','г. Москва, ул. Новая, д. 6, кв. 77','1403957612840375','blinova_yk','pbkdf2_sha256$200000$4be2ff6be65b28f945b9d2fd36aef3dc$96e0755517f4fe37ce1b6dccd4894e98a93dc0fbc8c284310ea9145d43a1d9e2'),
      ('Воронин Степан Александрович','+7-953-087-24-37','voronin.s@gmail.com',DATE '1966-10-11','г. Москва, ул. Ленина, д. 35, кв. 14','2514068723951486','voronin_sa','pbkdf2_sha256$200000$9466f9ef94fa6cfdb09a8c6dd5df2ec4$fd6cb13f8948a5764a5f4f56d9342cae967e0b073e64d15ddf1ffd60942fa5cb'),
      ('Гаврилова Диана Эдуардовна','+7-954-198-35-48','gavrilova.d@mail.ru',DATE '2010-07-25','г. Москва, ул. Победы, д. 28, кв. 52','3625179834062597','gavrilova_de','pbkdf2_sha256$200000$7747a8320ffcb7ebf8cc88fd71d5c786$f6e602a1da6c5315e7bc74a7ad71b2768f7e3d7543059aeeca0673e8c4d4d162'),
      ('Данилов Ярослав Игоревич','+7-955-209-46-59','danilov.y@yandex.ru',DATE '1982-12-02','г. Москва, ул. Школьная, д. 14, кв. 36','4736280945173608','danilov_yi','pbkdf2_sha256$200000$e85a61e62e27a88812de0574557fb0a0$ac53ec6e2639cd875c04c08c7a8d44c11179de9e7c960a29ccf8529653e2c177'),
      ('Ефимова Жанна Владимировна','+7-956-310-57-61','efimova.zh@mail.ru',DATE '1961-04-09','г. Москва, ул. Речная, д. 25, кв. 8','5847391056284719','efimova_zhv','pbkdf2_sha256$200000$abc3eabe8319377ba38616f971bebdff$e77d9bc4df62efd77420b284db258f7b73609a2d759bd69557d94acc4fb7c857'),
      ('Зайцев Леонид Артурович','+7-957-421-68-72','zaitsev.l@gmail.com',DATE '1997-01-19','г. Москва, ул. Парковая, д. 3, кв. 61','6958402167395820','zaitsev_la','pbkdf2_sha256$200000$41d438a38a63dbf78d1d8324b161e741$5647f86b151889ed27e9f52c659e97e9ad449f175eb74f19353f4b3728fc0c3a')
    ) AS p(fn, ph, em, bd, ad, pol, lg, pw)
    ON CONFLICT DO NOTHING;

    -- ------------------------------------------------------------- СЛОТЫ
    -- рабочие дни (пн–сб) с 09:00 до 17:00 шагом 15 минут: 45 дней назад
    -- и 14 дней вперёд; для дня, где у врача уже есть слоты, ничего не делаем
    INSERT INTO timeslots (dentist_id, slot_date, start_time, end_time, status)
    SELECT d.id, dd::date, tt::time, (tt + interval '15 minutes')::time, 'свободен'
    FROM dentists d
    CROSS JOIN generate_series(CURRENT_DATE - 45, CURRENT_DATE + 14, interval '1 day') AS dd
    CROSS JOIN generate_series(timestamp '2000-01-01 09:00',
                               timestamp '2000-01-01 16:45', interval '15 minutes') AS tt
    WHERE d.is_deleted = FALSE
      AND EXTRACT(dow FROM dd) <> 0
      AND NOT EXISTS (SELECT 1 FROM timeslots x
                      WHERE x.dentist_id = d.id AND x.slot_date = dd::date);

    -- ----------------------------------------------------------- ЗАПИСИ
    FOR i IN 1..TARGET LOOP
        SELECT id INTO pid FROM patients
         WHERE is_deleted = FALSE AND is_blocked = FALSE ORDER BY random() LIMIT 1;
        SELECT id INTO did FROM dentists WHERE is_deleted = FALSE ORDER BY random() LIMIT 1;
        sid := NULL;
        SELECT s.id, s.duration_minutes, s.price INTO sid, dur, price
          FROM services s JOIN dentists d ON d.id = did
         WHERE s.required_specialization_id = d.specialization_id
           AND s.is_deleted = FALSE
         ORDER BY random() LIMIT 1;
        CONTINUE WHEN sid IS NULL OR pid IS NULL OR did IS NULL;
        need := ceil(dur / 15.0)::int;

        r := random();
        IF r < 0.80 THEN dt := CURRENT_DATE - (1 + floor(random()*45))::int;      -- прошедшие
        ELSIF r < 0.88 THEN dt := CURRENT_DATE;                                   -- сегодня
        ELSE dt := CURRENT_DATE + (1 + floor(random()*13))::int; END IF;          -- будущие

        -- свободное «окно» нужной длины подряд
        SELECT s.id, s.start_time INTO first_slot, start_t
          FROM timeslots s
         WHERE s.dentist_id = did AND s.slot_date = dt AND s.status = 'свободен'
           AND (SELECT count(*) FROM timeslots x
                 WHERE x.dentist_id = did AND x.slot_date = dt AND x.status = 'свободен'
                   AND x.start_time >= s.start_time
                   AND x.start_time < s.start_time + need * interval '15 minutes') = need
         ORDER BY random() LIMIT 1;
        CONTINUE WHEN first_slot IS NULL;

        -- пациент не может быть записан на пересекающееся время
        CONTINUE WHEN EXISTS (
            SELECT 1 FROM appointments a
              JOIN appointment_slots aps ON aps.appointment_id = a.id
              JOIN timeslots t ON t.id = aps.slot_id
             WHERE a.patient_id = pid AND t.slot_date = dt
               AND t.start_time < start_t + need * interval '15 minutes'
               AND t.end_time > start_t);

        SELECT array_agg(x.id ORDER BY x.start_time) INTO slot_ids
          FROM timeslots x
         WHERE x.dentist_id = did AND x.slot_date = dt
           AND x.start_time >= start_t
           AND x.start_time < start_t + need * interval '15 minutes';

        r := random();
        IF dt < CURRENT_DATE THEN
            IF dt >= CURRENT_DATE - 4 AND r < 0.15 THEN stat := st_check;
            ELSIF r < 0.76 THEN stat := st_done;
            ELSIF r < 0.88 THEN stat := st_noshow;
            ELSE stat := st_cancel; END IF;
        ELSE
            IF r < 0.85 THEN stat := st_wait; ELSE stat := st_cancel; END IF;
        END IF;

        INSERT INTO appointments (patient_id, dentist_id, service_id, slot_id,
                                  status_id, price_at_moment, created_at,
                                  cancelled_by_admin_id)
        VALUES (pid, did, sid, slot_ids[1], stat, price,
                (dt - (1 + floor(random()*12))::int)::timestamp + start_t - interval '2 hours',
                CASE WHEN stat = st_cancel AND random() < 0.35 AND admin_ids IS NOT NULL
                     THEN admin_ids[1 + floor(random()*array_length(admin_ids,1))::int] END)
        RETURNING id INTO appt;

        UPDATE timeslots SET status = 'занят' WHERE id = ANY(slot_ids);
        INSERT INTO appointment_slots (appointment_id, slot_id)
            SELECT appt, unnest(slot_ids);
        new_ids := new_ids || appt;
        IF stat = st_cancel THEN cancelled_ids := cancelled_ids || appt; END IF;
    END LOOP;

    -- отменённые записи освобождают свои слоты (как делает программа)
    UPDATE timeslots SET status = 'свободен'
     WHERE id IN (SELECT slot_id FROM appointment_slots
                   WHERE appointment_id = ANY(cancelled_ids));
    DELETE FROM appointment_slots WHERE appointment_id = ANY(cancelled_ids);

    -- рекомендации врача по выполненным приёмам
    UPDATE appointments a
       SET recommendation_text = recs[1 + floor(random()*array_length(recs,1))::int],
           recommendation_read = (t.slot_date < CURRENT_DATE - 7 OR random() < 0.4),
           next_visit_date = CASE WHEN random() < 0.4
                THEN t.slot_date + (90 + floor(random()*90))::int END
      FROM timeslots t
     WHERE t.id = a.slot_id AND a.id = ANY(new_ids) AND a.status_id = st_done;

    -- отзывы по части выполненных приёмов
    INSERT INTO reviews (appointment_id, patient_id, dentist_id, rating, comment,
                         is_anonymous, is_read_by_dentist, is_edited, created_at)
    SELECT a.id, a.patient_id, a.dentist_id, q.rating,
           CASE q.rating WHEN 5 THEN c5[1 + floor(random()*array_length(c5,1))::int]
                         WHEN 4 THEN c4[1 + floor(random()*array_length(c4,1))::int]
                         WHEN 3 THEN c3[1 + floor(random()*array_length(c3,1))::int]
                         WHEN 2 THEN c2[1 + floor(random()*array_length(c2,1))::int]
                         ELSE c1[1] END,
           random() < 0.15, (t.slot_date < CURRENT_DATE - 7 OR random() < 0.4), random() < 0.08,
           t.slot_date::timestamp + interval '1 day' + (random()*10) * interval '1 hour'
      FROM appointments a
      JOIN timeslots t ON t.id = a.slot_id
      CROSS JOIN LATERAL (SELECT CASE WHEN x < 0.45 THEN 5 WHEN x < 0.75 THEN 4
                                      WHEN x < 0.87 THEN 3 WHEN x < 0.95 THEN 2 ELSE 1 END AS rating
                            FROM (SELECT random() + 0 * a.id AS x) z) q
     WHERE a.id = ANY(new_ids) AND a.status_id = st_done AND random() < 0.65
       AND NOT EXISTS (SELECT 1 FROM reviews r WHERE r.appointment_id = a.id);

    RAISE NOTICE 'Создано записей: %', array_length(new_ids, 1);
END $$;

-- Проверка результата
SELECT 'врачи' AS что, count(*) FROM dentists
UNION ALL SELECT 'пациенты', count(*) FROM patients
UNION ALL SELECT 'записи', count(*) FROM appointments
UNION ALL SELECT 'отзывы', count(*) FROM reviews
UNION ALL SELECT 'слоты', count(*) FROM timeslots;