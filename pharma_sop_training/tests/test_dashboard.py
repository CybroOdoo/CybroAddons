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
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import PharmaSopCommon


@tagged('post_install', '-at_install')
class TestSopDashboard(PharmaSopCommon):
    """Training and SOP figures on the pharma overview dashboard."""

    def dashboard(self, user=None):
        """The dashboard payload, checked to be free of broken sections."""
        data = self.env['pharma.dashboard'].with_user(user or self.qa_user).get_data()
        self.assertNotIn('Sop Training', data['errors'])
        return data

    def stats(self, data):
        """The figures of the Training and SOPs card, by label."""
        widgets = [w for tab in data['tabs'] for w in tab['widgets']
                   if w['title'] == 'Training and SOPs']
        self.assertEqual(len(widgets), 1)
        return {item['label']: item for item in widgets[0]['items']}

    def test_training_figures(self):
        """Trainings are counted by status; expired and expiring ones are listed."""
        before = self.stats(self.dashboard())
        today = fields.Date.today()
        expired = self.training_of(self.effective_sop('Expired SOP'))
        expired.write({'status': 'expired', 'expiry_date': today - timedelta(days=2)})
        soon = self.training_of(self.effective_sop('Expiring SOP'))
        soon.write({'status': 'passed', 'expiry_date': today + timedelta(days=3)})
        self.effective_sop('Pending SOP')

        data = self.dashboard()
        after = self.stats(data)
        for label in ('Trainings expired', 'Trainings pending',
                      'Trainings expiring within 30 days'):
            self.assertEqual(after[label]['value'], before[label]['value'] + 1, label)
        self.assertEqual(
            self.env['pharma.training'].search_count(
                after['Trainings expired']['action']['domain']),
            after['Trainings expired']['value'])
        self.assertIn('EXPIRED', [row['tag'] for row in data['attention']])
        self.assertIn(soon.id, [row['action'].get('res_id') for row in data['due']])

    def test_sop_figures(self):
        """Overdue reviews are raised, upcoming ones listed and drafts counted."""
        before = self.stats(self.dashboard())
        today = fields.Date.today()
        overdue = self.effective_sop('Overdue SOP')
        overdue.review_due_date = today - timedelta(days=5)
        upcoming = self.effective_sop('Upcoming SOP')
        upcoming.review_due_date = today + timedelta(days=4)
        self.create_sop('Draft SOP')

        data = self.dashboard()
        after = self.stats(data)
        for label in ('SOP reviews overdue', 'SOPs in draft or review'):
            self.assertEqual(after[label]['value'], before[label]['value'] + 1, label)
        self.assertIn(overdue.id, [
            row['action'].get('res_id') for row in data['attention']])
        self.assertIn(upcoming.id, [row['action'].get('res_id') for row in data['due']])

    def test_hidden_without_access(self):
        """A user who may not read trainings or SOPs gets no card."""
        user = self.env['res.users'].create({
            'name': 'No Pharma', 'login': 'sop_no_pharma',
            'group_ids': [(6, 0, self.env.ref('base.group_user').ids)],
        })
        data = self.dashboard(user)
        self.assertNotIn('Training and SOPs', [
            w['title'] for tab in data['tabs'] for w in tab['widgets']])
