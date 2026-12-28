.. image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

Textile Base
============

Textile Base provides the central hub, configuration settings, shared master
data, partner role classifications, material purchasing checks, textile sales
validations, and equipment maintenance scheduling for Textile ERP on Odoo 20.

Features
--------

- **Central Hub & Navigation**: Provides the ``Textile Management`` app menu,
  left app rail, searchable app grid, and Ruby Burgundy backend and login
  styling.
- **Role-Based Access Hierarchy**: Configures a four-tier ``Textile ERP Role``
  privilege (Operator, Supervisor, Manager, Administrator) in Odoo 20 unified
  security format.
- **Centralized Settings**: Manages companion module toggles and workflow
  options under ``Textile Management -> Configuration -> Settings`` across the
  ``Textile Modules``, ``Production Workflow``, ``Quality & Logistics``, and
  ``Sales & Commissions`` blocks.
- **Materials & Fabric Types**: Extends products and categories with textile
  process type, material type, fabric type, composition, technical
  specification, and default categories (Raw Fiber, Yarn, Greige Fabric,
  Finished Fabric, Dyes & Chemicals, Trims & Accessories, Packaging).
- **Partner Roles**: Classifies partners as buyers, suppliers, agents, brokers,
  and transporters with dedicated search filters and menu actions.
- **Material Purchasing**: Adds Material Purchase flag, broker, agent,
  transporter, and line-level shade/lot references with vendor and material
  validation before confirmation.
- **Textile Sales Orders**: Adds Textile Order flag, transporter tracking,
  non-negative fabric GSM/width constraints, mandatory fabric specification
  checks on confirmation, and propagation to outgoing deliveries.
- **Equipment Management**: Extends maintenance equipment and work centers with
  asset numbers, warranty and install dates, computed equipment age, activity
  counters, recurring activity types, schedules, configuration wizard, and a
  daily scheduled action.

Installation
------------

1. Place ``textile_base`` in your Odoo 20 addons path.
2. Update the Apps list in Odoo 20.
3. Install **Textile Base**.

No additional third-party PyPI packages are required beyond standard Odoo 20
dependencies.

Configuration
-------------

Navigate to ``Textile Management -> Configuration -> Settings`` to configure:

- **Textile Modules**: Enable ``Weaving``, ``Spinning``, and ``Knitting``.
- **Production Workflow**: Configure ``Create MO on Receipt Validation``,
  ``Material Requisition Slips``, ``Batch Assignment``, and
  ``Auto-Create Textile Plannings``.
- **Quality & Logistics**: Enable ``Quality Control``, ``Gate Pass``, and
  ``Waste Management``.
- **Sales & Commissions**: Enable ``Sales Commission``.

Master data configuration menus are available under
``Textile Management -> Configuration``:

- ``Fabric Types``
- ``Work Centers``
- ``Transporters``
- ``Bills of Materials``
- ``Equipment Management`` (``Equipment Types``, ``Recurring Types``,
  ``Activity Stages``)

Usage
-----

- **Materials & Products**: Open ``Textile Management -> Products -> Materials``
  to create textile materials with material type, fabric type, composition, and
  technical specifications.
- **Material Purchasing**: Open
  ``Textile Management -> Purchase -> Material RFQs`` or
  ``Material Purchase Orders`` to procure materials from tagged suppliers with
  broker, agent, and transporter details.
- **Textile Sales**: Open ``Textile Management -> Sales -> Quotations`` or
  ``Sales Orders`` to create textile orders specifying fabric shade, GSM, width,
  and transporter.
- **Equipment & Maintenance**: Open
  ``Textile Management -> Equipment Management -> Equipment`` to manage
  machinery details, configure recurring maintenance frequencies, and review
  open, unassigned, and closed activities.

License
-------

General Public License, Version 3 (LGPL-3).
(See https://www.gnu.org/licenses/lgpl-3.0.html)

Bug Tracker
-----------

Bugs are tracked on GitHub Issues at
https://github.com/CybroOdoo/CybroAddons/issues. In case of trouble, please
check whether your issue has already been reported.

Credits
-------

Developers
~~~~~~~~~~

* Cybrosys Techno Solutions

Contacts
--------

* Mail Contact: odoo@cybrosys.com
* Website: https://www.cybrosys.com

Maintainer
----------

This module is maintained by Cybrosys Techno Solutions.

