# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
#############################################################################
{
    'name': 'Import Template For Sales / Purchase / Invoice',
    'version': '20.0.1.0.0',
    'category': 'Extra Tools',
    'summary': "Download ready-to-use Excel import templates for Sales "
               "Orders, Purchase Orders and Invoices/Bills. Odoo Import "
               "Template, Sale Order Import, Purchase Order Import, Invoice "
               "Import, Bill Import, Odoo20 Import Template",
    'description': """
     Replaces the standard import templates of Sales Orders, Purchase Orders
     and Invoices/Bills with ready-to-use Excel templates. The templates are
     downloaded from the Import screen of each list view, come with sample
     rows, and every column is matched automatically to the right Odoo
     field. The Invoice/Bill template is offered for customer invoices,
     vendor bills, credit notes and journal entries.
    """,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['base_import', 'sale_management', 'purchase', 'account'],
    'license': 'LGPL-3',
    'images': ['static/description/banner.jpg'],
    'installable': True,
    'auto_install': False,
    'application': False,
}
