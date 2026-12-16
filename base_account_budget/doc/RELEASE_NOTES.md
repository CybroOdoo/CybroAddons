## Module <base_account_budget>

#### 13.09.2026
#### Version 20.0.1.0.0
#### ADD
- Initial commit for Budget Management

#### 27.11.2026
#### Version 20.0.2.0.0
#### ADD
- Budgetary positions are Expense or Revenue; amounts are entered and shown as positive numbers.
- Actuals from posted journal items on the position's accounts, also without an analytic account.
- Per line: Planned to Date, Variance (positive when better than plan), Used (%) and an Over Budget warning (ribbon on the budget).
- Phasing per line: spread evenly over the period or due at a date.
- Journal items button on each line (the entries behind the actual).
- Spread by Period: cut the lines of a draft budget into months or quarters (amount shared by days).
- Plan Next Period: a new draft budget right after this one, lines moved by whole months, optional % change.
- Alerts: an activity and a note for the responsible when an expense line reaches the budget's alert share (default 90%) and when it goes over budget (daily, and right after a bill is posted).
- Vendor bills: a warning on draft bills that would take an approved budget line over its plan; optional block for non-managers (Settings > Accounting > Budgets).
#### CHANGE
- States: Draft, Approved, Closed (and Cancelled); upgrading maps Confirmed / Validated to Approved and Done to Closed.
- New budget, line and position screens.
- Budgets menu in the Accounting bar, after Accounting: Budgets, Budget Analysis, Budgetary Positions (managers).
- Upgrading turns negative planned amounts positive and sets the position type from its accounts; a paid date becomes "At a date".
