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

from unittest.mock import patch

from odoo import models
from odoo.tests import TransactionCase, tagged

from odoo.addons.event_ticket_qr_scanner.models import event_event_ticket

QR_MODULE = 'odoo.addons.event_ticket_qr_scanner.models.event_event_ticket'


@tagged('post_install', '-at_install')
class TestEventEventTicket(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.event = cls.env['event.event'].create({
            'name': 'Test QR Code Event',
            'date_begin': '2026-07-01 10:00:00',
            'date_end': '2026-07-01 18:00:00',
        })

    def _create_ticket(self, name='Test Ticket'):
        return self.env['event.event.ticket'].create({
            'name': name,
            'event_id': self.event.id,
        })

    def test_create_generates_qr_code(self):
        """Creating a ticket generates a QR code."""
        ticket = self._create_ticket('VIP Ticket')
        self.assertTrue(ticket.ticket_qr_code_image,
                        "QR code should be generated on ticket creation.")

    def test_write_regenerates_qr_code(self):
        """Writing on a ticket regenerates a missing QR code."""
        ticket = self._create_ticket('Standard Ticket')
        # Bypass the overridden write to clear the QR code
        models.Model.write(ticket, {'ticket_qr_code_image': False})
        self.assertFalse(ticket.ticket_qr_code_image)
        ticket.write({'name': 'Updated Standard Ticket'})
        self.assertTrue(ticket.ticket_qr_code_image,
                        "QR code should be regenerated if missing on write.")

    def test_write_keeps_existing_qr_code(self):
        """Writing on a ticket keeps an existing QR code."""
        ticket = self._create_ticket()
        qr_code = ticket.ticket_qr_code_image
        ticket.write({'name': 'Renamed Ticket'})
        self.assertEqual(ticket.ticket_qr_code_image, qr_code)

    def test_generate_ticket_qr(self):
        """generate_ticket_qr returns a base64 encoded image."""
        ticket = self._create_ticket()
        self.assertTrue(ticket.generate_ticket_qr(),
                        "generate_ticket_qr should return the QR image.")

    def test_generate_ticket_qr_without_qrcode_lib(self):
        """generate_ticket_qr returns False when qrcode is unavailable."""
        ticket = self._create_ticket()
        with patch(f'{QR_MODULE}.qrcode', None):
            self.assertFalse(ticket.generate_ticket_qr())

    def _get_qr_data(self, ticket):
        """Return the list of strings added to the QR code."""
        qr_class = event_event_ticket.qrcode.QRCode
        with patch.object(qr_class, 'add_data', autospec=True,
                          side_effect=qr_class.add_data) as add_data:
            ticket.generate_ticket_qr()
        return [call.args[1] for call in add_data.call_args_list]

    def test_generate_ticket_qr_content_without_price(self):
        """QR data holds event and ticket info, no price without the field."""
        ticket = self._create_ticket()
        ticket_class = type(ticket)
        fields_without_price = {
            name: field for name, field in ticket_class._fields.items()
            if name != 'price'}
        with patch.object(ticket_class, '_fields', fields_without_price):
            data = self._get_qr_data(ticket)
        self.assertEqual(data, [
            f"Event: {self.event.name}, ",
            f"Event ID: {self.event.id}, ",
            f"Ticket ID: {ticket.id}",
        ])

    def test_generate_ticket_qr_content_with_price(self):
        """QR data includes the price when the 'price' field exists."""
        ticket = self._create_ticket()
        ticket_class = type(ticket)
        fields_with_price = dict(ticket_class._fields,
                                 price=ticket_class._fields['name'])
        with patch.object(ticket_class, '_fields', fields_with_price), \
                patch.object(ticket_class, 'price', 25.0, create=True):
            data = self._get_qr_data(ticket)
        self.assertIn(", Price: 25.0", data)
