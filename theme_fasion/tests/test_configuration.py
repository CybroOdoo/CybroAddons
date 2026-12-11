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

from odoo import Command
from odoo.tests.common import TransactionCase, new_test_user


class TestFashionConfiguration(TransactionCase):
    def test_wizard_saves_configuration_on_selected_website(self):
        other_website = self.env['website'].search([], limit=1)
        website = self.env['website'].create({'name': 'Fashion test website'})
        category = self.env['product.public.category'].create({'name': 'Fashion test category'})
        initial_categories = other_website.category_ids

        wizard = self.env['theme.fashion.wizard'].create({
            'website_id': website.id,
            'category_ids': [Command.set(category.ids)],
            'smart_clothing_ids': [Command.create({'category_id': category.id})],
            'insta_shopping_ids': [Command.create({
                'insta_link': 'https://www.instagram.com/',
            })],
        })

        self.assertEqual(website.category_ids, category)
        self.assertEqual(website.smart_clothing_ids.category_id, category)
        self.assertEqual(website.insta_shopping_ids.insta_link, 'https://www.instagram.com/')
        self.assertEqual(other_website.category_ids, initial_categories)

        wizard.write({'category_ids': [Command.clear()]})
        self.assertFalse(website.category_ids)
        wizard.unlink()
        self.assertEqual(website.smart_clothing_ids.category_id, category)
        self.assertTrue(website.insta_shopping_ids)

    def test_internal_user_cannot_configure_snippets(self):
        user = new_test_user(self.env, login='fashion_internal', groups='base.group_user')

        for model in ('theme.fashion.wizard', 'smart.clothing', 'insta.shopping'):
            with self.subTest(model=model):
                self.assertFalse(self.env[model].with_user(user).has_access('create'))
