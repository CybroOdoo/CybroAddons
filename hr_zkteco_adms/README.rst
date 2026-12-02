.. image:: https://img.shields.io/badge/license-AGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/agpl-3.0-standalone.html
    :alt: License: AGPL-3

ZKTeco Biometric Attendance (ADMS Push)
=======================================

ZKTeco biometric devices push attendance to Odoo over the ADMS/iclock protocol.

Installation
============

- www.odoo.com/documentation/18.0/setup/install.html
- Install our custom addon

Configuration
=============

ADMS push (default):

* Open the device's Cloud Server Setting (ADMS) and point it to your Odoo server address and port.
* In Odoo, go to the ZKTeco devices list and approve the new device once it registers.
* Map each device user to an employee, using the employee's ZKTeco user ID or barcode.

Direct IP (for terminals without the Cloud Server Setting menu):

* Install the ``pyzk`` Python library on the Odoo server.
* Set the device's Connection Mode to Direct IP and enter a reachable IP address.

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3)
(https://www.gnu.org/licenses/agpl-3.0-standalone.html)

Credits
-------
Developer: (V18) Nisarudheen M, Nivedhya T

Contact: odoo@cybrosys.com

Contacts
--------
* Mail Contact : odoo@cybrosys.com
* Website : https://cybrosys.com

Bug Tracker
-----------
Bugs are tracked on GitHub Issues. In case of trouble, please check there if your issue has already been reported.

Maintainer
----------
.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com

This module is maintained by Cybrosys Technologies.

For support and more information, please visit https://www.cybrosys.com.

Further information
===================
HTML Description: `<static/description/index.html>`__
