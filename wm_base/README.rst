.. image:: https://img.shields.io/badge/license-LGPL--3-green.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

=====================
Waste Management Base
=====================
Core foundational module for the Waste Management suite in Odoo 20.

* Core master data: Waste Categories, Waste Materials, Container Types, and Compliance Codes.
* Configurable Audit Trail Mixin with field-level change tracking and status transition logging.
* Role-based electronic signature workflows with PDF certificate generation, dynamic canvas placement, and hash verification.
* Centralized operations dashboard with real-time KPI metrics.

Configuration
=============
* Configure Waste Categories and Waste Materials under ``Waste Management > Configuration``.
* Set up Container Types and Compliance Codes under ``Waste Management > Configuration``.
* Enable and configure Audit Trail settings under ``Waste Management > Configuration > Settings``.

Company
=======
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
=======
GNU Lesser General Public License, Version 3 (LGPL-3).
(https://www.gnu.org/licenses/lgpl-3.0-standalone.html)

Credits
=======
* Developers: (V20) Cybrosys Techno Solutions
* Contact: odoo@cybrosys.com

Contacts
========
* Mail Contact : odoo@cybrosys.com
* Website : https://www.cybrosys.com

Bug Tracker
===========
Bugs are tracked on GitHub Issues. In case of trouble, please check whether your issue has already been reported.

Maintainer
==========
.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com

This module is maintained by Cybrosys Technologies.

For support and more information, please visit https://www.cybrosys.com

Further information
===================
HTML Description: `<static/description/index.html>`__

Dependencies
============
Python packages::

    pip install reportlab pillow
