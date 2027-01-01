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
from odoo import api, models
from odoo.exceptions import UserError


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'
    _description = 'Attachment'

    @api.ondelete(at_uninstall=False)
    def _unlink_except_submitted_request(self):
        """The files of a submitted request stay as the approvers saw them.

        Changing them is refused by the access rights of the request already. Deleting is checked here, because the
        messages also let the person who uploaded a file delete it without any other right.
        """
        request_ids = [
            attachment.res_id for attachment in self if attachment.res_model == 'approval.management.request'
        ]
        # sudo: only the status is read
        requests = self.env['approval.management.request'].sudo().browse(request_ids).exists()
        if any(request.state != 'draft' for request in requests):
            raise UserError(self.env._("The files of a submitted request cannot be deleted."))
