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

from datetime import date

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


# Minimal valid 1x1 PNG base64 string for Image fields
TINY_PNG = (
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLv'
    'AAAAAElFTkSuQmCC'
)


@tagged('post_install', '-at_install')
class TestThemeFlynova(TransactionCase):
    """Test Flynova models and booking confirmation flow."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Flynova Test Guest',
            'email': 'guest@flynova.test',
            'phone': '+1234567890',
        })
        cls.product = cls.env['product.template'].create({
            'name': 'Flynova Test Tour',
            'type': 'service',
            'flynova_listing_type': 'tour',
            'duration': '3 Days',
            'location_name': 'Bali',
            'list_price': 200.0,
            'image_1920': TINY_PNG,
            'included_details': 'Hotel\nBreakfast',
            'excluded_details': 'Flights',
        })

    def test_extra_service_and_traveller_photo(self):
        """Verify flynova.extra.service and flynova.traveller.photo records."""
        service = self.env['flynova.extra.service'].create({
            'name': 'Airport Pickup',
            'description': 'Private transfer',
            'price': 50.0,
            'sequence': 5,
            'active': True,
            'icon': 'fa-car',
        })
        self.assertEqual(service.price, 50.0)
        self.assertTrue(service.active)

        photo = self.env['flynova.traveller.photo'].create({
            'name': 'Test Traveller',
            'image_1920': TINY_PNG,
            'sequence': 1,
            'active': True,
        })
        self.assertTrue(photo.image_128)

    def test_event_custom_fields(self):
        """Verify Flynova fields on event.event."""
        event = self.env['event.event'].create({
            'name': 'Flynova Custom Event',
            'date_begin': '2026-12-10 09:00:00',
            'date_end': '2026-12-12 18:00:00',
            'image_1920': TINY_PNG,
            'duration': '2 Days',
            'location_name': 'Kyoto',
        })
        self.assertEqual(event.duration, '2 Days')
        self.assertEqual(event.location_name, 'Kyoto')
        self.assertTrue(event.image_128)

    def test_sale_order_booking_confirm_with_end_date(self):
        """Confirming a booking order with booking_date_end creates an event and registrations."""
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'booking_date': date(2026, 12, 15),
            'booking_date_end': date(2026, 12, 18),
            'adult_qty': 2,
            'child_qty': 1,
            'is_booking_order': True,
            'booking_product_id': self.product.id,
            'order_line': [(0, 0, {
                'product_id': self.product.product_variant_id.id,
                'product_uom_qty': 3,
                'price_unit': 200.0,
            })],
        })
        order.action_confirm()

        event = self.env['event.event'].search([
            ('name', '=', 'Flynova Test Tour (2026-12-15)'),
        ], limit=1)
        self.assertTrue(event)
        self.assertEqual(event.location_name, 'Bali')
        self.assertEqual(event.duration, '3 Days')

        registrations = self.env['event.registration'].search([
            ('sale_order_id', '=', order.id),
        ], order='id asc')
        self.assertEqual(len(registrations), 3)
        self.assertEqual(registrations[0].email, 'guest@flynova.test')

    def test_sale_order_booking_confirm_single_day(self):
        """Confirming a booking order without booking_date_end creates a single-day event."""
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'booking_date': date(2026, 12, 20),
            'adult_qty': 1,
            'child_qty': 0,
            'is_booking_order': True,
            'booking_product_id': self.product.id,
            'order_line': [(0, 0, {
                'product_id': self.product.product_variant_id.id,
                'product_uom_qty': 1,
                'price_unit': 200.0,
            })],
        })
        order.action_confirm()

        event = self.env['event.event'].search([
            ('name', '=', 'Flynova Test Tour (2026-12-20)'),
        ], limit=1)
        self.assertTrue(event)
        self.assertEqual(event.date_begin.date(), date(2026, 12, 20))
        self.assertEqual(event.date_end.date(), date(2026, 12, 20))
