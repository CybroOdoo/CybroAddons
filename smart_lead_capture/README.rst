.. image:: https://img.shields.io/badge/license-LGPL--3-green.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

Smart Lead Capture
==================
* This module captures leads from Google Form submissions into Odoo CRM through a
  secured webhook. It detects duplicates by email, phone and mobile, assigns a default
  salesperson, sends an email and a WhatsApp notification (Twilio) and can forward every
  lead change to an external URL.

Configuration
=============
* Go to Settings > General Settings > Smart Lead Capture.
* Set the Webhook Secret. Requests without the matching ``X-Webhook-Token`` header are rejected.
* Set the Default Salesperson. Optionally set the Twilio values and the Outbound Webhook URL.

Usage
=====
* Send a JSON ``POST`` request to ``/webhook/google-form`` with the fields ``full_name``,
  ``email``, ``phone``, ``company``, ``product_interest``, ``budget`` and ``message``.
* Check the result in CRM and in CRM > Configuration > Webhook Log.

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
General Public License, Version 3 (LGPL-3).
(https://www.gnu.org/licenses/lgpl-3.0-standalone.html)

Credits
-------
* Developer: (V18) Harshitha AP,
* Contact: odoo@cybrosys.com

Contacts
--------
* Mail Contact : odoo@cybrosys.com
* Website : https://cybrosys.com

Bug Tracker
-----------
Bugs are tracked on GitHub Issues. In case of trouble, please check there if your issue has already been reported.

Maintainer
==========
.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com

This module is maintained by Cybrosys Technologies.

For support and more information, please visit `Our Website <https://cybrosys.com/>`__

Further information
===================
HTML Description: `<static/description/index.html>`__
