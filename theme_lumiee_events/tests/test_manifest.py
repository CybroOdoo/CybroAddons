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
import ast
import os
from odoo.tests import common, tagged
from odoo.modules.module import get_manifest


@tagged('post_install', '-at_install')
class TestThemeLumieeEventsManifest(common.TransactionCase):
    """Test suite for theme_lumiee_events module manifest and file integrity."""

    def setUp(self):
        super().setUp()
        self.module_name = 'theme_lumiee_events'
        self.module_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.manifest = self._get_manifest()

    def _get_manifest(self):
        """Retrieve the manifest dictionary via Odoo API or ast.literal_eval fallback."""
        manifest = get_manifest(self.module_name)
        if manifest:
            return manifest
        manifest_path = os.path.join(self.module_path, '__manifest__.py')
        with open(manifest_path, 'r', encoding='utf-8') as f:
            return ast.literal_eval(f.read())

    def test_01_manifest_metadata(self):
        """Validate key manifest properties."""
        manifest = self.manifest
        self.assertEqual(manifest.get('name'), 'Theme Lumiee Events')
        self.assertEqual(manifest.get('version'), '17.0.1.0.0')
        self.assertEqual(manifest.get('category'), 'Theme/Corporate')
        self.assertEqual(manifest.get('license'), 'LGPL-3')
        self.assertEqual(manifest.get('author'), 'Cybrosys Techno Solutions')
        self.assertTrue(manifest.get('installable'), "Module must be marked installable.")

    def test_02_manifest_dependencies(self):
        """Validate required module dependencies."""
        depends = self.manifest.get('depends', [])
        self.assertIn('website', depends, "Module must depend on website.")
        self.assertIn('mail', depends, "Module must depend on mail.")

    def test_03_data_files_exist(self):
        """Ensure all data and view files declared in manifest exist on disk."""
        data_files = self.manifest.get('data', [])
        self.assertTrue(len(data_files) > 0, "Manifest should declare data files.")
        for relative_file in data_files:
            file_path = os.path.join(self.module_path, relative_file)
            self.assertTrue(
                os.path.isfile(file_path),
                f"Data file '{relative_file}' declared in manifest does not exist at {file_path}"
            )

    def test_04_asset_files_exist(self):
        """Ensure all asset files declared in manifest exist on disk."""
        assets = self.manifest.get('assets', {})
        self.assertIn('web._assets_primary_variables', assets)
        self.assertIn('web.assets_frontend', assets)

        for bundle_name, asset_list in assets.items():
            for asset_path in asset_list:
                # Remove module name prefix if present (e.g. 'theme_lumiee_events/static/...')
                clean_path = asset_path
                if asset_path.startswith(f"{self.module_name}/"):
                    clean_path = asset_path[len(self.module_name) + 1:]
                abs_path = os.path.join(self.module_path, clean_path)
                self.assertTrue(
                    os.path.isfile(abs_path),
                    f"Asset '{asset_path}' in bundle '{bundle_name}' not found at {abs_path}"
                )

    def test_05_static_images_exist(self):
        """Ensure all essential static images and previews exist on disk."""
        images = self.manifest.get('images', [])
        for image_path in images:
            abs_path = os.path.join(self.module_path, image_path)
            self.assertTrue(
                os.path.isfile(abs_path),
                f"Manifest image '{image_path}' not found at {abs_path}"
            )

        static_img_dir = os.path.join(self.module_path, 'static', 'src', 'img')
        required_images = [
            'banner.png', 'brochure.png', 'favicon.ico',
            'logo.png', 'logo-white.png',
            'img1.png', 'img2.png', 'img3.png', 'img4.png',
            'img5.png', 'img6.png', 'img7.png', 'img8.webp', 'img9.webp'
        ]
        for img_name in required_images:
            img_path = os.path.join(static_img_dir, img_name)
            self.assertTrue(
                os.path.isfile(img_path),
                f"Static image '{img_name}' is missing in {static_img_dir}"
            )
