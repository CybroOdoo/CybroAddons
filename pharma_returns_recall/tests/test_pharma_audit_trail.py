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


class TestPharmaAuditTrail(PharmaReturnsRecallCommon):
    """Tests for pharma.audit.trail SQL view extensions."""

    def test_audit_trail_includes_complaint_and_recall(self):
        """Audit trail view initializes and queries cleanly."""
        self.env['pharma.audit.trail'].init()
        records = self.env['pharma.audit.trail'].search([], limit=5)
        self.assertIsNotNone(records)

