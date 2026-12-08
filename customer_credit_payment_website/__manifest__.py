# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Safa KB(odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
{
    'name': 'Customer Credit Payment In Website',
    'version': '19.0.1.0.0',
    'category': 'Website',
    'summary': "Assign credit amounts to customers and let them pay with "
               "credit on the website and in sales orders.",
    'description': 'Assign credit to customers from the website and from '
                   'sales orders, and let customers pay with their credit.',
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'images': [
        'static/description/banner.png',
    ],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
    'depends': ['account', 'payment', 'product', 'sale', 'website_sale'],
    'data': [
        'security/website_credit_payment_security.xml',
        'security/ir.model.access.csv',
        'data/website_data.xml',
        'data/product_data.xml',
        'views/credit_amount_views.xml',
        'views/credit_details_views.xml',
        'wizard/credit_payment_views.xml',
        'views/sale_views.xml',
        'views/sale_order_views.xml',
        'views/res_partner_views.xml',
        'views/customer_credit_payment_website_templates.xml',
        'views/restrict_message_template.xml',
        'views/payment_demo_templates.xml',
        'views/payment_token_views.xml',
        'views/payment_transaction_views.xml',
        'data/payment_method_data.xml',
        'data/payment_provider_data.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'assets': {
        'web.assets_frontend': [
            'customer_credit_payment_website/static/src/interactions/**/*',
        ],
    },
}
