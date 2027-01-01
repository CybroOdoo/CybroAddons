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

from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestGateEntryBillableEvents(TransactionCase):
    """The Billable Events smart button on the facility gate entry belongs to this module."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.facility = cls.env['wm.disposal.facility'].create({
            'name': 'Billing Button Plant', 'facility_type': 'treatment',
            'license_no': 'BTN-PERMIT-1', 'company_id': cls.env.company.id,
        })
        brand = cls.env['fleet.vehicle.model.brand'].search([], limit=1) or \
            cls.env['fleet.vehicle.model.brand'].create({'name': 'Button Haulers'})
        model = cls.env['fleet.vehicle.model'].create({'name': 'Button Hauler', 'brand_id': brand.id})
        vehicle = cls.env['fleet.vehicle'].create({'license_plate': 'BTN-100', 'model_id': model.id})
        cls.partner = cls.env['res.partner'].create({'name': 'Button Client'})
        cls.entry = cls.env['wm.facility.gate.entry'].create({
            'facility_id': cls.facility.id, 'vehicle_id': vehicle.id})

    def _event(self, entry, **vals):
        vals = dict({'partner_id': self.partner.id, 'event_type': 'extra_pickup',
                     'gate_entry_id': entry.id}, **vals)
        return self.env['wm.billable.event'].create(vals)

    def test_count_follows_the_events_of_the_gate_entry(self):
        self.assertEqual(self.entry.billable_event_count, 0)
        self._event(self.entry)
        self._event(self.entry, event_type='overweight')
        self.entry.invalidate_recordset()
        self.assertEqual(self.entry.billable_event_count, 2)

    def test_button_opens_only_this_entrys_events(self):
        events = self._event(self.entry)
        action = self.entry.action_view_billable_events()
        self.assertEqual(action['res_model'], 'wm.billable.event')
        self.assertEqual(self.env['wm.billable.event'].search(action['domain']), events)
        self.assertEqual(action['context']['default_gate_entry_id'], self.entry.id)

    def test_button_is_on_the_gate_entry_form(self):
        arch = self.env['wm.facility.gate.entry'].get_view(view_type='form')['arch']
        self.assertIn('action_view_billable_events', arch)
        self.assertIn('billable_event_count', arch)
