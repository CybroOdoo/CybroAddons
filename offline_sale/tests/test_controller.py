################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestOfflineSaleController(HttpCase):
    """Tests for the routes serving the offline terminal."""

    def test_offline_sale_ui_requires_login(self):
        """Without a session the terminal redirects to the login page."""
        response = self.url_open('/offline_sale/ui', allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        self.assertIn('/web/login', response.headers.get('Location'))

    def test_offline_sale_ui_logged_in(self):
        self.authenticate('admin', 'admin')
        response = self.url_open('/offline_sale/ui')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'offline_sale_root', response.content)
        self.assertIn(b'offline_sale.assets', response.content)

    def test_offline_sale_sw(self):
        response = self.url_open('/offline_sale/sw.js')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get('Content-Type'), 'application/javascript')
        self.assertEqual(response.headers.get('Service-Worker-Allowed'), '/offline_sale/')
        self.assertIn(b'offline-sale-v18', response.content)

    def test_offline_sale_manifest(self):
        response = self.url_open('/offline_sale/manifest.json')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers.get('Content-Type').startswith('application/json'))
        manifest_data = response.json()
        self.assertEqual(manifest_data.get('name'), 'Offline Sales Terminal')
        self.assertEqual(manifest_data.get('start_url'), '/offline_sale/ui')
