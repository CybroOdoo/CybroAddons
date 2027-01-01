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
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |edition| |python| |maintainer|

Approval Management
===================

Puts any Odoo button, or any request people fill in, through approval levels that are set up on one simple form.

Key Features
------------

**Approval Flows**

* Pick any document type and one of its buttons or Action menu entries by its label
* Or create a request type with its own fields
* A condition decides which documents need approval
* The form says in one plain sentence what the flow does

**Approval Levels**

* Any one of the approvers or everyone
* A condition on a level skips it when it is not needed
* Requesters do not approve their own requests unless the flow allows it

**Approvals**

* Status panel on the document with Approve, Reject and Withdraw
* Approve one or several from the To Approve list, reject with a reason
* An Approval Administrator can decide for an absent approver
* Every decision is in the history of the request

**Requests**

* Subject, description, files and the fields of the request type
* My Requests shows the status of each one
* A rejected or withdrawn request can be reset to draft, corrected and submitted again

**Automatic Run**

* The held action runs with the requester's own rights
* A failed run keeps its approvals and can be run again
* A change to a key field starts the approval again

Installation
------------
The module is for Odoo 20 Community Edition. No external Python package is needed. Install the module from the **Apps** menu.

Configuration
-------------
Open **Approvals > Configuration > Approval Flows** and create a flow. The **Approval Administrator** right (field **Approvals** on the user form) is needed to set up flows.

Not held: buttons that only open a window or a report, Save and Delete, buttons inside pop-ups, another button with the same effect unless it has its own flow, and a status written directly through the API or an import. Purchase's own double validation still applies. Do not use two approval apps on the same button.

The user guide is in ``doc/Documentation.pdf``.

Tests
-----
The module ships automated tests (``tests/``). Run them on an empty
database::

    odoo-bin -c <config> -d <new_db> -i approval_management_community --test-enable --test-tags /approval_management_community --stop-after-init

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
GNU Lesser General Public License, Version 3 (LGPL v3).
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
