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

from types import SimpleNamespace
from unittest.mock import patch


from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestThemeUniversityData(TransactionCase):
    """Check that the theme's important XML data is available after install."""

    def test_page_templates_are_installed(self):
        template_xmlids = [
            'theme_university.university_homepage',
            'theme_university.university_apply_page',
            'theme_university.university_academics_page',
            'theme_university.university_campus_life_page',
            'theme_university.university_research_page',
            'theme_university.university_about_page',
            'theme_university.university_undergraduate_page',
            'theme_university.university_graduate_page',
            'theme_university.university_online_page',
            'theme_university.university_events_page',
            'theme_university.university_research_centers_page',
            'theme_university.university_housing_dining_page',
            'theme_university.university_clubs_orgs_page',
            'theme_university.university_athletics_page',
            'theme_university.university_health_wellness_page',
        ]
        for xmlid in template_xmlids:
            with self.subTest(xmlid=xmlid):
                self.assertTrue(
                    self.env.ref(xmlid, raise_if_not_found=False),
                    'Missing QWeb template: %s' % xmlid,
                )

    def test_crm_application_tag_is_installed(self):
        tag = self.env.ref(
            'theme_university.tag_university_app', raise_if_not_found=False,
        )
        self.assertTrue(tag, 'University application CRM tag is missing.')
        self.assertEqual(tag.name, 'University Application')

    def test_default_website_menus_are_installed(self):
        expected = {
            'simple_theme_menu_academics': ('Academics', '/academics', 20),
            'simple_theme_menu_campus_life': ('Campus Life', '/campus-life', 30),
            'simple_theme_menu_research': ('Research', '/research', 40),
            'simple_theme_menu_about': ('About', '/about', 50),
            'simple_theme_menu_events': ('Events', '/events', 60),
        }
        for xmlid, (name, url, sequence) in expected.items():
            menu = self.env.ref(
                'theme_university.%s' % xmlid, raise_if_not_found=False,
            )
            with self.subTest(xmlid=xmlid):
                self.assertTrue(menu, 'Missing default menu: %s' % xmlid)
                self.assertEqual((menu.name, menu.url, menu.sequence),
                                 (name, url, sequence))

    def test_rebuild_menus_without_http(self):
        """The rebuild controller can be exercised directly without a client."""
        from odoo.addons.theme_university.controllers import main

        website = self.env.ref('base.default_website')

        controller_request = SimpleNamespace(
            env=self.env,
            website=website,
        )

        with patch.object(main, 'request', controller_request):
            result = main.UniversityWebsite().rebuild_university_menus()

            self.assertEqual(
                result.get_data(as_text=True),
                'Menus successfully rebuilt! Please go back to your homepage.'
            )

            menu_env = self.env['website.menu']
            academics = menu_env.search([
                ('name', '=', 'Academics'),
                ('url', '=', '/academics'),
                ('parent_id', '=', website.menu_id.id),
                ('website_id', '=', website.id),
            ])

            self.assertEqual(len(academics), 1)
            self.assertEqual(academics.parent_id, website.menu_id)

            children = menu_env.search([
                ('parent_id', '=', academics.id)
            ])

            self.assertEqual(
                set(children.mapped('url')),
                {
                    '/academics',
                    '/academics/graduate',
                    '/academics/undergraduate',
                    '/academics/online-learning',
                    '/research/centers',
                },
            )
            self.assertEqual(
                len(children.filtered(lambda menu: menu.name == 'Academics')),
                1,
            )

            # Ensure rerunning does not create duplicate menus.
            main.UniversityWebsite().rebuild_university_menus()

            self.assertEqual(
                menu_env.search_count([
                    ('name', '=', 'Academics'),
                    ('url', '=', '/academics'),
                    ('parent_id', '=', website.menu_id.id),
                    ('website_id', '=', website.id),
                ]),
                1,
            )
