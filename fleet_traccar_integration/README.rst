.. image:: https://img.shields.io/badge/license-LGPL--3-green.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

Fleet Traccar Integration
=========================
Integrates the open-source Traccar GPS platform with Odoo Fleet.
Track vehicle locations, view trip and route history, and receive device
events such as overspeed and geofence alerts.

Configuration
-------------

#. In Fleet → Configuration → Traccar Configuration, enter the Traccar
   server URL and credentials. Test the connection and sync the devices.
#. Link each vehicle to its Traccar device and enable Traccar tracking.
#. For polling, set the sync interval in minutes and activate the
   **Traccar: Sync Vehicle Positions** scheduled action.

For webhooks, set a Webhook Secret Token in Odoo and configure both Traccar
forwarders to send it in the ``X-Webhook-Token`` header. Use JSON forwarding.
Set ``forward.url`` to the Odoo HTTPS URL ending in
``/traccar/webhook/position`` and ``event.forward.url`` to the URL ending in
``/traccar/webhook/event``. Set the header in ``forward.header`` and
``event.forward.header``. Select the intended database through the Odoo
hostname and database filter when serving multiple databases.

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
Lesser General Public License, Version 3 (LGPL v3).
(https://www.gnu.org/licenses/lgpl-3.0-standalone.html)

Credits
-------
*  Developer: (V17) Prasudhi A

    Contact : odoo@cybrosys.com

Contacts
--------
* Mail Contact : odoo@cybrosys.com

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
