.. |license| image:: https://img.shields.io/badge/license-LGPL--3-green.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-19.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 19.0

.. |edition| image:: https://img.shields.io/badge/edition-Community%20%7C%20Enterprise-875A7B.svg
    :target: https://www.odoo.com/page/editions
    :alt: Edition: Community and Enterprise

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |edition| |maintainer|

Pharmaceutical ERP — Dispatch & Transportation
==============================================

Pharmaceutical ERP — Dispatch & Transportation carries packed customer
deliveries from the warehouse to the customer under GDP: one shipment per
customer address, cold-chain deliveries in qualified cold boxes with a
logger, a pre-loading checklist, qualified transporters and the proof of
delivery.

Key Features
------------

* Shipment created automatically when a customer delivery is packed; deliveries split per temperature class.
* Deliveries are validated by the shipment's Dispatch, never by hand.
* Cold-chain deliveries travel in cold boxes qualified for their class, with a temperature logger.
* Pre-loading checklist of the vehicle (cold chain), with readings, photos and severity per check.
* Qualified transporters: transport contracts, drivers and escorts with licence, training and background checks.
* Transport documents, vehicle seal and e-way bill, delivery challan and packing list.
* Transit temperature readings; only products outside their own range are put on hold for QA.
* Proof of delivery with receiver signature; damaged quantities come back on a draft return.
* Delivery confirmation per delivery order.

Installation
------------

No external Python libraries are required. Requires the Pharmaceutical ERP base module and
Pharmaceutical ERP — Distribution (``pharmaceutical_base``,
``pharma_distribution``).

Configuration
-------------

No additional configuration is required. Set up transporters, drivers and
transport contracts, cold box package types and the pre-loading checklist
templates from the Inventory > Dispatch menus.

Company
-------

* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------

GNU Lesser General Public License v3.0 (LGPL-3).
(https://www.gnu.org/licenses/lgpl-3.0.html)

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
