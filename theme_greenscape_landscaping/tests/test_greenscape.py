# -*- coding: utf-8 -*-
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
import base64
import io

from PIL import Image

from odoo.addons.http_routing.tests.common import MockRequest
from odoo.addons.theme_greenscape_landscaping.controllers.theme_greenscape_landscaping import GreenscapeController
from odoo.tests.common import TransactionCase, tagged


def _make_sample_image():
    buf = io.BytesIO()
    Image.new('RGB', (10, 10), color='green').save(buf, format='PNG')
    return base64.b64encode(buf.getvalue()).decode('ascii')


SAMPLE_IMAGE = _make_sample_image()


@tagged('post_install', '-at_install')
class TestGreenscapeProject(TransactionCase):

    def test_project_crud_and_ordering(self):
        """Verify GreenscapeProject creation, defaults, and ordering."""
        Project = self.env['greenscape.project']
        proj_old = Project.create({
            'name': 'Old Garden',
            'category': 'garden',
            'image': SAMPLE_IMAGE,
            'location': 'Pasadena, CA',
            'year': '2023',
            'description': 'Cottage garden redesign.',
        })
        proj_new = Project.create({
            'name': 'Modern Patio',
            'category': 'hardscaping',
            'image': SAMPLE_IMAGE,
            'location': 'Bel Air, CA',
            'year': '2025',
            'is_published': False,
        })
        self.assertTrue(proj_old.is_published)
        self.assertFalse(proj_new.is_published)

        ordered = Project.search([('id', 'in', [proj_old.id, proj_new.id])])
        self.assertEqual(ordered[0], proj_new)
        self.assertEqual(ordered[1], proj_old)


@tagged('post_install', '-at_install')
class TestGreenscapeController(TransactionCase):

    def test_services_and_projects_controllers(self):
        """Verify /services and /projects controllers render with published projects."""
        website = self.env['website'].search([], limit=1)
        theme_module = self.env['ir.module.module'].search([
            ('name', '=', 'theme_greenscape_landscaping'),
        ], limit=1)
        if website and theme_module and website.theme_id != theme_module:
            theme_module.with_context(load_all_views=True)._theme_load(website)

        Project = self.env['greenscape.project']
        pub_proj = Project.create({
            'name': 'Published Oasis',
            'category': 'residential',
            'image': SAMPLE_IMAGE,
            'location': 'Los Angeles, CA',
            'year': '2026',
            'is_published': True,
        })
        priv_proj = Project.create({
            'name': 'Hidden Draft',
            'category': 'commercial',
            'image': SAMPLE_IMAGE,
            'location': 'Glendale, CA',
            'year': '2026',
            'is_published': False,
        })

        published = Project.search([('is_published', '=', True)])
        self.assertIn(pub_proj, published)
        self.assertNotIn(priv_proj, published)

        controller = GreenscapeController()
        with MockRequest(self.env, website=website):
            services_resp = controller.services_page()
            self.assertEqual(services_resp.status_code, 200)

            projects_resp = controller.projects_page()
            self.assertEqual(projects_resp.status_code, 200)
