.. |license| image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-20.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 20.0

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |maintainer|

Theme Framely
=============

Refined eCommerce theme for eyewear and optical stores in Odoo 20, featuring warm neutral surfaces, cognac accents, Plus Jakarta Sans headings, and editable website builder snippets.

Key Features
------------

* **Designed Pages:** Home page (``/``), About Us (``/about-us``), Help Centre (``/help``), and restyled Contact Us (``/contactus``), all editable with the Odoo Website Builder.
* **eCommerce Storefront:** Styled Shop catalog (``/shop``), Product detail page, Cart (``/shop/cart``), Checkout (``/shop/checkout``), and Wishlist (``/shop/wishlist``).
* **Navigation & Header:** Dismissible promotional announcement strip, centered header with icon actions, hoverable mega menus (*Men*, *Women*, *Sunglasses*), and curated navigation entries (*Shop*, *Kids*, *Eyeglasses*, *Blue Light*, *New Arrivals*, *Offers*).
* **Slide-Out Cart Drawer:** Clicking the header bag icon opens an offcanvas cart drawer backed by ``/theme_framely/cart_drawer`` with live quantity updates and subtotal display.
* **Interactive Storefront Tools:**

  * **Face Shape Finder:** Interactive selector with frame shape recommendations linking to matching shop searches.
  * **Shop Layout Switch:** Grid/list view switcher remembered in browser ``localStorage``.
  * **Wishlist Bulk Actions:** *Add all to bag* and *Clear wishlist* controls on the wishlist page.
  * **Brand Marquee:** Continuous scrolling partner/brand strip.

* **19 Website Builder Snippets:** Dedicated *Framely* snippet group including *Framely Hero*, *Category Cards*, *Trending Now*, *Fresh Frames*, *Face Shape Finder*, *Try-On Steps*, *Personal Styling*, *Brand Marquee*, *Customer Reviews*, *CTA Banner*, *Framely Newsletter*, *Page Header*, *Info Row*, *Key Figures*, *Store Locations*, *Feature Cards*, *Open Positions*, *Framely FAQ*, and *Contact Cards*.
* **Product Brand Field:** Adds a ``Brand`` (``brand_name``) field on ``product.template`` displayed above product names on shop tiles, product pages, cart lines, and the cart drawer.

Installation
------------

* **Odoo Dependencies:** ``website_sale``, ``website_mass_mailing`` (automatically installed as module dependencies).
* **External Dependencies:** No external Python or system dependencies.

Configuration
-------------

* Install the theme from **Website > Configuration > Settings** (via **Pick a Theme** / **Choose a Theme**) or from the website configurator's theme selector when creating a website.
* On theme installation, the header, footer, logo, hoverable mega menus, 4-column shop and wishlist layouts, dynamic product filter placeholders, and newsletter mailing list placeholder are configured automatically and remain editable in the Website Builder. Untouched default top-level ``/``, ``/shop``, and ``/contactus`` menu entries are replaced by the Framely navigation (custom user menus are preserved).
* No demo products or categories are created: the shop and dynamic product sections (*Trending Now* and *Fresh Frames*) display products from your website catalog.
* To display a brand above a product's title, open the product form, go to the **eCommerce** tab (**Shop** section, above **Categories**), and fill in the **Brand** field.

Company
-------

* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------

GNU Lesser General Public License, Version 3 (LGPL-3).
(https://www.gnu.org/licenses/lgpl-3.0-standalone.html)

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
