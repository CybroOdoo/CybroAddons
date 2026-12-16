# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
from odoo import api, fields, models

# Sections a pack can hold, in their usual order. Each is one of
# the kit's reports, printed with the dates of the fiscal year.
PACK_SECTIONS = [
    ('balance_sheet', "Balance Sheet"),
    ('profit_loss', "Profit and Loss"),
    ('cash_flow', "Cash Flow Statement"),
    ('trial_balance', "Trial Balance"),
    ('aged_receivable', "Aged Receivable"),
    ('aged_payable', "Aged Payable"),
    ('depreciation_summary', "Depreciation Summary"),
    ('tax_report', "Tax Report"),
    ('budget_performance', "Budget Performance"),
]


class AccountStatementsPackLayout(models.Model):
    """What a Annual Statement Pack holds and in which order: the
    reports, the Year at a Glance page, the notes and who signs it off.
    Set up once, printed for every fiscal year."""
    _name = 'account.statements.pack.layout'
    _description = 'Statement Pack Layout'
    _order = 'sequence, id'
    _check_company_auto = True

    name = fields.Char(string="Name", required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', string="Company",
        default=lambda self: self.env.company.root_id,
        help="Leave empty to offer this layout to every company.")
    cover_note = fields.Char(
        string="Cover Line", translate=True,
        help="A line under the title of the cover, e.g. \"For the annual "
             "general meeting\".")
    with_prior_year = fields.Boolean(
        string="With Prior Year", default=True,
        help="The reports that can compare show the prior year beside "
             "the year, with the variance.")
    year_at_a_glance = fields.Boolean(
        string="Year at a Glance", default=True,
        help="A page of headline figures (revenue, margin, result, cash, "
             "receivables, DSO, current ratio) against the prior year.")
    automatic_notes = fields.Boolean(
        string="Automatic Notes", default=True,
        help="Notes the kit writes from the books: fixed assets of the "
             "year and the year-end closing entry.")
    sign_off = fields.Boolean(
        string="Sign-Off Page", default=True,
        help="A last page with a signature block for each person below.")
    section_ids = fields.One2many(
        'account.statements.pack.section', 'layout_id', string="Reports",
        copy=True)
    note_ids = fields.One2many(
        'account.statements.pack.note', 'layout_id', string="Notes",
        copy=True)
    signatory_ids = fields.One2many(
        'account.statements.pack.signatory', 'layout_id',
        string="Signed Off By", copy=True)

    @api.model
    def _default_layout(self, company):
        """The first layout for ``company`` (its own, else a shared one)."""
        return self.search([('company_id', 'in', [company.root_id.id, False])],
                           order='company_id, sequence, id', limit=1)


class AccountStatementsPackSection(models.Model):
    _name = 'account.statements.pack.section'
    _description = 'Statement Pack Report'
    _order = 'sequence, id'

    layout_id = fields.Many2one(
        'account.statements.pack.layout', required=True, ondelete='cascade',
        index=True)
    sequence = fields.Integer(default=10)
    section = fields.Selection(PACK_SECTIONS, string="Report", required=True)

    _unique_section = models.Constraint(
        'UNIQUE (layout_id, section)',
        'A report can be in a layout only once.')


class AccountStatementsPackNote(models.Model):
    _name = 'account.statements.pack.note'
    _description = 'Statement Pack Note'
    _order = 'sequence, id'

    layout_id = fields.Many2one(
        'account.statements.pack.layout', required=True, ondelete='cascade',
        index=True)
    sequence = fields.Integer(default=10)
    title = fields.Char(string="Title", required=True, translate=True)
    body = fields.Html(string="Text", translate=True)


class AccountStatementsPackSignatory(models.Model):
    _name = 'account.statements.pack.signatory'
    _description = 'Statement Pack Signatory'
    _order = 'sequence, id'

    layout_id = fields.Many2one(
        'account.statements.pack.layout', required=True, ondelete='cascade',
        index=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Name", required=True)
    role = fields.Char(string="Role", translate=True,
                       help="e.g. Director, Chief Financial Officer")
