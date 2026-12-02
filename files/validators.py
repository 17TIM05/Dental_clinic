"""
Проверка и нормализация данных, вводимых при регистрации пациента.

Модуль не зависит от PyQt: каждая функция validate_* получает текст поля и
возвращает строку с описанием ошибки либо None, если значение корректно.
Одни и те же функции используются и для проверки «на лету» при вводе,
и для окончательной проверки при нажатии «Зарегистрироваться».
"""
import re
from datetime import date

# ---------------------------------------------------------------- пределы
MAX_FULL_NAME = 150
MAX_NAME_WORDS = 6
MAX_EMAIL = 100
MAX_ADDRESS = 255
POLICY_LEN = 16
MIN_LOGIN = 3
MAX_LOGIN = 50
MIN_PASSWORD = 6
MAX_PASSWORD = 64
MIN_BIRTH_DATE = date(1926, 1, 1)       # как в триггере БД
MAX_EMP_NUMBER = 20                     # табельный номер врача
MAX_EXPERIENCE = 70                     # стаж врача, лет

# ----------------------------------------------------------- вспомогательное
_CYR = "А-Яа-яЁё"
_LAT = "A-Za-z"
_APOS = "'’"

_WORD_CYR = re.compile(rf"^[{_CYR}]+(?:[-{_APOS}][{_CYR}]+)*$")
_WORD_LAT = re.compile(rf"^[{_LAT}]+(?:[-{_APOS}][{_LAT}]+)*$")
_NAME_BAD_CHAR = re.compile(rf"[^{_CYR}{_LAT}\s\-{_APOS}]")
_NAME_SUFFIXES = {"оглы", "кызы", "кзы", "угли", "уулу", "оглу"}


def _is_sequence(digits):
    """Строка цифр идёт строго по возрастанию или убыванию (…3456…, …7654…)."""
    if len(digits) < 5:
        return False
    steps = {(int(b) - int(a)) % 10 for a, b in zip(digits, digits[1:])}
    return steps == {1} or steps == {9}


def _has_sequence_run(digits, length):
    """В строке цифр есть отрезок из `length` подряд идущих цифр
    по возрастанию или убыванию (…12345678…, …987654…)."""
    for step in (1, 9):
        run = 1
        for a, b in zip(digits, digits[1:]):
            run = run + 1 if (int(b) - int(a)) % 10 == step else 1
            if run >= length:
                return True
    return False


def _is_repeating(digits, max_block=8):
    """Строка — повторение короткого блока (121212…, 12341234…)."""
    n = len(digits)
    for size in range(1, max_block + 1):
        if n % size == 0 and n // size > 1 and digits == digits[:size] * (n // size):
            return True
    return False


# ------------------------------------------------------------------- ФИО
def normalize_name(raw):
    """Убирает лишние пробелы и приводит регистр: «иванов  ПЁТР» → «Иванов Пётр»."""
    parts = re.sub(r"\s+", " ", (raw or "").strip()).split(" ")
    out = []
    for part in parts:
        if part.lower() in _NAME_SUFFIXES:
            out.append(part.lower())
            continue
        pieces = re.split(rf"([-{_APOS}])", part)
        out.append("".join(
            p[:1].upper() + p[1:].lower() if p not in ("-", "'", "’") else p
            for p in pieces
        ))
    return " ".join(out)


def validate_name(raw):
    s = re.sub(r"\s+", " ", (raw or "").strip())
    if not s:
        return "Введите ФИО."
    if len(s) > MAX_FULL_NAME:
        return f"ФИО не должно превышать {MAX_FULL_NAME} символов."
    if re.search(r"\d", s):
        return "ФИО не должно содержать цифры."
    bad = _NAME_BAD_CHAR.search(s)
    if bad:
        return (f"Недопустимый символ «{bad.group()}»: в ФИО разрешены "
                "только буквы, пробел, дефис и апостроф.")

    parts = s.split(" ")
    if len(parts) < 2:
        return "Введите фамилию и имя (отчество — при наличии)."
    if len(parts) > MAX_NAME_WORDS:
        return f"ФИО — не более {MAX_NAME_WORDS} слов."

    has_cyr = has_lat = False
    for part in parts:
        if part.lower() in _NAME_SUFFIXES:
            has_cyr = True
            continue
        if _WORD_CYR.match(part):
            has_cyr = True
        elif _WORD_LAT.match(part):
            has_lat = True
        elif re.search(rf"[{_CYR}]", part) and re.search(rf"[{_LAT}]", part):
            return f"В слове «{part}» смешаны русские и латинские буквы."
        else:
            return (f"Слово «{part}» записано некорректно: дефис и апостроф "
                    "допустимы только внутри слова.")
        if len(re.sub(r"[-'’]", "", part)) < 2:
            return f"Слишком короткое слово «{part}»."
    if has_cyr and has_lat:
        return "Пишите ФИО одним алфавитом: либо русским, либо латинским."
    if re.search(r"(.)\1\1", s.lower()):
        return "Слишком много одинаковых букв подряд — проверьте написание."
    return None


# --------------------------------------------------------------- телефон
def phone_digits(text):
    """Цифры номера, приведённые к виду 7XXXXXXXXXX (не более 11)."""
    d = re.sub(r"\D", "", text or "")
    if not d:
        return ""
    if d[0] == "8":
        d = "7" + d[1:]
    elif d[0] != "7":
        d = "7" + d
    return d[:11]


def format_phone(digits):
    """7900123456 → «+7-900-123-45-6» (по мере ввода)."""
    if not digits:
        return ""
    rest = digits[1:]
    out = "+7"
    for group in (rest[0:3], rest[3:6], rest[6:8], rest[8:10]):
        if group:
            out += "-" + group
    return out


def validate_phone(text):
    raw = re.sub(r"\D", "", text or "")
    if not raw:
        return "Введите номер телефона."
    d = phone_digits(text)
    if len(d) < 11:
        left = 11 - len(d)
        word = "цифра" if left == 1 else ("цифры" if left < 5 else "цифр")
        return f"Номер введён не полностью: ещё {left} {word}."
    national = d[1:]
    if national[0] in "012":
        return (f"Номер не может начинаться с «{national[0]}» после +7 — "
                "проверьте код оператора или города.")
    if len(set(national)) == 1 or re.search(r"(\d)\1{5}", national):
        return "Слишком много одинаковых цифр подряд — похоже на вымышленный номер."
    if _has_sequence_run(national, 8):
        return "Номер выглядит как последовательность цифр — проверьте его."
    return None


def normalize_phone(text):
    return format_phone(phone_digits(text))


# ----------------------------------------------------------------- email
_EMAIL_LOCAL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+$")
_EMAIL_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?$")


def normalize_email(text):
    return (text or "").strip().lower()


def validate_email(text):
    s = (text or "").strip()
    if not s:
        return None                         # необязательное поле
    if len(s) > MAX_EMAIL:
        return f"Email не должен превышать {MAX_EMAIL} символов."
    if re.search(r"\s", s):
        return "В email не должно быть пробелов."
    if s.count("@") != 1:
        return "Email должен содержать ровно один символ «@»."
    local, domain = s.split("@")
    if not local:
        return "Укажите имя перед «@»."
    if len(local) > 64:
        return "Имя перед «@» слишком длинное."
    if not _EMAIL_LOCAL_RE.match(local):
        return "Имя перед «@»: допустимы латинские буквы, цифры и . _ % + -"
    if local[0] == "." or local[-1] == "." or ".." in local:
        return "Имя перед «@» не может начинаться или заканчиваться точкой и содержать «..»."
    if not domain:
        return "Укажите домен после «@», например mail.ru."
    if "." not in domain:
        return "Домен должен содержать точку, например mail.ru."
    labels = domain.split(".")
    for label in labels:
        if not label or len(label) > 63 or not _EMAIL_LABEL_RE.match(label):
            return "Некорректный домен (латинские буквы, цифры и дефис, без пустых частей)."
    tld = labels[-1]
    if not re.fullmatch(r"[A-Za-z]{2,}", tld):
        return "Домен верхнего уровня — минимум две латинские буквы (например, .ru)."
    return None


# ----------------------------------------------------------------- адрес
_ADDRESS_ALLOWED = re.compile(rf"^[{_CYR}{_LAT}0-9\s.,\-/№#()'’\"«»:;]+$")


def normalize_address(text):
    return re.sub(r"\s+", " ", (text or "").strip())


def validate_address(text):
    s = normalize_address(text)
    if not s:
        return None                         # необязательное поле
    if len(s) > MAX_ADDRESS:
        return f"Адрес не должен превышать {MAX_ADDRESS} символов."
    if not _ADDRESS_ALLOWED.match(s):
        return "В адресе недопустимые символы (разрешены буквы, цифры и . , - / № # ( ) )."
    if not re.search(rf"[{_CYR}{_LAT}]", s):
        return "Адрес должен содержать буквы, а не только цифры."
    if len(s) < 5 or len(re.findall(rf"[{_CYR}{_LAT}0-9]+", s)) < 2:
        return "Укажите адрес полностью: город, улица, дом."
    if re.search(r"(.)\1\1\1", s.lower()):
        return "Слишком много одинаковых символов подряд — проверьте адрес."
    return None


# ----------------------------------------------------------------- полис
def policy_digits(text):
    """Только цифры из введённого текста, не более 16."""
    return re.sub(r"\D", "", text or "")[:POLICY_LEN]


def validate_policy(text):
    s = (text or "").strip()
    if not s:
        return "Введите номер полиса."
    if not re.fullmatch(r"[0-9]*", s):
        return "Полис состоит только из цифр (от 0 до 9)."
    if len(s) < POLICY_LEN:
        return f"Введено {len(s)} из {POLICY_LEN} цифр."
    if len(s) > POLICY_LEN:
        return f"Слишком много цифр: должно быть ровно {POLICY_LEN}."
    if len(set(s)) == 1:
        return "Номер полиса не может состоять из одинаковых цифр."
    if re.search(r"(\d)\1{5}", s):
        return "Слишком много одинаковых цифр подряд — похоже на вымышленный номер."
    if _is_repeating(s):
        return "Номер выглядит вымышленным (повторяющийся шаблон) — проверьте полис."
    if _has_sequence_run(s, 7):
        return "Номер выглядит как последовательность цифр — проверьте полис."
    return None


# ----------------------------------------------------------------- логин
_LOGIN_RE = re.compile(r"^[A-Za-z0-9_\-]+$")
_RESERVED_LOGINS = {
    "admin", "administrator", "root", "system", "support", "user",
    "doctor", "dentist", "patient", "test", "guest", "null", "none",
}


def validate_login(text):
    s = text or ""
    if not s:
        return "Введите логин."
    if s != s.strip() or re.search(r"\s", s):
        return "Логин не должен содержать пробелы."
    if len(s) < MIN_LOGIN:
        return f"Логин слишком короткий: минимум {MIN_LOGIN} символа (сейчас {len(s)})."
    if len(s) > MAX_LOGIN:
        return f"Логин слишком длинный: максимум {MAX_LOGIN} символов."
    if not _LOGIN_RE.match(s):
        return "Логин: только латинские буквы, цифры, «_» и «-»."
    if not re.match(r"[A-Za-z]", s):
        return "Логин должен начинаться с латинской буквы."
    if s.lower().startswith("deleted_"):
        return ("Логин не может начинаться с «deleted_» — это служебный "
                "префикс удалённых учётных записей.")
    if s.lower() in _RESERVED_LOGINS:
        return "Этот логин зарезервирован системой, выберите другой."
    return None


# ---------------------------------------------------------------- пароль
def _is_letter_run(text):
    """abcdef / fedcba: подряд идущие буквы алфавита."""
    if len(text) < 6 or not text.isalpha():
        return False
    steps = {ord(b) - ord(a) for a, b in zip(text, text[1:])}
    return steps == {1} or steps == {-1}


_COMMON_PASSWORDS = {
    "123456", "1234567", "12345678", "123456789", "1234567890", "654321",
    "111111", "000000", "123123", "121212", "112233", "qwerty", "qwerty123",
    "qwertyuiop", "password", "password1", "pass123", "passw0rd", "abc123",
    "admin", "admin123", "letmein", "welcome", "iloveyou", "monkey",
    "1q2w3e", "1q2w3e4r", "123qwe", "qazwsx", "zaq12wsx", "йцукен",
    "doctor123", "patient123", "пароль", "qwe123", "asdfgh", "zxcvbn",
}


def validate_password(pwd, login=""):
    if not pwd:
        return "Введите пароль."
    if len(pwd) < MIN_PASSWORD:
        left = MIN_PASSWORD - len(pwd)
        word = "символ" if left == 1 else ("символа" if left < 5 else "символов")
        return f"Слишком короткий пароль: ещё минимум {left} {word}."
    if len(pwd) > MAX_PASSWORD:
        return f"Пароль не должен превышать {MAX_PASSWORD} символов."
    if pwd.strip() == "":
        return "Пароль не может состоять только из пробелов."
    if pwd != pwd.strip():
        return "Пароль не должен начинаться или заканчиваться пробелом."
    if len(set(pwd)) == 1:
        return "Пароль не может состоять из одного повторяющегося символа."
    low = pwd.lower()
    if (low in _COMMON_PASSWORDS
            or (low.isdigit() and _is_sequence(low))
            or _is_letter_run(low)):
        return "Слишком простой пароль — его легко подобрать. Придумайте другой."
    if login:
        lg = login.lower()
        if low == lg:
            return "Пароль не должен совпадать с логином."
        if len(lg) >= 4 and lg in low:
            return "Пароль не должен содержать логин."
    return None


def password_strength(pwd):
    """(уровень 1..4, подпись) для корректного пароля."""
    score = 0
    if len(pwd) >= 8:
        score += 1
    if len(pwd) >= 12:
        score += 1
    if re.search(r"[a-zа-яё]", pwd) and re.search(r"[A-ZА-ЯЁ]", pwd):
        score += 1
    if re.search(r"\d", pwd):
        score += 1
    if re.search(r"[^\w\s]|_", pwd):
        score += 1
    if score <= 1:
        return 1, "слабый"
    if score == 2:
        return 2, "средний"
    if score == 3:
        return 3, "хороший"
    return 4, "отличный"


# ---------------------------------------------------------- дата рождения
def validate_birth_date(value):
    if value is None:
        return "Укажите дату рождения."
    if value > date.today():
        return "Дата рождения не может быть в будущем."
    if value < MIN_BIRTH_DATE:
        return "Дата рождения не может быть раньше 01.01.1926."
    return None


# ------------------------------------------------- данные врача (админ)
_EMP_RE = re.compile(r"^[A-Za-zА-Яа-я]{1,5}-?\d{1,10}$")


def normalize_employee_number(text):
    return re.sub(r"\s+", "", text or "").upper()


def validate_employee_number(text):
    """Табельный номер вида D-016 / Д016 (необязателен: пустой — без ошибки)."""
    s = text or ""
    if not s.strip():
        return None
    if re.search(r"\s", s):
        return "В табельном номере не должно быть пробелов."
    if len(s) > MAX_EMP_NUMBER:
        return f"Табельный номер не длиннее {MAX_EMP_NUMBER} символов."
    if not re.match(r"^[A-Za-zА-Яа-я0-9\-]+$", s):
        return "Табельный номер: только буквы, цифры и дефис."
    if not _EMP_RE.match(s):
        return "Формат табельного номера: буквы и цифры, например D-016."
    return None


# минимальный стаж для категории (как в описании справочника категорий)
CATEGORY_MIN_EXPERIENCE = {
    "вторая категория": 3,
    "первая категория": 7,
    "высшая категория": 10,
}


def validate_experience_for_category(category_name, years):
    """Ошибка, если стаж меньше требуемого для выбранной категории."""
    need = CATEGORY_MIN_EXPERIENCE.get((category_name or "").strip().lower())
    if need is not None and years < need:
        return (f"Для категории «{category_name}» нужен стаж "
                f"от {need} лет (указано {years}).")
    return None