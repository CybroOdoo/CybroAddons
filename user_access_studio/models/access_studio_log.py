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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import logging
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields, models

from ..client_address import client_address

_logger = logging.getLogger(__name__)

KEEP_DAYS = 90


class AccessStudioLog(models.Model):
    """Attempts refused by an access profile."""
    _name = 'access.studio.log'
    _description = 'Blocked Attempt'
    _order = 'id desc'
    _log_access = False
    _rec_name = 'description'

    date = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    user_id = fields.Many2one('res.users', string="User", index=True, ondelete='cascade')
    profile_name = fields.Char(string="Profile")
    operation = fields.Char()
    model_name = fields.Char(string="Model")
    record_ids = fields.Char(string="Record IDs")
    description = fields.Char()
    ip_address = fields.Char(string="IP Address")

    @api.model
    def _add(self, user, operation, description, profile=False, records=None, handled=False):
        """Log a refusal once the request it stopped is rolled back.

        Nothing is logged when the error is handled, for example when a screen
        only tests what the user may do, unless ``handled`` is set.
        """
        vals = {
            'user_id': user.id,
            'profile_name': profile,
            'operation': operation,
            'model_name': records._name if records is not None else False,
            'record_ids': ', '.join(map(str, records.ids[:20])) if records is not None else False,
            'description': description,
            'ip_address': client_address() or False,
        }
        registry = self.env.registry

        def save():
            try:
                with registry.cursor() as cr:
                    api.Environment(cr, SUPERUSER_ID, {})['access.studio.log'].create(vals)
            except Exception:  # noqa: BLE001 the refusal itself must reach the user
                _logger.warning("Could not log a blocked attempt", exc_info=True)

        self.env.cr.postrollback.add(save)
        if handled:
            self.env.cr.postcommit.add(save)

    @api.autovacuum
    def _gc_logs(self):
        limit = fields.Datetime.now() - timedelta(days=KEEP_DAYS)
        self.sudo().search([('date', '<', limit)], limit=10000).unlink()
