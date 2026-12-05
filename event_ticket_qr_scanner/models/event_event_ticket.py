# -*- coding: utf-8 -*-
###############################################################################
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
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
import base64
from io import BytesIO

from odoo import api, fields, models


try:
    import qrcode
except ImportError:
    qrcode = None


class EventEventTicket(models.Model):
    """This class extends the 'event.event.ticket' model to include
    the generation of QR codes for event tickets."""
    _inherit = 'event.event.ticket'

    ticket_qr_code_image = fields.Binary(string='QRcode', attachment=False,
                                         help='QR code for Event Tickets.',
                                         readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        """Generate a QR code when creating new ticket types."""
        records = super().create(vals_list)

        for record in records:
            record.ticket_qr_code_image = record.generate_ticket_qr()

        return records

    def write(self, vals):
        """Regenerate qrcode if it is missing after a write."""
        res = super(EventEventTicket, self).write(vals)
        for record in self:
            if not record.ticket_qr_code_image:
                record.ticket_qr_code_image = record.generate_ticket_qr()
        return res

    def generate_ticket_qr(self):
        """Generate and return the ticket QR code image."""
        self.ensure_one()

        if not qrcode:
            return False

        code = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=3,
            border=4,
        )

        code.add_data(f"Event: {self.event_id.name}, ")
        code.add_data(f"Event ID: {self.event_id.id}, ")
        code.add_data(f"Ticket ID: {self.id}")
        # 'price' is only available when 'event_product' is installed
        if 'price' in self._fields:
            code.add_data(f", Price: {self.price}")

        code.make(fit=True)

        img = code.make_image()

        temp = BytesIO()
        img.save(temp, format="PNG")

        qr_image = base64.b64encode(temp.getvalue()).decode('ascii')
        return qr_image