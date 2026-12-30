# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author:K Sai Saran Varma(<https://www.cybrosys.com>)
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
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ResPartner(models.Model):
    """ This class inherited to add some extra fields and functions in the
        Partner """
    _inherit = 'res.partner'

    customer_supplier = fields.Char(string="Customer Supplier Id",
                                    help="Unique id for partners")
    is_hide_button = fields.Boolean(default=False,
                                    string='Hide Approve Button',
                                    help="TChecking the box enables to hide "
                                         "the approve button")
    is_hide_button_validate = fields.Boolean(default=False,
                                             string='Hide Validate Button',
                                             help="This boolean field is used "
                                                  "to hide the Validate button"
                                             )
    state = fields.Selection([('draft', 'Draft'), ('validated', 'Validated'),
                              ('approved', 'Approved')], default='draft',
                             string='Status',
                             help="The status of contacts")
    _id_uniq = models.Constraint(
        'unique (customer_supplier)', 'The partner id unique !')

    def action_validate(self):
        """  Method of button validate to validate customer or supplier """
        for rec in self:
            rec.is_hide_button_validate = True
            rec.write({'state': 'validated'})

    def action_approve(self):
        """ Method of button approve to approve customer or supplier """
        for rec in self:
            rec.is_hide_button = True
            rec.write({'state': 'approved'})

    @api.model_create_multi
    def create(self, vals_list):
        """ Prevent creating partners directly in a validated or approved
            state without the matching group (bypass of the write check)"""
        for vals in vals_list:
            new_state = vals.get('state')
            if new_state == 'approved' and not self.env.user.has_group(
                    'customer_supplier_approval.'
                    'customer_supplier_approval_group_approval'):
                raise ValidationError(
                    _("Only Manager can perform that move!"))
            if new_state == 'validated' and not self.env.user.has_group(
                    'customer_supplier_approval.'
                    'customer_supplier_approval_group_validation'):
                raise ValidationError(
                    _("Only Managers can perform that move!"))
        return super().create(vals_list)

    def write(self, values):
        """ To raise validation error when validator changes the state"""
        if 'state' in values:
            new_state = values.get('state')
            for rec in self:
                if new_state == 'approved' or rec.state == 'approved':
                    if not self.env.user.has_group(
                            'customer_supplier_approval.'
                            'customer_supplier_approval_group_approval'):
                        raise ValidationError(
                            _("Only Manager can perform that move!"))
                if new_state == 'validated' or rec.state == 'draft':
                    if not self.env.user.has_group(
                            'customer_supplier_approval.'
                            'customer_supplier_approval_group_validation'):
                        raise ValidationError(
                            _("Only Managers can perform that move!"))
        return super().write(values)
