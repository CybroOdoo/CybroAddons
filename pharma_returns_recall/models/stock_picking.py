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
#############################################################################
from datetime import date
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.addons.pharmaceutical_base.models.qa_disposition import qa_disposition
from odoo.fields import Command
from odoo.tools import float_compare
from .complaint_stock import (
    DESTRUCTION_METHODS, company_warehouse, is_recall_recovery_move, picking_type,
    recalled_lots, release_location_for_product, transfer_lot,
)


class StockPicking(models.Model):
    """Extends stock.picking with native return QA controls."""
    _inherit = 'stock.picking'

    pharma_in_recall = fields.Boolean(
        string='Under Recall',
        compute='_compute_pharma_in_recall',
        search='_search_pharma_in_recall',
        help='Every batch delivered on this transfer was recalled and sent to disposal.',
    )
    pharma_fully_returned = fields.Boolean(
        string='Fully Returned',
        compute='_compute_pharma_fully_returned',
        search='_search_pharma_fully_returned',
        help='True when all delivered quantities on this outgoing transfer have been returned.',
    )
    pharma_recall_return = fields.Boolean(
        string='Recall Return',
        compute='_compute_pharma_recall_return',
        help='Return of a recalled batch recorded on a recall: the recall decides '
             'this stock (no QA Restock, no sales return deviation).',
    )
    pharma_qa_decision = fields.Selection(
        selection=[
            ('pending', 'Pending QA'),
            ('restock', 'Restocked (Saleable)'),
            ('dispose', 'Moved to Disposal'),
        ],
        string='Pharma QA Disposition',
        default='pending',
        readonly=True,
        index=True,
        tracking=True,
        copy=False,
        help='QA disposition decision for returned pharmaceutical stock.',
    )
    pharma_qa_user_id = fields.Many2one(
        comodel_name='res.users',
        string='QA Decision By',
        readonly=True,
        tracking=True,
        copy=False,
        ondelete='set null',
        help='QA officer who approved restocking or destruction of this return.',
    )
    pharma_qa_decision_date = fields.Datetime(
        string='QA Decision Date',
        readonly=True,
        tracking=True,
        copy=False,
        help='Timestamp when QA recorded the return disposition.',
    )
    pharma_temperature_history_attachment = fields.Binary(
        string='Cold-Chain Logger File',
        attachment=True,
        copy=False,
        help='Temperature history data logger export file for returned cold-chain goods.',
    )
    pharma_temperature_history_filename = fields.Char(
        string='Logger Filename',
        copy=False,
        help='Filename of the uploaded cold-chain logger data.',
    )
    pharma_credit_note_id = fields.Many2one(
        comodel_name='account.move',
        string='Credit Note',
        readonly=True,
        copy=False,
        ondelete='set null',
        help='Credit note issued to the customer for the returned quantities.',
    )
    pharma_return_type = fields.Selection(
        selection=[
            ('damaged', 'Damaged in Transit'),
            ('near_expiry', 'Near Expiry / Expired'),
            ('complaint', 'Quality Complaint'),
            ('other', 'Other'),
        ],
        string='Return Type',
        index=True,
        tracking=True,
        copy=False,
        help='Primary pharmaceutical category explaining why goods were returned.',
    )
    pharma_return_reason = fields.Text(
        string='Return Reason',
        tracking=True,
        copy=False,
        help='Detailed customer or transit reason for returning the product.',
    )
    pharma_deviation_id = fields.Many2one(
        comodel_name='pharma.deviation',
        string='Linked Deviation',
        readonly=True,
        copy=False,
        ondelete='set null',
        tracking=True,
        help='Quality deviation automatically opened when this return was validated.',
    )
    pharma_destroyed = fields.Boolean(
        string='Destroyed',
        readonly=True,
        copy=False,
        tracking=True,
        help='True once the rejected return stock has been destroyed to Inventory Loss.',
    )
    pharma_destruction_date = fields.Date(
        string='Destruction Date',
        readonly=True,
        copy=False,
        tracking=True,
    )
    pharma_destruction_method = fields.Selection(
        selection=DESTRUCTION_METHODS,
        string='Destruction Method',
        readonly=True,
        copy=False,
        tracking=True,
    )
    pharma_destruction_witness_id = fields.Many2one(
        comodel_name='res.users',
        string='Destruction Witness',
        readonly=True,
        copy=False,
        tracking=True,
    )
    pharma_destruction_certificate = fields.Binary(
        string='Destruction Certificate',
        attachment=True,
        readonly=True,
        copy=False,
    )
    pharma_destruction_certificate_filename = fields.Char(
        string='Destruction Certificate Filename',
        readonly=True,
        copy=False,
    )
    pharma_destruction_picking_ids = fields.Many2many(
        comodel_name='stock.picking',
        relation='pharma_picking_destruction_rel',
        column1='picking_id',
        column2='destruction_picking_id',
        string='Destruction Transfers',
        readonly=True,
        copy=False,
    )
    pharma_destruction_picking_count = fields.Integer(
        string='Destruction Transfers Count',
        compute='_compute_pharma_destruction_picking_count',
    )

    def _get_returns_quarantine_location(self):
        """Return or auto-create the designated Returns Quarantine stock location."""
        self.ensure_one()
        loc = self.company_id.pharma_returns_quarantine_location_id
        if not loc:
            loc = self.env['stock.location'].sudo().search([
                ('company_id', 'in', [self.company_id.id, False]),
                ('usage', '=', 'internal'),
                ('name', 'ilike', 'Quarantine'),
            ], limit=1)
        if not loc:
            warehouse = self.picking_type_id.warehouse_id or self.env['stock.warehouse'].sudo().search(
                [('company_id', '=', self.company_id.id)], limit=1
            )
            loc = self.env['stock.location'].sudo().create({
                'name': 'Returns Quarantine',
                'usage': 'internal',
                'location_id': warehouse.view_location_id.id if warehouse else False,
                'company_id': self.company_id.id,
            })
            self.company_id.sudo().pharma_returns_quarantine_location_id = loc
        return loc

    def _get_saleable_stock_location(self):
        """Return the standard saleable warehouse stock location."""
        self.ensure_one()
        warehouse = self.picking_type_id.warehouse_id or self.env['stock.warehouse'].search(
            [('company_id', '=', self.company_id.id)], limit=1
        )
        if warehouse and warehouse.lot_stock_id:
            return warehouse.lot_stock_id
        return self.env['stock.location'].search([
            ('company_id', '=', self.company_id.id),
            ('usage', '=', 'internal'),
            ('name', 'ilike', 'Stock'),
        ], limit=1)

    def _get_release_destination_location(self, product):
        """Return the release destination for ``product`` (matching its Storage Class,
        or falling back to the standard saleable warehouse stock location)."""
        self.ensure_one()
        warehouse = self.picking_type_id.warehouse_id or self.env['stock.warehouse'].search(
            [('company_id', '=', self.company_id.id)], limit=1
        )
        if warehouse:
            return release_location_for_product(self.env, product, warehouse)
        return self._get_saleable_stock_location()

    def _prepare_return_picking_default_values(self):
        """Route native outgoing returns to the Returns Quarantine location when configured."""
        vals = super()._prepare_return_picking_default_values()
        if self.picking_type_id.code == 'outgoing':
            quarantine_loc = self._get_returns_quarantine_location()
            if quarantine_loc:
                vals['location_dest_id'] = quarantine_loc.id
        return vals

    def _pharma_is_sales_return(self):
        """True only for customer (sales) returns (incoming from a customer location)."""
        self.ensure_one()
        return bool(
            self.return_id
            and self.picking_type_code == 'incoming'
            and self.location_id.usage == 'customer'
        )

    def _pharma_return_to_quarantine(self):
        """Return True if this picking is a sales return landing in Returns Quarantine."""
        quarantine = self.company_id.pharma_returns_quarantine_location_id
        return bool(self._pharma_is_sales_return() and quarantine
                    and self.location_dest_id._child_of(quarantine))

    def _check_pharma_qa_role(self, error_msg):
        """Ensure the current user belongs to the QA role."""
        if not (self.env.user.has_group('pharmaceutical_base.group_pharma_role_qa') or self.env.su):
            raise AccessError(error_msg)

    def _check_cold_chain_temperature_history(self):
        """Verify temperature logger attachment for cold-chain returned products."""
        self.ensure_one()
        for move in self.move_ids:
            # Cold chain = the product's Storage Class is a cold-chain class;
            # every product has a class (Ambient too), so having one is not enough.
            storage_class = move.product_id.storage_category_id
            is_cold = (
                storage_class.pharma_cold_chain if storage_class
                else 'cold' in (move.product_id.name or '').lower()
            )
            if is_cold and not self.pharma_temperature_history_attachment:
                raise ValidationError(self.env._(
                    "Cold-Chain Compliance: Product '%s' requires temperature logger "
                    "history to be attached before QA decision.",
                    move.product_id.display_name,
                ))

    def action_pharma_qa_restock(self):
        """QA Decision: Restock returned goods from Quarantine to Saleable Stock."""
        self.ensure_one()
        self._check_pharma_qa_role(
            self.env._("Only QA can authorize restocking of returned pharmaceutical goods.")
        )
        if not self._pharma_is_sales_return() or self.state != 'done':
            raise UserError(self.env._("QA restock applies only to completed return transfers."))
        if self.pharma_recall_return:
            raise UserError(self.env._(
                "Return %s belongs to a recall: the recall's QA decision handles this stock.",
                self.name))
        if self.pharma_qa_decision and self.pharma_qa_decision != 'pending':
            raise UserError(self.env._(
                "A QA disposition decision has already been recorded for this return."
            ))
        self._check_cold_chain_temperature_history()

        threshold_days = self.company_id.pharma_near_expiry_return_days or 90
        today = date.today()
        for sml in self.move_line_ids:
            lot = sml.lot_id.sudo() if sml.lot_id else False
            if lot and lot.lot_status in ('recalled', 'rejected'):
                raise ValidationError(self.env._(
                    "QA Quality Gate: Batch %(lot)s has status '%(status)s' and cannot be restocked.",
                    lot=lot.name, status=lot.lot_status,
                ))
            if lot and lot.expiry_date:
                remaining_days = (lot.expiry_date - today).days
                if remaining_days < threshold_days:
                    raise ValidationError(self.env._(
                        "QA Quality Gate: Batch %(lot)s has only %(remaining)d days remaining before expiry "
                        "(below threshold of %(threshold)d days). Restocking rejected — product must "
                        "be destroyed.",
                        lot=lot.name, remaining=remaining_days, threshold=threshold_days,
                    ))

        quarantine_loc = self.location_dest_id
        moves_by_dest = {}
        for move in self.move_ids.filtered(lambda m: m.quantity > 0):
            dest_loc = self._get_release_destination_location(move.product_id)
            if quarantine_loc and dest_loc and quarantine_loc != dest_loc:
                moves_by_dest.setdefault(dest_loc, self.env['stock.move'])
                moves_by_dest[dest_loc] |= move

        if moves_by_dest:
            # A one-step warehouse keeps its internal type archived.
            PickingType = self.env['stock.picking.type'].sudo().with_context(active_test=False)
            int_picking_type = PickingType.search([
                ('code', '=', 'internal'), ('company_id', '=', self.company_id.id),
            ], order='active desc, sequence, id', limit=1)
            if not int_picking_type:
                raise UserError(self.env._(
                    "No internal transfer type exists for %s.", self.company_id.name))
            for dest_loc, moves in moves_by_dest.items():
                qty_by_product = {}
                for move in moves:
                    prod = move.product_id
                    qty_by_product[prod] = qty_by_product.get(prod, 0.0) + move.product_uom._compute_quantity(
                        move.quantity, prod.uom_id
                    )
                move_vals = [(0, 0, {
                    'product_id': prod.id,
                    'product_uom_qty': qty,
                    'product_uom': prod.uom_id.id,
                    'location_id': quarantine_loc.id,
                    'location_dest_id': dest_loc.id,
                    'company_id': self.company_id.id,
                }) for prod, qty in qty_by_product.items()]
                transfer = self.env['stock.picking'].sudo().create({
                    'picking_type_id': int_picking_type.id,
                    'location_id': quarantine_loc.id,
                    'location_dest_id': dest_loc.id,
                    'company_id': self.company_id.id,
                    'origin': self.env._("QA Restock: %s", self.name),
                    'move_ids': move_vals,
                })
                transfer.sudo().action_confirm()
                for m in transfer.move_ids:
                    src_smls = self.move_line_ids.filtered(
                        lambda line: line.product_id == m.product_id and line.quantity > 0
                    )
                    m.move_line_ids.unlink()
                    if src_smls:
                        for src_sml in src_smls:
                            sml_qty = src_sml.product_uom_id._compute_quantity(
                                src_sml.quantity, m.product_id.uom_id
                            )
                            pkg = src_sml.result_package_id or src_sml.package_id
                            self.env['stock.move.line'].sudo().create({
                                'move_id': m.id,
                                'picking_id': transfer.id,
                                'product_id': m.product_id.id,
                                'product_uom_id': m.product_id.uom_id.id,
                                'lot_id': src_sml.lot_id.id if src_sml.lot_id else False,
                                'package_id': pkg.id if pkg else False,
                                'result_package_id': pkg.id if pkg else False,
                                'owner_id': src_sml.owner_id.id if src_sml.owner_id else False,
                                'quantity': sml_qty,
                                'picked': True,
                                'location_id': quarantine_loc.id,
                                'location_dest_id': dest_loc.id,
                                'company_id': self.company_id.id,
                            })
                    else:
                        self.env['stock.move.line'].sudo().create({
                            'move_id': m.id,
                            'picking_id': transfer.id,
                            'product_id': m.product_id.id,
                            'product_uom_id': m.product_id.uom_id.id,
                            'lot_id': False,
                            'quantity': m.product_uom_qty,
                            'picked': True,
                            'location_id': quarantine_loc.id,
                            'location_dest_id': dest_loc.id,
                            'company_id': self.company_id.id,
                        })
                    m.picked = True
                with qa_disposition():
                    transfer.sudo().with_context(pharma_qa_disposition=True)._action_done()

        self.write({
            'pharma_qa_decision': 'restock',
            'pharma_qa_user_id': self.env.user.id,
            'pharma_qa_decision_date': fields.Datetime.now(),
        })
        dest_names = ', '.join(loc.display_name for loc in moves_by_dest) if moves_by_dest else ''
        self.message_post(body=self.env._(
            "QA Decision: Returned stock restocked to saleable inventory%(dest)s by %(user)s.",
            dest=f" ({dest_names})" if dest_names else '',
            user=self.env.user.name,
        ))

    def _pharma_dispose_returned_stock(self):
        """QA Reject (sales return deviation): what the return still holds in
        quarantine goes to the warehouse Disposal location."""
        for picking in self:
            if not picking._pharma_is_sales_return() or picking.state != 'done':
                raise UserError(self.env._("Disposal applies only to completed return transfers."))
            if picking.pharma_qa_decision != 'pending':
                raise UserError(self.env._("QA has already decided on return %s.", picking.name))
            warehouse = company_warehouse(self.env, picking.company_id, picking)
            disposal = warehouse.sudo()._get_or_create_dispose_location()
            int_type = picking_type(self.env, warehouse, 'internal')
            Quant = self.env['stock.quant'].sudo()
            for line in picking.move_line_ids.filtered(lambda entry: entry.quantity and entry.lot_id):
                # Unreserve any open moves holding this lot in quarantine so
                # reserved stock is not left behind when disposing the return.
                reserving = self.env['stock.move.line'].sudo().search([
                    ('lot_id', '=', line.lot_id.id),
                    ('location_id', '=', line.location_dest_id.id),
                    ('state', 'not in', ('done', 'cancel')),
                    ('move_id', '!=', False),
                ]).move_id
                if reserving:
                    reserving._do_unreserve()
                # Only what is still in quarantine (part may have left already).
                pkg = line.result_package_id or line.package_id
                owner = line.owner_id
                on_hand = Quant._get_available_quantity(
                    line.product_id, line.location_dest_id, lot_id=line.lot_id,
                    package_id=pkg, owner_id=owner, strict=True,
                )
                exact_match = on_hand > 0
                if not exact_match:
                    loc_quants = Quant.search([
                        ('product_id', '=', line.product_id.id),
                        ('lot_id', '=', line.lot_id.id),
                        ('location_id', '=', line.location_dest_id.id),
                        ('quantity', '>', 0),
                    ])
                    on_hand = sum(max(0.0, q.quantity - q.reserved_quantity) for q in loc_quants)
                quantity = min(line.product_uom_id._compute_quantity(line.quantity, line.product_id.uom_id),
                               max(0.0, on_hand))
                if quantity > 0:
                    transfer_lot(
                        self.env, line.lot_id, quantity, line.location_dest_id,
                        disposal, int_type, self.env._("QA Reject: %s", picking.name),
                        package=pkg if exact_match else None,
                        owner=owner if exact_match else None,
                    )
                if reserving:
                    reserving.filtered(
                        lambda m: m.state in ('confirmed', 'partially_available')
                    )._action_assign()
            picking.write({
                'pharma_qa_decision': 'dispose',
                'pharma_qa_user_id': self.env.user.id,
                'pharma_qa_decision_date': fields.Datetime.now(),
            })
            picking.message_post(body=self.env._(
                "QA Decision: returned stock moved to %(location)s by %(user)s.",
                location=disposal.display_name, user=self.env.user.name))

    @api.depends('pharma_destruction_picking_ids')
    def _compute_pharma_destruction_picking_count(self):
        """Compute the number of destruction pickings linked to this return."""
        for picking in self:
            picking.pharma_destruction_picking_count = len(picking.pharma_destruction_picking_ids)

    def action_view_pharma_destruction_pickings(self):
        """Open the destruction transfer(s) created for this return."""
        self.ensure_one()
        pickings = self.pharma_destruction_picking_ids
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Destruction Transfers'),
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', pickings.ids)],
        }
        if len(pickings) == 1:
            action.update({'view_mode': 'form', 'res_id': pickings.id})
        return action

    def action_open_destruction_wizard(self):
        """Open the Destruction wizard pre-populated with disposed lots from this return."""
        self.ensure_one()
        self._check_pharma_qa_role(self.env._(
            "Only QA can initiate controlled pharmaceutical destruction."
        ))
        if not self._pharma_is_sales_return() or self.pharma_qa_decision != 'dispose':
            raise UserError(self.env._(
                "Destruction applies only to rejected sales return transfers."
            ))
        if self.pharma_destroyed:
            raise UserError(self.env._(
                "Return %s has already been destroyed.", self.name
            ))
        warehouse = company_warehouse(self.env, self.company_id, self)
        disposal = warehouse.sudo()._get_or_create_dispose_location()
        Quant = self.env['stock.quant'].sudo()
        qty_by_lot = {}
        for line in self.move_line_ids.filtered(lambda entry: entry.quantity and entry.lot_id):
            qty = line.product_uom_id._compute_quantity(line.quantity, line.product_id.uom_id)
            qty_by_lot[line.lot_id] = qty_by_lot.get(line.lot_id, 0.0) + qty
        wizard_lines = []
        for lot, returned_qty in qty_by_lot.items():
            disposal_quants = Quant.search([
                ('product_id', '=', lot.product_id.id),
                ('lot_id', '=', lot.id),
                ('location_id', '=', disposal.id),
                ('quantity', '>', 0),
            ])
            on_hand = sum(max(0.0, q.quantity - q.reserved_quantity) for q in disposal_quants)
            avail = min(returned_qty, max(0.0, on_hand))
            if avail > 0:
                wizard_lines.append((0, 0, {
                    'product_id': lot.product_id.id,
                    'lot_id': lot.id,
                    'location_id': disposal.id,
                    'available_qty': avail,
                    'quantity': avail,
                }))
        if not wizard_lines:
            raise UserError(self.env._(
                "No disposed stock of return %(picking)s remains available in %(location)s.",
                picking=self.name, location=disposal.display_name,
            ))
        wizard = self.env['pharma.destruction.wizard'].create({
            'picking_id': self.id,
            'company_id': self.company_id.id,
            'line_ids': wizard_lines,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Controlled Destruction'),
            'res_model': 'pharma.destruction.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _pharma_create_credit_note(self):
        """A customer return of invoiced goods is credited: one credit note
        per return, for the returned quantities at the order price."""
        AccountMove = self.env['account.move'].sudo()
        for picking in self:
            if picking.pharma_credit_note_id or picking.state != 'done' \
                    or picking.return_id.picking_type_code != 'outgoing':
                continue
            lines = []
            for move in picking.move_ids.filtered(
                lambda m: m.sale_line_id and m.quantity and (m.to_refund if 'to_refund' in m._fields else True)
            ):
                sale_line = move.sale_line_id
                quantity = min(
                    move.product_uom._compute_quantity(move.quantity, sale_line.product_uom_id),
                    sale_line.qty_invoiced)
                if quantity > 0:
                    lines.append(Command.create(sale_line._prepare_invoice_line(quantity=quantity)))
            if not lines:
                continue
            order = picking.move_ids.sale_line_id.order_id[:1]
            vals = order.with_company(order.company_id)._prepare_invoice()
            vals.update({
                'move_type': 'out_refund',
                'invoice_origin': '%s, %s' % (order.name, picking.name),
                'ref': self.env._('Return %s', picking.name),
                'invoice_line_ids': lines,
            })
            refund = AccountMove.with_company(order.company_id).create(vals)
            picking.pharma_credit_note_id = refund
            picking.message_post(body=self.env._(
                "Credit note %s created for the returned goods.", refund.display_name))

    def _compute_pharma_recall_return(self):
        """Compute whether this picking is linked as a return picking on a recall."""
        linked = self.env['pharma.recall'].sudo().search(
            [('return_picking_ids', 'in', self.ids)]).return_picking_ids if self.ids else self.browse()
        for picking in self:
            picking.pharma_recall_return = picking in linked

    @api.model
    def _get_fully_returned_picking_ids(self, picking_ids=None):
        """Return IDs of done outgoing pickings whose done returns cover all delivered qty."""
        Picking = self.env['stock.picking'].sudo()
        domain = [('picking_type_id.code', '=', 'outgoing'), ('state', '=', 'done')]
        if picking_ids is not None:
            domain.append(('id', 'in', picking_ids))
        outgoing = Picking.search(domain)
        if not outgoing:
            return []
        done_returns = Picking.search([
            ('return_id', 'in', outgoing.ids),
            ('state', '=', 'done'),
        ])
        if not done_returns:
            return []
        ret_by_origin = {}
        for ret in done_returns:
            qty = sum(
                m.product_uom._compute_quantity(m.quantity, m.product_id.uom_id)
                for m in ret.move_ids.filtered(lambda m: m.state == 'done')
            )
            ret_by_origin[ret.return_id.id] = ret_by_origin.get(ret.return_id.id, 0.0) + qty
        fully_returned = []
        for pick in outgoing.filtered(lambda p: p.id in ret_by_origin):
            delivered = sum(
                m.product_uom._compute_quantity(m.quantity, m.product_id.uom_id)
                for m in pick.move_ids.filtered(lambda m: m.state == 'done')
            )
            if delivered > 0.0 and float_compare(ret_by_origin[pick.id], delivered, precision_digits=4) >= 0:
                fully_returned.append(pick.id)
        return fully_returned

    @api.depends('state', 'move_ids.quantity', 'move_ids.state')
    def _compute_pharma_fully_returned(self):
        """Determine whether all delivered quantities have been returned."""
        fully_ids = set(self._get_fully_returned_picking_ids(self.ids)) if self.ids else set()
        for rec in self:
            rec.pharma_fully_returned = rec.id in fully_ids

    def _search_pharma_fully_returned(self, operator, value):
        """Search pickings by whether they have been completely returned."""
        if operator not in ('=', '!='):
            raise NotImplementedError(self.env._("Unsupported operator for pharma_fully_returned search."))
        fully_ids = self._get_fully_returned_picking_ids()
        want_returned = (operator == '=' and bool(value)) or (operator == '!=' and not bool(value))
        return [('id', 'in' if want_returned else 'not in', fully_ids)]

    def _pharma_recalled_pickings(self):
        """Done deliveries whose every batch was recalled and sent to disposal."""
        lots = recalled_lots(self.env)
        if not lots:
            return self.browse()
        candidates = self.env['stock.move.line'].sudo().search([
            ('lot_id', 'in', lots.ids), ('state', '=', 'done'),
            ('location_dest_id.usage', '=', 'customer')]).picking_id
        return candidates.filtered(
            lambda p: p.move_line_ids.lot_id and not (p.move_line_ids.lot_id - lots))

    def _compute_pharma_in_recall(self):
        """Compute whether this picking contains lots currently under an active recall."""
        recalled = self._pharma_recalled_pickings()
        for picking in self:
            picking.pharma_in_recall = picking in recalled

    def _search_pharma_in_recall(self, operator, value):
        """Search domain helper for the pharma_in_recall boolean field."""
        if operator not in ('=', '!=') or not isinstance(value, bool):
            return NotImplemented
        ids = self._pharma_recalled_pickings().ids
        positive = (operator == '=') == value
        return [('id', 'in' if positive else 'not in', ids)]

    def _action_done(self):
        """Record recall recovery quantities after a picking is marked done."""
        result = super()._action_done()
        self.filtered(lambda p: p.state == 'done')._pharma_record_recall_recovery()
        return result

    def _pharma_record_recall_recovery(self):
        """Recalled batches coming back from a customer are recovered on
        the customer's line of every recall still in progress (not the
        recall's own transfer of the quantity already recovered)."""
        if is_recall_recovery_move():
            return
        lines = self.move_line_ids.filtered(
            lambda entry: entry.quantity and entry.lot_id.lot_status == 'recalled'
            and entry.location_id.usage == 'customer' and entry.location_dest_id.usage == 'internal')
        if not lines:
            return
        recall_lines = self.env['pharma.recall.customer'].sudo().search([
            ('lot_id', 'in', lines.lot_id.ids),
            ('recall_id.state', 'in', ('initiated', 'recovery')),
        ])
        for line in lines:
            partner = line.picking_id.partner_id
            if not partner:
                continue
            targets = recall_lines.filtered(
                lambda r: r.lot_id == line.lot_id
                and r.partner_id == partner)
            quantity = line.product_uom_id._compute_quantity(line.quantity, line.product_id.uom_id)
            for target in targets:
                # A quantity already entered as recovered is not counted twice.
                returned = target.returned_qty + quantity
                target.write({
                    'returned_qty': returned,
                    'recovered_qty': max(target.recovered_qty, returned),
                })
                if not target.recall_id.recover_stock:
                    target.recall_id.recover_stock = True
                target.recall_id.return_picking_ids = [(4, line.picking_id.id)]
                target.recall_id.message_post(body=self.env._(
                    "%(qty)s of batch %(lot)s recovered from %(partner)s (%(picking)s).",
                    qty=quantity, lot=line.lot_id.name,
                    partner=target.partner_id.display_name, picking=line.picking_id.name))

    def action_view_pharma_credit_note(self):
        """Open the credit note form view linked to this return picking."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Credit Note'),
            'res_model': 'account.move',
            'res_id': self.pharma_credit_note_id.id,
            'view_mode': 'form',
        }

    def action_view_pharma_deviation(self):
        """Open the quality deviation linked to this return picking."""
        self.ensure_one()
        if not self.pharma_deviation_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Quality Deviation'),
            'res_model': 'pharma.deviation',
            'res_id': self.pharma_deviation_id.id,
            'view_mode': 'form',
        }

    def _create_return_deviation(self):
        """Create and link a Quality Deviation for a validated return picking."""
        classification_map = {
            'damaged': 'major',
            'complaint': 'major',
            'near_expiry': 'major',
            'other': 'minor',
        }
        type_labels = dict(self._fields['pharma_return_type'].selection)
        for picking in self:
            if not picking._pharma_is_sales_return() or picking.state != 'done' or picking.pharma_deviation_id \
                    or picking.pharma_recall_return:
                continue
            lot = picking.move_line_ids.mapped('lot_id')[:1]
            type_label = type_labels.get(picking.pharma_return_type, picking.pharma_return_type)
            deviation = self.env['pharma.deviation'].sudo().create({
                'stage': 'sales_return',
                'classification': classification_map.get(picking.pharma_return_type, 'minor'),
                'lot_id': lot.id if lot else False,
                'description': self.env._(
                    "Sales Return %(picking)s (%(type)s): %(reason)s",
                    picking=picking.name,
                    type=type_label or 'Return',
                    reason=picking.pharma_return_reason or '',
                ),
            })
            picking.pharma_deviation_id = deviation
            picking.message_post(body=self.env._(
                "Quality Deviation %s automatically opened for validated return.",
                deviation.name,
            ))

    def button_validate(self):
        """Require return type/reason via wizard and log a deviation upon validation."""
        missing_reason_pickings = self.filtered(
            lambda p: p._pharma_is_sales_return()
            and (
                not p.pharma_return_type
                or not (p.pharma_return_reason and p.pharma_return_reason.strip())
            )
        )
        if missing_reason_pickings:
            first = missing_reason_pickings[0]
            return {
                'name': self.env._('Return Reason Required'),
                'type': 'ir.actions.act_window',
                'res_model': 'pharma.return.reason.wizard',
                'view_mode': 'form',
                'target': 'new',
                'context': {
                    'default_picking_ids': missing_reason_pickings.ids,
                    'default_pharma_return_type': first.pharma_return_type or False,
                    'default_pharma_return_reason': first.pharma_return_reason or False,
                },
            }
        res = super().button_validate()
        returns = self.filtered(lambda p: p._pharma_is_sales_return() and p.state == 'done')
        returns.filtered(lambda p: not p.pharma_deviation_id)._create_return_deviation()
        returns._pharma_create_credit_note()
        return res

