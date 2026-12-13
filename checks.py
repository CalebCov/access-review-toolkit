"""Flag accounts that need a reviewer. Reads the database and never changes it."""
import sqlite3
import sys
from pathlib import Path

from completeness import CheckError

# Anything not clearly a system account or disabled is checked, so bad data can't hide
LEAVERS = """
SELECT a.source_system, a.line, a.account, a.status, a.last_login,
       MAX(p.termination_date) AS left_on
FROM accounts a
JOIN loads l ON l.source_system = a.source_system
JOIN people p ON p.employee_id = a.employee_id COLLATE NOCASE
WHERE a.account_type != 'system'
  AND a.status != 'disabled'
  AND a.employee_id != ''
  AND (p.status = 'terminated' OR p.termination_date <= l.export_date)
GROUP BY a.source_system, a.line
ORDER BY a.source_system, a.line
"""

UNMATCHED = """
SELECT a.source_system, a.line, a.account
FROM accounts a
WHERE a.account_type != 'system'
  AND a.status != 'disabled'
  AND NOT EXISTS (
      SELECT 1 FROM people p
      WHERE a.employee_id != '' AND p.employee_id = a.employee_id COLLATE NOCASE)
ORDER BY a.source_system, a.line
"""


def open_read_only(db_path):
    path = Path(db_path)
    if not path.is_file():
        raise CheckError(f"No database at {path}. Run load.py first.")
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row  # lets us read columns by name
    return connection


def leaver_reason(row):
    left_on = row["left_on"]
    parts = [f"person left on {left_on}" if left_on else "person has left",
             f"account is {row['status'] or 'of unknown status'}"]
    if left_on and row["last_login"] and row["last_login"] > left_on:
        parts.append(f"USED AFTER LEAVING on {row['last_login']}")
    return "; ".join(parts)


def find_leavers(db_path):
    """Return (flagged accounts, accounts that could not be checked)."""
    connection = open_read_only(db_path)
    try:
        for table in ("accounts", "people"):
            if not connection.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                raise CheckError(f"No {table} loaded, so leavers cannot be checked")
        flagged = [
            {"source_system": row["source_system"], "line": row["line"],
             "account": row["account"], "control": "AC-2", "reason": leaver_reason(row)}
            for row in connection.execute(LEAVERS)]
        unmatched = [dict(row) for row in connection.execute(UNMATCHED)]
    finally:
        connection.close()
    return flagged, unmatched


def main(args):
    if len(args) != 1:
        print("Usage: python checks.py review.db")
        return 2
    try:
        flagged, unmatched = find_leavers(args[0])
    except (CheckError, sqlite3.Error) as error:
        print(f"CANNOT CHECK: {error}")
        return 2
    print(f"LEAVERS WITH ACCOUNTS (AC-2): {len(flagged)}")
    for item in flagged:
        print(f"  {item['source_system']} line {item['line']} "
              f"{item['account']!r}: {item['reason']}")
    print(f"NOT CHECKED, no HR match: {len(unmatched)}")
    for item in unmatched:
        print(f"  {item['source_system']} line {item['line']} {item['account']!r}")
    if unmatched:
        print("RESULT: INCOMPLETE. Resolve the unchecked accounts.")
        return 1
    print("RESULT: every person account was checked")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
