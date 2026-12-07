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
from odoo import models


class BarcodeDataReport(models.AbstractModel):
    """
    Abstract model that provides report data for the custom barcode PDF report.

    This model is registered under the name
    'report.barcode_for_community.barcode_data_report' and supplies the
    QWeb template with barcode data for products, operation types, or
    internal stock locations depending on the mode selected.
    """
    _name = "report.barcode_for_community.barcode_data_report"
    _description = "Custom Barcode Pdf Report"

    def _get_report_values(self, docids, data):
        """
        Prepares and returns the data dictionary for the barcode PDF report.
        """
        model = data.get('mode')
        data = {
            'mode': model,
        }
        if model == 'product.product':
            data['items'] = self.env[model].search_read([('barcode', '!=', False)], ['name', 'barcode'])
        elif model == 'stock.picking.type':
            data['items'] = self.env[model].search_read([('barcode', '!=', False)], ['name', 'barcode'])
        elif model == 'stock.location':
            data['items'] = [{'name': location.complete_name, 'barcode': location.barcode}
                             for location in self.env['stock.location'].search([("usage", "=", "internal")])]
        return data


class BarcodeLocationLabelReport(models.AbstractModel):
    """Barcode labels of the given locations, printed from their form or list."""
    _name = "report.barcode_for_community.barcode_location_label_report"
    _description = "Location Barcode Labels"

    def _get_report_values(self, docids, data=None):
        locations = self.env['stock.location'].browse(docids)
        return {
            'mode': 'stock.location',
            'docs': locations,
            'items': [{'name': location.complete_name, 'barcode': location.barcode} for location in locations],
        }


class BarcodePickingTypeLabelReport(models.AbstractModel):
    """Barcode labels of the given operation types, printed from their form or list."""
    _name = "report.barcode_for_community.barcode_picking_type_label_report"
    _description = "Operation Type Barcode Labels"

    def _get_report_values(self, docids, data=None):
        picking_types = self.env['stock.picking.type'].browse(docids)
        return {
            'mode': 'stock.picking.type',
            'docs': picking_types,
            'items': [{'name': picking_type.display_name, 'barcode': picking_type.barcode}
                      for picking_type in picking_types],
        }
