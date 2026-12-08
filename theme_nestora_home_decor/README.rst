.. |license| image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-19.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 19.0

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |maintainer|

Theme Nestora
=============

Warm, editorial eCommerce theme for home decor, furniture, and interior design stores in Odoo 19, featuring charcoal ink surfaces, olive accents, ``Abhaya Libre`` typography, and editable website builder snippets.

Key Features
------------

* **Designed Pages:** Home (``/``), Collections (``/collections``), About (``/about``), FAQs (``/faqs``), Terms & Conditions (``/terms-and-conditions``), restyled Privacy Policy (``/privacy``), and restyled Contact Us (``/contactus``), all editable with the Odoo Website Builder.
* **eCommerce & Journal Storefront:** Styled Shop catalog (``/shop``), Product detail page, Cart (``/shop/cart``), Checkout (``/shop/checkout``), Wishlist (``/shop/wishlist``), and restyled Blog/Journal (``/blog``) with active *Journal* menu highlighting across blog routes.
* **Navigation & Floating Header:** Fixed overlay header that starts transparent over imagery and contracts on scroll, paired with icon-only account/cart/wishlist actions, mobile drawer quick links, and a custom editorial footer.
* **Drawers & Product Quick View:** Slide-out shopping bag and wishlist offcanvas drawers backed by ``/theme_nestora_home_decor/cart_drawer`` and ``/theme_nestora_home_decor/wishlist_drawer``, plus a product quick-view modal backed by ``/theme_nestora_home_decor/quick_view``.
* **Interactive Storefront Tools:**

  * **Shop Layout Switch:** Grid/list view switcher on ``/shop`` remembered in browser ``localStorage``.
  * **Materials Ticker:** Continuous scrolling marquee band with configurable loop duration.
  * **Website Builder Grid Reordering:** Custom website builder plugin enabling horizontal drag-and-drop card reordering inside Nestora grid and list snippets.

* **17 Website Builder Snippets:** Dedicated *Nestora* snippet group including *Hero*, *Materials Ticker*, *Category Index*, *Editorial*, *Collection Banner*, *Brand Story*, *Newsletter*, *Page Head*, *Featured Collection*, *Family Cards*, *Mood Edits*, *Stat Band*, *Numbered Rules*, *Workshop Split*, *Materials List*, *Visit Panel*, and *Help Band*.

Installation
------------

No external dependencies.

The required modules (``website_sale_wishlist``, ``website_blog``, ``website_mass_mailing``) are installed automatically with the theme.

Configuration
-------------

* Install the theme from **Website > Configuration > Settings** (via **Choose a Theme** / **Pick a Theme**) or from the website configurator's theme selector when creating a website.
* On theme installation, the header, footer, logo, favicon, 3-column shop grid, 4-column wishlist grid, shop sidebar filters and product ratings, category pill bar, blog layout defaults, dynamic product filter and mailing list placeholders are configured automatically and remain editable in the Website Builder. Untouched default top-level ``/blog`` and ``/contactus`` menu entries are replaced by the Nestora navigation (*Home*, *Shop*, *Collections*, *About*, *Journal*).
* Category links (footer, category tiles and cards) open the shop page; set each one to your own category in the Website Builder.
* No demo products, categories, reviews, or blog posts are created: the shop and journal display data from your website catalog and blog.
* The Terms & Conditions (``/terms-and-conditions``) and Privacy Policy (``/privacy``) pages hold template placeholder wording: replace it with text written for your own business before publishing.
* All standard shop and blog options remain available in the Website Builder (products design, columns, filters, categories, toolbar, layouts); newsletter forms subscribe visitors to the default mailing list via ``website_mass_mailing``.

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
