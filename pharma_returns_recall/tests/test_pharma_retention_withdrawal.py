# -*- coding: utf-8 -*-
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
from .common import PharmaReturnsRecallCommon


class TestPharmaRetentionWithdrawal(PharmaReturnsRecallCommon):
    """Tests for pharma.retention.withdrawal display_name."""

    def test_withdrawal_display_name(self):
        """Display name combines sample name and reference/date."""
        self.tablet_tmpl.write({
            'retention_required': True,
            'retention_period_months': 12,
            'retention_location_id': self.retention_location.id,
        })
        self.released_lot.action_create_retention_sample()
        sample = self.released_lot.retention_sample_ids
        sample.retained_qty = 5.0
        sample.action_confirm()

        withdrawal = self.env['pharma.retention.withdrawal'].create({
            'sample_id': sample.id,
            'purpose': 'recall',
            'quantity': 1.0,
            'reason': 'Test withdrawal',
            'reference': 'REC-TEST-001',
        })
        self.assertIn(sample.name, withdrawal.display_name)
        self.assertIn('REC-TEST-001', withdrawal.display_name)

