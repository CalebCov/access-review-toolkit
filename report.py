"""Write the exception report. Reads the database and never changes it."""
import argparse
import csv
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import checks
from completeness import CheckError

COLUMNS = ("review_status", "app", "line", "account", "check", "control", "reason",
           "employee_id", "owner_id", "role", "last_login", "account_status",
           "export_date", "file_sha256")

# A cell starting with one of these can run as a formula in a spreadsheet
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n",
                  "\uff1d", "\uff0b", "\uff0d", "\uff20")  # wide = + - @

ACCOUNT_DETAILS = """
SELECT a.source_system, a.line, a.account, a.employee_id, a.owner_id, a.role,
       a.last_login, a.status AS account_status, a.problems,
       l.export_date, l.sha256 AS file_sha256
FROM accounts a JOIN loads l ON l.source_system = a.source_system
"""

HR_PROBLEMS = """
SELECT p.source_system, p.line, p.employee_id, p.problems, l.export_date,
       l.sha256 AS file_sha256
FROM people p JOIN loads l ON l.source_system = p.source_system
WHERE p.problems != ''
"""


def safe_cell(value):
    """Make a value show as text, never run as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(FORMULA_STARTS) else text


def collect(db_path, days):
    """Return (report rows, COMPLETE or INCOMPLETE)."""
    leavers, unmatched = checks.find_leavers(db_path)
    no_owner = checks.find_no_owner(db_path)
    unused, bad_dates = checks.find_unused(db_path, days)
    connection = checks.open_read_only(db_path)
    try:
        details = {(row["source_system"], row["line"]): dict(row)
                   for row in connection.execute(ACCOUNT_DETAILS)}
        hr_problems = [dict(row) for row in connection.execute(HR_PROBLEMS)]
    finally:
        connection.close()

    found = [("Leaver", item) for item in leavers]
    found += [("No owner", item) for item in no_owner]
    found += [("Unused", item) for item in unused]
    found += [("NOT CHECKED: leaver status",
               {**item, "control": "AC-2", "reason": "no HR match"}) for item in unmatched]
    found += [("NOT CHECKED: use", item) for item in bad_dates]
    found += [("Data problem", {**item, "control": "", "reason": item["problems"]})
              for item in details.values() if item["problems"]]

    status = "INCOMPLETE" if unmatched or bad_dates else "COMPLETE"
    rows = [{**details[(item["source_system"], item["line"])], "review_status": status,
             "app": item["source_system"], "check": check,
             "control": item["control"], "reason": item["reason"]}
            for check, item in found]
    rows += [{**item, "review_status": status, "app": item["source_system"],
              "account": item["employee_id"], "check": "HR data problem",
              "reason": item["problems"]} for item in hr_problems]
    rows.sort(key=lambda row: (row["app"], row["line"], row["check"]))
    return rows, status


def write_report(db_path, folder, days):
    """Write a new report file. Older reports are never overwritten."""
    rows, status = collect(db_path, days)
    folder = Path(folder)
    folder.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = folder / f"exceptions_{status}_{stamp}.csv"
    partial = path.with_suffix(".part")
    with open(partial, "x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, quoting=csv.QUOTE_ALL)
        writer.writerow(COLUMNS)
        for row in rows:
            writer.writerow([safe_cell(row.get(column)) for column in COLUMNS])
    partial.rename(path)  # a half-written file never gets the report name
    return path, status, len(rows)


def main(args):
    parser = argparse.ArgumentParser(description="Write the exception report.")
    parser.add_argument("database")
    parser.add_argument("--days", type=int, default=checks.DEFAULT_DAYS,
                        help="flag accounts unused for more than this many days")
    options = parser.parse_args(args)
    if options.days < 1:
        parser.error("--days must be 1 or more")
    try:
        path, status, count = write_report(options.database, "reports", options.days)
    except (CheckError, sqlite3.Error, OSError) as error:
        print(f"CANNOT REPORT: {error}")
        return 2
    print(f"Wrote {count} rows to {path.as_posix()}")
    print(f"RESULT: {status}")
    return 0 if status == "COMPLETE" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
