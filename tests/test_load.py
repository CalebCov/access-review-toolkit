import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

import load
from completeness import CheckError

SAMPLES = Path(__file__).parent.parent / "sample_data"


class LoadTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name, "data")
        shutil.copytree(SAMPLES, self.folder)
        self.db = self.folder / "review.db"
        self.records = sorted(self.folder.glob("*.record.json"))

    def query(self, sql):
        connection = sqlite3.connect(self.db)
        try:
            return connection.execute(sql).fetchall()
        finally:
            connection.close()

    def change_record(self, name, **changes):
        path = self.folder / name
        record = json.loads(path.read_text(encoding="utf-8"))
        record.update(changes)
        path.write_text(json.dumps(record), encoding="utf-8")

    def test_both_layouts_load(self):
        load.load(self.db, self.records)
        self.assertEqual(self.query("SELECT COUNT(*) FROM accounts"), [(17,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM people"), [(9,)])

    def test_bad_rows_are_kept_and_marked(self):
        load.load(self.db, self.records)
        lines = self.query("SELECT line FROM accounts WHERE problems != '' ORDER BY line")
        self.assertEqual(lines, [(2,), (7,), (8,)])

    def test_sql_text_stays_text(self):
        load.load(self.db, self.records)
        role = self.query("SELECT role FROM accounts WHERE account = 'fpilot2'")
        self.assertEqual(role, [("x'; DROP TABLE accounts;--",)])

    def test_loading_twice_does_not_duplicate(self):
        load.load(self.db, self.records)
        load.load(self.db, self.records)
        self.assertEqual(self.query("SELECT COUNT(*) FROM accounts"), [(17,)])

    def test_one_incomplete_file_changes_nothing(self):
        load.load(self.db, self.records)
        self.change_record("payroll_access.record.json", expected_rows=99)
        with self.assertRaises(CheckError):
            load.load(self.db, self.records)
        self.assertEqual(self.query("SELECT COUNT(*) FROM accounts"), [(17,)])

    def test_missing_column_is_refused(self):
        self.change_record("hr_list.record.json", columns={
            "employee_id": "nope", "name": "name", "job_title": "job_title",
            "status": "status", "termination_date": "termination_date"})
        with self.assertRaises(CheckError):
            load.load(self.db, self.records)

    def test_database_name_must_end_in_db(self):
        with self.assertRaises(CheckError):
            load.load(self.folder / "review.txt", self.records)


if __name__ == "__main__":
    unittest.main()
