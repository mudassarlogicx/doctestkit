import unittest
from doctestkit.matching import matches, evidence_contains, quote_exists, date_value, decimal_value

class MatchingTests(unittest.TestCase):
    def test_exact_types(self):
        self.assertFalse(matches(1, True, "exact"))
        self.assertFalse(matches(1, "1", "exact"))
        self.assertTrue(matches("id", "id", "exact"))

    def test_null_zero(self):
        self.assertFalse(matches(0, None, "decimal"))
        self.assertFalse(matches(0, False, "decimal"))
        self.assertTrue(matches(None, None, "date"))

    def test_text(self):
        self.assertTrue(matches("Demo    Cedar", "demo cedar", "text"))
        self.assertFalse(matches("Demo Cedar", "Demo", "text"))

    def test_dates(self):
        self.assertTrue(matches("2026-11-18", "18 Nov 2026", "date"))
        self.assertTrue(matches("2026-11-18", "November 18, 2026", "date"))
        self.assertFalse(matches("2026-11-18", "11/18/2026", "date"))
        self.assertIsNone(date_value("2026-02-30"))

    def test_decimals(self):
        self.assertTrue(matches("1245.50", "1,245.50", "decimal"))
        self.assertTrue(matches(0, "0.00", "decimal"))
        self.assertIsNone(decimal_value("1,24"))
        self.assertIsNone(decimal_value("NaN"))
        self.assertFalse(matches("12", "12.01", "decimal"))

    def test_evidence_boundaries(self):
        self.assertTrue(evidence_contains("ID-10", "Primary ID: ID-10", "exact"))
        self.assertFalse(evidence_contains("ID-10", "Secondary ID: ID-100", "exact"))
        self.assertFalse(evidence_contains("Ann", "Name: Anna", "text"))
        self.assertFalse(evidence_contains("10", "Quantity: 100", "decimal"))
        self.assertTrue(evidence_contains("1245.50", "Total: 1,245.50", "decimal"))
        self.assertTrue(evidence_contains("2026-11-18","Invoice date: 18 Nov 2026","date"))

    def test_quote_provenance(self):
        self.assertTrue(quote_exists("Invoice ID: X", "Header\nInvoice ID:    X\nFooter"))
        self.assertFalse(quote_exists("Invoice ID: X", "Invoice ID: XY"))
        self.assertFalse(quote_exists("invoice ID: X", "Invoice ID: X"))
        self.assertFalse(quote_exists("   ", "any text"))
