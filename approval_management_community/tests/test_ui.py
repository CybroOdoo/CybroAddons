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
"""Browser tests of the two OWL pieces: the status panel (F6) and the button picker (F1)."""
from odoo.tests import HttpCase, tagged

from .common import ApprovalData

WAIT = """
const wait = async (selector, text) => {
    for (let i = 0; i < 150; i++) {
        const el = [...document.querySelectorAll(selector)].find(e => !text || e.textContent.includes(text));
        if (el) return el;
        await new Promise(r => setTimeout(r, 100));
    }
    throw new Error("not found: " + selector + " " + (text || ""));
};
"""


@tagged('post_install', '-at_install', 'amc_ui')
class TestPanelBrowser(ApprovalData, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_approval_data()

    def test_approve_from_the_panel(self):
        self.make_flow(levels=[self.level(name='Lead')])
        record = self.partner('Panel Document')
        self.click(self.requester, record)
        self.browser_js(
            '/odoo/res.partner/%d' % record.id,
            "(async () => {" + WAIT + """
                await wait('.o_approval_management_panel', 'Waiting for approval');
                await wait('.o_approval_management_panel', 'Lead');
                (await wait('.o_approval_management_panel button', 'Approve')).click();
                await wait('.o_approval_management_panel.alert-success', 'Approved');
                console.log('test successful');
            })().catch(e => console.error(e.message));""",
            ready="odoo.isReady", login=self.approver.login, timeout=60)
        self.env.invalidate_all()
        self.assertEqual(self.requests_of(record).state, 'approved')
        self.assertTrue(record.comment)

    def test_button_picker_offers_labels(self):
        flow = self.make_flow()
        action = self.env.ref('approval_management_community.approval_management_flow_menu').action
        self.browser_js(
            '/odoo/action-%d/%d' % (action.id, flow.id),
            "(async () => {" + WAIT + """
                const input = await wait('div[name="button_key"] input');
                input.click();
                await wait('.o_select_menu_item', 'Archive It');
                const item = await wait('.o_select_menu_item', 'Stamp (Action menu)');
                if ([...document.querySelectorAll('.o_select_menu_item')].some(e => e.textContent.includes('action_')))
                    throw new Error('technical name offered');
                item.click();
                console.log('test successful');
            })().catch(e => console.error(e.message));""",
            ready="odoo.isReady", login=self.admin.login, timeout=60)
