.. |license| image:: https://img.shields.io/badge/license-LGPL--3-green.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-20.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 20.0

.. |edition| image:: https://img.shields.io/badge/edition-Community-875A7B.svg
    :target: https://www.odoo.com/page/editions
    :alt: Edition: Community

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |edition| |maintainer|

Pharmaceutical ERP — Finished Goods Distribution
================================================

End-to-end pharmaceutical customer qualification, portal-based license verification,
sale order compliance enforcement, storage-temperature delivery controls, Certificate
of Analysis (CoA) integration, and automated expired lot disposal for Odoo 20.0.

Key Features
------------
* **Customer Qualification & Portal Onboarding**: Manage pharmaceutical customer
  registrations (``Pharmacy``, ``Hospital``, ``Wholesaler``, ``Manufacturer``,
  ``Research``) through a structured approval workflow (``Draft`` →
  ``Waiting for Customer Action`` → ``Approval Pending`` → ``Approved`` / ``Rejected``)
  with token-protected portal document uploads, supporting documents (GST, PAN),
  blocking/unblocking, and license renewal tracking.
* **License Scope & Category Enforcement**: Define regulatory license scopes
  (General & OTC, Schedule H, Schedule X, Cold Chain, Clinical Trial, Medical Devices)
  and restrict Sale Order customer selection strictly to approved, unblocked,
  non-expired pharmaceutical partners. Real-time warnings and confirmation blocks
  prevent selling products outside a customer's permitted scopes or categories.
* **Storage Temperature Controls & Delivery Splitting**: Configure storage
  temperature ranges (``is_storage``, ``min_temperature``, ``max_temperature``)
  on products, packages, and storage categories, and automatically group/split
  outgoing deliveries by storage condition.
* **Expired Lot Exclusion & Automated Disposal**: Exclude expired and
  short-shelf-life lots from outgoing delivery reservations, flag expired lots
  with an ``Expired`` badge, and automatically move expired internal stock to the
  warehouse's dedicated disposal location (``WH/Disposal``) via scheduled cron or
  manual action.
* **Certificate of Analysis (CoA) & Compliance Reports**: View and download batch
  CoA PDFs directly from Sale Orders and Delivery Orders, and print enhanced
  Delivery Slips, Customer Invoices (with batch/lot, manufacturing date, and expiry
  date), and Package Reports.

Installation
------------

Requires the Pharmaceutical ERP base module (pharmaceutical_base), the
Traceability & CoA module (pharma_traceability_coa), and the Odoo Sales,
Inventory, Invoicing, Surveys and Website apps. No external Python libraries are
required.

Configuration
-------------

In the Pharmaceutical ERP settings, choose what happens to sales when a customer
license has expired: Block, Warning or No Action.

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
GNU Lesser General Public License v3.0 (LGPL-3).
(https://www.gnu.org/licenses/lgpl-3.0.html)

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
