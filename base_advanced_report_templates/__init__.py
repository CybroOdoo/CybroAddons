# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
"""Initialize base_advanced_report_templates module."""
from . import models
from . import wizard


_DEFAULT_REPORT_VALUES = {
    'sale.action_report_saleorder': {
        'name': 'Quotation / Order',
        'report_name': 'sale.report_saleorder',
        'print_report_name': (
            "(object.state in ('draft', 'sent') and "
            "'Quotation - %s' % (object.name)) or 'Order - %s' % (object.name)"
        ),
    },
    'purchase.report_purchase_quotation': {
        'name': 'Request for Quotation',
        'report_name': 'purchase.report_purchasequotation',
        'print_report_name': "'Request for Quotation - %s' % (object.name)",
    },
    'purchase.action_report_purchase_order': {
        'name': 'Purchase Order',
        'report_name': 'purchase.report_purchaseorder',
        'print_report_name': (
            "(object.state in ('draft', 'sent') and "
            "'Request for Quotation - %s' % (object.name) or "
            "'Purchase Order - %s' % (object.name))"
        ),
    },
    'account.account_invoices': {
        'name': 'Invoice PDF',
        'report_name': 'account.report_invoice_with_payments',
        'domain': '[]',
        'is_invoice_report': True,
        'print_report_name': '(object._get_report_base_filename())',
        'attachment': False,
    },
    'stock.action_report_delivery': {
        'name': 'Delivery Slip',
        'report_name': 'stock.report_deliveryslip',
        'print_report_name': (
            "'Delivery Slip - %s - %s' % "
            "(object.partner_id.name or '', object.name)"
        ),
    },
}


def uninstall_hook(env):
    """Restore any report actions still referencing templates of this module."""
    for xmlid, vals in _DEFAULT_REPORT_VALUES.items():
        report = env.ref(xmlid, raise_if_not_found=False)
        if report and (report.report_name or '').startswith('base_advanced_report_templates.'):
            write_vals = dict(vals)
            if xmlid == 'stock.action_report_delivery' and not report.binding_model_id:
                picking_model = env.ref('stock.model_stock_picking', raise_if_not_found=False)
                if picking_model:
                    write_vals['binding_model_id'] = picking_model.id
            report.write(write_vals)
