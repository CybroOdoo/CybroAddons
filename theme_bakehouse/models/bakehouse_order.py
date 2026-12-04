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
"""Store custom bakery orders submitted through the website."""

from datetime import timedelta
from html import escape

# pylint: disable=import-error
from odoo import api, fields, models


def _website_occasion(value):
    """Map website labels to the order selection keys."""
    occasion_map = {
        'everyday pickup': 'everyday',
        'everyday': 'everyday',
        'celebration cake': 'cake',
        'cake': 'cake',
        'catering & events': 'catering',
        'catering': 'catering',
        'baking workshop': 'workshop',
        'workshop': 'workshop',
    }
    return occasion_map.get(value, 'everyday')


def _website_quantity(value):
    """Return a valid website quantity, falling back to one."""
    try:
        quantity = int(value)
    except (ValueError, TypeError):
        return 1
    return quantity if 1 <= quantity <= 500 else 1


def _website_text(value, max_length):
    """Accept bounded text input and reject non-string JSON values."""
    if not isinstance(value, str):
        return ''
    return value.strip()[:max_length]


def _website_pickup_date(value):
    """Parse the requested date, or use tomorrow for absent/invalid dates."""
    today = fields.Date.today()
    if not value:
        return today + timedelta(days=1)
    try:
        pickup_date = fields.Date.from_string(value)
    except (TypeError, ValueError):
        return today + timedelta(days=1)
    return pickup_date if pickup_date > today else None


def _normalize_website_order(vals):
    """Normalize website form aliases into the order's stored values."""
    description = _website_text(
        vals.get('description') or vals.get('items_description') or vals.get('message'),
        5000,
    )
    dietary_notes = _website_text(
        vals.get('dietary_notes') or vals.get('notes'), 1000
    )
    pickup_time = _website_text(
        vals.get('pickup_time') or vals.get('time'), 100
    )
    extra_details = []
    if pickup_time:
        extra_details.append(f'Pickup time: {pickup_time}')
    if dietary_notes:
        extra_details.append(f'Dietary notes: {dietary_notes}')
    if extra_details:
        description = '\n'.join([description, *extra_details])

    return {
        'contact_name': _website_text(
            vals.get('contact_name') or vals.get('partner_name') or vals.get('name'),
            120,
        ),
        'email': _website_text(
            vals.get('email_from') or vals.get('partner_email') or vals.get('email'),
            254,
        ),
        'phone': _website_text(
            vals.get('phone') or vals.get('partner_phone'), 50
        ),
        'description': description,
        'pickup_date': vals.get('pickup_date') or vals.get('date'),
        'quantity': vals.get('quantity') or vals.get('qty') or '1',
        'occasion': _website_text(
            vals.get('occasion') or vals.get('order_type') or vals.get('type')
            or 'everyday', 50,
        ).lower(),
    }


class BakehouseOrder(models.Model):
    """A customer enquiry for a bakery pickup, event, or workshop."""

    _name = 'bakehouse.order'
    _description = 'Bake House Custom Order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc, id desc'

    name = fields.Char(
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default=lambda self: self.env['ir.sequence'].next_by_code('bakehouse.order') or 'New',
        tracking=True,
    )
    lead_id = fields.Many2one(
        'crm.lead',
        string='CRM Lead',
        readonly=True,
        copy=False,
        tracking=True,
    )
    occasion = fields.Selection(
        [
            ('everyday', 'Everyday Pickup'),
            ('cake', 'Celebration Cake'),
            ('catering', 'Catering & Events'),
            ('workshop', 'Baking Workshop'),
        ],
        string='Occasion / Category',
        required=True,
        default='everyday',
        tracking=True,
    )
    pickup_date = fields.Date(
        string='Pickup / Event Date',
        required=True,
        tracking=True,
    )
    quantity = fields.Integer(
        string='Quantity / Servings / Guests',
        required=True,
        default=1,
        tracking=True,
    )
    description = fields.Text(
        string='Order Details / Requirements',
        required=True,
    )
    contact_name = fields.Char(
        string='Customer Name',
        required=True,
        tracking=True,
    )
    email = fields.Char(
        string='Email Address',
        required=True,
        tracking=True,
    )
    phone = fields.Char(
        string='Phone Number',
        tracking=True,
    )
    state = fields.Selection(
        [
            ('draft', 'New Enquiry'),
            ('confirmed', 'Confirmed'),
            ('ready', 'Ready for Pickup'),
            ('done', 'Completed'),
            ('cancel', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
        required=True,
    )

    def action_confirm(self):
        """Mark this enquiry as confirmed."""
        self.write({'state': 'confirmed'})

    def action_ready(self):
        """Mark this enquiry as ready for pickup."""
        self.write({'state': 'ready'})

    def action_done(self):
        """Mark this enquiry as completed."""
        self.write({'state': 'done'})

    def action_cancel(self):
        """Cancel this enquiry."""
        self.write({'state': 'cancel'})

    @api.model
    def create_order_from_website(self, vals):
        """Validate website data, then create the order enquiry and its CRM lead."""
        order_values = _normalize_website_order(vals)
        if not order_values['contact_name']:
            return {'status': 'error', 'message': 'Please provide your name.'}
        if not order_values['email'] or '@' not in order_values['email']:
            return {'status': 'error', 'message': 'Please provide a valid email address.'}
        if not order_values['description'] or len(order_values['description']) < 5:
            return {
                'status': 'error',
                'message': 'Please provide order details (at least 5 characters).',
            }

        pickup_date = _website_pickup_date(order_values['pickup_date'])
        if pickup_date is None:
            return {
                'status': 'error',
                'message': (
                    'Earliest pickup date is tomorrow. Please pick a date '
                    'from tomorrow onwards.'
                ),
            }

        ref = self.env['ir.sequence'].next_by_code('bakehouse.order') or 'New'
        occasion = _website_occasion(order_values['occasion'])
        quantity = _website_quantity(order_values['quantity'])
        occasion_labels = dict(self._fields['occasion'].selection)
        occasion_label = occasion_labels.get(occasion, 'Everyday Pickup')
        pickup_label = pickup_date.strftime('%a, %d %b %Y')
        details_html = escape(order_values['description']).replace('\n', '<br/>')

        lead = self.env['crm.lead'].sudo().create({
            'name': f"Website order {ref} — {order_values['contact_name']}",
            'type': 'lead',
            'contact_name': order_values['contact_name'],
            'partner_name': order_values['contact_name'],
            'email_from': order_values['email'],
            'phone': order_values['phone'],
            'description': (
                f"<p><strong>Order reference:</strong> {escape(ref)}</p>"
                f"<p><strong>Order type:</strong> {escape(occasion_label)}</p>"
                f"<p><strong>Pickup / event date:</strong> "
                f"{escape(pickup_label)}</p>"
                f"<p><strong>Quantity:</strong> {quantity}</p>"
                f"<p><strong>Requested items and details:</strong><br/>"
                f"{details_html}</p>"
            ),
        })

        order = self.sudo().create({
            'name': ref,
            'lead_id': lead.id,
            'contact_name': order_values['contact_name'],
            'email': order_values['email'],
            'phone': order_values['phone'],
            'description': order_values['description'],
            'pickup_date': pickup_date,
            'quantity': quantity,
            'occasion': occasion,
            'state': 'draft',
            'company_id': self.env.company.id,
        })

        return {
            'status': 'success',
            'order_id': order.id,
            'order_ref': order.name,
            'lead_id': lead.id,
            'contact_name': order.contact_name,
            'occasion': order.occasion,
            'occasion_label': occasion_label,
            'pickup_date': pickup_label,
            'quantity': order.quantity,
            'email': order.email,
        }
