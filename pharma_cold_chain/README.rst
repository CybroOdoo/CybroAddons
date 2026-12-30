.. |license| image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: http://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-19.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 19.0

.. |edition| image:: https://img.shields.io/badge/Edition-Community-1ABC9C.svg
    :alt: Community Edition

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |edition| |maintainer|


Pharmaceutical ERP — Cold Chain Management
==========================================
Cold chain monitoring across storage and transit for the Pharmaceutical ERP suite: enforces temperature limits, verifies logger calibration, detects excursions, and manages Temperature Hold and QA disposition.

Key Features
------------
* Temperature limits, alert thresholds, and excursion tolerance duration on Storage Categories, with optional overrides per product template.
* Monitoring points for cold rooms, freezers, refrigerators, and transit shipments linked with calibrated data loggers.
* Multi-source temperature ingestion via manual entry, logger CSV/Excel import wizard, or automated capture, with immutable audit-ready readings.
* Excursion detection that distinguishes transient spikes within tolerance from confirmed excursions, tracking exact min/max temperatures (including 0.0 °C) and re-checking newly breached products when peaks worsen.
* Automatic creation of linked GMP Deviations and targeted transfer of affected stock to a designated Temperature Hold location, leaving unaffected batches and locations available.
* Per-line QA disposition (partial or full release, reject, and destruction wizard) plus transit excursion hold gating on outbound deliveries.

Installation
------------
Requires the Pharmaceutical ERP base module (``pharmaceutical_base``), the CAPA & Deviations module (``pharma_capa_deviation``) and the Equipment Maintenance module (``pharma_equipment_maintenance``).
No external Python libraries are required.

Configuration
-------------
Configure the default Temperature Hold location under Inventory Settings and set temperature limits on Storage Categories or Products.

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
Lesser General Public License, Version 3 (LGPL v3).
(http://www.gnu.org/licenses/lgpl-3.0-standalone.html)

Credits
-------
* Developer: (V19) Fahmida M A
* Contact: odoo@cybrosys.com

Contacts
--------
* Mail Contact : odoo@cybrosys.com
* Website : https://cybrosys.com

Bug Tracker
-----------
Bugs are tracked on GitHub Issues. In case of trouble,
please check there if your issue has already been reported.

Maintainer
==========
.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com

This module is maintained by Cybrosys Technologies.

For support and more information, please visit `Our Website <https://cybrosys.com/>`__

Further information
===================
HTML Description: `<static/description/index.html>`__
