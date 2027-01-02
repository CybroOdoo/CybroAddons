################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Technologies (<https://www.cybrosys.com>)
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
################################################################################
from odoo import fields, models


class ProductChangeTracking(models.TransientModel):
    """
    Model for changing tracking method
    """
    _name = 'product.change.tracking'
    _description = 'Change Product Tracking Method'

    product_ids = fields.Many2many('product.template',
                                   string='Selected Products',
                                   readonly=True,
                                   help='Products that are selected to change '
                                        'the tracking')
    tracking = fields.Selection([
        ('serial', 'By Unique Serial Number'),
        ('lot', 'By Lots'),
        ('none', 'By Quantity'),
    ],
    help='Select a tracking type to update for the selected products',
    default='none', required=True)

    def action_change_product_tracking(self):
        """
        Function for changing tracking method of selected products
        """
        tracking = self.tracking
        # Odoo 20: product.template.tracking no longer has a 'none' value,
        # an untracked (by quantity) product has an empty tracking.
        tracking_field = self.env['product.template']._fields['tracking']
        if tracking not in tracking_field.get_values(self.env):
            tracking = False
        for product in self.product_ids:
            product.write({
                'is_storable': True,
                'tracking': tracking,
            })
