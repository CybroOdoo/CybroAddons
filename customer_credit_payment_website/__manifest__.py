# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

{
    'name': 'Customer Credit Payment In Website',
    'version': '20.0.1.0.0',
    'category': 'Website',
    'summary': 'Approve customer credit top-ups and accept credit at website checkout',
    'description': '''
Customers can view their credit balance and purchase top-ups from the website.
Authorized staff can approve top-ups, review credit history, and post credit
payments in Accounting. The test-mode Credit Payment provider applies available
credit at checkout and lets customers switch methods if their balance is too low.
    ''',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['sale_management', 'website_sale'],
    'data': [
        'security/website_credit_payment_security.xml',
        'security/ir.access.csv',
        'data/website_data.xml',
        'data/product_data.xml',
        'views/credit_amount_views.xml',
        'views/credit_details_views.xml',
        'views/credit_payment_views.xml',
        'views/sale_views.xml',
        'views/sale_order_views.xml',
        'views/res_partner_views.xml',
        'views/customer_credit_payment_website_templates.xml',
        'views/restrict_message_template.xml',
        'views/payment_demo_templates.xml',
        'views/payment_provider_views.xml',
        'views/payment_token_views.xml',
        'views/payment_transaction_views.xml',
        'data/payment_provider_data.xml',
        'data/payment_method_data.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'assets': {
        'web.assets_frontend': [
            'customer_credit_payment_website/static/src/js/**/*',
            'customer_credit_payment_website/static/src/scss/credit_payment.scss',
        ],
    },
    'images': [
        'static/description/assets/screenshots/1.png',
    ],
    'license': 'LGPL-3',
    'application': True,
}
