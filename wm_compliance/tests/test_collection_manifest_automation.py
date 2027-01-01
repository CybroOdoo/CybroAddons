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

from datetime import datetime, time, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'wm_compliance')
class TestCollectionManifestAutomation(TransactionCase):
    """How completed collection orders land on compliance manifests, and how the
    gate entry copes with a manifest that cannot be disposed of.

    These started in wm_collection's tests, but they exercise wm.compliance.*
    models, so they live with the module that provides them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.context_today(cls.env.user)
        cls.category = cls.env['wm.waste.category'].create({'name': 'Man Glass', 'code': 'MANGLS'})
        cls.category2 = cls.env['wm.waste.category'].create({'name': 'Man Metal', 'code': 'MANMTL'})
        cls.product = cls.env['product.product'].create({
            'name': 'Man Glass Waste', 'is_waste_material': True,
            'wm_waste_category_id': cls.category.id,
        })
        cls.product2 = cls.env['product.product'].create({
            'name': 'Man Metal Waste', 'is_waste_material': True,
            'wm_waste_category_id': cls.category2.id,
        })
        cls.partner = cls.env['res.partner'].create({'name': 'Man Generator'})
        cls.point = cls.env['wm.collection.point'].create({'name': 'Man Bay', 'partner_id': cls.partner.id})
        brand = cls.env['fleet.vehicle.model.brand'].create({'name': 'Man Trucks'})
        vmodel = cls.env['fleet.vehicle.model'].create({'name': 'Man Hauler', 'brand_id': brand.id})
        cls.vehicle = cls.env['fleet.vehicle'].create({'model_id': vmodel.id, 'license_plate': 'MAN-001'})

    def _order(self, start=None, lines=None, **vals):
        start = start or datetime.combine(self.today, time(9, 0))
        lines = lines or [(self.category, self.product, 50.0)]
        return self.env['wm.collection.order'].create(dict({
            'partner_id': self.partner.id,
            'collection_point_id': self.point.id,
            'scheduled_start': start,
            'scheduled_end': start + timedelta(hours=1),
            'order_line_ids': [(0, 0, {
                'category_id': cat.id, 'product_id': prod.id, 'weight': weight,
            }) for cat, prod, weight in lines],
        }, **vals))

    def _completed(self, order):
        order.sudo().with_context(programmatic_state_change=True).write({'state': 'completed'})
        return order

    def _manifest_lines(self, order):
        return self.env['wm.compliance.manifest.line'].search([
            ('collection_order_id', '=', order.id)])

    # Manifest reuse -------------------------------------------------------
    def test_same_day_orders_both_on_manifests(self):
        """Two orders of one generator on one day both get their waste on a
        manifest (a new one once the first has left draft)."""
        self.env['wm.disposal.facility'].create({'name': 'Man Plant', 'facility_type': 'landfill'})
        order1 = self._completed(self._order())
        order2 = self._completed(self._order(
            start=datetime.combine(self.today, time(14, 0)),
            lines=[(self.category, self.product, 30.0), (self.category2, self.product2, 20.0)]))
        order1._automate_compliance_manifest()
        order2._automate_compliance_manifest()

        lines1, lines2 = self._manifest_lines(order1), self._manifest_lines(order2)
        self.assertEqual(sorted(lines1.mapped('quantity')), [50.0])
        self.assertEqual(lines1.uom_id, self.env.ref('uom.product_uom_kgm'))
        self.assertEqual(sorted(lines2.mapped('quantity')), [20.0, 30.0])
        self.assertEqual(set(lines2.mapped('waste_category_id').ids), {self.category.id, self.category2.id})
        for manifest in (lines1 | lines2).manifest_id:
            self.assertEqual(manifest.company_id, order1.company_id)
            self.assertEqual(manifest.generator_id, self.partner)

        # Called again: the order's lines are not added twice
        order2._automate_compliance_manifest()
        self.assertEqual(len(self._manifest_lines(order2)), 2)

    def test_draft_manifest_reused_and_extended(self):
        """A manifest still in draft (e.g. blocked on compliance codes) gets
        the next order's lines appended; non-draft manifests are not reused."""
        self.env['wm.disposal.facility'].create({'name': 'Man Plant', 'facility_type': 'landfill'})
        Manifest = type(self.env['wm.compliance.manifest'])
        order1 = self._completed(self._order())
        order2 = self._completed(self._order(
            start=datetime.combine(self.today, time(14, 0)),
            lines=[(self.category2, self.product2, 25.0)]))
        with patch.object(Manifest, 'action_submit', autospec=True,
                          side_effect=UserError("Missing compliance codes")):
            order1._automate_compliance_manifest()
            order2._automate_compliance_manifest()
        manifest = self._manifest_lines(order1).manifest_id
        self.assertEqual(len(manifest), 1)
        self.assertEqual(manifest.state, 'draft')
        self.assertEqual(self._manifest_lines(order2).manifest_id, manifest)
        self.assertEqual(sorted(manifest.line_ids.mapped('quantity')), [25.0, 50.0])

        # Once submitted it is no longer extended
        manifest.sudo().with_context(bypass_compliance_lock=True).write({'state': 'submitted'})
        order3 = self._completed(self._order(start=datetime.combine(self.today, time(16, 0))))
        order3._automate_compliance_manifest()
        self.assertNotEqual(self._manifest_lines(order3).manifest_id, manifest)
        self.assertTrue(self._manifest_lines(order3))

    # A failed manifest disposal does not abort gate processing --------------
    def test_gate_entry_survives_manifest_dispose_error(self):
        facility = self.env['wm.disposal.facility'].create({
            'name': 'Man Treatment Plant', 'facility_type': 'treatment', 'license_no': 'MAN-LIC-1',
        })
        transporter = self.env['res.partner'].create({'name': 'Man Transporter'})
        manifest = self.env['wm.compliance.manifest'].create({
            'generator_id': self.partner.id,
            'transporter_id': transporter.id,
            'disposal_facility_id': facility.id,
        })
        manifest.sudo().with_context(bypass_compliance_lock=True).write({'state': 'collected'})
        order = self._order(datetime.combine(self.today, time(9, 0)), state='completed')
        entry = self.env['wm.facility.gate.entry'].create({
            'facility_id': facility.id,
            'vehicle_id': self.vehicle.id,
            'collection_order_id': order.id,
            'confirmed_weight': 1000.0,
            'estimated_weight': 1000.0,
        })
        entry.action_start_weighing()
        Manifest = type(self.env['wm.compliance.manifest'])
        with patch.object(Manifest, 'action_dispose', autospec=True,
                          side_effect=UserError("Cannot dispose a manifest with zero quantity.")):
            entry.action_process_reconciliation()
        self.assertEqual(entry.state, 'accepted')
        self.assertEqual(manifest.state, 'collected')
        self.assertTrue(any('zero quantity' in (m.body or '') for m in entry.message_ids))
