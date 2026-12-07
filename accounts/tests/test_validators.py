"""Unit tests for phone validation. No database or Django needed:

    python -m unittest accounts.tests.test_validators
"""
import unittest

from accounts.validators import is_valid_bd_mobile, normalize_phone


class PhoneValidationTests(unittest.TestCase):
    def test_accepts_common_formats(self):
        for number in ["01712345678", "+8801712345678", "8801712345678", "017-1234-5678", "01 9123 45678"]:
            with self.subTest(number=number):
                self.assertTrue(is_valid_bd_mobile(number))

    def test_rejects_invalid_numbers(self):
        for number in ["", None, "0171234567", "017123456789", "01212345678", "+4407123456789", "abcdefghijk"]:
            with self.subTest(number=number):
                self.assertFalse(is_valid_bd_mobile(number))

    def test_normalize_removes_separators(self):
        self.assertEqual(normalize_phone(" (017) 1234-5678 "), "01712345678")


if __name__ == "__main__":
    unittest.main()
