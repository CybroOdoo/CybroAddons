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
from odoo.exceptions import ValidationError
from .common import PharmaReturnsRecallCommon


class TestResCompany(PharmaReturnsRecallCommon):
    """Tests for res.company pharma_returns_recall settings."""

    def test_company_day_thresholds_must_be_non_negative(self):
        """Negative complaint or expiry day thresholds raise ValidationError."""
        self.company.pharma_complaint_critical_days = 2
        self.assertEqual(self.company.pharma_complaint_critical_days, 2)
        with self.assertRaises(ValidationError):
            self.company.pharma_near_expiry_return_days = -1
        with self.assertRaises(ValidationError):
            self.company.pharma_complaint_major_days = -5

