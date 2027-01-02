.. image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: https://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

Workflow Automation Studio
==========================
Visual, multi-step workflows for Odoo 20 Community, built on top of the
standard Automation Rules (``base_automation``).

Configuration
=============
* No additional configuration is required.
* Give the *Workflow Studio / Administrator* role to the people who build
  workflows. Workflows run with full access rights, like standard automation
  rules, so this role also grants Settings administrator rights.
* Give the *Workflow Studio / User* role to people who follow runs.
* Workflow Studio > Configuration > Settings: number of days finished runs
  are kept (90 by default).

Usage
=====
#. Open Workflow Studio > Workflows and create a workflow, or use one of the
   templates in Workflow Studio > Templates.
#. Choose the model and the trigger, exactly like an Automation Rule.
#. In the Workflow tab, click a **+** to add steps: Action, If / Else, Switch,
   Delay, Wait until, Loop, Find records, Try / Catch, Call workflow or Stop.
#. Use **Preview Path** to check the path of a record without changing data,
   or **Run on a Record** to run the workflow on one record.
#. Follow every run in Workflow Studio > Runs: retry failed runs, resume or
   cancel waiting ones.
#. Move workflows to another database with **Export**, then Workflow Studio >
   Configuration > Import Workflows. Only import files you trust: a workflow
   can run any code. Filters on one precise record must be checked by hand.

Python code in the "If it fails" branch of a Try / Catch step can read the
error as ``workflow_error``. The filter of a Find records step can use
``record``, the record the step runs on.

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
GNU LESSER GENERAL PUBLIC LICENSE, Version 3 (LGPL v3)
(https://www.gnu.org/licenses/lgpl-3.0-standalone.html)

Credits
-------
Developer: (V20) Cybrosys Techno Solutions,
Contact: odoo@cybrosys.com

Contacts
--------
* Mail Contact : odoo@cybrosys.com
* Website : https://cybrosys.com

Bug Tracker
-----------
Bugs are tracked on GitHub Issues. In case of trouble, please check there if
your issue has already been reported.

Maintainer
==========
.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com

This module is maintained by Cybrosys Technologies.

For support and more information, please visit `Our Website <https://cybrosys.com/>`__

Further information
===================
HTML Description: `<static/description/index.html>`__
