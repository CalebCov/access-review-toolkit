# access-review-toolkit

Checks who has access to what and flags accounts a person should review.

**Status:** first working version. Uses made-up data only.

## Problem
Manual spreadsheet access reviews are slow, and risky accounts get missed.

## Why I built this
As of December 2026, tools such as Microsoft Entra, AWS, GCP, SailPoint, Okta and
BeyondTrust can automate much of access review work. I learned the work by
automating manual reviews, before today's AI and automation tools matured.

Manual reviews give a practitioner a deeper, more personal understanding of IAM,
and show why account management is on the front line of reducing risk.

I built this out of curiosity, and to show how access can be reviewed for legacy,
closed-source or in-house applications that keep their own user IDs. I hope it
gives others inspiration, clarity or a way to think through the problem.

## What it does
| Feature | Who uses it, when | Control |
|---|---|---|
| Check an export is whole | IAM analyst, on receiving a file | AC-2 |
| Read different column layouts | IAM analyst, adding an application | AC-2 |
| Flag leavers with accounts | IAM analyst and app owner, each review | AC-2 |
| Flag accounts with no known owner | App owner, for system accounts | AC-2 |
| Flag unused accounts | App owner, deciding what to remove | AC-2(3) |
| Exception report with reasons | Reviewer now; auditor as supporting data | AC-2 |

Control numbers are from NIST 800-53. The 90-day unused default follows
PCI DSS 8.2.6. Other policies differ, so it can be changed. The tool only
reports. It never changes accounts.

## Run it
Needs Python 3 and Git. No packages to install.

~~~bash
git clone https://github.com/CalebCov/access-review-toolkit.git
cd access-review-toolkit
python -m unittest
python load.py review.db sample_data/*.record.json
python checks.py review.db
python report.py review.db
python report.py review.db --days 45
~~~

The sample data returns INCOMPLETE on purpose: one account has no HR match and
one has a bad date. Expected findings: [sample_data/EXPECTED.md](sample_data/EXPECTED.md).

## Threats handled
| Threat | How it is handled |
|---|---|
| Cut-off or damaged export | Row count and layout checked against the record file |
| Bad rows | Kept, marked and reported |
| File text running as SQL | Parameterized queries |
| Report cells running as formulas | Risky cells are saved as text |
| Access lists uploaded to GitHub | `.gitignore` blocks databases, reports and spreadsheets |
| Half-loaded data | Loads are all or nothing |

## Not protected
- The database and reports are not encrypted.
- Reports can be edited. They are not tamper-proof.
- A file fingerprint shows which file was read, not that it is genuine.
- A wrong expected row count or HR list gives wrong results.
- CSV files inside `sample_data/` are not blocked from upload.
- The system name and export date are typed in by a person. The tool does not verify them or prove the source is production.

## Not built yet
- Access that does not fit the job (AC-6)
- Recording keep or remove decisions, with who and when
- Exception list per application owner
- Comparison with the previous review
- Audit evidence report
- Audit evidence report: how and when data was pulled, source environment, exclusions and time stamps

## What I learned
- Treat every input file as untrusted.
- Check what is staged before committing.
- Fit the tool to the standards that apply.
- In audit and compliance work, a report must show where it came from.
Capture:
  - how the report was generated, and from which system
  - how we know the source is production
  - what was excluded, and why that is appropriate
  - whether shadow IT (apps IT does not manage) is in scope
  - a date and time stamp on every capture

## How I use AI
Designed from real-world IAM experience. I set the requirements and security
rules, and use AI to code faster. I review and test every change myself.
Example: I questioned the AI's 120-day default for unused accounts. We changed
it to 90 days to match PCI DSS.

## Walkthrough
How it works and why: [docs/walkthrough.md](docs/walkthrough.md)
