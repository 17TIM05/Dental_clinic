import hashlib
import unittest

from files.security import hash_password, verify_password, needs_rehash
from files.validators import validate_login, validate_password


class CoreTests(unittest.TestCase):

    def test_password(self):
        a = hash_password('Example!42')
        b = hash_password('Example!42')

        self.assertNotEqual(a, b)
        self.assertTrue(verify_password('Example!42', a))
        self.assertFalse(verify_password('wrong', a))
        self.assertFalse(needs_rehash(a))

    def test_legacy(self):
        old = hashlib.sha256(b'example').hexdigest()

        self.assertTrue(verify_password('example', old))
        self.assertTrue(needs_rehash(old))

    def test_malformed(self):
        self.assertFalse(
            verify_password('x', 'pbkdf2_sha256$bad')
        )

    def test_login(self):
        self.assertIsNone(validate_login('clinic_user42'))
        self.assertIsNotNone(
            validate_login("x'; DROP TABLE patients;")
        )

    def test_weak_password(self):
        self.assertIsNotNone(validate_password('123'))


if __name__ == '__main__':
    unittest.main()