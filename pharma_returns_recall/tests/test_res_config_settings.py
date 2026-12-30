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


class TestResConfigSettings(PharmaReturnsRecallCommon):
    """Tests for res.config.settings pharma_returns_recall fields."""

    def test_settings_sync_with_company(self):
        """Settings transient model reads/writes company pharma fields."""
        settings = self.env['res.config.settings'].create({
            'pharma_complaint_critical_days': 3,
            'pharma_near_expiry_return_days': 60,
        })
        settings.execute()
        self.assertEqual(self.company.pharma_complaint_critical_days, 3)
        self.assertEqual(self.company.pharma_near_expiry_return_days, 60)

