# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
{
    'name': 'WhatsApp Connector for Community',
    'version': '20.0.1.0.0',
    'category': 'Discuss/Productivity',
    'summary': 'Connect your WhatsApp with Odoo 20 Community: two-way WhatsApp '
               'chat, Meta Cloud API templates, chatbot, broadcasts, invoice '
               'and quotation PDFs on WhatsApp, payment reminders and CRM leads.',
    'description': """
WhatsApp Connector for Community
================================
Connect your WhatsApp with Odoo 20 Community Edition through Meta's official
WhatsApp Business Cloud API: no third-party gateway (BSP), no monthly gateway
fee.

Key features
------------
* WhatsApp live chat in Odoo: two-way messaging with media, read ticks and the
  24-hour customer service window.
* Shared WhatsApp inbox in Discuss, so your team replies from Odoo.
* Send by WhatsApp from any record: contacts, quotations, sale orders,
  invoices, deliveries, purchase orders and CRM leads.
* WhatsApp message templates with dynamic variables and PDF reports, submitted
  to Meta with approval status sync.
* No-code WhatsApp chatbot: keyword rules, interactive button and list menus,
  record lookups and human handoff.
* WhatsApp broadcasts and bulk messaging to contact lists, scheduled or
  immediate, with delivery logs.
* WhatsApp automation: send quotations, invoices, delivery slips and purchase
  orders automatically when they are confirmed or posted.
* WhatsApp payment reminders for overdue customer invoices.
* Automatic contacts and CRM leads from new WhatsApp numbers.
* Multi-company WhatsApp Business accounts, encrypted credentials, signed
  webhooks and WhatsApp analytics.
""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['base_setup', 'mail', 'contacts', 'sale', 'account', 'stock', 'purchase', 'crm'],
    'external_dependencies': {
        'python': ['cryptography', 'requests'],
    },
    'data': [
        'security/whatsapp_community_security.xml',
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'wizard/wacloud_send_wizard_views.xml',
        'views/wacloud_account_views.xml',
        'views/wacloud_template_views.xml',
        'views/wacloud_message_views.xml',
        'views/wacloud_conversation_views.xml',
        'views/wacloud_broadcast_views.xml',
        'views/wacloud_reminder_views.xml',
        'views/wacloud_bot_views.xml',
        'views/wacloud_bot_menu_views.xml',
        'views/wacloud_automation_rule_views.xml',
        'views/wacloud_dashboard_views.xml',
        'views/crm_lead_views.xml',
        'views/res_config_settings_views.xml',
        'views/whatsapp_community_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'whatsapp_community/static/src/chatter/*',
            'whatsapp_community/static/src/whatsapp_ui/*',
        ],
    },
    'images': ['static/description/banner.gif'],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
}
