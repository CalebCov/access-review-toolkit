import csv
import sqlite3
import tempfile
import unittest
from pathlib import Path

import load
import report
from completeness import CheckError

SAMPLES = Path(__file__).parent.parent / "sample_data"


class ReportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.db = self.folder / "review.db"
        self.out = self.folder / "reports"
        load.load(self.db, sorted(SAMPLES.glob("*.record.json")))

    def change(self, sql):
        connection = sqlite3.connect(self.db)
        with connection:
            connection.execute(sql)
        connection.close()

    def write(self):
        path = report.write_report(self.db, self.out, 90)[0]
        with open(path, encoding="utf-8-sig", newline="") as handle:
            return path, list(csv.DictReader(handle))

    def test_each_kind_of_problem_is_listed(self):
        rows = self.write()[1]
        self.assertEqual({row["check"] for row in rows},
                         {"Leaver", "No owner", "Unused", "Data problem",
                          "NOT CHECKED: leaver status", "NOT CHECKED: use"})

    def test_incomplete_review_says_so(self):
        path, rows = self.write()
        self.assertIn("INCOMPLETE", path.name)
        self.assertEqual({row["review_status"] for row in rows}, {"INCOMPLETE"})

    def test_complete_review_says_so(self):
        self.change("DELETE FROM accounts WHERE account IN ('ghost', 'fpilot2')")
        self.assertIn("exceptions_COMPLETE_", self.write()[0].name)

    def test_formula_in_data_is_disarmed(self):
        self.change("UPDATE accounts SET role = '=1+1' WHERE account = 'btest'")
        roles = {row["role"] for row in self.write()[1] if row["account"] == "btest"}
        self.assertEqual(roles, {"'=1+1"})

    def test_every_formula_start_is_disarmed(self):
        for start in report.FORMULA_STARTS:
            with self.subTest(start=start):
                self.assertTrue(report.safe_cell(start + "x").startswith("'"))

    def test_old_reports_are_kept(self):
        first = self.write()[0]
        second = self.write()[0]
        self.assertNotEqual(first, second)
        self.assertTrue(first.exists())

    def test_missing_database_writes_nothing(self):
        with self.assertRaises(CheckError):
            report.write_report(self.folder / "none.db", self.out, 90)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
