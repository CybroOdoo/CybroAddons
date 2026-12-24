# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    This program is under the terms of the Odoo Proprietary License v1.0
#    (OPL-1)
#    It is forbidden to publish, distribute, sublicense, or sell copies of the
#    Software or modified copies of the Software.
#
#    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
#    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
#    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
#    IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
#    DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
#    OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
#    USE OR OTHER DEALINGS IN THE SOFTWARE.
#
#############################################################################

from odoo import api, fields, models


class ResPartner(models.Model):
    """Class to add the fields in partner form"""
    _inherit = 'res.partner'

    agent_id = fields.Many2one(comodel_name='res.partner',
                               string='Assigned Agent',
                               help='Select an agent for the customer, so '
                                    'that the agent can create sale orders '
                                    'for the customer')
    is_agent = fields.Boolean(help='Enable if this person is an agent',
                              default=False)

    @api.onchange('is_agent')
    def _onchange_agent(self):
        """On change function for the agent field"""
        if not self.is_agent:
            self.agent_id = False
            self.search([('agent_id', '=', self.id)]).write({'agent_id': False})
