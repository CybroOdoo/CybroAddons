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

from odoo.tests import TransactionCase

from .common import EducationalData, edu_tagged

STATIC_TEMPLATES = [
    'theme_educational.choose_a_category_snippet',
    'theme_educational.choose_a_plan_snippet',
    'theme_educational.faq_snippet',
    'theme_educational.search_course_snippet',
    'theme_educational.top_trending_courses',
    'theme_educational.awards_and_stuff',
]


@edu_tagged
class TestEducationalViews(EducationalData, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._create_edu_data()
        cls.View = cls.env['ir.ui.view'].with_context(website_id=cls.website.id, lang='en_US')

    def test_views_are_loaded(self):
        views = self.env['ir.ui.view'].search([('key', '=like', 'theme_educational.%')])
        self.assertTrue(views)

    def test_inherited_views_combine(self):
        """Every extension view must still find its anchor in the V20 parent."""
        views = self.env['ir.ui.view'].search([
            ('key', '=like', 'theme_educational.%'), ('inherit_id', '!=', False),
        ])
        for view in views:
            with self.subTest(view=view.key):
                root = view
                while root.inherit_id and root.mode != 'primary':
                    root = root.inherit_id
                root.with_context(check_view_ids=view.ids)._get_combined_arch()

    def test_static_templates_render(self):
        for xmlid in STATIC_TEMPLATES:
            with self.subTest(template=xmlid):
                html = self.View._render_template(xmlid, {'lang': 'en_US'})
                self.assertTrue(html)

    def test_snippet_placeholders(self):
        trending = self.View._render_template('theme_educational.top_trending_courses', {'lang': 'en_US'})
        awards = self.View._render_template('theme_educational.awards_and_stuff', {'lang': 'en_US'})
        self.assertIn('o_trending_courses_content', str(trending))
        self.assertIn('o_awards_content', str(awards))

    def test_course_cards_render(self):
        html = self.View._render_template(
            'theme_educational.popular_courses_cards',
            {'courses': self.channel | self.other_channel, 'website': self.website, 'lang': 'en_US'},
        )
        self.assertIn('Edu Course Tagged', str(html))
        self.assertIn('Edu Course Untagged', str(html))

    def test_no_font_awesome_left(self):
        views = self.env['ir.ui.view'].search([('key', '=like', 'theme_educational.%')])
        for view in views:
            with self.subTest(view=view.key):
                self.assertNotIn('fa fa-', view.arch_db or '')