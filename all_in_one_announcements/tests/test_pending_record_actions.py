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

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPendingRecordActions(TransactionCase):
    """Test the actions opened from the announcement systray panel."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Test Partner'})
        cls.lead = cls.env['crm.lead'].create({'name': 'Test Lead'})
        cls.sale_order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
        })
        cls.purchase_order = cls.env['purchase.order'].create({
            'partner_id': cls.partner.id,
        })

    def _assert_action(self, action, model, record, name):
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['res_model'], model)
        self.assertEqual(action['name'], name)
        self.assertEqual(action['domain'], [('id', '=', record.id)])
        self.assertEqual(action['view_mode'], 'list,form')
        self.assertEqual(action['target'], 'main')

    def test_crm_lead_action(self):
        """The CRM entry opens the selected lead."""
        action = self.env['crm.lead'].get_pending_tasks(self.lead.id)
        self._assert_action(action, 'crm.lead', self.lead, 'CRM')

    def test_sale_order_action(self):
        """The sales entry opens the selected sale order."""
        action = self.env['sale.order'].get_pending_tasks(self.sale_order.id)
        self._assert_action(action, 'sale.order', self.sale_order,
                            'Sale Order')

    def test_purchase_order_action(self):
        """The purchase entry opens the selected purchase order."""
        action = self.env['purchase.order'].get_pending_tasks(
            self.purchase_order.id)
        self._assert_action(action, 'purchase.order', self.purchase_order,
                            'Purchase Order')

    def test_panel_lists_confirmed_orders_and_won_leads(self):
        """Confirmed orders and won leads appear in the systray panel."""
        self.sale_order.write({'state': 'sale'})
        self.purchase_order.write({'state': 'purchase'})
        won_stage = self.env['crm.stage'].search(
            [('is_won', '=', True)], limit=1)
        self.lead.stage_id = won_stage
        result = self.env['project.task'].task_assigned()
        self.assertIn(self.purchase_order.id, [r['id'] for r in result[1]])
        self.assertIn(self.sale_order.id, [r['id'] for r in result[2]])
        self.assertIn(self.lead.id, [r['id'] for r in result[3]])

    def test_unconfirmed_records_not_listed(self):
        """Draft orders and open leads are not listed in the panel."""
        result = self.env['project.task'].task_assigned()
        self.assertNotIn(self.purchase_order.id, [r['id'] for r in result[1]])
        self.assertNotIn(self.sale_order.id, [r['id'] for r in result[2]])
        self.assertNotIn(self.lead.id, [r['id'] for r in result[3]])
