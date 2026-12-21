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
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .freight_access import GROUP_DG_VERIFIER, has_group


class FreightDocumentCheck(models.Model):
    """Review status for a required customer document on a freight shipment."""

    _name = 'freight.document.check'
    _description = "Customer Document Check"
    _order = 'picking_id, kind'

    picking_id = fields.Many2one(
        'stock.picking', string="Shipment", required=True, ondelete='cascade', index=True)
    kind = fields.Selection([
        ('ci', "Commercial Invoice"),
        ('pl', "Packing List"),
        ('ti', "Tax Invoice / Delivery Challan"),
        ('ew', "E-way Bill"),
        ('ei', "E-invoice (IRN / QR)"),
        ('lr', "Lorry Receipt / Consignment Note"),
        ('dgd', "Safety Data Sheet (SDS)"),
        ('dgun', "UN Packaging Certificate"),
        ('dgpack', "Container Packing Certificate"),
        ('bol', "Bill of Lading"),
        ('awb', "Air Waybill"),
        ('customs', "Shipping Bill / Export Clearance"),
        ('customs_import', "Bill of Entry / Import Clearance"),
        ('coo', "Certificate of Origin"),
        ('export_licence', "Export Licence"),
        ('insurance', "Insurance Certificate"),
        ('isf', "ISF (10+2) Filing"),
        ('ens', "ENS (Entry Summary Declaration)"),
    ], string="Document", required=True)
    state = fields.Selection([
        ('pending', "To verify"),
        ('verified', "Verified"),
        ('rejected', "Not verified"),
    ], string="Status", default='pending', required=True)

    uploaded_by_id = fields.Many2one(
        'res.users', string="Uploaded By", readonly=True, copy=False,
        help="Whoever last uploaded the file.")
    reason = fields.Text(string="Reason")
    user_id = fields.Many2one('res.users', string="Reviewer")
    date = fields.Datetime(string="Reviewed On")

    doc_label = fields.Char(compute='_compute_doc_label')

    @api.model
    def _check_decision_rights(self, vals):
        """A decision (verified / rejected) is taken by a Document Verifier, whatever else the user is."""
        if vals.get('state') in ('verified', 'rejected') and not (
                has_group(self.env, GROUP_DG_VERIFIER) or self.env.user.has_group('base.group_system')):
            raise AccessError(_("Only Document Verifiers can verify documents."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_decision_rights(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._check_decision_rights(vals)
        return super().write(vals)

    @api.constrains('state', 'reason')
    def _check_reason(self):
        """A document that is not accepted always says why: the customer is told the reason."""
        for check in self:
            if check.state == 'rejected' and not (check.reason or '').strip():
                raise ValidationError(_("Give the reason why the document is not verified."))

    @api.depends('kind')
    def _compute_doc_label(self):
        labels = dict(self._fields['kind']._description_selection(self.env))
        for check in self:
            check.doc_label = labels.get(check.kind, '')

    def _freight_notify_customer_rejected(self):
        """E-mail the customer: which document was not accepted, why, and the page to send a new one."""
        template = self.env.ref('freight_management_system.mail_template_freight_doc_rejected', raise_if_not_found=False)
        for check in self:
            picking, customer = check.picking_id, check.picking_id.owner_id
            if not template or not customer.email:
                picking.message_post(body=_(
                    "%s was not accepted but the customer could not be e-mailed (no e-mail address). "
                    "Tell them the reason: %s", check.doc_label, check.reason))
                continue
            template.send_mail(check.id, force_send=False,
                               email_values={'recipient_ids': [(6, 0, customer.ids)]})
            picking.message_post(body=_("%(doc)s: the customer was e-mailed the reason and the upload link.",
                                        doc=check.doc_label))

    _picking_kind_uniq = models.Constraint(
        'unique(picking_id, kind)',
        'Only one review record is allowed per document type on a shipment.',
    )
