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
from odoo import api, fields, models


class PharmaAiAnalysisWizard(models.TransientModel):
    """Popup wizard showing point-by-point AI verification findings and Registration Score."""
    _name = 'pharma.ai.analysis.wizard'
    _description = 'AI Verification Analysis Details'

    title = fields.Char(readonly=True)
    passing_probability = fields.Float(string='Registration Score (%)', readonly=True)
    verdict = fields.Selection(
        selection=[
            ('high_pass', 'Likely Pass'),
            ('review', 'Needs Review'),
            ('high_risk', 'High Risk / Likely Fail'),
        ],
        string='AI Assessment',
        readonly=True,
    )
    provider_label = fields.Char(string='AI Provider', readonly=True)
    analyzed_at = fields.Datetime(string='Analyzed On', readonly=True)
    summary = fields.Text(string='Overall Summary', readonly=True)
    finding_ids = fields.One2many(
        comodel_name='pharma.ai.analysis.wizard.line',
        inverse_name='wizard_id',
        string='All AI Analysis Points',
        readonly=True,
    )
    question_finding_ids = fields.One2many(
        comodel_name='pharma.ai.analysis.wizard.line',
        compute='_compute_categorized_findings',
        string='Questions & Answers Findings',
    )
    document_finding_ids = fields.One2many(
        comodel_name='pharma.ai.analysis.wizard.line',
        compute='_compute_categorized_findings',
        string='Documents & Authenticity Findings',
    )
    expiry_finding_ids = fields.One2many(
        comodel_name='pharma.ai.analysis.wizard.line',
        compute='_compute_categorized_findings',
        string='Expiry Dates Findings',
    )

    @api.depends('finding_ids', 'finding_ids.category')
    def _compute_categorized_findings(self):
        for rec in self:
            rec.question_finding_ids = rec.finding_ids.filtered(lambda line: line.category == 'questions')
            rec.document_finding_ids = rec.finding_ids.filtered(lambda line: line.category == 'documents')
            rec.expiry_finding_ids = rec.finding_ids.filtered(lambda line: line.category == 'expiry')


class PharmaAiAnalysisWizardLine(models.TransientModel):
    """Individual AI verification bullet point shown inside the analysis popup wizard."""
    _name = 'pharma.ai.analysis.wizard.line'
    _description = 'AI Verification Analysis Point'
    _order = 'sequence, id'

    wizard_id = fields.Many2one(
        comodel_name='pharma.ai.analysis.wizard',
        required=True,
        ondelete='cascade',
    )
    sequence = fields.Integer(default=10)
    category = fields.Selection(
        selection=[
            ('questions', 'Questions & Answers'),
            ('documents', 'Documents & Authenticity'),
            ('expiry', 'Expiry Dates & Validity'),
            ('scoring', 'Probability Basis'),
        ],
        string='Check Area',
        readonly=True,
    )
    status = fields.Selection(
        selection=[
            ('pass', 'Passed'),
            ('warning', 'Warning'),
            ('fail', 'Failed / Risk'),
        ],
        string='Result',
        readonly=True,
    )
    point_title = fields.Char(string='Point', readonly=True)
    details = fields.Text(string='AI Findings', readonly=True)

