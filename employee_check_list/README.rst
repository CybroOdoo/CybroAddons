.. |license| image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-20.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 20.0

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |maintainer|

Employee Checklist
==================

Track and manage employee entry and exit processes with checklist progress in Odoo 20.

Key Features
------------

* Configure custom entry and exit checklists for employee onboarding and offboarding.
* Automatic checklist completion tracking upon uploading employee documents.
* Visual progress calculation for entry and exit completion percentages on employee records.
* Progress bar in the employee list view and an optional progress widget in the Kanban view.
* Toggle Kanban progress bar display via HR General Settings.

Dependencies
------------
* ``hr``: Odoo core Human Resources module.
* ``employee_documents_expiry``: Cybrosys Employee Documents Expiry module providing ``employee.checklist`` and ``hr.employee.document``.

Installation
------------
1. Ensure ``employee_documents_expiry`` is present in your Odoo addons path.
2. Install the ``employee_check_list`` module. All models and views will be loaded seamlessly.

Configuration
-------------
1. Navigate to Employees -> Configuration -> Settings to enable or disable checklist progress in the Kanban view.
2. Navigate to Employees -> Configuration -> Entry Checklist or Exit Checklist to configure checklist items.

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
GNU Lesser General Public License, v3.0 (LGPL v3).
(https://www.gnu.org/licenses/lgpl-3.0-standalone.html)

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
