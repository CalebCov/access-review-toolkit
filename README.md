# access-review-toolkit

Checks who has access to what and flags accounts a person should review.

**Status:** early build. Leaver, owner and unused checks work, with an exception report.

## Problem
Manual spreadsheet access reviews are slow, and risky accounts get missed.

## Who it helps
- IAM analysts preparing reviews
- Application owners deciding keep or remove
- Auditors confirming the review happened

## Rules
- Reports only. It never changes accounts.
- Made-up data only.
- Python built-in libraries, SQLite and Git.

## How I use AI
Designed from real-world IAM experience. I set the requirements and
security rules, and use AI to code faster. I review and test every
change myself.

## Walkthrough
How it works and why: [docs/walkthrough.md](docs/walkthrough.md)
