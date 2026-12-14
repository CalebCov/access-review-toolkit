"""Flag accounts that need a reviewer. Reads the database and never changes it."""
import argparse
import sqlite3
import sys
from pathlib import Path

from completeness import CheckError

DEFAULT_DAYS = 90  # PCI DSS 8.2.6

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


# Every account that isn't disabled, with days since its last login
ACTIVE = """
SELECT a.source_system, a.line, a.account, a.problems,
       CAST(julianday(l.export_date) - julianday(a.last_login) AS INTEGER) AS idle_days,
       EXISTS (SELECT 1 FROM people p
               WHERE a.employee_id != '' AND p.status = 'leave'
                 AND p.employee_id = a.employee_id COLLATE NOCASE) AS on_leave
FROM accounts a
JOIN loads l ON l.source_system = a.source_system
WHERE a.status != 'disabled'
ORDER BY a.source_system, a.line
"""


def find_unused(db_path, limit_days):
    """Return (accounts idle past the limit, accounts whose date can't be used)."""
    connection = open_read_only(db_path)
    try:
        if not connection.execute("SELECT 1 FROM accounts LIMIT 1").fetchone():
            raise CheckError("No accounts loaded, so use cannot be checked")
        rows = connection.execute(ACTIVE).fetchall()
    finally:
        connection.close()

    flagged, unchecked = [], []
    for row in rows:
        days = row["idle_days"]  # measured to the export date, so reruns match
        if days is None and "no last_login" in row["problems"]:
            reason = "no login on record"
        elif days is None or days < 0:
            unchecked.append(finding(row, row["problems"]))
            continue
        elif days > limit_days:
            reason = f"no login for {days} days (limit {limit_days})"
        else:
            continue
        if row["on_leave"]:
            reason += "; employee is on leave"
        flagged.append({**finding(row, reason), "control": "AC-2(3)"})
    return flagged, unchecked


def show(title, items):
    print(f"{title}: {len(items)}")
    for item in items:
        print(f"  {item['source_system']} line {item['line']} "
              f"{item['account']!r}: {item['reason']}")


def main(args):
    parser = argparse.ArgumentParser(description="Flag accounts that need a reviewer.")
    parser.add_argument("database")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS,
                        help="flag accounts unused for more than this many days")
    options = parser.parse_args(args)
    if options.days < 1:
        parser.error("--days must be 1 or more")
    try:
        leavers, unmatched = find_leavers(options.database)
        no_owner = find_no_owner(options.database)
        unused, bad_dates = find_unused(options.database, options.days)
    except (CheckError, sqlite3.Error) as error:
        print(f"CANNOT CHECK: {error}")
        return 2
    show("LEAVERS WITH ACCOUNTS (AC-2)", leavers)
    show("NO KNOWN OWNER (AC-2)", no_owner)
    show(f"UNUSED OVER {options.days} DAYS (AC-2(3))", unused)
    show("USE NOT CHECKED, bad date", bad_dates)
    if unmatched or bad_dates:
        print(f"RESULT: INCOMPLETE. Unchecked: {len(unmatched)} for leaver status, "
              f"{len(bad_dates)} for use.")
        return 1
    print("RESULT: every account was checked")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
