"""Хранение паролей: PBKDF2-HMAC-SHA256 со случайной солью.

В колонке password_hash лежит строка вида
    pbkdf2_sha256$<итераций>$<соль, hex>$<хеш, hex>
Соль у каждого пароля своя, поэтому одинаковые пароли дают разные записи.
Старые записи (просто SHA-256, 64 символа) по-прежнему принимаются при
входе и автоматически заменяются на новый формат (см. needs_rehash).
"""
import hashlib
import hmac
import secrets

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 200_000
SALT_BYTES = 16


def _derive(password, salt, iterations):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations)


def hash_password(password):
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _derive(password, salt, ITERATIONS)
    return f"{ALGORITHM}${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    """True, если пароль подходит к записи из БД (новой или старой)."""
    if not stored:
        return False
    if stored.startswith(ALGORITHM + "$"):
        try:
            _, iterations, salt_hex, digest_hex = stored.split("$")
            expected = bytes.fromhex(digest_hex)
            actual = _derive(password, bytes.fromhex(salt_hex),
                             int(iterations))
        except ValueError:
            return False
        return hmac.compare_digest(actual, expected)
    # старый формат: SHA-256 без соли
    legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored)


def needs_rehash(stored):
    """Запись в старом формате — при успешном входе её стоит обновить."""
    return not (stored or "").startswith(ALGORITHM + "$")