# -*- coding: utf-8 -*-
#############################################################################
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
#    If not, see <https://www.gnu.org/licenses/>.
#
from odoo import models
from odoo.fields import Domain


class StockMove(models.Model):
    """Customer deliveries reserve only QA-released batches (the split of
    deliveries per storage class is done by pharma_distribution).

    Validation and dispatch refuse any other batch, so reserving a batch in
    quarantine, on hold, rejected or recalled would only block the delivery.
    """
    _inherit = 'stock.move'

    def _pharma_released_only(self):
        self.ensure_one()
        return self.location_dest_id.usage == 'customer' and self.product_id.tracking != 'none'

    # ------------------------------------------------------------------
    # Released batches only; a packed delivery goes on a shipment
    # ------------------------------------------------------------------
    def _action_assign(self, force_qty=False):
        res = super()._action_assign(force_qty=force_qty)
        self.picking_id._pharma_delivery_changed()
        return res

    def _update_reserved_quantity_vals(self, need, location_id, lot_id=None, package_id=None,
                                       owner_id=None, strict=True):
        move = self.with_context(pharma_released_lots_only=self._pharma_released_only())
        return super(StockMove, move)._update_reserved_quantity_vals(
            need, location_id, lot_id=lot_id, package_id=package_id, owner_id=owner_id, strict=strict)

    def _get_available_quantity(self, location_id, lot_id=None, package_id=None, owner_id=None,
                                strict=False, allow_negative=False):
        move = self.with_context(pharma_released_lots_only=self._pharma_released_only())
        return super(StockMove, move)._get_available_quantity(
            location_id, lot_id=lot_id, package_id=package_id, owner_id=owner_id,
            strict=strict, allow_negative=allow_negative)


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    def _get_gather_domain(self, product_id, location_id, lot_id=None, package_id=None,
                           owner_id=None, strict=False):
        domain = super()._get_gather_domain(
            product_id, location_id, lot_id=lot_id, package_id=package_id,
            owner_id=owner_id, strict=strict)
        if self.env.context.get('pharma_released_lots_only'):
            domain &= Domain('lot_id.lot_status', '=', 'released')
        return domain
