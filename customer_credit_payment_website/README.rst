.. |license| image:: https://img.shields.io/badge/license-LGPL--3-green.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-20.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 20.0

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |maintainer|

Customer Credit Payment In Website
==================================

Customers can view their credit balance and purchase top-ups on the website.
Authorized staff can approve settled top-ups in Sales and post approved credit
payments in Accounting. The Credit Payment provider simulates website checkout
payments in test mode.

Key Features
------------

* Signed-in customers can view their balance from the website's **Credit** menu
  and use **Add Credit Balance** to start a top-up.
* A website top-up paid in full using another payment method creates a credit
  request. The customer's balance increases when a staff member approves it in
  **Sales › Credit › Credit Amount**.
* Authorized staff can review credit and debit history in
  **Sales › Credit › Credit Details** and use **Update With Accounting Entry**
  to post a payment for approved credit.
* Customers can use Credit Payment at checkout in test mode. If the balance is
  too low, checkout directs them to choose another payment method when the
  customer's balance limit is enforced.

Installation
------------

Install **Customer Credit Payment In Website** from Apps in Odoo 20. Odoo
installs its **Sales** (``sale_management``) and **eCommerce**
(``website_sale``) dependencies automatically.

No external dependencies.

Configuration
-------------

#. Under Sales access rights, assign **Credit Payment Approval** to staff who
   manage customer credit. Settings administrators inherit this permission.
#. To accept website top-ups, configure a separate payment provider for
   customers to pay for their credit purchases.
#. To try credit checkout in a test database, open **Credit payment** in
   **Payment Providers**, enable **Test Mode**, and publish the provider.

Company
-------

* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------

GNU Affero General Public License, Version 3 (LGPLv3).
(https://www.gnu.org/licenses/lgpl-3.0.html)

Contacts
--------

* Email — odoo@cybrosys.com
* Website — https://cybrosys.com

Maintainer
==========

.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com
   :alt: Cybrosys Techno Solutions

This module is maintained by Cybrosys Techno Solutions.

For support and more information, visit the
`Cybrosys website <https://cybrosys.com/>`__.
