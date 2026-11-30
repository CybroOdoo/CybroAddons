# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Harshitha AP (Contact : odoo@cybrosys.com)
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
#############################################################################
import base64
import re
import requests
from odoo import api, models, _
from odoo.exceptions import UserError


class ProductTemplate(models.Model):
    """Inherit product.template to add functionality for creating new
    products using UPC."""
    _inherit = "product.template"

    @api.onchange('barcode')
    def _onchange_barcode(self):
        """Onchange method to create a new product by passing the UPC code given
        in the barcode field. The barcode is sent to the UPCitemdb API and the
        response is used to populate product details."""
        if self.barcode and len(str(self.barcode)) in (12, 13):
            domain = [('barcode', '=', self.barcode)]
            if self._origin.id:
                domain.append(('id', '!=', self._origin.id))
            product = self.search(domain, limit=1)
            if product:
                raise UserError(_("Barcode already exists"))

            url = f"https://api.upcitemdb.com/prod/trial/lookup?upc={self.barcode}"
            response = requests.get(url, timeout=10)
            result = response.json()
            if result.get('code') == 'OK' and result.get('items'):
                item = result['items'][0]
                self.name = item.get('title')
                self.description_sale = item.get('description')
                self.list_price = item.get('highest_recorded_price')
                self.default_code = item.get('model')

                if "category" in item:
                    category_str = item.get('category')
                    if not category_str:
                        self.categ_id = self.env['product.category'].search(
                            [('name', '=', 'All')], limit=1
                        )
                    else:
                        parent = False
                        category_names = [
                            c.strip() for c in category_str.split('>') if c.strip()
                        ]
                        for categ_name in category_names:
                            category = self.env['product.category'].search([
                                ('name', '=', categ_name),
                                ('parent_id', '=', parent.id if parent else False),
                            ], limit=1)
                            if not category:
                                category = self.env['product.category'].create({
                                    'name': categ_name,
                                    'parent_id': parent.id if parent else False,
                                })
                            parent = category
                        if parent:
                            self.categ_id = parent
                        else:
                            self.categ_id = self.env['product.category'].search(
                                [('name', '=', 'All')], limit=1
                            )

                if "weight" in item:
                    if not item.get('weight'):
                        self.weight = 0
                    else:
                        matches = re.findall(
                            r"(\d+(?:\.\d+)?)\s*(\w+)", item['weight']
                        )
                        conversion_factors = {
                            'kg': 1, 'g': 0.001, 'mg': 0.000001,
                            'lb': 0.453592, 'lbs': 0.453592,
                            'pound': 0.453592, 'pounds': 0.453592,
                            'oz': 0.0283495, 'ounce': 0.0283495,
                        }
                        product_weight_in_lbs_param = self.env[
                            'ir.config_parameter'
                        ].sudo().get_param('product.weight_in_lbs')
                        if product_weight_in_lbs_param == '1':
                            conversion_factors.update({
                                'lb': 1, 'lbs': 1, 'pound': 1,
                                'pounds': 1, 'oz': 16, 'ounce': 16,
                                'kg': 0.45359237, 'g': 453.59237,
                                'mg': 453592.37,
                            })
                        if matches and matches[0][1].lower() in conversion_factors:
                            self.weight = (
                                float(matches[0][0])
                                * conversion_factors[matches[0][1].lower()]
                            )
                        else:
                            raise UserError(_("Invalid Unit"))

                # Note: currency_id is a computed field in Odoo 18
                # (derived from company_id) and cannot be set directly.
                if "images" in item and item.get('images'):
                    img_url = item['images'][0]
                    img_response = requests.get(img_url, timeout=10)
                    image_content = base64.b64encode(img_response.content)
                    self.image_1920 = image_content.decode('utf-8')
            else:
                raise UserError(_("Invalid UPC"))
