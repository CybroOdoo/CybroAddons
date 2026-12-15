.. |license| image:: https://img.shields.io/badge/license-OPL--1-red.svg
    :target: https://www.odoo.com/documentation/master/legal/licenses.html
    :alt: License: OPL-1

.. |odoo| image:: https://img.shields.io/badge/Odoo-20.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 20.0

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://www.cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |maintainer|

Fitness Center for Odoo Online
==============================
A complete gym management solution for managing members, memberships, fitness programs, training sessions, equipment, invoicing, and operational analytics from a centralized platform.

Key Features
------------
* **Interactive Operations Dashboard**: Real-time management overview of active members, monthly recurring revenue (MRR), attendance rate gauge, today's training sessions, upcoming expiries, and Chart.js trend analytics.
* **Flexible Membership Plans**: Configure customized membership tiers with monthly fees, custom durations, and bundled service toggles (trainer access, group classes, personal training).
* **Comprehensive Member Profiles**: Track personal contact details, physical fitness metrics, assigned trainers, emergency contacts, and complete enrollment history.
* **Group Fitness Classes**: Organize group classes (Yoga, HIIT, Cycling) with dedicated employee instructors, schedules, and strict maximum capacity validation guards.
* **Personal Training Packages**: Define 1-on-1 personal training packages with assigned employee trainers, session durations, package session quotas, and specialized pricing.
* **Gym Equipment & Maintenance**: Track equipment inventory, categories (Cardio, Strength), vendor warranties, and manage repair requests across structured pipeline stages (New, In Progress, Repaired, Scrapped).
* **Automated Member Enrollment**: Sequential enrollment ID generation (ENR/XXXXX), automatic start/end date calculation, and duplicate active enrollment prevention.
* **Integrated Invoicing & Auto-Activation**: One-click customer invoice generation (``account.move``) directly from enrollments, with automated transition to Active upon payment registration.
* **Incremental Session Generator**: Background automated cron dynamically plans daily member training sessions up to month-end without bloating database storage.
* **Session Check-In & Check-Out Tracking**: Automated start/end timestamps on training sessions for accurate attendance and member check-in history.
* **Automated Expirations & One-Click Renewals**: Daily scheduled cron flags expired memberships; one-click renewal archives completed enrollments and opens pre-filled renewals.
* **100% Odoo Online (SaaS) Compatible**: Pure SaaS architecture utilizing standard automated actions, server actions, and OWL client actions without custom Python backend files.

Installation
------------
No external Python dependencies are required.

1. Place the ``fitness_center_saas`` folder in your Odoo addons directory (or import the module ZIP on Odoo Online).
2. Enable Developer Mode, go to **Apps**, and click **Update Apps List**.
3. Search for **Fitness Center for Odoo Online** (``fitness_center_saas``) and click **Install** (Odoo will automatically install the required ``account``, ``base_automation``, ``hr``, and ``maintenance`` dependencies).

Configuration
-------------
No additional configuration is required.

Company
-------
* `Cybrosys Techno Solutions <https://www.cybrosys.com/>`__

License
-------
Odoo Proprietary License v1.0.
(https://www.odoo.com/documentation/master/legal/licenses.html)

Contacts
--------
* Mail Contact : odoo@cybrosys.com
* Website : https://www.cybrosys.com

Maintainer
==========
.. image:: https://www.cybrosys.com/images/logo.png
   :target: https://www.cybrosys.com


This module is maintained by Cybrosys Techno Solutions.

For support and more information, please visit `Our Website <https://www.cybrosys.com/>`__
