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
#############################################################################
from odoo import Command
from odoo.tests import HttpCase, tagged

from .common import AqmCommon

# Wait for the view, click every notebook tab one after the other, wait for
# lazy widgets (charts / gauges) and only then report success. Any OwlError or
# console.error makes browser_js fail the test.
OPEN_ALL_TABS = """
(async () => {
    const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    const waitFor = async (selector, label) => {
        for (let i = 0; i < 100; i++) {
            const el = document.querySelector(selector);
            if (el) { return el; }
            await sleep(100);
        }
        throw new Error(`${label}: "${selector}" not found`);
    };
    await waitFor(%(ready)r, %(label)r);
    for (const tab of document.querySelectorAll('.o_notebook_headers .nav-link')) {
        tab.click();
        await sleep(400);
    }
    if (%(expect)r) {
        await waitFor(%(expect)r, %(label)r);
    }
    await sleep(800);
    console.log('test successful');
})();
"""


@tagged('post_install', '-at_install', 'aqm', 'aqm_ui')
class TestUi(HttpCase, AqmCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        admin = cls.env.ref('base.user_admin')
        admin.group_ids = [Command.link(cls.env.ref('advanced_quality_management.group_quality_manager').id)]

        # receipt with a failed check -> vendor score, alert, failure costs
        cls.picking = cls._create_receipt([(cls.product, 5)])
        cls.check = cls.picking.check_ids
        cls._run(cls.check, 'fail')
        cls.alert = cls.check.alert_id

        cls.point_mo = cls.env['quality.point'].create({
            'title': 'Final inspection', 'picking_type_id': cls.manu_type.id,
            'team_id': cls.team.id, 'validation_type': 'measurement',
            'norm': 120, 'tolerance_min': 100, 'tolerance_max': 130, 'norm_unit': 'mm',
        })
        cls.mo = cls.env['mrp.production'].create({
            'product_id': cls.product.id, 'product_qty': 1, 'picking_type_id': cls.manu_type.id})
        cls.mo.action_confirm()

        cls.prevention = cls.env['quality.cost.prevention'].create({
            'name': 'Supplier audit', 'product_id': cls.product.id, 'cost_amount': 2000})
        cls.po = cls.env['purchase.order'].create({
            'partner_id': cls.vendor.id,
            'order_line': [Command.create({'product_id': cls.product.id, 'product_qty': 1})],
        })

    def _open(self, url, ready='.o_form_view', expect='', label=None):
        code = OPEN_ALL_TABS % {'ready': ready, 'expect': expect, 'label': label or url}
        self.browser_js(url, code, login='admin', timeout=90)

    # ------------------------------------------------------------ regression
    def test_partner_quality_tab_gauge(self):
        """screenshot15: Quality Performance tab with the score gauge."""
        self._open(f'/odoo/m-res.partner/{self.vendor.id}',
                   expect='.o_field_gauge canvas', label='partner gauge')

    # ---------------------------------------------------------- module forms
    def test_quality_check_form(self):
        self._open(f'/odoo/m-quality.check/{self.check.id}')

    def test_quality_alert_form(self):
        self._open(f'/odoo/m-quality.alert/{self.alert.id}')

    def test_quality_point_form(self):
        self._open(f'/odoo/m-quality.point/{self.point_receipt.id}')
        self._open(f'/odoo/m-quality.point/{self.point_mo.id}')

    def test_quality_team_form(self):
        self._open(f'/odoo/m-quality.team/{self.team.id}')

    def test_cost_forms(self):
        self._open(f'/odoo/m-quality.cost/{self.prevention.quality_cost_id.id}')
        self._open(f'/odoo/m-quality.cost.prevention/{self.prevention.id}')
        appraisal = self.env['quality.cost.appraisal'].search([('check_id', '=', self.check.id)])
        self._open(f'/odoo/m-quality.cost.appraisal/{appraisal.id}')

    # ------------------------------------------------- inherited core forms
    def test_mo_form_scanner_codes(self):
        """screenshot19: QR code and barcode images on the MO."""
        self._open(f'/odoo/m-mrp.production/{self.mo.id}',
                   expect='div[name=mo_qr_code] img', label='MO QR')

    def test_picking_form(self):
        self._open(f'/odoo/m-stock.picking/{self.picking.id}')

    def test_purchase_order_form(self):
        self._open(f'/odoo/m-purchase.order/{self.po.id}')

    def test_product_form(self):
        self._open(f'/odoo/m-product.template/{self.product.product_tmpl_id.id}')

    # ------------------------------------------------- lists, settings, dashboards
    def test_lists(self):
        for xmlid in ('action_quality_check', 'action_quality_alert', 'action_quality_point',
                      'action_quality_team', 'action_quality_cost', 'action_quality_cost_prevention',
                      'action_quality_cost_appraisal', 'action_quality_cost_internal_failure',
                      'action_quality_cost_external_failure'):
            self._open(f'/odoo/action-advanced_quality_management.{xmlid}',
                       ready='.o_list_view, .o_kanban_view', label=xmlid)

    def test_settings(self):
        self._open('/odoo/action-advanced_quality_management.action_quality_configuration',
                   ready='.o_setting_container, .o_form_view', label='settings')

    def test_dashboards(self):
        self._open('/odoo/action-advanced_quality_management.quality_dashboard_action',
                   ready='.o_action canvas', label='quality dashboard')
        self._open('/odoo/action-advanced_quality_management.quality_coq_dashboard_action',
                   ready='.o_action canvas', label='CoQ dashboard')
