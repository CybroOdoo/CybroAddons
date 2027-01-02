.. image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

User Access Management Studio
=============================
Restrict what users and groups can see and do: models, records, fields, menus,
buttons, reports and logins. A profile only removes access, it never gives any.

Configuration
=============
* Open *Access Studio* and create a profile, or choose *Ready-Made and Import*.
* Add the users or groups, then the rules on each tab.
* Use *Check Access* to see the result for a user.
* Behind a reverse proxy, turn on ``proxy_mode`` in the Odoo configuration before
  using *Allowed IP Addresses*, so that Odoo sees the real address of users.

Good to know
============
* Model, record and field rules, blocked reports and blocked server actions are
  enforced on the server. Menus, buttons, tabs, filters and the chatter are only
  hidden from the screen.
* Code that runs with full rights (sudo), PDF reports and messages already posted
  in the chatter can still show the value of a hidden field.
* *No Export* stops the export of Odoo. Other downloads, such as a PDF report or a
  vCard, are blocked on the *Reports and Actions* tab.
* A standard button that writes a hidden or read-only field as the user is refused.

Recovery
========
If a profile keeps everybody out, archive all profiles from the server::

    odoo-bin shell -d <database>
    >>> env['access.studio.profile'].search([]).active = False
    >>> env.cr.commit()

Then restart Odoo.

Company
=======
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
=======
GNU LESSER GENERAL PUBLIC LICENSE, Version 3 (LGPL v3)
https://www.gnu.org/licenses/lgpl-3.0-standalone.html

Maintainer
==========
This module is maintained by Cybrosys Technologies. For support and more
information, please visit `Our Website <https://cybrosys.com/>`__
