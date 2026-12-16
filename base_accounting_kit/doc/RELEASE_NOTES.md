## Module <base_accounting_kit>

#### 17.09.2026
#### Version 20.0.1.0.0
#### ADD
- Initial commit for Odoo 20 Full Accounting Kit for Community.

#### 15.10.2026
#### Version 20.0.2.1.0
#### ADD
- Bank reconciliation: quick actions, smart matching, multi-invoice reconciliation.
- German translations updated; 19+ new languages.

#### 16.11.2026
#### Version 20.0.2.6.0
#### REMOVE
- Automatic currency rate updates removed; use manual rates or another module (FX revaluation not affected).
- After upgrading from 20.0.2.1.0 or earlier, archive the old currency-rate scheduled action manually.
#### CHANGE
- Chief Accountant no longer implies Administrator (the upgrade log lists affected users).
- Stylesheet limited to the kit's own screens.
- Translations cleaned; new template i18n/base_accounting_kit.pot.

#### 26.11.2026
#### Version 20.0.3.0.0
#### ADD
- All 12 accounting reports are interactive screens with filters, comparison, unfold, search and drill-down.
- Export menu on every report: PDF, Excel, CSV and Print, matching the screen.
- Saved filters (Favorites) per user and report.
- Columns by quarter or month in Profit and Loss, Balance Sheet and Trial Balance.
- Amount units (as is, no decimals, K, M) and optional currency symbol in amounts.
- Bank Reconciliation report (Reporting > Audit Reports).
- Print Journal Entry PDF on the company letterhead.
- New bank reconciliation screen: Sure match / Please confirm / Needs you, Accept all sure, suggestions drawer.
- Open items matching for invoices, bills, payments and credit notes without a bank line.
- Statement import: CAMT.052 / .053 / .054, MT940, saved CSV / XLSX formats, several files at once, email alias.
- Accounting > Closing: Lock Dates (all five), Lock Exceptions, Currency Revaluation.
- Fiscal Years: custom-length years used by reports and entry numbering.
- Year-end Closing: checks, closing entry to Retained Earnings, Reopen.
- Month-end Closing: automatic checks, closing tasks, optional month lock.
- Tax Report: taxes based on payment counted when paid; Withholding section with core's withholding module.
#### CHANGE
- Reporting menu follows Odoo's folders (Statement, Audit, Partner, Taxes, Daily, Management).
- Review > To Review menu; Assets and Budgets under Accounting > Management.
- Profit and Loss, Balance Sheet and Cash Flow read as statements, result on the last line.
- An account line opens its General Ledger; a click anywhere on a line unfolds or opens it.
- PDF and Excel restyled as statements: heading panel, subtotal lines, double line under the total, page footer.
- Negative amounts in red; zeros in light grey in PDF and Excel.
- Accounting roles: read-only users see all reports; Chief Accountants can set lock dates.
- "Odoo20 Dynamic Accounting Reports" (dynamic_accounts_report) is no longer needed: uninstall it.
- Follow-up screens redesigned: reminder plan with editable steps; statuses Reminder due / Overdue, waiting / Up to date.
- Translation files updated in all languages (new texts in English until translated).
#### REMOVE
- Report wizards and old report PDF templates (menus open the screens directly).
- Old reconciliation kanban.

#### 15.12.2026
#### Version 20.0.4.0.0
#### ADD
- Follow-ups: several follow-up plans per company, credit controller, Will Pay By date, pause and disputed invoices.
- Follow-ups: send dialog with editable email and overdue invoice PDFs; Send Due Follow-ups; daily sending.
- Follow-up History, Payment Promises (kept / broken), Record Call and Payment Behaviour per customer.
- Collections Dashboard: overdue, DSO, disputes, promises, top debtors and credit controller workload.
- Follow-up Overview, Follow-up Aging and Receivables KPIs reports.
- Customer / Vendor Balance Statement, sent from the contact with Email Statement.
- Assets: Declining then Straight Line, annual rate, depreciation before import, value decrease, partial disposal.
- Assets created from bill lines on the asset model's account, one asset per unit.
- Depreciation Summary report: value and depreciation movements per asset model and asset.
- Cheque designer with regional starter designs and amount in words in two languages.
- Cheque register: Cheques in Hand and Cheques Issued with deposit, clear, bounce, stop, void and replace.
- Post-dated cheques: holding accounts per bank journal; PDC Maturity report.
- Budget Performance report: budgets against actuals, with comparison and drill-down.
- Tax Periods: close a month, quarter or year of taxes with one entry.
- Cash Forecast: weekly or monthly cash from open invoices, bills, recurring and planned movements.
- Annual Statement Pack: one PDF per fiscal year with the chosen statements, prior year, key figures, notes and sign-off.
- Recurring Templates create payments too, with run history, Run Next Now and Skip Next.
- Review menu: Review Overview, Health Checks and Scheduled Entries.
- Balance Sheet: Current Year Earnings and Earlier Years' Earnings lines.
#### CHANGE
- Cash Flow Statement rebuilt from the real bank and cash movements; closing cash matches the bank.
- Currency Revaluation: preview of every row before posting; one revaluation per date.
- Large reports: faster Unfold all; 100 rows at a time on screen with Show more.
- Accounting menu: Reconciliation and Statements sections, Bank and Cash Transactions lists, Follow-up and Budgets in the bar.
- General Ledger, Bank Book and Cash Book: account rows show opening balance plus the period.
- Recurring invoices and entries keep the month end (31 Jan, 28 Feb, 31 Mar).
- Translations regenerated (new texts in English until translated).
#### REMOVE
- Old contact statement buttons (Print / Send PDF and Excel): replaced by Open Statement and Email Statement.
