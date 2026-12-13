"""Check an export is whole before anyone reviews it (supports NIST 800-53 AC-2)."""
import csv
import hashlib
import io
import json
import sys
from datetime import date
from pathlib import Path

MAX_BYTES = 50 * 1024 * 1024  # refuse huge files instead of running out of memory


class CheckError(Exception):
    """The check could not run, so nothing can be called complete."""


def read_limited(path):
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_BYTES + 1)
    except OSError as error:
        raise CheckError(f"Cannot read {path.name}: {error.strerror}") from error
    if len(data) > MAX_BYTES:
        raise CheckError(f"{path.name} is too large")
    return data


def decode(data, name):
    try:
        return data.decode("utf-8-sig")  # -sig removes the hidden mark Excel adds
    except UnicodeDecodeError as error:
        raise CheckError(f"{name} is not UTF-8 text") from error


def load_record(record_path):
    """Read the record file and reject anything unexpected."""
    text = decode(read_limited(record_path), record_path.name)
    try:
        record = json.loads(text)
    except (ValueError, RecursionError) as error:
        raise CheckError(f"{record_path.name} is not valid JSON") from error
    if not isinstance(record, dict):
        raise CheckError(f"{record_path.name} must hold one JSON object")

    for key in ("file", "source_system", "export_date"):
        value = record.get(key)
        if not isinstance(value, str) or not value.strip() or not value.isprintable():
            raise CheckError(f"Record field '{key}' is missing or invalid")
    expected = record.get("expected_rows")
    if type(expected) is not int or expected < 1:  # type(): True would pass as 1
        raise CheckError("Record field 'expected_rows' must be a whole number above 0")
    try:
        date.fromisoformat(record["export_date"])
    except ValueError as error:
        raise CheckError("Record field 'export_date' must look like 2026-12-13") from error
    name = record["file"]
    if Path(name).name != name or not name.lower().endswith(".csv"):
        raise CheckError("Record field 'file' must be a .csv file in the same folder")
    return record


def count_rows(text, name):
    """Return the row count, blank line numbers and wrong-width line numbers."""
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows, blank, uneven = 0, [], []
    try:
        header = next(reader, None)
        if not header:
            raise CheckError(f"{name} has no header row")
        for row in reader:
            if not row:
                blank.append(reader.line_num)
                continue
            rows += 1
            if len(row) != len(header):
                uneven.append(reader.line_num)
    except csv.Error as error:
        raise CheckError(f"{name} is damaged near line {reader.line_num}") from error
    return rows, blank, uneven


def check_export(record_path):
    record_path = Path(record_path)
    record = load_record(record_path)
    # Read once, so the fingerprint describes exactly the bytes we counted
    data = read_limited(record_path.parent / record["file"])
    rows, blank, uneven = count_rows(decode(data, record["file"]), record["file"])
    return {
        "source_system": record["source_system"],
        "export_date": record["export_date"],
        "file": record["file"],
        "sha256": hashlib.sha256(data).hexdigest(),
        "expected_rows": record["expected_rows"],
        "found_rows": rows,
        "blank_lines": blank,
        "uneven_lines": uneven,
        "complete": rows == record["expected_rows"] and not uneven,
    }


def main(args):
    if len(args) != 1:
        print("Usage: python completeness.py RECORD.json")
        return 2
    try:
        result = check_export(args[0])
    except CheckError as error:
        print(f"CANNOT CHECK: {error}")
        return 2
    for key, value in result.items():
        if key != "complete":
            print(f"{key:14} {value}")
    if result["complete"]:
        print("RESULT: COMPLETE")
        return 0
    print("RESULT: INCOMPLETE. Do not review this file.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
