import sqlite3
import tempfile
import unittest
from pathlib import Path

import checks
import load

SAMPLES = Path(__file__).parent.parent / "sample_data"


class OwnerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name, "review.db")
        load.load(self.db, sorted(SAMPLES.glob("*.record.json")))

    def change_backup_account(self, column_and_value):
        connection = sqlite3.connect(self.db)
        with connection:
            connection.execute(
                f"UPDATE accounts SET {column_and_value} WHERE account = 'svc_backup'")
        connection.close()

    def reasons(self):
        return {item["account"]: item["reason"] for item in checks.find_no_owner(self.db)}

    def test_sample_data_flags_three_accounts(self):
        self.assertEqual(sorted(self.reasons()), ["ghost", "svc_report", "svc_sync"])

    def test_reason_says_why(self):
        self.assertIn("no owner", self.reasons()["svc_report"])
        self.assertIn("has left", self.reasons()["svc_sync"])
        self.assertIn("not in the HR list", self.reasons()["ghost"])

    def test_unknown_owner_is_flagged(self):
        self.change_backup_account("owner_id = 'E999'")
        self.assertIn("svc_backup", self.reasons())

    def test_owner_on_leave_still_counts(self):
        self.change_backup_account("owner_id = 'E008'")
        self.assertNotIn("svc_backup", self.reasons())

    def test_disabled_account_is_not_flagged(self):
        self.change_backup_account("owner_id = '', status = 'disabled'")
        self.assertNotIn("svc_backup", self.reasons())


if __name__ == "__main__":
    unittest.main()
