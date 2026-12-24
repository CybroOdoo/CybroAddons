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

AI Assistant for Odoo 20 Community
==================================

AI Assistant for Odoo 20 Community brings AI features to Odoo 20 Community
Edition: an assistant that asks before every change, knowledge search with
sources, document reading and custom assistants. It works with the AI provider
of your choice or with a local model, without any Enterprise licence.

Key Features
------------

**Assistant**

* Assistant panel on every screen, about any record or file
* Approval card for every change; approved changes can be put back
* Looks up and changes data with the user's own access rights
* Dictation, read-aloud and image generation
* Dashboard with each user's figures and, for managers, usage, cost and quality

**Custom Assistants**

* Assistant builder without code: instructions, tools, knowledge and model
* Test scenarios that never change data, and a version for every publication
* Runs on a schedule, on a mention, from a button or from an automation rule
* Trace of every run: what was sent, what was answered, tokens, cost and time
* Four ready-made drafts: Analyst, Data Clean-up, Sales Helper, Accounting Helper

**Knowledge**

* Collections of files, web pages, pasted text and records
* Answers with numbered sources that can be opened
* Keyword search out of the box, meaning search with an embedding model
* Passages filtered by what each user may read

**Documents**

* Reads business cards, vendor bills, receipts, resumes and leads
* Side-by-side review with a confidence level per value
* The record is created only after the user confirms
* Own document templates

**AI Inside Records**

* Writing tools in every rich-text field: write, rewrite, shorten, translate
* Search with AI: a sentence becomes filters on a list or kanban view
* Quick actions on forms and AI server actions for automation rules
* Smart fields that AI fills and keeps up to date
* HR helpers, including a resume check that never scores or ranks candidates

**Channels**

* Public chat bot that answers only from the chosen collections
* Telegram and WhatsApp, with account linking
* Scheduled digests by email
* MCP server with scoped access keys, and tools from external MCP servers

**Privacy & Control**

* Masking of personal data before a request leaves Odoo
* Data rules that keep models or fields away from AI, or on local models only
* Budgets per company, user, feature or assistant, and a switch that stops all AI
* Tamper-evident audit log with export, retention periods and data erasure
* Data flow page and compliance checklist

**Providers**

* Ten ready-made providers: OpenAI, Anthropic, Google Gemini, Mistral, Groq,
  xAI, DeepSeek, OpenRouter, Ollama and LM Studio
* Any OpenAI-compatible server, including vLLM
* Fetch Models and Test Connection on every provider
* A model per feature: chat, writing, document reading, search, voice, images

Installation
------------
The module depends on the Odoo apps ``mail``, ``html_editor`` and
``base_automation``. No external Python package is needed. Helpers for CRM,
Sales, Invoicing, Recruitment and Employees appear when those apps are
installed.

Configuration
-------------
1. In **Settings > Users**, set the *AI Kit* access of each user to User,
   Manager or Administrator.
2. In **AI Kit > Configuration > Providers**, open a provider, paste the API
   key (a local server needs none), then press *Fetch Models* and
   *Test Connection*.
3. In **AI Kit > Configuration > Settings**, choose the default models.

The full guide is in ``Documentation.pdf``.

Tests
-----
The module ships automated tests (``tests/`` and ``static/tests/``). Run them
with::

    odoo-bin -c <config> -d <new_db> -i ai_kit_community --test-enable --test-tags /ai_kit_community --stop-after-init

The browser tests need Google Chrome.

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
