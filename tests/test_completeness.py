import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import completeness

GOOD = "account,role\nasample,user\nbtest,user\n"


class CompletenessTests(unittest.TestCase):
    def check(self, csv_text, **changes):
        record = {"file": "a.csv", "source_system": "Test",
                  "export_date": "2026-12-13", "expected_rows": 2}
        record.update(changes)
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.csv").write_text(csv_text, encoding="utf-8", newline="")
            record_path = Path(folder, "a.record.json")
            record_path.write_text(json.dumps(record), encoding="utf-8")
            return completeness.check_export(record_path)

    def test_matching_count_is_complete(self):
        self.assertTrue(self.check(GOOD)["complete"])

    def test_missing_row_is_incomplete(self):
        self.assertFalse(self.check("account,role\nasample,user\n")["complete"])

    def test_cut_off_row_is_incomplete(self):
        result = self.check("account,role\nasample,user\nbte")
        self.assertFalse(result["complete"])
        self.assertEqual(result["uneven_lines"], [3])

    def test_blank_line_is_reported(self):
        self.assertEqual(self.check(GOOD + "\n")["blank_lines"], [4])

    def test_unclosed_quote_is_refused(self):
        with self.assertRaises(completeness.CheckError):
            self.check('account,role\nasample,"user\n')

    def test_file_outside_folder_is_refused(self):
        with self.assertRaises(completeness.CheckError):
            self.check(GOOD, file="../a.csv")

    def test_bad_expected_count_is_refused(self):
        for bad in (True, 0, "2", None):
            with self.subTest(bad=bad), self.assertRaises(completeness.CheckError):
                self.check(GOOD, expected_rows=bad)

    def test_missing_data_file_is_refused(self):
        with self.assertRaises(completeness.CheckError):
            self.check(GOOD, file="other.csv")

    def test_too_large_file_is_refused(self):
        with mock.patch.object(completeness, "MAX_BYTES", 10):
            with self.assertRaises(completeness.CheckError):
                self.check(GOOD)

    def test_sample_data_is_complete(self):
        folder = Path(__file__).parent.parent / "sample_data"
        records = sorted(folder.glob("*.record.json"))
        self.assertEqual(len(records), 3)
        for record in records:
            with self.subTest(record=record.name):
                self.assertTrue(completeness.check_export(record)["complete"])


if __name__ == "__main__":
    unittest.main()
