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
# pylint: disable=import-error
"""Automated tests for university admission models."""
from odoo.tests import TransactionCase


class TestUniversityModels(TransactionCase):
    """Tests for the university theme's admission models and workflow."""

    @classmethod
    # Odoo test framework requires this exact setup method name.
    def setUpClass(cls):  # pylint: disable=invalid-name
        """Create shared admission records for the test methods."""
        super().setUpClass()
        cls.requirement = cls.env['university.admission.requirement'].create({
            'name': 'Official transcript',
            'sequence': 10,
        })
        cls.application_type = cls.env['university.application.type'].create({
            'name': 'Undergraduate',
            'target_audience': 'First-year applicants',
            'description': 'Bachelor degree application.',
            'requirement_ids': [(6, 0, [cls.requirement.id])],
            'cta_text': 'Apply now',
            'cta_url': '/apply/form',
        })
        cls.admission_round = cls.env['university.admission.round'].create({
            'name': 'Regular Decision',
            'deadline_date_str': 'January 1',
            'decision_date_str': 'March 31',
            'sequence': 20,
        })

    def test_application_creation_and_default_state(self):
        """Check application creation, default status and linked records."""
        application = self.env['university.application'].create({
            'name': 'Test Applicant',
            'email': 'applicant@example.com',
            'application_type_id': self.application_type.id,
            'admission_round_id': self.admission_round.id,
        })
        self.assertEqual(application.state, 'submitted')
        self.assertEqual(application.application_type_id, self.application_type)
        self.assertEqual(application.admission_round_id, self.admission_round)

    def test_application_required_fields(self):
        """Ensure applicant name and email are declared as required fields.

        Missing required Char values are enforced by PostgreSQL NOT NULL in
        this model, so attempting create() without them raises a database
        IntegrityError rather than an Odoo ValidationError. Inspect the field
        definitions instead of deliberately triggering a database error.
        """
        application_model = self.env['university.application']
        self.assertTrue(application_model._fields['name'].required)
        self.assertTrue(application_model._fields['email'].required)

    def test_application_review_workflow(self):
        """Check transitions through the application review stages."""
        application = self.env['university.application'].create({
            'name': 'Workflow Applicant',
            'email': 'workflow@example.com',
        })
        application.action_set_in_review()
        self.assertEqual(application.state, 'in_review')
        application.action_accept()
        self.assertEqual(application.state, 'accepted')
        application.action_reject()
        self.assertEqual(application.state, 'rejected')

    def test_application_type_requirements_relation(self):
        """Check application types expose their configured requirements."""
        self.assertIn(self.requirement, self.application_type.requirement_ids)

    def test_admission_round_sequence_order(self):
        """Check admission rounds are ordered by their sequence."""
        earlier_round = self.env['university.admission.round'].create({
            'name': 'Early Decision',
            'deadline_date_str': 'November 1',
            'decision_date_str': 'December 15',
            'sequence': 5,
        })
        rounds = self.env['university.admission.round'].search([
            ('id', 'in', [self.admission_round.id, earlier_round.id]),
        ])
        self.assertEqual(rounds[0], earlier_round)

    def test_faq_creation(self):
        """Check FAQ records can be created with question and answer."""
        faq = self.env['university.faq'].create({
            'question': 'When can I apply?',
            'answer': '<p>Applications are open now.</p>',
        })
        self.assertEqual(faq.question, 'When can I apply?')
        self.assertTrue(faq.answer)


class UniversityProgramTest(TransactionCase):
    """Basic integrity checks for backend-managed program content."""

    def test_program_requires_category(self):
        """test case for category"""
        category = self.env['university.program.category'].create({'name': 'Test Category'})
        program = self.env['university.program'].create({
            'name': 'Test Program', 'category_id': category.id,
        })
        self.assertEqual(program.category_id, category)
        self.assertTrue(program.website_published)

    def test_program_category_count(self):
        """test case for category count"""
        category = self.env['university.program.category'].create({'name': 'Test Category'})
        self.env['university.program'].create({
            'name': 'Program One', 'category_id': category.id,
        })
        self.assertEqual(category.program_count, 1)
