.. |license| image:: https://img.shields.io/badge/license-LGPL--3-green.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-19.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 19.0

.. |edition| image:: https://img.shields.io/badge/edition-Community%20%7C%20Enterprise-875A7B.svg
    :target: https://www.odoo.com/page/editions
    :alt: Edition: Community and Enterprise

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |edition| |maintainer|

Pharmaceutical ERP — Returns, Complaints & Recall
=================================================
Post-dispatch pharmaceutical quality governance and reverse-logistics control for Odoo 19.0.
It manages customer sales returns through ``WH/Returns Quarantine`` with mandatory return reason
capture, auto-created Quality Deviations and CAPAs, QA-gated restocking or controlled
destruction, customer complaint handling, Class I/II/III product recalls with retention sample
CoA re-testing, customer traceability, and printable Product Recall Reports.

Key Features
------------

* **Sales Returns & QA Disposition**
    * Automatically routes customer sales returns to ``Returns Quarantine`` (auto-created if not configured) instead of saleable stock.
    * Enforces mandatory Return Type (*Damaged in Transit*, *Near Expiry / Expired*, *Quality Complaint*, *Other*) and Return Reason via a validation wizard before completing return transfers.
    * Automatically opens a Quality Deviation (``sales_return`` stage) upon return validation and generates a ``to_refund``-aware Customer Credit Note for invoiced quantities.
    * Enforces cold-chain temperature logger attachment and configurable near-expiry shelf-life checks before QA can restock returned goods to storage-class-matched saleable stock.
    * Supports QA rejection to Disposal and controlled destruction via the Destruction Wizard with destruction date, method, witness, and mandatory Destruction Certificate.

* **Customer Complaints & Pharmacovigilance**
    * Manages customer complaints (``CMP/YYYY/XXXX``) with source tracking, severity classification (*Critical*, *Major*, *Minor*), and SLA-based response deadlines.
    * Dispatches automated acknowledgement and official reply emails, and enforces an explicit Closure Justification gate before closing a complaint.
    * Supports Adverse Drug Reaction (ADR) flagging with immediate activity and chatter notifications to the designated Pharmacovigilance Responsible.
    * Automatically creates or links open Product Recalls for *Major* (Class II) and *Critical* (Class I) complaints upon review, and places *Critical* complaint batches On Hold.

* **Product Recalls & Batch Traceability**
    * Governs Class I, Class II, and Class III recalls (``RCL/YYYY/XXXX``) through *Draft*, *Under Evaluation*, *Initiated*, *Recovery*, *QA Decision*, *Closed*, *Not Required*, and *Cancelled* stages.
    * Suggests sibling batches sharing common raw material lots via batch genealogy.
    * Supports reserve sample withdrawal and CoA parameter re-testing for *Manufacturing Defect* recalls, allowing closure as *Not Required* if the sample passes or escalation if confirmed.
    * Traces affected customers with UoM-converted net in-market quantities, sends recall notification emails, tracks acknowledgements, and reconciles recovered, returned, and unaccounted quantities (requiring written justification for unaccounted stock).
    * Segregates recovered and internal stock into storage-class-matched Recalled locations (*Ambient*, *Controlled Cool*, *Cold*, *Frozen*), integrates with a Recall Quality Deviation for final Release or Disposal, and supports witnessed destruction with certificates.

* **Compliance, Reporting & Audit Trail**
    * Extends ``pharma.audit.trail`` with field-level change tracking for customer complaints and product recalls.
    * Includes a printable QWeb PDF **Product Recall Report** summarizing batches in scope, customer reconciliation, and QA closure sign-off.
    * Role-based access integrated with Pharmaceutical Base security groups.

Installation
------------
Requires the Pharmaceutical ERP base module (``pharmaceutical_base``) and these modules of the suite: ``pharma_distribution``, ``pharma_dispatch``, ``pharma_traceability_coa``, ``pharma_capa_deviation`` and ``pharma_retention_sample``.
No external Python libraries are required.

Configuration
-------------
No additional configuration is required.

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
