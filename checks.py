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
SELECT a.source_system, a.line, a.account, a.employee_id
FROM accounts a
WHERE a.account_type != 'system'
  AND a.status != 'disabled'
  AND NOT EXISTS (
      SELECT 1 FROM people p
      WHERE a.employee_id != '' AND p.employee_id = a.employee_id COLLATE NOCASE)
ORDER BY a.source_system, a.line
"""

# System accounts whose owner is blank, unknown or gone
SYSTEM_NO_OWNER = """
SELECT a.source_system, a.line, a.account, a.owner_id,
       SUM(p.status = 'terminated'
           OR IFNULL(p.termination_date <= l.export_date, 0)) AS departed,
       COUNT(p.employee_id) AS matches
FROM accounts a
JOIN loads l ON l.source_system = a.source_system
LEFT JOIN people p ON a.owner_id != '' AND p.employee_id = a.owner_id COLLATE NOCASE
WHERE a.account_type = 'system'
  AND a.status != 'disabled'
GROUP BY a.source_system, a.line
HAVING matches = 0 OR departed > 0
"""


def finding(row, reason):
    return {"source_system": row["source_system"], "line": row["line"],
            "account": row["account"], "control": "AC-2", "reason": reason}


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
        flagged = [finding(row, leaver_reason(row)) for row in connection.execute(LEAVERS)]
        unmatched = [dict(row) for row in connection.execute(UNMATCHED)]
    finally:
        connection.close()
    return flagged, unmatched


def find_no_owner(db_path):
    """Return accounts that nobody currently at the company answers for."""
    _, unmatched = find_leavers(db_path)  # also refuses to run without data
    flagged = []
    for row in unmatched:
        employee_id = row["employee_id"]
        flagged.append(finding(row, f"employee ID {employee_id!r} is not in the HR list"
                               if employee_id else "no employee ID"))
    connection = open_read_only(db_path)
    try:
        for row in connection.execute(SYSTEM_NO_OWNER):
            owner = row["owner_id"]
            if not owner:
                reason = "system account with no owner"
            elif row["departed"]:
                reason = f"system account owner {owner!r} has left"
            else:
                reason = f"system account owner {owner!r} is not in the HR list"
            flagged.append(finding(row, reason))
    finally:
        connection.close()
    return sorted(flagged, key=lambda item: (item["source_system"], item["line"]))


def show(title, items):
    print(f"{title}: {len(items)}")
    for item in items:
        print(f"  {item['source_system']} line {item['line']} "
              f"{item['account']!r}: {item['reason']}")


def main(args):
    if len(args) != 1:
        print("Usage: python checks.py review.db")
        return 2
    try:
        leavers, unmatched = find_leavers(args[0])
        no_owner = find_no_owner(args[0])
    except (CheckError, sqlite3.Error) as error:
        print(f"CANNOT CHECK: {error}")
        return 2
    show("LEAVERS WITH ACCOUNTS (AC-2)", leavers)
    show("NO KNOWN OWNER (AC-2)", no_owner)
    if unmatched:
        print(f"RESULT: INCOMPLETE. Leaver status is unknown for {len(unmatched)} account(s).")
        return 1
    print("RESULT: every person account was checked")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
