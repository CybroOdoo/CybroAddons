.. |license| image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: http://www.gnu.org/licenses/lgpl-3.0-standalone.html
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

Agriculture Base
=================
Manage farms, crops and livestock in Odoo: land and plots, crop cycles, field work, harvests, animals, and the cost and profit of each crop cycle and livestock batch.

Key Features
------------
* Farm, land and plot management: farms organised into blocks and plots with area, soil type and water source. Each farm gets its own warehouse, land totals update automatically, and overlapping crops on a plot are blocked by default.
* Crop cycles and field work: crops, varieties, growth stages and seasons, with a planned harvest date suggested from the variety and a seed quantity suggested from the seed rate.
* Harvest and produce: quantities by grade with rejects kept out of stock, one lot per grade for tracked produce, yield per acre, harvest yield analysis, and a sales order created from the harvest.
* Costs, budgets and profit: cost by category for each crop cycle and batch, planned against actual cost, revenue and profit, vendor bills and invoices linked to a crop cycle, and a printable cost statement.
* Labour, machinery and weather: workers are Odoo employees with timesheets, machine hours are charged at an hourly rate, repairs are handled as maintenance requests, and each farm has a daily weather log.
* Irrigation and crop scouting: water used on field activities, and pests, diseases, weeds and deficiencies recorded with their severity.
* Livestock: poultry, cattle, goats, sheep and pigs in batches, with feed and medicine taken from farm stock, eggs, milk and meat received into stock, mortality rate and daily weight gain.
* Animal register and trade: ear tag, breed, purpose and birth date, health events and withdrawal periods, animals created from a purchase order, and live animals sold on a sales order.
* Dashboards and reports: farm overview, finance and inventory dashboards, crop cycle analysis, cost analysis and profitability.
* Role-based access: Viewer, Farm User and Farm Manager. Viewers and Farm Users only see the farms assigned to them.

Installation
------------
No external dependencies.

The Odoo apps this module needs (Inventory, Invoicing, Purchase, Sales, Timesheets and Maintenance) are installed automatically with it.

Configuration
-------------
1. Give each user an Agriculture role on their user form: Viewer, Farm User or Farm Manager.
2. As an administrator, go to *Agriculture > Configuration > Settings* and turn on the optional features the farm needs:

   * Crop farming: Crop Budget and Cost Statement, Farm Equipment, Irrigation, Labour and Timesheets, Weather Logs, Crop Scouting.
   * Livestock and poultry: Livestock Batches, Weight and Growth, Poultry, Individual Animals, Sell Animals.
   * Sales: Sell Harvested Produce.

3. Create the crops and seasons under *Agriculture > Configuration*, then the farm and its plots, and start the first crop cycle.

Farms, crop cycles, field activities and harvests are always available. The menus of an optional feature appear once it is turned on.

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
Lesser General Public License, Version 3 (LGPL v3).
(http://www.gnu.org/licenses/lgpl-3.0-standalone.html)

Credits
-------
* Developer: (V20) Anagha S
* Contact: odoo@cybrosys.com

Contacts
--------
* Mail Contact : odoo@cybrosys.com
* Website : https://cybrosys.com

Bug Tracker
-----------
Bugs are tracked on GitHub Issues. In case of trouble,
please check there if your issue has already been reported.

Maintainer
==========
.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com

This module is maintained by Cybrosys Technologies.

For support and more information, please visit `Our Website <https://cybrosys.com/>`__

Further information
===================
HTML Description: `<static/description/index.html>`__
