.. |license| image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: http://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-20.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 20.0

.. |edition| image:: https://img.shields.io/badge/Edition-Community-1ABC9C.svg
    :alt: Community Edition

.. |python| image:: https://img.shields.io/badge/Python-3.12-3776AB.svg
    :alt: Python 3.12

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |edition| |python| |maintainer|

Odoo 20 Accounting for Community
================================

Odoo 20 Full Accounting Kit brings full accounting features to Odoo 20
Community Edition. It adds advanced financial reports, complete asset
management, payment follow-ups, bank tools and much more — without any
Enterprise licence or per-user fees.

Key Features
------------

**Financial Reports (screen, PDF, Excel & CSV)**

* Profit & Loss and Balance Sheet, with Current Year and Earlier Years' Earnings
* General Ledger, Trial Balance and Partner Ledger
* Aged Receivable and Aged Payable
* Tax Report with cash basis taxes, tax groups and withholding
* Cash Flow Statement from the real bank and cash movements
* Bank Book, Cash Book, Day Book and Journals Audit
* Budget Performance, Cash Forecast and Depreciation Summary
* Receivables KPIs, Follow-up Overview, Balance Statement and PDC Maturity
* Annual Statement Pack: the year's statements, notes and sign-off in one PDF
* Comparison with variance, filters, unfold, search, drill-down and saved filters

**Bank & Reconciliation**

* Reconciliation screen grouped by Sure match, Please confirm and Needs you
* Open items matching of invoices, payments and credit notes
* Statement import: CAMT.052 / .053 / .054, MT940, OFX, QIF, CSV and XLSX
* Bank and cash transaction lists, reconciliation models and auto-reconcile

**Assets**

* Straight line, declining, or declining then straight line, with an annual rate
* Assets from vendor bills, one per unit if needed
* Pause, resume, value increase or decrease
* Full or partial disposal, sale through a customer invoice

**Payments & Cheques**

* Post-dated cheques on the effective date or on holding accounts
* Cheque designer with US, Canada, UK, Gulf, India CTS and A4 starters
* Cheque lifecycle: deposit, clear, bounce, stop, void and replace
* Bulk payments
* Recurring invoices, bills, journal entries and payments with run history

**Follow-ups**

* Follow-up levels by email, letter or task, one follow-up per customer if needed
* Follow-up Reports dashboard: overdue, DSO, promises and top debtors
* Follow-up history, payment promises (kept or broken) and recorded calls
* Credit controller per customer, disputed invoices and paused follow-ups
* Customer and vendor statements, opened or emailed from the contact
* Customer credit limit with warning and blocking stages

**Closing & Review**

* Lock dates and lock date exceptions
* Fiscal years of any length, year-end closing to retained earnings
* Month-end closing with checks, tasks and an optional month lock
* Tax periods: close a month, quarter or year of taxes with one entry
* Foreign-currency revaluation with a preview of every row
* Review menu: overview, health checks and scheduled entries

**Other Tools**

* Print journal entry on the company letterhead
* Multiple-invoice printing with custom layouts
* 57 translations

Installation
------------
This module uses the external Python packages ``openpyxl``, ``ofxparse``,
``qifparse`` and ``xlsxwriter``. Install them before installing the module::

    pip install openpyxl
    pip install ofxparse
    pip install qifparse
    pip install xlsxwriter

Configuration
-------------
No additional configuration is required. After installation, restart the Odoo
service and refresh the browser — the **Accounting** menu then appears in the
top navigation bar. Configure follow-up levels, asset models, cheque designs and the
foreign-currency revaluation accounts from the Accounting settings.


Tests
-----
The module ships automated tests (``tests/``). Run them on an empty
database::

    odoo-bin -c <config> -d <new_db> -i base_accounting_kit --test-enable --test-tags /base_accounting_kit --stop-after-init

The browser tests need Google Chrome; skip them with
``--test-tags /base_accounting_kit,-kit_ui``.

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
General Public License, Version 3 (LGPL v3).
(http://www.gnu.org/licenses/lgpl-3.0-standalone.html)

Contacts
--------
* Mail Contact : odoo@cybrosys.com
* Website : https://cybrosys.com

Maintainer
==========
.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com

This module is maintained by Cybrosys Technologies.

For support and more information, please visit `Our Website <https://cybrosys.com/>`__

