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
from odoo import api, fields, models

# hints for the records that existed before the hint field: filled only when empty
LEGACY_HINTS = {
    'freight_management_system.product_cargo_general':
        "Mixed or unknown goods. Type the weight and volume yourself. E.g. a mixed load of office items.",
    'freight_management_system.product_cargo_palletized':
        "Goods already stacked on pallets: packaged food, bottled drinks, paper, retail stock.",
    'freight_management_system.product_cargo_dangerous':
        "Any other regulated hazardous good. Put the UN number and class in the line notes.",
    'freight_management_system.product_cargo_perishable':
        "Chilled food kept at 2–8 °C: dairy, meat, ready meals. Needs a reefer.",
    'freight_management_system.package_type_pallet':
        "Standard pallet, 120×100 cm (EUR 120×80), up to ~1,000 kg. Moved by forklift. Most truck loads.",
    'freight_management_system.package_type_carton':
        "Cardboard box carried by hand, up to ~30 kg: parcels, e-commerce orders, small parts.",
    'freight_management_system.package_type_crate':
        "Wooden crate for heavy, fragile or high-value items: machines, glass, export shipments.",
    'freight_management_system.package_type_drum':
        "200 L steel or plastic drum for liquids or powders: oils, chemicals, paints.",
}


class ProductTemplate(models.Model):
    """Mark which products are freight cargo types and which are charges."""
    _inherit = 'product.template'

    freight_use_for = fields.Char(
        string="When to use", translate=True,
        help="Examples of goods for this commodity, shown when choosing cargo lines.")


class StockPackageType(models.Model):
    """Mark which package types are offered on freight cargo lines."""
    _inherit = 'stock.package.type'

    freight_use_for = fields.Char(
        string="When to use", translate=True,
        help="Examples of what is packed this way, shown when choosing cargo lines.")

    @api.model
    def _freight_fill_legacy_hints(self):
        for xmlid, hint in LEGACY_HINTS.items():
            record = self.env.ref(xmlid, raise_if_not_found=False)
            if record and not record.freight_use_for:
                record.freight_use_for = hint
