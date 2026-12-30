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
"""Stock moves made by a complaint or a recall, by cause of the complaint."""
from contextlib import contextmanager
from contextvars import ContextVar

from odoo.exceptions import UserError
from odoo.addons.pharmaceutical_base.models.qa_disposition import qa_disposition

RECALL_CAUSES = [
    ('manufacturing_defect', 'Manufacturing Defect'),
    ('other', 'Other'),
]
RETENTION_VERDICTS = [
    ('genuine', 'Genuine Defect'),
    ('not_genuine', 'Not Genuine'),
]
DESTRUCTION_METHODS = [
    ('incineration', 'Incineration'),
    ('chemical_inactivation', 'Chemical Inactivation'),
    ('autoclaving', 'Autoclaving'),
    ('encapsulation', 'Encapsulation'),
    ('other', 'Other'),
]
# Recalls whose stock went to Disposal: closed with the deviation's Reject
# (released or not genuine recalls do not count).
DISPOSED_RECALL_DOMAIN = [('recall_id.state', '=', 'closed'),
                          ('recall_id.deviation_id.disposition', '=', 'reject')]

_INTERNAL_WRITE = ContextVar('pharma_returns_recall_complaint_write', default=False)


@contextmanager
def internal_write():
    """Fields set only by the complaint/recall workflow may be written."""
    token = _INTERNAL_WRITE.set(True)
    try:
        yield
    finally:
        _INTERNAL_WRITE.reset(token)


def is_internal_write():
    """Return True when inside an internal recall/complaint write context."""
    return _INTERNAL_WRITE.get()


# The recall's own transfer of a quantity already counted as recovered: not
# recorded again as a customer return (server-only, not a context key).
_RECOVERY_MOVE = ContextVar('pharma_returns_recall_recovery_move', default=False)


@contextmanager
def recall_recovery_move():
    token = _RECOVERY_MOVE.set(True)
    try:
        yield
    finally:
        _RECOVERY_MOVE.reset(token)


def is_recall_recovery_move():
    return _RECOVERY_MOVE.get()


def company_warehouse(env, company, picking=None):
    """Warehouse of the delivery, else the company's first warehouse."""
    warehouse = picking.picking_type_id.warehouse_id if picking else env['stock.warehouse']
    return warehouse or env['stock.warehouse'].sudo().search(
        [('company_id', '=', company.id)], limit=1)


def picking_type(env, warehouse, code):
    """Receipt / internal type of the warehouse (an archived internal type
    of a one-step warehouse still records the move)."""
    PickingType = env['stock.picking.type'].sudo().with_context(active_test=False)
    ptype = PickingType.search([
        ('code', '=', code), ('warehouse_id', '=', warehouse.id),
    ], order='active desc, sequence, id', limit=1) or PickingType.search([
        ('code', '=', code), ('company_id', '=', warehouse.company_id.id),
    ], order='active desc, sequence, id', limit=1)
    if not ptype:
        raise UserError(env._("No %(code)s operation type exists for %(company)s.",
                              code=code, company=warehouse.company_id.name))
    return ptype


def transfer_lot(env, lot, quantity, source, dest, ptype, origin, partner=None, package=None, owner=None):
    """Validated transfer of ``quantity`` of ``lot`` from ``source`` to ``dest``."""
    product = lot.product_id
    company = ptype.company_id or env.company
    picking = env['stock.picking'].sudo().create({
        'picking_type_id': ptype.id,
        'partner_id': partner.id if partner else False,
        'location_id': source.id,
        'location_dest_id': dest.id,
        'company_id': company.id,
        'origin': origin,
        'move_ids': [(0, 0, {
            'product_id': product.id,
            'product_uom_qty': quantity,
            'product_uom': product.uom_id.id,
            'location_id': source.id,
            'location_dest_id': dest.id,
            'company_id': company.id,
        })],
    })
    picking.action_confirm()
    move = picking.move_ids
    move.move_line_ids.unlink()
    uom = product.uom_id
    ml_vals = []
    remaining = quantity
    if source.usage == 'internal':
        quant_domain = [
            ('product_id', '=', product.id),
            ('lot_id', '=', lot.id),
            ('location_id', '=', source.id),
            ('quantity', '>', 0),
        ]
        if package is not None:
            quant_domain.append(('package_id', '=', package.id if package else False))
        if owner is not None:
            quant_domain.append(('owner_id', '=', owner.id if owner else False))
        quants = env['stock.quant'].sudo().search(quant_domain, order='in_date, id')
        for quant in quants:
            if uom.compare(remaining, 0.0) <= 0:
                break
            take_qty = min(remaining, quant.quantity)
            if uom.compare(take_qty, 0.0) <= 0:
                continue
            pkg = quant.package_id
            result_pkg_id = pkg.id if (pkg and uom.compare(take_qty, quant.quantity) == 0) else False
            ml_vals.append({
                'move_id': move.id,
                'picking_id': picking.id,
                'product_id': product.id,
                'product_uom_id': uom.id,
                'lot_id': lot.id,
                'package_id': pkg.id if pkg else False,
                'result_package_id': result_pkg_id,
                'owner_id': quant.owner_id.id if quant.owner_id else False,
                'quantity': take_qty,
                'picked': True,
                'location_id': source.id,
                'location_dest_id': dest.id,
                'company_id': company.id,
            })
            remaining -= take_qty
    if uom.compare(remaining, 0.0) > 0:
        ml_vals.append({
            'move_id': move.id,
            'picking_id': picking.id,
            'product_id': product.id,
            'product_uom_id': uom.id,
            'lot_id': lot.id,
            'quantity': remaining,
            'picked': True,
            'location_id': source.id,
            'location_dest_id': dest.id,
            'company_id': company.id,
        })
    if ml_vals:
        env['stock.move.line'].sudo().create(ml_vals)
    move.picked = True
    with qa_disposition():
        picking.with_context(pharma_qa_disposition=True)._action_done()
    return picking


def return_lot_from_deliveries(env, lot, partner, quantity, dest, in_type, origin):
    """Receive ``quantity`` of ``lot`` from ``partner`` as real return pickings
    of the original deliveries (landing in ``dest``), falling back to
    ``transfer_lot`` for any remainder with no unreturned delivery.
    Returns ``(return_pickings, all_created_pickings)``."""
    product = lot.product_id
    prod_uom = product.uom_id
    return_pickings = env['stock.picking']
    all_pickings = env['stock.picking']
    left = quantity

    if partner:
        out_smls = env['stock.move.line'].sudo().search([
            ('lot_id', '=', lot.id),
            ('state', '=', 'done'),
            ('location_dest_id.usage', '=', 'customer'),
            ('location_id.usage', '!=', 'customer'),
            ('picking_id.partner_id', '=', partner.id),
        ], order='date desc, id desc')
        deliveries = env['stock.picking']
        for sml in out_smls:
            if sml.picking_id and sml.picking_id not in deliveries:
                deliveries |= sml.picking_id
        for delivery in deliveries:
            if left <= 0:
                break
            delivered = sum(
                sml.product_uom_id._compute_quantity(sml.quantity, prod_uom)
                for sml in delivery.move_line_ids
                if sml.lot_id == lot and sml.state == 'done'
            )
            already_returned = sum(
                sml.product_uom_id._compute_quantity(sml.quantity, prod_uom)
                for r in delivery.return_ids.filtered(lambda p: p.state == 'done')
                for sml in r.move_line_ids
                if sml.lot_id == lot and sml.state == 'done'
            )
            avail = max(0.0, delivered - already_returned)
            take = min(left, avail)
            if take <= 0:
                continue
            ret = delivery.sudo()._create_return()
            other_moves = ret.move_ids.filtered(lambda m: m.product_id != product)
            if other_moves:
                other_moves.unlink()
            if not ret.move_ids:
                ret.unlink()
                continue
            ret.write({'location_dest_id': dest.id, 'origin': origin})
            lot_moves = ret.move_ids.filtered(
                lambda m: lot in m.origin_returned_move_id.move_line_ids.lot_id
            )
            if lot_moves:
                (ret.move_ids - lot_moves).unlink()
            move_alloc = []
            rem = take
            for m in ret.move_ids:
                if rem <= 0:
                    m.unlink()
                    continue
                orig_move = m.origin_returned_move_id
                orig_smls = orig_move.move_line_ids.filtered(
                    lambda line: line.lot_id == lot and line.state == 'done'
                )
                m_cap = orig_move.product_uom._compute_quantity(orig_move.quantity, prod_uom)
                if orig_smls:
                    lot_cap = sum(
                        line.product_uom_id._compute_quantity(line.quantity, prod_uom) for line in orig_smls
                    )
                    orig_returned = sum(
                        line.product_uom_id._compute_quantity(line.quantity, prod_uom)
                        for rm in orig_move.returned_move_ids
                        if rm.state == 'done'
                        for line in rm.move_line_ids
                        if line.lot_id == lot and line.state == 'done'
                    )
                    m_cap = min(m_cap, max(0.0, lot_cap - orig_returned))
                if m_cap <= 0:
                    m.unlink()
                    continue
                m_take = min(rem, m_cap)
                move_vals = {
                    'location_dest_id': dest.id,
                    'product_uom': prod_uom.id,
                    'product_uom_qty': m_take,
                }
                if 'to_refund' in m._fields:
                    move_vals['to_refund'] = True
                m.write(move_vals)
                move_alloc.append((m, m_take))
                rem -= m_take
            if not move_alloc:
                ret.unlink()
                continue
            ret.move_ids.filtered(lambda m: m.state == 'draft')._action_confirm(merge=False)
            for m, m_take in move_alloc:
                m.move_line_ids.unlink()
                # Take the goods out of the package they were delivered in
                # (keep the package when all of it comes back).
                pkg = m.origin_returned_move_id.move_line_ids.filtered(
                    lambda line: line.lot_id == lot and line.state == 'done').result_package_id[:1]
                pkg_qty = sum(env['stock.quant'].sudo().search([
                    ('package_id', '=', pkg.id), ('lot_id', '=', lot.id),
                    ('location_id', '=', m.location_id.id)]).mapped('quantity')) if pkg else 0.0
                if pkg and prod_uom.compare(pkg_qty, m_take) < 0:
                    pkg = env['stock.package']
                env['stock.move.line'].sudo().create({
                    'package_id': pkg.id,
                    'result_package_id': pkg.id if pkg and prod_uom.compare(pkg_qty, m_take) == 0 else False,
                    'move_id': m.id,
                    'picking_id': ret.id,
                    'product_id': product.id,
                    'product_uom_id': prod_uom.id,
                    'lot_id': lot.id,
                    'quantity': m_take,
                    'picked': True,
                    'location_id': m.location_id.id,
                    'location_dest_id': dest.id,
                    'company_id': ret.company_id.id,
                })
                m.picked = True
            with recall_recovery_move(), qa_disposition():
                ret.with_context(pharma_qa_disposition=True)._action_done()
            ret._pharma_create_credit_note()
            return_pickings |= ret
            all_pickings |= ret
            left -= take

    if left > 0:
        customer_loc = env.ref('stock.stock_location_customers')
        all_pickings |= transfer_lot(
            env, lot, left, customer_loc, dest, in_type, origin, partner=partner
        )
    return return_pickings, all_pickings


def move_internal_lot_stock(env, lot, dest, ptype, origin, source=None):
    """Moves every internal quantity of ``lot`` (only the one in ``source``
    and its sub-locations when given) to ``dest``. Stock reserved on
    open transfers is unreserved first (the batch may no longer ship) and
    those transfers are reserved again from released batches.
    Returns the transfers made and the quantity that could not be moved."""
    inside_dest = env['stock.location'].sudo().search([('id', 'child_of', dest.id)])
    outside = [('lot_id', '=', lot.id), ('location_id.usage', '=', 'internal'),
               ('location_id', 'not in', inside_dest.ids)]
    if source:
        outside.append(('location_id', 'child_of', source.id))
    reserving = env['stock.move.line'].sudo().search(
        outside + [('state', 'not in', ('done', 'cancel')), ('move_id', '!=', False)]
    ).move_id
    reserving._do_unreserve()
    quants = env['stock.quant'].sudo().search(outside + [('quantity', '>', 0)])
    pickings = env['stock.picking']
    reserved = 0.0
    for quant in quants:
        reserved += quant.reserved_quantity
        available = quant.quantity - quant.reserved_quantity
        if available > 0:
            pickings |= transfer_lot(env, lot, available, quant.location_id, dest, ptype, origin)
    reserving.filtered(lambda m: m.state in ('confirmed', 'partially_available'))._action_assign()
    return pickings, reserved


def recalled_lots(env):
    """Batches of the recalls that sent their stock to Disposal."""
    return env['pharma.recall.batch'].sudo().search(DISPOSED_RECALL_DOMAIN).lot_id



def lot_qty_in(env, lots, location, inside=True):
    """On-hand quantity of ``lots`` inside ``location`` (or, with ``inside``
    False, in every other internal location)."""
    inside_ids = env['stock.location'].sudo().search([('id', 'child_of', location.id)]).ids
    domain = [('lot_id', 'in', lots.ids), ('location_id.usage', '=', 'internal'),
              ('location_id', 'in' if inside else 'not in', inside_ids)]
    return sum(env['stock.quant'].sudo().search(domain).mapped('quantity'))


def move_returned_stock(env, line, dest, ptype, origin):
    """Moves the quantity a recall customer line got back through return
    transfers from where those returns put it to ``dest``. Returns the
    transfers made."""
    returns = env['stock.move.line'].sudo().search([
        ('lot_id', '=', line.lot_id.id), ('state', '=', 'done'),
        ('location_id.usage', '=', 'customer'), ('location_dest_id.usage', '=', 'internal'),
        ('picking_id.partner_id', 'child_of', line.partner_id.commercial_partner_id.id),
    ])
    inside_dest = env['stock.location'].sudo().search([('id', 'child_of', dest.id)])
    pickings = env['stock.picking']
    left = line.returned_qty
    for location in returns.location_dest_id - inside_dest:
        if left <= 0:
            break
        quants = env['stock.quant'].sudo().search([
            ('lot_id', '=', line.lot_id.id), ('location_id', '=', location.id)])
        available = sum(q.quantity - q.reserved_quantity for q in quants)
        quantity = min(left, available)
        if quantity > 0:
            # The customer stays on the transfer: on release this stock goes
            # back to the location it was delivered from.
            pickings |= transfer_lot(env, line.lot_id, quantity, location, dest, ptype, origin,
                                     partner=line.partner_id)
            left -= quantity
    return pickings


def delivered_from_location(env, lot, partner):
    """Internal location ``lot`` was taken from for its deliveries to
    ``partner`` (the latest one): the source of the delivery, followed back
    through the pick and pack steps of a multi-step warehouse. Empty when the
    delivery cannot be traced or its location is no longer in use."""
    lines = env['stock.move.line'].sudo().search([
        ('lot_id', '=', lot.id), ('state', '=', 'done'),
        ('location_dest_id.usage', '=', 'customer'), ('location_id.usage', '=', 'internal'),
        ('picking_id.partner_id', 'child_of', partner.commercial_partner_id.id),
    ], order='date desc, id desc')
    for line in lines:
        location, move, seen = line.location_id, line.move_id, set()
        while move and move.move_orig_ids and move.id not in seen:
            seen.add(move.id)
            previous = move.move_orig_ids.move_line_ids.filtered(
                lambda ml: ml.lot_id == lot and ml.state == 'done'
                and ml.location_id.usage == 'internal')
            if not previous:
                break
            location, move = previous[0].location_id, previous[0].move_id
        if location.active and location.usage == 'internal':
            return location
    return env['stock.location']


def return_to_origin(env, lot, pickings, held_in, ptype, origin, fallback):
    """Moves ``lot`` held in ``held_in`` back to where ``pickings`` brought it
    from: our own stock to the location it was taken from, stock coming from a
    customer (a transfer with a partner) to the location it was delivered
    from. A location that cannot take it back (no longer internal, archived,
    inside ``held_in``) is replaced by ``fallback``, which also takes anything
    left. Returns the transfers made."""
    Location = env['stock.location'].sudo()
    inside_held = Location.search([('id', 'child_of', held_in.id)])
    lines = pickings.move_line_ids.filtered(
        lambda ml: ml.lot_id == lot and ml.state == 'done' and ml.quantity > 0
        and ml.location_dest_id in inside_held)
    plan = {}
    for line in lines.sorted('id'):
        partner = line.picking_id.partner_id
        if line.location_id.usage == 'customer' or partner:
            dest = delivered_from_location(env, lot, partner) if partner else Location
        else:
            dest = line.location_id
        if not dest or not dest.active or dest.usage != 'internal' or dest in inside_held:
            dest = fallback
        key = (line.location_dest_id, dest)
        plan[key] = plan.get(key, 0.0) + line.product_uom_id._compute_quantity(
            line.quantity, line.product_id.uom_id)
    moved = env['stock.picking']
    for (held_at, dest), quantity in plan.items():
        quants = env['stock.quant'].sudo().search([
            ('lot_id', '=', lot.id), ('location_id', '=', held_at.id)])
        available = sum(q.quantity - q.reserved_quantity for q in quants)
        quantity = min(quantity, available)
        if quantity > 0:
            moved |= transfer_lot(env, lot, quantity, held_at, dest, ptype, origin)
    rest, _left = move_internal_lot_stock(env, lot, fallback, ptype, origin, source=held_in)
    return moved | rest


def _non_saleable_location_ids(env, warehouse):
    """IDs of recalled, quarantine, and disposal locations never used for release."""
    excluded = env['stock.location'].sudo()
    for xmlid in (*_RECALLED_DATA_LOCS, 'pharma_returns_recall.stock_location_recalled_products'):
        loc = env.ref(xmlid, raise_if_not_found=False)
        if loc:
            excluded |= loc
    company = warehouse.company_id
    if company.pharma_recalled_location_id:
        excluded |= company.pharma_recalled_location_id
    if company.pharma_returns_quarantine_location_id:
        excluded |= company.pharma_returns_quarantine_location_id
    if warehouse.dispose_location_id:
        excluded |= warehouse.dispose_location_id
    named_non_saleable = env['stock.location'].sudo().search([
        ('usage', '=', 'internal'),
        ('company_id', 'in', (company.id, False)),
        '|', '|',
        ('name', 'ilike', 'recalled'),
        ('name', 'ilike', 'quarantine'),
        ('name', 'ilike', 'dispos'),
    ])
    excluded |= named_non_saleable
    if not excluded:
        return []
    return env['stock.location'].sudo().search([('id', 'child_of', excluded.ids)]).ids


def release_location_for_product(env, product, warehouse):
    """Where released stock of ``product`` is stored: a saleable location of
    its Storage Class (preferring under ``warehouse.lot_stock_id``, never a
    recalled/quarantine/disposal location), else ``warehouse.lot_stock_id``."""
    storage_class = product.storage_category_id
    if storage_class:
        Location = env['stock.location'].sudo()
        domain = [
            ('usage', '=', 'internal'),
            ('storage_category_id', '=', storage_class.id),
            ('company_id', 'in', (warehouse.company_id.id, False)),
        ]
        excluded_ids = _non_saleable_location_ids(env, warehouse)
        if excluded_ids:
            domain.append(('id', 'not in', excluded_ids))
        area = (
            Location.search(domain + [('id', 'child_of', warehouse.lot_stock_id.id)],
                            limit=1, order='complete_name')
            or Location.search(domain + [('id', 'child_of', warehouse.view_location_id.id)],
                               limit=1, order='complete_name')
            or Location.search(domain, limit=1, order='complete_name')
        )
        if area:
            return area
    return warehouse.lot_stock_id


def release_location(env, lot, warehouse):
    """Where released stock of ``lot`` is stored: a location of its product's
    Storage Class (the warehouse's first), else the warehouse stock."""
    return release_location_for_product(env, lot.product_id, warehouse)


def reserve_sample_issues(env, lots):
    """Why ``lots`` have no reserve sample to withdraw, and what to do."""
    Sample = env['pharma.retention.sample'].sudo()
    missing = lots.filtered(lambda lot: not Sample.search_count([
        ('lot_id', '=', lot.id), ('state', '=', 'retained'), ('remaining_qty', '>', 0)]))
    drafts = missing.filtered(lambda lot: Sample.search_count([
        ('lot_id', '=', lot.id), ('state', '=', 'draft')]))
    rest = missing - drafts
    can_add = rest.filtered(lambda lot: lot._pharma_sample_allowed())
    blocked = rest - can_add
    issues = []
    if drafts:
        issues.append(env._(
            "Confirm the draft reserve sample of batch %s (quantity and location).",
            ', '.join(drafts.mapped('name'))))
    if can_add:
        issues.append(env._(
            "Batch %s has no reserve sample: open the batch, click Retention Sample, "
            "enter the quantity and location and confirm it. A sample of another "
            "batch does not count.", ', '.join(can_add.mapped('name'))))
    if blocked:
        issues.append(env._(
            "Batch %s has no reserve sample and is not Released or Recalled, so "
            "none can be recorded.", ', '.join(blocked.mapped('name'))))
    return issues


def retention_check_issues(env, lots, withdrawal, check_lines, verdict, owner, final_step,
                           withdraw_step=None):
    """What is still missing before stock of a manufacturing defect moves; the
    last item is ``final_step`` (the button that checks the CoA and moves it)."""
    if verdict == 'genuine':
        return []
    if verdict == 'not_genuine':
        return [env._("The CoA check of the reserve sample passed: the defect is "
                      "Not Genuine, nothing is moved.")]
    issues = []
    if not withdrawal:
        issues += reserve_sample_issues(env, lots)
        issues.append(withdraw_step or env._("Click Withdraw Reserve Sample on %s.", owner))
    elif not check_lines:
        issues.append(env._("Click Load CoA Parameters (or add the parameters tested)."))
    elif check_lines.filtered(lambda line: line.status == 'pending'):
        issues.append(env._("Enter the re-test result of every CoA parameter."))
    issues.append(final_step)
    return issues


def batch_coa(env, lot):
    """Latest Certificate of Analysis of ``lot``."""
    return env['pharma.coa'].sudo().search(
        [('lot_id', '=', lot.id)], order='release_date desc, id desc', limit=1)


def coa_check_line_vals(env, lot):
    """CoA check lines for the reserve sample of ``lot``, one per CoA result."""
    return [{
        'coa_line_id': line.id,
        'parameter': line.parameter,
        'expected_min': line.expected_min,
        'expected_max': line.expected_max,
        'coa_value': line.actual_value,
        'uom': line.uom,
    } for line in batch_coa(env, lot).coa_line_ids if line.parameter]


def coa_check_verdict(env, check_lines):
    """Verdict of a completed CoA check: any failed parameter is a genuine defect."""
    if not check_lines:
        raise UserError(env._(
            "Load the CoA parameters of the batch (or add the parameters tested) first."))
    pending = check_lines.filtered(lambda line: line.status == 'pending')
    if pending:
        raise UserError(env._(
            "Enter the re-test result of: %s.", ', '.join(pending.mapped('parameter'))))
    failed = check_lines.filtered(lambda line: line.status == 'fail')
    return ('genuine' if failed else 'not_genuine'), failed


def coa_check_summary(env, check_lines):
    """One line per parameter for the chatter."""
    return '; '.join(
        f"{line.parameter}: {line.retest_value:g}{(' ' + line.uom) if line.uom else ''} "
        f"[{line.expected_min:g}-{line.expected_max:g}] {dict(line._fields['status'].selection)[line.status]}"
        for line in check_lines)


def dispose_location(env, warehouse):
    """Disposal location of ``warehouse`` if it exists (never created here)."""
    return warehouse.dispose_location_id or env['stock.location'].sudo().search([
        ('warehouse_id', '=', warehouse.id), ('usage', '=', 'internal'),
        ('name', 'ilike', 'dispos')], limit=1)



def recalled_location(env, company):
    """Recalled Products location of the company, created when missing."""
    loc = company.pharma_recalled_location_id
    if not loc:
        loc = env.ref(
            'pharma_returns_recall.stock_location_recalled_products',
            raise_if_not_found=False,
        )
        if loc and loc.company_id and loc.company_id != company:
            loc = False
    if not loc:
        loc = env['stock.location'].sudo().search([
            ('company_id', 'in', [company.id, False]),
            ('usage', '=', 'internal'),
            ('name', '=', 'Recalled Products'),
        ], limit=1)
    if not loc:
        warehouse = env['stock.warehouse'].sudo().search(
            [('company_id', '=', company.id)], limit=1
        )
        loc = env['stock.location'].sudo().create({
            'name': 'Recalled Products',
            'usage': 'internal',
            'location_id': warehouse.view_location_id.id if warehouse else False,
            'company_id': company.id,
        })
    if loc and not company.pharma_recalled_location_id:
        company.sudo().pharma_recalled_location_id = loc
    return loc


_RECALLED_DATA_LOCS = (
    'pharma_returns_recall.stock_location_recalled_ambient',
    'pharma_returns_recall.stock_location_recalled_controlled_cool',
    'pharma_returns_recall.stock_location_recalled_cold',
    'pharma_returns_recall.stock_location_recalled_frozen',
)


def recalled_location_for_lot(env, company, lot, base_loc=None):
    """Recalled location for ``lot``: a location matching its product's
    Storage Class, else ``base_loc`` / ``recalled_location``."""
    default_loc = recalled_location(env, company)
    base = base_loc or default_loc
    storage_class = lot.product_id.storage_category_id if lot else False
    if storage_class:
        Location = env['stock.location'].sudo()
        domain = [
            ('usage', '=', 'internal'),
            ('storage_category_id', '=', storage_class.id),
            ('company_id', 'in', (company.id, False)),
        ]
        if base:
            match = Location.search(
                domain + [('id', 'child_of', base.id)],
                limit=1, order='complete_name',
            )
            if match:
                return match
        if not base_loc or base_loc == default_loc:
            for xmlid in _RECALLED_DATA_LOCS:
                loc = env.ref(xmlid, raise_if_not_found=False)
                if loc and loc.storage_category_id == storage_class \
                        and (not loc.company_id or loc.company_id == company):
                    return loc
    return base
