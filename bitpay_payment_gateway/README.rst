BitPay Payment Gateway
======================
BitPay Cryptocurrency Payment Gateway Integration for Odoo

Installation
============
- Install the module from the Apps menu.

Configuration
=============
- In the BitPay dashboard, go to Payment Tools > API Tokens and create a token
  with the 'pos' facade.
- In Odoo, go to Invoicing/Website > Configuration > Payment Providers > BitPay,
  paste the token in the POS Token field, set the state to Test or Enabled and
  publish the provider.
- BitPay must be able to reach the Odoo URL so that the IPN notifications
  (/payment/bitpay/notification) are received.

License
=======
GNU Lesser General Public License, Version 3 (LGPL v3).
(https://www.gnu.org/licenses/lgpl-3.0-standalone.html)

Credits
=======
Developers: Cybrosys Techno Solutions <https://www.cybrosys.com>

Bug Tracker
===========
Bugs are tracked on GitHub. In case of trouble, please check there whether your
issue has already been reported.
