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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
"""Survey question extension to isolate pharma customer registration questions."""
from odoo import fields, models


class SurveyQuestion(models.Model):
    """Tag survey.question records managed by Customer Registration so Surveys menus stay isolated."""
    _inherit = 'survey.question'

    is_pharma_customer_question = fields.Boolean(
        string='Pharma Customer Registration Question',
        default=False,
        copy=False,
        index=True,
        help='Technical flag excluding customer registration questions from standard Survey menus.',
    )
