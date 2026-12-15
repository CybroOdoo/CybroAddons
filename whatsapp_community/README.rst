.. image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: http://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

WhatsApp Connector for Community
================================
Two-way WhatsApp messaging for Odoo 20 Community Edition, connected directly
to Meta's official WhatsApp Cloud API: no third-party gateway (BSP) and no
monthly gateway fee.

Odoo's own WhatsApp app is part of Odoo Enterprise. This module brings
WhatsApp to Community: a live chat workspace, a shared Discuss inbox,
Meta-approved templates, a no-code chatbot, broadcasts, automatic document
messages, payment reminders and CRM leads from new numbers.

Features
========
Live chat and inbox
-------------------
* Live chat workspace (*WhatsApp > Chat*) with every conversation, search,
  unread status, read ticks and media preview.
* Each customer gets a WhatsApp channel in Discuss. The operators of the
  account see incoming messages there in real time and can reply from
  Discuss; the reply is sent to the customer on WhatsApp.
* Inbound images, documents, audio and video are downloaded into Odoo;
  files can be sent from the chat.
* The 24-hour customer service window is shown per conversation.

Sending from Odoo
-----------------
* *Send by WhatsApp* button in the chatter of any record (contacts,
  quotations, invoices, deliveries, purchase orders, leads, ...).
* Free-text messages while the 24-hour window is open, approved templates at
  any time, with an optional attachment.

Message templates
-----------------
* Templates with ``{{1}}``, ``{{2}}`` ... variables filled from record fields
  (``partner_id.name`` or ``object.partner_id.name``) or fixed values.
* Text, image, video or document headers; footer; quick reply, URL, call and
  copy-code buttons.
* Optional PDF report of the record attached to the message.
* Submission to Meta and status sync: Draft, Pending, Approved, Rejected (with
  the rejection reason).
* Each new account gets draft templates for sale orders, invoices, purchase
  orders and deliveries.

Chatbot
-------
* Keyword rules that answer automatically.
* Interactive button and list menus leading to sub-menus or bot actions.
* Record lookup (for example the status of an order) answered straight from
  Odoo records.
* Handoff to a human operator, with a handoff timeout and optional working
  hours.

Broadcasts
----------
* Contact lists built from contacts or imported phone numbers.
* Bulk sending of an approved template to a list, immediately or at a
  scheduled time, with the variables filled per recipient.
* Delivery log per recipient (sent or failed, with the reason).

Automation
----------
* Automated triggers on sale order confirmation, invoice posting, delivery
  validation and purchase order confirmation, with the document PDF
  attached.
* Automatic messages are queued and sent in the background, so confirming
  documents stays fast; a document whose confirmation fails sends nothing.
* Payment reminders for overdue customer invoices, by days overdue and
  minimum amount, with a reminder log.
* Failed messages show the reason Meta returned; temporary errors are retried
  automatically.

CRM and contacts
----------------
* A message from an unknown number creates the contact and, if enabled on
  the account, a CRM lead with the first message.
* Phone numbers are matched whatever their spaces, dashes or country code.

Security and control
--------------------
* Access token and app secret stored encrypted.
* Incoming webhooks verified with the Meta app secret signature.
* Several WhatsApp accounts, each linked to a company; data is kept per
  company.
* User and Manager access levels.
* Analytics (*WhatsApp > Analytics*): pivot and graph reports on inbound and
  outbound messages.

Requirements
============
* Odoo 20 Community Edition, installed on your own server (On Premise).
  Odoo Online and Odoo.sh are not supported.
* Odoo apps: Sales, Invoicing, Inventory, Purchase and CRM (installed
  automatically as dependencies), plus Contacts and Discuss.
* Python packages: ``cryptography`` and ``requests``.
* A public HTTPS address for Odoo, so that Meta can call the webhook.
  Without it, outgoing messages work but replies, delivery statuses and
  template approvals do not reach Odoo.
* A Meta developer app with the WhatsApp product, a WhatsApp Business Account
  and a phone number registered on the WhatsApp Cloud API. A number that is
  active in the WhatsApp or WhatsApp Business app must be moved to the Cloud
  API first; Meta provides a free test number for trials.

Installation
============
1. Install the Python packages::

       pip install cryptography
       pip install requests

2. Copy the ``whatsapp_community`` folder into your addons path.
3. Restart Odoo, update the apps list and install
   *WhatsApp Integration for Community*.

Configuration
=============
1. Meta app
-----------
In the Meta developer portal, open your app with the WhatsApp product and
note:

* the Phone Number ID and the WhatsApp Business Account ID (WABA ID),
* a permanent access token (System User token),
* the app secret (*App settings > Basic*),
* the App ID, needed only to submit templates with a media header.

2. WhatsApp account in Odoo
---------------------------
1. Go to *WhatsApp > Configuration > Accounts* and create an account.
2. Enter the Phone Number ID, the WABA ID, the access token, the app secret
   and, if needed, the App ID. The token and secret are stored encrypted.
3. Choose the operators (users who receive the conversations in Discuss), an
   optional chatbot, and whether unknown numbers should create contacts and
   CRM leads (with a salesperson and sales team).
4. Click *Test Connection*. The account status changes to *Connected*.

3. Webhook
----------
1. Copy the *Webhook URL* and the *Webhook Verify Token* shown on the
   account.
2. In the Meta app, open *WhatsApp > Configuration > Webhook*, paste both
   values and verify.
3. Subscribe to the ``messages`` and ``message_template_status_update``
   fields.

The webhook URL is built from the ``web.base.url`` system parameter: make sure
it is your public HTTPS address.

4. Users and access
-------------------
In *Settings > Users & Companies > Users*, set the *WhatsApp Cloud* access
level of each user:

* **User**: chats, replies from Discuss and sends messages and templates.
* **Manager**: also configures accounts, templates, chatbots, contact lists,
  broadcasts, automated triggers and payment reminders.

Users only see the WhatsApp data of the companies they have access to.

5. Settings
-----------
In *Settings > WhatsApp*, section *WhatsApp Cloud API*:

* **Default WhatsApp Account**: account used by default for the company.
* **Download Inbound Media**: download images, documents and audio sent by
  customers (enabled by default).

Usage
=====
Live chat
---------
Open *WhatsApp > Chat*, select a conversation and reply. The badge in the
header shows whether the 24-hour window is open. Outside the window, Meta only
accepts approved templates.

Discuss inbox
-------------
Every customer has a channel named *WhatsApp: <customer> (<account>)* in
Discuss. Operators of the account receive the incoming messages there and can
answer from the channel.

Send from any record
--------------------
Click *Send by WhatsApp* in the chatter, pick the account, then write a
free-text message (window open) or select an approved template. Attach a file
if needed and click *Send*.

Templates
---------
1. Go to *WhatsApp > Configuration > Templates* and create a template: Meta
   name, language, category, the model it applies to and an optional PDF
   report.
2. Write the body with ``{{1}}``, ``{{2}}`` ... and define each variable in the
   *Variables* tab: a field path such as ``partner_id.name`` (relations are
   shown by name) or a static value, plus an example value for Meta.
3. For an image, video or document header, upload a *Header Sample* and set
   the App ID on the account.
4. Click *Submit to Meta*, then *Sync status* (approvals also arrive by
   webhook).

Chatbots
--------
1. Go to *WhatsApp > Configuration > Chatbots* and create a bot with its
   rules: keywords and match type, then the response (text, template, menu,
   record lookup or handoff).
2. Build interactive menus under *Chatbot Menus*: button or list options that
   lead to another menu or a bot action.
3. Set the bot on the WhatsApp account. While an operator handles a
   conversation, the bot stays silent until the handoff timeout.

Broadcasts
----------
1. Create a contact list under *WhatsApp > Configuration > Contact Lists*.
2. Go to *WhatsApp > Broadcast*, choose the account, an approved template and
   the list, and send now or set a scheduled time.
3. Recipients are sent in the background; the log shows the result of each
   one.

Automated triggers
------------------
Under *WhatsApp > Configuration > Automated Triggers*, create a rule for one of
the events: sale order confirmation, invoice posted, delivery validated or
purchase order confirmation. Choose *Template* mode with an approved template
(recommended, works at any time) or *Free text* (only sent while the customer's
24-hour window is open), and whether to attach the document PDF.

Payment reminders
-----------------
Under *WhatsApp > Configuration > Payment Reminders*, create rules with the
days overdue, a minimum amount, the account and an approved template. The
daily scheduled action sends the reminder for posted, unpaid customer invoices;
each reminder is recorded in the *Reminder Log*.

Leads from new numbers
----------------------
With *Auto-create CRM Lead* enabled on the account, the first message from an
unknown number creates a contact and a CRM lead. The lead's *Extra Info* tab
shows the WhatsApp account and conversation it came from.

Scheduled actions
=================
=====================================  ===============
Scheduled action                       Default interval
=====================================  ===============
WhatsApp: Send Queued Messages         5 minutes (also triggered when a message is queued)
WhatsApp: Process Broadcast Queue      1 minute
WhatsApp: Retry Failed Sends           30 minutes
WhatsApp: Refresh 24h Windows          20 minutes
WhatsApp: Payment Reminders            1 day
=====================================  ===============

Troubleshooting
===============
* **Incoming messages do not appear**: check that Odoo is reachable on the
  public HTTPS webhook URL, that the webhook is verified in Meta and that the
  ``messages`` field is subscribed. Signatures are checked with the app
  secret, so the secret on the account must match the Meta app.
* **"The 24-hour window is closed"**: the customer has not written in the last
  24 hours; send an approved template instead.
* **Template rejected**: read the rejection reason on the template, adjust the
  text, category or example values and submit again.
* **Template with a media header cannot be submitted**: upload a header sample
  and set the App ID on the account.
* **A message failed**: open it under *WhatsApp > Messages* to see the reason
  returned by Meta. Temporary errors are retried automatically.
* **Secrets cannot be decrypted** after moving the database: the encryption
  key lives in a system parameter; re-enter the access token and app secret
  on the account.

Tests
=====
The module ships automated tests (security, phone matching, templates,
messaging, automation). Run them with::

    odoo-bin -d <database> -u whatsapp_community --test-enable \
        --test-tags /whatsapp_community --stop-after-init

Company
-------
* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

License
-------
General Public License, Version 3 (LGPL v3).
(http://www.gnu.org/licenses/lgpl-3.0-standalone.html)

Credits
-------
Developer: (V19) Jigin K, Contact: odoo@cybrosys.com

Contacts
--------
* Mail Contact : odoo@cybrosys.com
* Website : https://cybrosys.com

Bug Tracker
-----------
Bugs are tracked on GitHub Issues. In case of trouble, please check there if your issue has already been reported.

Maintainer
==========
.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com

This module is maintained by Cybrosys Technologies.

For support and more information, please visit `Our Website <https://cybrosys.com/>`__

Further information
===================
HTML Description: `<static/description/index.html>`__
