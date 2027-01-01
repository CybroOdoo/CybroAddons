.. |license| image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: http://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-20.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 20.0

.. |edition| image:: https://img.shields.io/badge/Edition-Community-1ABC9C.svg
    :alt: Community Edition

.. |python| image:: https://img.shields.io/badge/Python-3.12-3776AB.svg
    :alt: Python 3.12

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Technologies

|license| |odoo| |edition| |python| |maintainer|

Studio for Community
====================

Studio for Community lets an administrator build and customise Odoo 20
Community from the interface, without writing code: create apps and models,
add and edit fields, edit views and menus, set access rights, build simple
PDF reports and export the result as an installable module.

Every customisation is stored in standard Odoo records (models, fields,
views, menus, actions, access records and report actions), so it keeps
working like any other part of the database.

Key Features
------------

**Apps and Models**

* New app: a root menu with an icon, a first model, its views and its action
* New model with form, list and search views and its access rights
* Ready-made features: archiving, manual ordering, pipeline stages, priority,
  responsible, contact, company, date, monetary value and notes
* Chatter on new models when Discuss is installed
* Delete a model created from the interface, with its views, menus and reports

**Fields**

* Add new or existing fields from the view editor, by click or drag and drop
* Field types: text, multiline text, rich text, integer, decimal, monetary,
  checkbox, date, date and time, selection, many2one, one2many, many2many
  and file
* Related fields
* Rename a field and change its help, required, read-only and copied options
* Edit the options of a selection field
* Delete custom fields; they are removed from the views and reports first

**View Editor**

* Form, list, kanban and search views edited by drag and drop
* Calendar, pivot and graph views: create them and edit their main settings
* Layout blocks on forms: columns, tabs and separators
* Properties panel: label, placeholder, widget, required, read-only and
  hidden with conditions, and the groups an element is visible to
* List options: editable lists, totals, optional columns and default order
* Desktop, tablet and phone preview of the canvas
* Works on standard apps too: changes are stored in a separate extension
  view and the original view is left untouched

**Menus and Actions**

* Add a menu for any model, rename it, nest it and reorder it by drag and drop
* Reorder the apps
* Create a new model directly in a submenu
* Edit the action behind a menu: views, domain, context and page size

**Access Rights and Reports**

* Permissions per group: read, create, edit and delete
* Record restrictions with a domain, applying to every user
* Deactivate an access defined by an app instead of deleting it
* Simple PDF reports listing the fields you select, added to the Print menu

**History and Export**

* Undo and redo for every view change, and reset a view to its original
* A history of every Studio change with its type, model, author and date
* Export as module: download the custom models, fields, default values,
  views, actions, menus, access rights and reports as a zip to install on
  another database

Installation
------------
The module has no external Python dependency. Copy the ``studio_community``
folder into an addons path of your Odoo 20 server, restart the Odoo service,
update the apps list and install **Studio for Community**.

Configuration
-------------
* Only users of the **Studio Administrator** group can use Studio. The group
  is under *Settings > Users & Companies > Users* and also gives the
  *Administration / Settings* right. The administrator gets it on
  installation.
* No other configuration is required.

Usage
-----
* Open **Studio** from the apps menu to reach the home screen: quick actions,
  your apps and the recent changes.
* Or click the **Studio** button in the top bar while looking at any view to
  edit that view directly.
* Use **Preview** or **Close** to go back to the application. The page is
  reloaded when something was changed.

Known Limitations
-----------------
* Computed fields are not created from the interface.
* Undo covers view changes. Field, model, menu and access changes are listed
  in the history but are not undone from it.
* Views embedded in a one2many field are not edited.
* The canvas is a schematic of the view, not the live view.

Company
-------
* `Cybrosys Technologies <https://cybrosys.com/>`__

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
