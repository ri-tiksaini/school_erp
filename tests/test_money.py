"""Unit tests enforcing exact integer-paise money discipline."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.exceptions import ValidationError
from utils.money import format_inr, split, to_paise


class TestMoney(unittest.TestCase):
    """Verify conversion, Indian formatting, and remainder-safe allocation."""

    def test_to_paise_from_valid_inputs(self) -> None:
        self.assertEqual(to_paise(0), 0)
        self.assertEqual(to_paise(250), 25000)
        self.assertEqual(to_paise("1234.56"), 123456)
        self.assertEqual(to_paise("₹ 12,345.50"), 1234550)
        self.assertEqual(to_paise(Decimal("99.05")), 9905)
        self.assertEqual(to_paise("-42.10"), -4210)

    def test_to_paise_rejects_floats_and_bools(self) -> None:
        with self.assertRaises(TypeError):
            to_paise(12.34)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            to_paise(True)  # type: ignore[arg-type]

    def test_to_paise_rejects_excess_precision_and_garbage(self) -> None:
        with self.assertRaises(ValidationError):
            to_paise("10.123")
        with self.assertRaises(ValidationError):
            to_paise("")
        with self.assertRaises(ValidationError):
            to_paise("abc")
        with self.assertRaises(ValidationError):
            to_paise(Decimal("NaN"))

    def test_format_inr_indian_grouping(self) -> None:
        self.assertEqual(format_inr(0), "₹ 0.00")
        self.assertEqual(format_inr(50), "₹ 0.50")
        self.assertEqual(format_inr(123456), "₹ 1,234.56")
        self.assertEqual(format_inr(123456789), "₹ 12,34,567.89")
        self.assertEqual(format_inr(-123450), "-₹ 1,234.50")

    def test_split_preserves_exact_total(self) -> None:
        parts = split(100, [1, 1, 1])
        self.assertEqual(sum(parts), 100)
        self.assertEqual(parts, [34, 33, 33])

        weighted = split(1000, [2, 3, 5])
        self.assertEqual(weighted, [200, 300, 500])

        negative = split(-100, [1, 1, 1])
        self.assertEqual(sum(negative), -100)
        self.assertEqual(negative, [-34, -33, -33])

    def test_split_rejects_invalid_ratios(self) -> None:
        with self.assertRaises(ValidationError):
            split(100, [])
        with self.assertRaises(ValidationError):
            split(100, [0, 0])
        with self.assertRaises(ValidationError):
            split(100, [1, -1])
        with self.assertRaises(TypeError):
            split(100, [0.5, 0.5])  # type: ignore[list-item]


if __name__ == "__main__":
    unittest.main()
