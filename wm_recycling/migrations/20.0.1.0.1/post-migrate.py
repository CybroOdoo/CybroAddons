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
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Recompute the input quantity of the open orders on a sorted batch, which was stored as 0."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    orders = env['recycling.order'].search([
        ('state', '!=', 'done'),
        ('waste_batch_id', '!=', False),
        ('input_qty', '<=', 0),
    ])
    env.add_to_compute(orders._fields['input_qty'], orders)
    env.flush_all()
