# What the tool should find

All data here is made up. Review date: 2026-12-13. Unused means more than 120 days.

| File | Account | Expected result |
|---|---|---|
| crm | btest | Leaver with active account |
| crm | cdemo | Unused |
| crm | dmock | Role does not fit job |
| crm | efake | Not flagged (already disabled) |
| crm | iprobe | Role is a formula: must not run in reports |
| crm | svc_report | No owner |
| crm | svc_sync | Owner has left |
| payroll | fpilot | No last-login date |
| payroll | gtrial | Duplicate row; exactly 120 days, so not unused |
| payroll | hdraft | Unused, employee on leave |
| payroll | btest | Leaver with active account |
| payroll | ghost | Employee not in HR list |
| payroll | fpilot2 | Bad date; SQL text must stay plain text |
| payroll | svc_payfile | Unused |
