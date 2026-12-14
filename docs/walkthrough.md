# Walkthrough

## In one minute
This tool reads access lists exported from applications and an HR list. It checks
the files are whole, flags accounts a person should review, says why, and writes
a report. It never changes an account.

It is for applications not connected to an identity platform, where access is
still reviewed from exported lists.

## How it flows
| Step | File | What happens |
|---|---|---|
| 1. Check | `completeness.py` | Is the export whole? |
| 2. Load | `load.py` | Put rows into SQLite under common column names |
| 3. Flag | `checks.py` | Find leavers, ownerless and unused accounts |
| 4. Report | `report.py` | Write one row per account per problem |

Each export has a **record file** (`*.record.json`): source system, export date,
expected row count, date format and column names. The expected count must come
from the source system, not from counting the file.

## Decisions and why
| Decision | Why |
|---|---|
| A record file per export | A reviewer can see what the file was compared against |
| Keep bad rows and mark them | One bad date should not hide an account from review |
|SQLite | No server or password to protect, and easy for others to run |
| 90-day unused limit, adjustable | Matches PCI DSS 8.2.6; other policies differ |
| Dates measured from the export date | Running it again gives the same answer |
| Report only | A person decides; a wrong flag cannot remove access |

## Sample data
Everything is invented. There are two apps with different column names and date
formats, plus an HR list: 9 CRM accounts, 8 payroll rows and 9 people.

Problems are planted on purpose so each check has something to find: a leaver,
accounts with no owner, unused accounts, a duplicate, a missing date, an
impossible date, a formula and a database command.
[sample_data/EXPECTED.md](../sample_data/EXPECTED.md) is the answer key. Its
job-fit case is not built yet.

## Tests
A test runs a small piece of the tool and compares the result with what should
happen. Run them all with `python -m unittest`. Each follows three steps:

1. **Set up:** copy or load the sample data into a temporary folder.
2. **Act:** run one check, sometimes after changing a value.
3. **Assert:** state what must be true. If it is not, the test fails.

| Test file | Tests | Protects against |
|---|---|---|
| `test_completeness.py` | 10 | Cut-off or damaged files passing |
| `test_load.py` | 7 | Lost rows, partial loads, text running as SQL |
| `test_checks.py` | 6 | Missed leavers |
| `test_owners.py` | 5 | Accounts nobody answers for |
| `test_unused.py` | 5 | Off-by-one limits and bad dates |
| `test_report.py` | 7 | Formulas running, old reports overwritten |

Example: `test_limit_means_more_than` checks that an account idle exactly 120
days is not flagged at a limit of 120, and is flagged at 119.

Passing tests show the tested cases work, not that there are no bugs. Check the
count too (40 now): once, 33 passed because a test file was missing.

## The report
Written to `reports/`, with COMPLETE or INCOMPLETE in the file name.

| Column | Use it to |
|---|---|
| `review_status` | See whether everything could be checked |
| `check`, `reason`, `control` | Know why the account is listed |
| `account`, `role`, `last_login` | Decide whether access is still needed |
| `export_date`, `file_sha256` | Show which data was reviewed |

**How to use it**
1. If INCOMPLETE, resolve the unmatched accounts and bad dates first.
2. Send each app owner their accounts to keep or remove, with a reason.
3. Make removals through the normal access process.
4. Save the report, the decisions and proof of removal together.

An account can appear more than once, one row per problem. The report supports a
review. On its own it is not audit proof: it can be edited, and it does not yet
record decisions.

## Reading results
| Result | Meaning |
|---|---|
| `COMPLETE` | Every account could be checked. It does not mean no problems. |
| `INCOMPLETE` | Some accounts could not be fully checked |
| `CANNOT ...` | The tool stopped. Read the reason and fix it. |
