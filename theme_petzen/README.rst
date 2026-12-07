.. |license| image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: http://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-20.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 20.0

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |maintainer|

Theme Petzen
============

Theme Petzen is a modern and responsive Odoo 20 website and eCommerce theme
designed for pet shops, pet supply stores, and pet care service providers. It
provides dedicated storefront pages, reusable building blocks, dynamic product
and category snippets, quick view, service booking, newsletter signup, and a
moderated customer review workflow integrated with Odoo Website, eCommerce, and CRM.

Key Features
------------

* Dedicated website pages for Home, Shop, Cart & Checkout, Services (``/services``),
  About (``/about``), Customer Reviews (``/reviews``), and Contact (``/contact``).
* Reusable Website Builder snippets including Hero, Shop by Category, Top Picks
  Products, Promo Banner, Gallery, and Services blocks.
* Dynamic "Shop by Category" and tabbed "Top Picks" product showcase powered by
  JSON-RPC endpoints (``/petzen/snippet/categories`` and ``/petzen/snippet/products``)
  with quick-add to cart, wishlist support, and discount price badges.
* Interactive product Quick View modal on shop and snippet product cards.
* Custom Shop layout with category filters, attribute pills, custom ribbons, and
  stock/sellable variant checks, plus a streamlined Cart & Checkout layout with
  checkout progress breadcrumb steps.
* Online pet care service booking (``/petzen/booking``) and newsletter
  subscription (``/petzen/newsletter``) creating leads directly in Odoo CRM.
* Customer review submission (``/reviews/submit``) with honeypot spam protection
  and backend moderation workflow (``pending``, ``approved``, ``rejected``).

Installation
------------
No external dependencies.

Configuration
=============
* Install the theme from Website > Configuration > Settings > Choose a Theme
  (or the theme selection of a new website).
* Open a product category and enable **Show in Petzen Snippets** to show it in
  the "Shop by Category" block. Products assigned to that category or one of
  its sub-categories are shown in the "Top Picks" block.
* Approve the customer reviews from Website > Configuration > Customer Reviews.
* Service booking requests sent from the /services page are created as CRM
  leads ("[Petzen] Booking: <service>").
* Demo data adds a sample "Petzen" product category tree (Dog, Cat, Bird, Fish,
  Accessories) for internal and eCommerce categories.

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
Lesser General Public License, Version 3 (LGPL v3).
(http://www.gnu.org/licenses/lgpl-3.0-standalone.html)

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
