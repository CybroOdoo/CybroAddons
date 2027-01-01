.. image:: https://img.shields.io/badge/license-LGPL--3-green.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

==========================
Waste Management Recycling
==========================
Material Recovery Facility (MRF) management, sorting line recovery tracking, and recyclable commodity sales in Odoo 20.

* Material Recovery Facility order lifecycle tracking: Draft, Confirmed, In Progress, Done, and Cancelled.
* Detailed recovery lines capturing input waste batches, recovered recyclable materials, residual waste, and recovery rates.
* Direct integration with Odoo Sales orders to monetize recovered raw materials and recyclable commodities.
* Comprehensive Carbon Accounting and avoided greenhouse gas emissions reporting.
* Recycling Efficiency analytics comparing recovery performance across facilities and material categories.

Configuration
=============
* Set the Recycling Facility Location and the destination location of each recovery line on the recycling order. Process-loss residue is moved to a dedicated "Recycling Process Loss" location, which is created automatically.
* Define the recovered output product and destination location for each waste material under ``Waste Management > Configuration > Material Sort Configuration``. The output product's sales price is used as the default sale price on recovery lines.
* Set the EPA WARM carbon emission factor on each waste category under ``Waste Management > Configuration > Master Data > Waste Categories``.

Company
=======
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
=======
GNU Lesser General Public License, Version 3 (LGPL-3).
(https://www.gnu.org/licenses/lgpl-3.0-standalone.html)

Credits
=======
* Developers: (V20) Cybrosys Techno Solutions
  Contact: odoo@cybrosys.com

Contacts
========
* Mail Contact : odoo@cybrosys.com
* Website : https://www.cybrosys.com

Bug Tracker
===========
Bugs are tracked on GitHub Issues. In case of trouble, please check whether your issue has already been reported.

Maintainer
==========
.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com

This module is maintained by Cybrosys Technologies.

For support and more information, please visit https://www.cybrosys.com

Further information
===================
HTML Description: `<static/description/index.html>`__
