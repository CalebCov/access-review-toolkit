import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import checks
import load

SAMPLES = Path(__file__).parent.parent / "sample_data"


class UnusedTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name, "review.db")
        load.load(self.db, sorted(SAMPLES.glob("*.record.json")))

    def reasons(self, days=90):
        flagged = checks.find_unused(self.db, days)[0]
        return {item["account"]: item["reason"] for item in flagged}

    def test_sample_data(self):
        self.assertEqual(sorted(self.reasons()),
                         ["cdemo", "fpilot", "gtrial", "hdraft", "svc_payfile"])

    def test_limit_means_more_than(self):
        self.assertNotIn("gtrial", self.reasons(120))  # idle exactly 120 days
        self.assertIn("gtrial", self.reasons(119))

    def test_leave_is_noted(self):
        self.assertIn("on leave", self.reasons()["hdraft"])

    def test_bad_date_is_not_called_used(self):
        unchecked = checks.find_unused(self.db, 120)[1]
        self.assertEqual([item["account"] for item in unchecked], ["fpilot2"])

    def test_zero_day_limit_is_refused(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            checks.main([str(self.db), "--days", "0"])


if __name__ == "__main__":
    unittest.main()
