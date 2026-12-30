##############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Jigin K (Contact : odoo@cybrosys.com)
#
#    This program is under the terms of the Odoo Proprietary License v1.0
#    (OPL-1)
#    It is forbidden to publish, distribute, sublicense, or sell copies of the
#    Software or modified copies of the Software.
#
#    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
#    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
#    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
#    IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM
#    DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
#    OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
#    USE OR OTHER DEALINGS IN THE SOFTWARE.
#
##############################################################################
from odoo import api, fields, models


class PosOrderType(models.Model):
    """Model to set the order type in the pos"""
    _name = 'pos.order.type'
    _description = 'Pos Order Type'
    _inherit = ['pos.load.mixin']

    name = fields.Char(string="Order Type", required=True,
        help="Name of the POS order type.")

    @api.model
    def _load_pos_data_domain(self, data):
        """Only load the order types enabled on the active POS config."""
        config = data['pos.config']
        return [('id', 'in', config.order_type_ids.ids)]

    @api.model
    def _load_pos_data_fields(self, config):
        """Fields the POS frontend needs for the order type selector."""
        return ['name']

    @api.model
    def _load_pos_data_dependencies(self):
        """The load domain reads pos.config, so it must be loaded first."""
        return ['pos.config']
