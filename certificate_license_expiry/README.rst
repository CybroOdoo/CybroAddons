.. |license| image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-20.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 20.0

.. |edition| image:: https://img.shields.io/badge/Edition-Community-1ABC9C.svg
    :alt: Community Edition

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |edition| |maintainer|

Certificate And License With Expiry Management
==============================================
Manages customer certificates and licenses with expiry reminder notifications, PDF report generation, and customer portal access.

Key Features
------------
* Create and manage customer certificates and licenses linked to projects, tasks, and products.
* Automatically transition records to **Expiring Soon** and **Expired** states via scheduled actions and notify customers by email.
* Print formatted PDF reports for certificates and licenses directly from the form action menu.
* Expose customer-specific certificates and licenses on the portal (``/my/certificates`` and ``/my/license``) with search and group-by controls.
* View partner certificate and license counts directly from the **Certificates** and **License** smart buttons on the contact form.

Installation
------------
* https://www.odoo.com/documentation/20.0/administration/on_premise.html
* Install the ``certificate_license_expiry`` custom addon.

Configuration
-------------
* Navigate to **Settings -> Users & Companies -> Users** and assign users to either the **Customer** or **Manager** role under the **Certificates License Expiry** section.
* Navigate to **Certificates And Licenses -> Configuration** to configure certificate types, license types, and tags.

Usage
-----
1. Navigate to **Certificates And Licenses -> Certificates And Licenses -> Certificates** (or **Licenses**) to create and activate records.
2. Open **Actions -> PDF Report** on any certificate or license form to generate its PDF report.
3. Portal users can visit **My Account -> Certificates** (``/my/certificates``) or **Licenses** (``/my/license``) to search and group their records by Type or Tags.

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
GNU LESSER GENERAL PUBLIC LICENSE v3.0 (LGPL-3)
(https://www.gnu.org/licenses/lgpl-3.0-standalone.html)

Credits
-------
* Developers: (V18) Jigin K,
              (V19) Abhijith ck,
              (V20) Cybrosys Techno Solutions

Contacts
--------
* Mail Contact: odoo@cybrosys.com
* Website: https://cybrosys.com

Bug Tracker
-----------
Bugs are tracked on GitHub Issues. In case of trouble, please check there if your issue has already been reported.

Maintainer
----------
.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com

This module is maintained by Cybrosys Technologies.

For support and more information, please visit `Our Website <https://cybrosys.com/>`__

Further information
-------------------
HTML Description: `<static/description/index.html>`__
