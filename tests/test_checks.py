import sqlite3
import tempfile
import unittest
from pathlib import Path

import checks
import load
from completeness import CheckError

SAMPLES = Path(__file__).parent.parent / "sample_data"


class LeaverTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.db = self.folder / "review.db"
        load.load(self.db, sorted(SAMPLES.glob("*.record.json")))

    def change(self, sql):
        connection = sqlite3.connect(self.db)
        with connection:
            connection.execute(sql)
        connection.close()

    def flagged(self):
        return [item["account"] for item in checks.find_leavers(self.db)[0]]

    def test_leaver_is_flagged_in_both_apps(self):
        self.assertEqual(self.flagged(), ["btest", "btest"])

    def test_unmatched_account_is_reported(self):
        unmatched = checks.find_leavers(self.db)[1]
        self.assertEqual([item["account"] for item in unmatched], ["ghost"])

    def test_past_leave_date_beats_active_hr_status(self):
        self.change("UPDATE people SET termination_date = '2026-12-01' "
                    "WHERE employee_id = 'E003'")
        self.assertIn("cdemo", self.flagged())

    def test_login_after_leaving_is_called_out(self):
        self.change("UPDATE accounts SET last_login = '2026-11-15' WHERE account = 'btest'")
        reason = checks.find_leavers(self.db)[0][0]["reason"]
        self.assertIn("USED AFTER LEAVING", reason)

    def test_no_hr_data_is_refused(self):
        self.change("DELETE FROM people")
        with self.assertRaises(CheckError):
            checks.find_leavers(self.db)

    def test_missing_database_is_not_created(self):
        missing = self.folder / "none.db"
        with self.assertRaises(CheckError):
            checks.find_leavers(missing)
        self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()
