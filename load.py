"""Load checked exports into SQLite. Bad rows are marked, never dropped."""
import csv
import hashlib
import io
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

import completeness
from completeness import CheckError

FIELDS = {
    "access": ("account", "employee_id", "account_type", "owner_id",
               "role", "last_login", "status"),
    "hr": ("employee_id", "name", "job_title", "status", "termination_date"),
}
DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y")

SCHEMA = """
CREATE TABLE IF NOT EXISTS loads (
    source_system TEXT, file TEXT, export_date TEXT, sha256 TEXT, row_count INTEGER);
CREATE TABLE IF NOT EXISTS accounts (
    source_system TEXT, line INTEGER, account TEXT, employee_id TEXT,
    account_type TEXT, owner_id TEXT, role TEXT, last_login TEXT,
    status TEXT, problems TEXT);
CREATE TABLE IF NOT EXISTS people (
    source_system TEXT, line INTEGER, employee_id TEXT, name TEXT,
    job_title TEXT, status TEXT, termination_date TEXT, problems TEXT);
"""
# The :name placeholders keep file contents as data, never as SQL commands
INSERT_ACCOUNT = """INSERT INTO accounts VALUES (:source_system, :line, :account,
    :employee_id, :account_type, :owner_id, :role, :last_login, :status, :problems)"""
INSERT_PERSON = """INSERT INTO people VALUES (:source_system, :line, :employee_id,
    :name, :job_title, :status, :termination_date, :problems)"""


def parse_date(row, field, date_format, problems):
    """Return the date as 2026-12-13, or None and note why."""
    text = row[field]
    if not text:
        return None
    try:
        return datetime.strptime(text, date_format).date().isoformat()
    except ValueError:
        problems.append(f"bad {field} date {text!r}")
        return None


def account_problems(row, date_format, export_date):
    problems = [f"no {field}" for field in ("account", "account_type", "status", "last_login")
                if not row[field]]
    if row["account_type"] not in ("", "person", "system"):
        problems.append("unknown account_type")
    if row["status"] not in ("", "active", "disabled"):
        problems.append("unknown status")
    if row["account_type"] == "person" and not row["employee_id"]:
        problems.append("no employee_id")
    row["last_login"] = parse_date(row, "last_login", date_format, problems)
    if row["last_login"] and row["last_login"] > export_date:
        problems.append("last_login is after the export date")
    return problems


def person_problems(row, date_format):
    problems = [f"no {field}" for field in ("employee_id", "status") if not row[field]]
    if row["status"] not in ("", "active", "terminated", "leave"):
        problems.append("unknown status")
    if row["status"] == "terminated" and not row["termination_date"]:
        problems.append("no termination_date")
    row["termination_date"] = parse_date(row, "termination_date", date_format, problems)
    return problems


def read_export(record_path):
    """Check one export, then return its details and cleaned rows."""
    record_path = Path(record_path)
    result = completeness.check_export(record_path)
    if not result["complete"]:
        raise CheckError(f"{result['file']} is incomplete")
    record = completeness.load_record(record_path)
    data = completeness.read_limited(record_path.parent / result["file"])
    if hashlib.sha256(data).hexdigest() != result["sha256"]:
        raise CheckError(f"{result['file']} changed while being read")

    kind, date_format = record.get("kind"), record.get("date_format")
    columns = record.get("columns")
    if kind not in ("access", "hr"):
        raise CheckError(f"{record_path.name}: 'kind' must be access or hr")
    if date_format not in DATE_FORMATS:
        raise CheckError(f"{record_path.name}: 'date_format' is not supported")
    if not isinstance(columns, dict) or sorted(columns) != sorted(FIELDS[kind]):
        raise CheckError(f"{record_path.name}: 'columns' must map {', '.join(FIELDS[kind])}")

    text = completeness.decode(data, result["file"])
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    header = next(reader)
    if len(set(header)) != len(header):
        raise CheckError(f"{result['file']} repeats a column name")
    for field in FIELDS[kind]:
        if columns[field] not in header:
            raise CheckError(f"{result['file']} has no column for {field}")

    export_date = date.fromisoformat(result["export_date"]).isoformat()
    id_field = "account" if kind == "access" else "employee_id"
    rows, first_seen = [], {}
    for values in reader:
        if not values:  # blank lines are reported by the completeness check
            continue
        cells = dict(zip(header, values))
        row = {field: cells[columns[field]].strip() for field in FIELDS[kind]}
        row["status"] = row["status"].lower()
        if kind == "access":
            row["account_type"] = row["account_type"].lower()
            problems = account_problems(row, date_format, export_date)
        else:
            problems = person_problems(row, date_format)
        key = row[id_field].casefold()
        if key in first_seen:
            problems.append(f"same {id_field} as line {first_seen[key]}")
        elif key:
            first_seen[key] = reader.line_num
        row.update(source_system=result["source_system"], line=reader.line_num,
                   problems="; ".join(problems))
        rows.append(row)
    return {**result, "kind": kind, "rows": rows}


def load(db_path, record_paths):
    """Load every export, or none of them."""
    if not str(db_path).lower().endswith(".db"):
        raise CheckError("Database name must end in .db so Git ignores it")
    exports = [read_export(path) for path in record_paths]
    names = [export["source_system"] for export in exports]
    if len(set(names)) != len(names):
        raise CheckError("Two record files use the same source_system")

    connection = sqlite3.connect(db_path)
    try:
        connection.executescript(SCHEMA)
        with connection:  # one transaction: all of it is saved, or none
            connection.execute("DELETE FROM loads")
            connection.execute("DELETE FROM accounts")
            connection.execute("DELETE FROM people")
            for export in exports:
                connection.execute(
                    "INSERT INTO loads VALUES (?, ?, ?, ?, ?)",
                    (export["source_system"], export["file"], export["export_date"],
                     export["sha256"], export["found_rows"]))
                statement = INSERT_ACCOUNT if export["kind"] == "access" else INSERT_PERSON
                connection.executemany(statement, export["rows"])
    finally:
        connection.close()
    return exports


def main(args):
    if len(args) < 2:
        print("Usage: python load.py review.db RECORD.json [RECORD.json ...]")
        return 2
    try:
        exports = load(args[0], args[1:])
    except (CheckError, sqlite3.Error) as error:
        print(f"CANNOT LOAD: {error}")
        return 2
    for export in exports:
        bad = [row for row in export["rows"] if row["problems"]]
        print(f"{export['source_system']}: {len(export['rows'])} rows loaded, "
              f"{len(bad)} with problems")
        if export["blank_lines"]:
            print(f"  blank lines skipped: {export['blank_lines']}")
        for row in bad:
            name = row.get("account") or row.get("employee_id") or ""
            print(f"  line {row['line']} {name!r}: {row['problems']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
