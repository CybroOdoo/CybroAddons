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

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestComplianceSamples(TransactionCase):

    def test_manifest(self):
        done, live = self.env.ref('wm_compliance.manifest_done'), self.env.ref('wm_compliance.manifest_live')
        self.assertEqual(done.state, 'disposed')
        certificate = self.env['wm.compliance.certificate'].search([('manifest_id', '=', done.id)])
        self.assertEqual(certificate.state, 'issued')
        self.assertEqual(certificate.quantity, 820)
        report = self.env['ir.actions.report']
        for name, record, title in (
            ('manifest', done, 'BORDEREAU DE SUIVI DES DÉCHETS'),
            ('certificate', certificate, 'Certificat de conformité environnementale'),
        ):
            # French for a French-speaking producer, whatever the user's language
            html = report.with_context(lang='en_US')._render_qweb_html(
                f'wm_compliance.report_compliance_{name}_template', record.ids)[0].decode()
            self.assertIn(title, html)
        live.action_submit()
        live.action_collect()
        live.action_dispose()
        self.assertEqual(live.state, 'disposed')
