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
"""Tests for Theme PowerFit: model fields, lead cleanup, access rights, trainer photo route, controller data and theme views."""

import base64
import io
from unittest.mock import MagicMock, patch

from PIL import Image
from werkzeug.exceptions import NotFound

from odoo.addons.website.tools import MockRequest
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from odoo.addons.theme_powerfit.controllers.theme_powerfit import ThemePowerfit


@tagged('post_install', '-at_install')
class TestThemePowerfit(TransactionCase):
    """Fast tests that need no browser and no website theme application."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Start every test without trainers or plans so results are predictable.
        cls.env['hr.employee'].search([('is_gym_trainer', '=', True)]).write({'is_gym_trainer': False})
        cls.env['product.template'].search([('is_gym_plan', '=', True)]).write({'is_gym_plan': False})

    # ------------------------------------------------------------------
    # Models
    # ------------------------------------------------------------------
    def test_hr_employee_trainer_fields(self):
        """Trainer fields default to empty and save the values given."""
        staff = self.env['hr.employee'].create({'name': 'Regular Staff'})
        self.assertFalse(staff.is_gym_trainer)
        self.assertEqual(staff.trainer_experience, 0)
        self.assertEqual(staff.trainer_clients, 0)
        self.assertEqual(staff.trainer_rating, 0.0)

        trainer = self.env['hr.employee'].create({
            'name': 'Jane Coach',
            'is_gym_trainer': True,
            'trainer_short_description': 'Certified strength specialist.',
            'trainer_experience': 8,
            'trainer_clients': 250,
            'trainer_rating': 4.9,
            'trainer_instagram': 'https://instagram.com/janecoach',
            'trainer_twitter': 'https://twitter.com/janecoach',
            'trainer_linkedin': 'https://linkedin.com/in/janecoach',
        })
        self.assertTrue(trainer.is_gym_trainer)
        self.assertEqual(trainer.trainer_short_description, 'Certified strength specialist.')
        self.assertEqual(trainer.trainer_experience, 8)
        self.assertEqual(trainer.trainer_clients, 250)
        self.assertAlmostEqual(trainer.trainer_rating, 4.9, places=1)
        self.assertEqual(trainer.trainer_instagram, 'https://instagram.com/janecoach')
        self.assertEqual(trainer.trainer_twitter, 'https://twitter.com/janecoach')
        self.assertEqual(trainer.trainer_linkedin, 'https://linkedin.com/in/janecoach')

    def test_product_template_gym_plan_fields(self):
        """Gym plan fields default to off and save the values given."""
        product = self.env['product.template'].create({'name': 'Water Bottle'})
        self.assertFalse(product.is_gym_plan)

        plan = self.env['product.template'].create({
            'name': 'PowerFit Standard Plan',
            'list_price': 59.0,
            'is_gym_plan': True,
            'gym_plan_category': 'standard',
            'gym_plan_description': 'For serious athletes',
            'membership_details': 'Full Gym Access\nUnlimited Classes',
        })
        self.assertTrue(plan.is_gym_plan)
        self.assertEqual(plan.gym_plan_category, 'standard')
        self.assertEqual(plan.gym_plan_description, 'For serious athletes')
        self.assertIn('Full Gym Access', plan.membership_details)

    def test_crm_lead_description_unescape(self):
        """A description holding 'Selected Gym Plan' is unescaped on create and write."""
        escaped = '&amp;lt;p&amp;gt;Interested&amp;lt;/p&amp;gt;&amp;lt;br/&amp;gt;Selected Gym Plan : Standard'
        lead = self.env['crm.lead'].create({'name': 'Plan enquiry', 'description': escaped})
        self.assertIn('Interested', str(lead.description))
        self.assertIn('Selected Gym Plan : Standard', str(lead.description))
        self.assertNotIn('&lt;', str(lead.description))
        self.assertNotIn('&amp;', str(lead.description))

        other = self.env['crm.lead'].create({'name': 'General', 'description': '&lt;p&gt;General enquiry&lt;/p&gt;'})
        self.assertIn('&lt;p&gt;General enquiry&lt;/p&gt;', other.description)
        other.write({'description': escaped})
        self.assertNotIn('&lt;', str(other.description))
        self.assertIn('Selected Gym Plan : Standard', str(other.description))

    def test_crm_lead_batch_and_plain_writes(self):
        """Several leads at once, and writes that must leave the description alone."""
        escaped = '&amp;lt;b&amp;gt;Hi&amp;lt;/b&amp;gt; Selected Gym Plan : Basic'
        leads = self.env['crm.lead'].create([
            {'name': 'Plan lead', 'description': escaped},
            {'name': 'Empty lead', 'description': False},
            {'name': 'No description lead'},
            {'name': 'Plain lead', 'description': '&lt;p&gt;Hello&lt;/p&gt;'},
        ])
        self.assertIn('<b>Hi</b> Selected Gym Plan : Basic', str(leads[0].description))
        self.assertFalse(leads[1].description)
        self.assertFalse(leads[2].description)
        self.assertIn('&lt;p&gt;Hello&lt;/p&gt;', leads[3].description)

        leads[2].write({'name': 'Renamed lead'})
        self.assertFalse(leads[2].description)
        leads[1].write({'description': False})
        self.assertFalse(leads[1].description)
        leads[3].write({'description': '&lt;p&gt;Other&lt;/p&gt;'})
        self.assertIn('&lt;p&gt;Other&lt;/p&gt;', leads[3].description)
        leads[2].write({'description': '<p>Selected Gym Plan : Premium</p>'})
        self.assertIn('<p>Selected Gym Plan : Premium</p>', str(leads[2].description))

    # ------------------------------------------------------------------
    # Access rights
    # ------------------------------------------------------------------
    def test_public_and_portal_cannot_read_employees(self):
        """Public and portal users get no access to the private employee model."""
        portal_user = self.env['res.users'].create({
            'name': 'PowerFit Portal User',
            'login': 'powerfit_portal_test',
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        trainer = self.env['hr.employee'].create({'name': 'ACL Trainer', 'is_gym_trainer': True})
        for user in (self.env.ref('base.public_user'), portal_user):
            with self.assertRaises(AccessError):
                trainer.with_user(user).read(['name'])

    @staticmethod
    def _png_bytes():
        """Return a tiny valid PNG image."""
        buffer = io.BytesIO()
        Image.new('RGB', (4, 4), (230, 57, 70)).save(buffer, 'PNG')
        return buffer.getvalue()

    def test_trainer_image_route(self):
        """Only the photo of a gym trainer is served; anything else is not found."""
        image = base64.b64encode(self._png_bytes())
        trainer = self.env['hr.employee'].create({'name': 'Photo Trainer', 'is_gym_trainer': True, 'image_1920': image})
        not_trainer = self.env['hr.employee'].create({'name': 'Staff', 'image_1920': image})
        route = ThemePowerfit.trainer_image.__wrapped__
        with MockRequest(self.env):
            for record_id in (not_trainer.id, 0):
                with self.assertRaises(NotFound):
                    route(ThemePowerfit(), record_id)
            self.assertEqual(route(ThemePowerfit(), trainer.id).status_code, 200)

    # ------------------------------------------------------------------
    # Controller data
    # ------------------------------------------------------------------
    def test_controller_trainers(self):
        """Only gym trainers are returned, oldest first."""
        with MockRequest(self.env):
            self.assertFalse(ThemePowerfit()._get_gym_trainers())
        first = self.env['hr.employee'].create({'name': 'Trainer One', 'is_gym_trainer': True})
        second = self.env['hr.employee'].create({'name': 'Trainer Two', 'is_gym_trainer': True})
        self.env['hr.employee'].create({'name': 'Not A Trainer'})
        with MockRequest(self.env):
            trainers = ThemePowerfit()._get_gym_trainers()
        self.assertEqual(trainers.ids, [first.id, second.id])

    def test_controller_plans_sorted_and_active_only(self):
        """Plans come back Basic, Standard, Premium, then the rest; archived plans are left out."""
        create = self.env['product.template'].create
        premium = create({'name': 'Premium', 'is_gym_plan': True, 'gym_plan_category': 'premium'})
        other = create({'name': 'Other', 'is_gym_plan': True})
        basic = create({'name': 'Basic', 'is_gym_plan': True, 'gym_plan_category': 'basic'})
        standard = create({'name': 'Standard', 'is_gym_plan': True, 'gym_plan_category': 'standard'})
        create({'name': 'Archived', 'is_gym_plan': True, 'gym_plan_category': 'basic', 'active': False})
        create({'name': 'Not a plan', 'gym_plan_category': 'basic'})
        with MockRequest(self.env):
            plans = ThemePowerfit()._get_gym_plans()
        self.assertEqual(plans.ids, [basic.id, standard.id, premium.id, other.id])

    def test_controller_pages_render_expected_templates(self):
        """Each page route renders its own template, with trainers and plans where needed."""
        trainer = self.env['hr.employee'].create({'name': 'Page Trainer', 'is_gym_trainer': True})
        plan = self.env['product.template'].create({'name': 'Page Plan', 'is_gym_plan': True})
        controller = ThemePowerfit()
        request = MagicMock(env=self.env)
        with patch('odoo.addons.theme_powerfit.controllers.theme_powerfit.request', request):
            for method, template in (
                (ThemePowerfit.services_page.__wrapped__, 'theme_powerfit.powerfit_services_page'),
                (ThemePowerfit.about_page.__wrapped__, 'theme_powerfit.powerfit_about_us_page'),
                (ThemePowerfit.contact_page.__wrapped__, 'theme_powerfit.powerfit_contact_us_page'),
            ):
                request.render.reset_mock()
                method(controller)
                request.render.assert_called_once_with(template)

            request.render.reset_mock()
            ThemePowerfit.trainers_page.__wrapped__(controller)
            template, values = request.render.call_args.args
            self.assertEqual(template, 'theme_powerfit.powerfit_trainers_page')
            self.assertEqual(values['trainers'], trainer)

            request.render.reset_mock()
            ThemePowerfit.membership_page.__wrapped__(controller)
            template, values = request.render.call_args.args
            self.assertEqual(template, 'theme_powerfit.powerfit_membership_page')
            self.assertEqual(values['gym_plans'], plan)

    # ------------------------------------------------------------------
    # Theme views
    # ------------------------------------------------------------------
    def test_theme_page_templates_exist(self):
        """Every page the controller renders is shipped as a theme template."""
        for name in ('services', 'trainers', 'membership', 'about_us', 'contact_us'):
            key = 'theme_powerfit.powerfit_%s_page' % name
            self.assertTrue(
                self.env['theme.ir.ui.view'].search_count([('key', '=', key)]),
                'Missing theme template %s' % key,
            )
