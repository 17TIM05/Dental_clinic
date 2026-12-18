
# АИС «Учёт записи пациентов на приём в стоматологическую клинику»

## Описание проекта

Автоматизированная информационная система предназначена для организации записи пациентов на приём, управления расписанием врачей, ведения истории посещений и формирования аналитических отчётов.

## Используемые технологии

- Python 3
- PyQt5
- PostgreSQL
- psycopg2
- python-dotenv

## Основные функции

- Регистрация и авторизация пользователей.
- Разграничение доступа по ролям: пациент, врач, администратор.
- Запись пациентов на приём и отмена записи.
- Управление расписанием врачей.
- Управление услугами и справочниками.
- Ведение истории посещений.
- Формирование рекомендаций и отзывов.
- Формирование аналитических отчётов.

## Архитектура приложения

```mermaid
flowchart TD
    P[Пациент] --> UI[Интерфейс PyQt5]
    V[Врач] --> UI
    A[Администратор] --> UI
    UI --> B[Бизнес-логика Python]
    B --> D[db.py / psycopg2]
    E[Локальный .env] -.-> D
    D <--> PG[(PostgreSQL)]
    PG --- T[Таблицы и ограничения]
    PG --- TR[Триггеры]
    PG --- PR[Процедура отмены записи]
```

## ER-диаграмма базы данных

На диаграмме представлены 11 таблиц базы данных, первичные и внешние ключи, а также связи между таблицами.

Полная структура таблиц, типы данных и ограничения представлены в файле [database_structure.sql](database/database_structure.sql).

```mermaid
erDiagram
    SPECIALIZATIONS ||..o{ DENTISTS : specialization_id
    DENTIST_CATEGORIES |o..o{ DENTISTS : category_id
    SPECIALIZATIONS |o..o{ SERVICES : required_specialization_id
    DENTISTS ||..o{ TIMESLOTS : dentist_id
    PATIENTS ||..o{ APPOINTMENTS : patient_id
    DENTISTS ||..o{ APPOINTMENTS : dentist_id
    SERVICES ||..o{ APPOINTMENTS : service_id
    TIMESLOTS ||..o{ APPOINTMENTS : slot_id
    APPOINTMENT_STATUSES ||..o{ APPOINTMENTS : status_id
    ADMINS |o..o{ APPOINTMENTS : cancelled_by_admin_id
    APPOINTMENTS ||--o{ APPOINTMENT_SLOTS : appointment_id
    TIMESLOTS ||--o{ APPOINTMENT_SLOTS : slot_id
    APPOINTMENTS ||..o| REVIEWS : appointment_id
    PATIENTS ||..o{ REVIEWS : patient_id
    DENTISTS ||..o{ REVIEWS : dentist_id

    SPECIALIZATIONS {
        integer id PK
    }
    DENTIST_CATEGORIES {
        integer id PK
    }
    APPOINTMENT_STATUSES {
        integer id PK
    }
    DENTISTS {
        integer id PK
        integer specialization_id FK
        integer category_id FK
    }
    PATIENTS {
        integer id PK
    }
    ADMINS {
        integer id PK
    }
    SERVICES {
        integer id PK
        integer required_specialization_id FK
    }
    TIMESLOTS {
        integer id PK
        integer dentist_id FK
    }
    APPOINTMENTS {
        integer id PK
        integer patient_id FK
        integer dentist_id FK
        integer service_id FK
        integer slot_id FK
        integer status_id FK
        integer cancelled_by_admin_id FK
    }
    APPOINTMENT_SLOTS {
        integer appointment_id PK, FK
        integer slot_id PK, FK
    }
    REVIEWS {
        integer id PK
        integer appointment_id FK, UK
        integer patient_id FK
        integer dentist_id FK
    }
```

Обозначения:

- PK — первичный ключ.
- FK — внешний ключ.
- UK — уникальный ключ.

Таблица appointment_slots обеспечивает связь записи на приём со всеми занятыми временными слотами. Отменённые записи сохраняются в истории посещений. Для одного приёма допускается не более одного отзыва.

## Безопасность

В системе реализованы следующие механизмы:

- Хеширование паролей пользователей с помощью PBKDF2 и индивидуальной соли.
- Хранение параметров подключения к базе данных в переменных окружения.
- Исключение конфиденциальных настроек из репозитория.
- Параметризованные SQL-запросы.
- Разграничение доступа по ролям пользователей.
- Обеспечение целостности данных с помощью ограничений и триггеров.
- Использование хранимой процедуры отмены записи на приём.
- Использование транзакций и отката изменений при возникновении ошибок.
- Логирование ошибок.

## Структура проекта

| Файл или каталог | Назначение |
|---|---|
| files/ | Исходный код приложения |
| database/ | SQL-скрипты базы данных |
| tests/ | Автоматические тесты |
| .env.example | Шаблон параметров подключения |
| .gitignore | Исключения для Git |
| README.md | Описание проекта |
| TASK.md | Техническое задание |

## Установка и настройка

### 1. Создание виртуального окружения

```cmd
py -m venv .venv
.venv\Scripts\activate
```

### 2. Установка зависимостей

```cmd
python -m pip install -r files/requirements.txt
```

### 3. Настройка подключения к базе данных

Создать файл .env на основе .env.example:

```ini
DB_HOST=localhost
DB_PORT=5432
DB_NAME=dental_clinic
DB_USER=postgres
DB_PASSWORD=
```

Указать действительные параметры подключения к PostgreSQL.

Файл .env содержит конфиденциальные данные и исключён из репозитория с помощью .gitignore. Доступ к данному файлу необходимо ограничить. Ранее опубликованные пароли рекомендуется сменить.

### 4. Создание базы данных

Для новой базы данных необходимо:

1. Создать базу данных dental_clinic в PostgreSQL.
2. Выполнить database/database_structure.sql.
3. При необходимости выполнить database/test_data.sql для заполнения учебными данными.

Для обновления существующей базы данных необходимо выполнить database/update_existing.sql, предварительно создав резервную копию.

Повторное выполнение database_structure.sql на существующей базе данных приводит к удалению таблиц и содержащихся в них данных.

## Запуск приложения

```cmd
python files/main.py
```

Запуск демонстрационного режима:

```cmd
python files/demo.py
```

## Автоматическое тестирование

Для запуска автоматических тестов выполнить:

```cmd
python -m unittest discover -s tests -v
```

## Проверка работоспособности

Основные сценарии проверки:

- Авторизация под всеми ролями пользователей.
- Регистрация пациента.
- Создание записи на приём.
- Отмена записи на приём.
- Повторная запись на освободившееся время.
- Управление расписанием врачей.
- Управление услугами и справочниками.
- Сортировка истории записей.
- Формирование аналитических отчётов.
- Проверка обработки некорректных данных.
- Проверка обработки ошибок подключения к базе данных.

Тестирование рекомендуется проводить на отдельной учебной базе данных.
