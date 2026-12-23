.. |license| image:: https://img.shields.io/badge/license-LGPL--3-green.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0.html
    :alt: License: LGPL-3


.. |odoo| image:: https://img.shields.io/badge/Odoo-20.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 20.0


.. |edition| image:: https://img.shields.io/badge/edition-Community%20%7C%20Enterprise-875A7B.svg
    :target: https://www.odoo.com/page/editions
    :alt: Edition: Community and Enterprise


.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions


|license| |odoo| |edition| |maintainer|


Pharmaceutical ERP — Cold Chain Management
==========================================


Pharmaceutical ERP — Cold Chain Management provides cold chain monitoring across
storage and transit for the Pharmaceutical ERP suite: enforcing temperature limits,
verifying logger calibration, detecting excursions, and managing Temperature Hold
and QA disposition.


Key Features
------------


* Temperature limits, alert thresholds, and excursion tolerance duration on Storage Categories, with optional overrides per product template.
* Monitoring points for cold rooms, freezers, refrigerators, and transit shipments linked with calibrated data loggers.
* Multi-source temperature ingestion via manual entry, logger CSV/Excel import wizard, or automated capture, with immutable audit-ready readings.
* Excursion detection that distinguishes transient spikes within tolerance from confirmed excursions, tracking exact min/max temperatures and re-checking newly breached products when peaks worsen.
* Automatic creation of linked GMP Deviations and targeted transfer of affected stock to a designated Temperature Hold location, leaving unaffected batches and locations available.
* Per-line QA disposition (partial or full release, reject, and destruction wizard) plus transit excursion hold gating on outbound deliveries.


Installation
------------


No external dependencies.


Configuration
-------------


Configure the default Temperature Hold location under Inventory Settings and set temperature limits on Storage Categories or Products.


Company
-------
`Cybrosys Techno Solutions <https://cybrosys.com/>`__


License
-------
Lesser General Public License, Version 3 (LGPL v3).
(http://www.gnu.org/licenses/lgpl-3.0-standalone.html)


Contacts
--------
Mail Contact : odoo@cybrosys.com
Website : https://cybrosys.com


Maintainer
==========
.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com




This module is maintained by Cybrosys Technologies.


For support and more information, please visit `Our Website <https://cybrosys.com/>`__
