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
"""Cheque designs: where each piece of a cheque is printed, in
millimetres, so payments print on any pre-printed cheque paper. Used by
core's Print Checks when the bank journal has a design (numbering and the
"sent" flag stay core's)."""
import re
from datetime import date

from odoo import _, api, fields, models
from odoo.addons.base.models.res_partner import _lang_get
from odoo.exceptions import ValidationError
from odoo.tools.misc import formatLang

ITEM_KINDS = [
    ('date', "Date"),
    ('payee', "Payee"),
    ('amount', "Amount in Figures"),
    ('amount_words', "Amount in Words"),
    ('amount_words_extra', "Amount in Words (additional language)"),
    ('memo', "Memo"),
    ('number', "Cheque Number"),
    ('company', "Company Name"),
    ('crossing', "Crossing"),
    ('signature', "Signature Line"),
    ('documents', "Paid Documents"),
    ('text', "Fixed Text"),
]
DATE_STYLES = [
    ('%d/%m/%Y', "31/12/2026"),
    ('%m/%d/%Y', "12/31/2026"),
    ('%Y-%m-%d', "2026-12-31"),
    ('%d %b %Y', "31 Dec 2026"),
    ('%B %d, %Y', "December 31, 2026"),
    ('boxes', "Boxes: D D M M Y Y Y Y"),
    ('boxes_ymd', "Boxes: Y Y Y Y M M D D"),
    ('boxes_mdy', "Boxes: M M D D Y Y Y Y"),
]
# boxed dates: digits printed one per box, and how the stub writes them
BOX_DATES = {
    'boxes': ('%d%m%Y', '%d/%m/%Y'),
    'boxes_ymd': ('%Y%m%d', '%Y-%m-%d'),
    'boxes_mdy': ('%m%d%Y', '%m/%d/%Y'),
}


class ChequeDesign(models.Model):
    _name = 'cheque.design'
    _description = 'Cheque Design'
    _order = 'name, id'

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', string="Company",
                                 help="Empty: available to every company.")
    sheet_width = fields.Float(string="Sheet Width", default=210.0,
                              help="Width of the sheet fed to the printer, in mm.")
    sheet_height = fields.Float(string="Sheet Height", default=297.0,
                               help="Height of the sheet fed to the printer, in mm.")
    cheque_height = fields.Float(
        string="Cheque Height", default=99.0,
        help="Height of one cheque and its stub on the sheet, in mm: the second "
             "cheque of a sheet starts that much lower.")
    cheques_per_page = fields.Integer(string="Cheques per Sheet", default=1)
    shift_x = fields.Float(string="Print Shift Right", default=0.0,
                           help="Printer correction in mm: a positive value prints further "
                                "right, a negative one further left.")
    shift_y = fields.Float(string="Print Shift Down", default=0.0,
                           help="Printer correction in mm: a positive value prints lower, "
                                "a negative one higher.")
    date_style = fields.Selection(DATE_STYLES, string="Date Style", required=True,
                                   default='%d/%m/%Y')
    box_spacing = fields.Float(string="Date Box Width", default=5.0,
                               help="Width of one date box, in mm (boxed dates).")
    currency_symbol = fields.Boolean(string="Currency Symbol in Amount")
    filler = fields.Char(string="Filler", default='*', size=1,
                         help="Character printed around the amount and after the amount "
                              "in words, so nothing can be added.")
    wording_lang = fields.Selection(_lang_get, string="Wording Language",
                                  help="Language of the amount in words. Empty: the user's language.")
    extra_wording_lang = fields.Selection(
        _lang_get, string="Additional Wording Language",
        help="Language of the item Amount in Words (additional language): the "
             "amount written again below, e.g. in Arabic on UAE and Saudi cheques.")
    cents_style = fields.Selection(
        [('spelled', "Spelled out (fifty-six cents)"), ('over_100', "Over 100 (56/100)")],
        string="Cents Written As", required=True, default='spelled',
        help="Over 100 is the usual way on US and Canadian cheques.")
    words_ending = fields.Char(string="Words Ending", translate=False,
                               help="Text after the amount in words, e.g. Only.")
    extra_words_ending = fields.Char(string="Additional Language Ending",
                                      help="Text after the amount in words of the additional "
                                           "language, e.g. فقط لا غير.")
    item_ids = fields.One2many('cheque.design.item', 'design_id', string="Items", copy=True)
    paperformat_id = fields.Many2one('report.paperformat', string="Paper Format",
                                     readonly=True, copy=False, ondelete='set null')
    design_preview = fields.Html(string="Preview", compute='_compute_design_preview',
                                 sanitize=False)

    @api.constrains('sheet_width', 'sheet_height', 'cheque_height', 'cheques_per_page')
    def _check_sizes(self):
        for design in self:
            if design.sheet_width <= 0 or design.sheet_height <= 0 or design.cheque_height <= 0:
                raise ValidationError(_("The page and the cheque need a width and a height."))
            if not 1 <= design.cheques_per_page <= 3:
                raise ValidationError(_("A sheet holds one to three cheques."))
            if design.cheque_height * design.cheques_per_page > design.sheet_height + 0.01:
                raise ValidationError(_("%s cheques of %s mm do not fit on a sheet of %s mm.",
                                        design.cheques_per_page, design.cheque_height,
                                        design.sheet_height))

    # ------------------------------------------------------------------
    # Sheet format: each design prints on its own report.paperformat, the
    # exact sheet with no margins, so item positions match the paper.
    # ------------------------------------------------------------------
    SHEET_FIELDS = ('name', 'sheet_width', 'sheet_height')

    def _sheet_format_values(self):
        self.ensure_one()
        no_margins = dict.fromkeys(('margin_top', 'margin_right', 'margin_bottom', 'margin_left'), 0)
        return dict(no_margins, name=_("Sheet – %s", self.name), format='custom',
                    orientation='Portrait', page_width=round(self.sheet_width),
                    page_height=round(self.sheet_height), dpi=96, disable_shrinking=True,
                    header_line=False, header_spacing=0)

    def _refresh_sheet_format(self):
        """Create or update the sheet format of each design."""
        papers = self.env['report.paperformat'].sudo()
        for design in self:
            paper = design.paperformat_id.sudo()
            if paper:
                paper.write(design._sheet_format_values())
            else:
                design.sudo().write({'paperformat_id': papers.create(design._sheet_format_values()).id})

    @api.model_create_multi
    def create(self, vals_list):
        designs = super().create(vals_list)
        designs._refresh_sheet_format()
        return designs

    def write(self, vals):
        res = super().write(vals)
        if any(name in vals for name in self.SHEET_FIELDS):
            self._refresh_sheet_format()
        return res

    def unlink(self):
        papers = self.paperformat_id
        res = super().unlink()
        # drop the sheet formats no other design still prints on
        used = self.sudo().with_context(active_test=False).search([('paperformat_id', 'in', papers.ids)])
        (papers - used.paperformat_id).sudo().unlink()
        return res

    # ------------------------------------------------------------------
    # Values printed
    # ------------------------------------------------------------------
    def _date_text(self, day):
        self.ensure_one()
        if not day:
            return ''
        if self.date_style in BOX_DATES:
            return day.strftime(BOX_DATES[self.date_style][0])
        return day.strftime(self.date_style)

    def _stub_date_text(self, day):
        """Dates of the paid documents: the design's style, written out
        when the cheque date is in boxes."""
        self.ensure_one()
        if not day:
            return ''
        if self.date_style in BOX_DATES:
            return day.strftime(BOX_DATES[self.date_style][1])
        return day.strftime(self.date_style)

    @api.model
    def _words_text(self, words):
        """Amount in words as written on a cheque: first letter capital."""
        words = (words or '').strip()
        return words[:1].upper() + words[1:]

    def _cheque_wording(self, amount, currency, lang=None, ending=None):
        """Amount in words in ``lang`` (empty: the user's language), from
        core's ``amount_to_text`` with the currency's unit names; cents
        spelled out or over 100; ``ending`` (e.g. Only) after the words.
        English is written in sentence case; with cents over 100 (US and
        Canadian cheques) "and" only stands before the cents."""
        self.ensure_one()
        speaker = currency.with_context(lang=lang or self.env.lang)
        english = (speaker.env.lang or 'en_US').startswith('en')
        places = speaker.decimal_places
        if self.cents_style == 'over_100' and places:
            units, minor = divmod(round(abs(amount) * 10 ** places), 10 ** places)
            fraction = '%0*d/%d' % (places, minor, 10 ** places)
            whole = speaker.amount_to_text(units)
            if english:
                whole = re.sub(r'\s+and\s+', ' ', whole.replace(',', ''), flags=re.IGNORECASE)
            text = speaker.env._("%(words)s and %(fraction)s", words=whole, fraction=fraction)
        else:
            text = speaker.amount_to_text(amount)
        if english:
            # some currencies come back in Title Case from core
            text = text.lower()
        text = self._words_text(text)
        return ' '.join(filter(None, [text, ending]))

    def _wordings(self, amount, currency):
        """The amount in words, and in the additional language when set."""
        self.ensure_one()
        return {
            'amount_words': self._cheque_wording(amount, currency, self.wording_lang, self.words_ending),
            'amount_words_extra': self._cheque_wording(
                amount, currency, self.extra_wording_lang, self.extra_words_ending)
            if self.extra_wording_lang else '',
            'wording_direction': self.env['res.lang']._get_data(code=self.extra_wording_lang).direction
            if self.extra_wording_lang else 'ltr',
        }

    def _documents(self, rows, currency):
        """Paid documents of the stub, plus their total line."""
        self.ensure_one()
        return {
            'rows': [(self._stub_date_text(day), ref, formatLang(self.env, amount, currency_obj=currency))
                     for day, ref, amount in rows],
            'total': formatLang(self.env, sum(row[2] for row in rows), currency_obj=currency) if rows else '',
        }

    def _amount_text(self, amount, currency):
        self.ensure_one()
        # digit grouping of the wording language, e.g. 12,34,567.89 in Indian English
        env = self.with_context(lang=self.wording_lang).env if self.wording_lang else self.env
        text = formatLang(env, amount, currency_obj=currency if self.currency_symbol else None,
                          digits=currency.decimal_places)
        return '%s%s%s' % (self.filler or '', text, self.filler or '') if self.filler else text

    def _cheque_values(self, payment):
        """What one payment prints."""
        self.ensure_one()
        currency = payment.currency_id
        documents = (payment.reconciled_bill_ids | payment.reconciled_invoice_ids).sorted('invoice_date')
        return {
            'date': self._date_text(payment.date),
            'stub_date': self._stub_date_text(payment.date),
            'payee': payment.partner_id.name or '',
            'amount': self._amount_text(payment.amount, currency),
            **self._wordings(payment.amount, currency),
            'memo': payment.memo or '',
            'number': payment.check_number or '',
            'company': payment.company_id.name or '',
            'documents': self._documents([(move.invoice_date, move.ref or move.name, move.amount_total)
                                          for move in documents], currency),
        }

    def _sample_values(self):
        """Values of the sample cheque (preview and Print Sample)."""
        self.ensure_one()
        currency = (self.company_id or self.env.company).currency_id
        return {
            'date': self._date_text(fields.Date.context_today(self)),
            'stub_date': self._stub_date_text(fields.Date.context_today(self)),
            'payee': _("Sample Supplies Ltd"),
            'amount': self._amount_text(1234.56, currency),
            **self._wordings(1234.56, currency),
            'memo': _("Invoices of November"),
            'number': '000123',
            'company': (self.company_id or self.env.company).name,
            'documents': self._documents([(date(2026, 11, 3), 'BILL/2026/0042', 834.56),
                                          (date(2026, 11, 18), 'BILL/2026/0057', 400.00)], currency),
        }

    def _render_sheets(self, cheques, outline=False, single=False):
        """HTML of the sheets: ``cheques`` is a list of value dicts;
        ``single`` renders one cheque area only (preview)."""
        self.ensure_one()
        per_sheet = 1 if single else self.cheques_per_page
        sheets = [cheques[i:i + per_sheet] for i in range(0, len(cheques), per_sheet)] or [[]]
        return self.env['ir.qweb']._render('base_accounting_kit.cheque_design_sheets', {
            'design': self, 'sheets': sheets, 'outline': outline, 'single': single,
            'items': self.item_ids.sorted('sequence'),
        })

    @api.depends('item_ids', 'item_ids.kind', 'item_ids.x', 'item_ids.y', 'item_ids.width',
                 'item_ids.font_size', 'item_ids.bold', 'item_ids.align', 'item_ids.rotation',
                 'item_ids.lines', 'item_ids.text', 'sheet_width', 'cheque_height', 'date_style',
                 'box_spacing', 'currency_symbol', 'filler', 'wording_lang', 'extra_wording_lang',
                 'cents_style', 'words_ending', 'extra_words_ending')
    def _compute_design_preview(self):
        for design in self:
            design.design_preview = design._render_sheets([design._sample_values()], outline=True,
                                                          single=True)

    # ------------------------------------------------------------------
    # Printing
    # ------------------------------------------------------------------
    def _report(self):
        return self.env.ref('base_accounting_kit.action_report_cheque_design').with_context(
            cheque_design_id=self.id)

    def action_print_sample(self):
        """A sheet of sample cheques with the item outlines, to line the
        design up with the cheque paper."""
        self.ensure_one()
        return self._report().report_action(None, data={'design_id': self.id, 'sample': True},
                                            config=False)

    def _print_payments(self, payments):
        self.ensure_one()
        # The web client leaves the record ids out of the report URL when the
        # action carries data, so the payments travel in the data too.
        return self._report().report_action(
            payments, data={'design_id': self.id, 'payment_ids': payments.ids}, config=False)

    @api.model
    def _upgrade_cents_style(self):
        """Upgrade: the cents options were renamed; the sheet formats get
        their new names."""
        self.env.cr.execute("""
            UPDATE cheque_design
               SET cents_style = CASE cents_style WHEN 'fraction' THEN 'over_100' ELSE 'spelled' END
             WHERE cents_style IN ('words', 'fraction')
        """)
        self.env.invalidate_all()
        self.with_context(active_test=False).search([])._refresh_sheet_format()

    @api.model
    def _set_starter_words(self):
        """Upgrade: amount-in-words settings of the regional starters, on
        those still at the defaults."""
        settings = {
            'cheque_design_us_letter': {'cents_style': 'over_100'},
            'cheque_design_ca_letter': {'cents_style': 'over_100'},
            'cheque_design_uk_a4': {'words_ending': 'Only'},
            'cheque_design_gulf_single': {'words_ending': 'Only'},
            'cheque_design_in_cts': {'words_ending': 'Only'},
        }
        for xmlid, vals in settings.items():
            design = self.env.ref('base_accounting_kit.' + xmlid, raise_if_not_found=False)
            if design and design.cents_style == 'spelled' and not design.words_ending:
                design.write(vals)
        self._set_indian_wording()
        gulf = self.env.ref('base_accounting_kit.cheque_design_gulf_single', raise_if_not_found=False)
        if gulf and not gulf.item_ids.filtered(lambda item: item.kind == 'amount_words_extra'):
            gulf.item_ids = [fields.Command.create({
                'sequence': 5, 'kind': 'amount_words_extra', 'x': 25, 'y': 44, 'width': 105,
                'font_size': 10, 'align': 'right'})]

    @api.model
    def _set_indian_wording(self):
        """Upgrade, once: in databases with an Indian company or rupee
        accounts, the India CTS starter writes figures and words in Indian
        English (lakh / crore: 12,34,567.89, "Twelve lakh ...")."""
        params = self.env['ir.config_parameter'].sudo()
        if params.get_bool('base_accounting_kit.indian_cheque_wording'):
            return
        india = self.env.ref('base_accounting_kit.cheque_design_in_cts', raise_if_not_found=False)
        companies = self.env['res.company'].sudo().search([])
        indian = any(c.country_id.code == 'IN' or c.currency_id.name == 'INR' for c in companies)
        if not (india and indian):
            return
        if not india.wording_lang and self.env['res.lang']._activate_lang('en_IN'):
            india.wording_lang = 'en_IN'
        params.set_bool('base_accounting_kit.indian_cheque_wording', True)

    @api.model
    def _complete_starter_stub(self):
        """Upgrade: the starter design's stub gets the date and the amount,
        unless its items were already changed by the user."""
        starter = self.env.ref('base_accounting_kit.cheque_design_generic_a4', raise_if_not_found=False)
        if not starter or starter.item_ids.filtered(lambda item: item.y >= 99 and item.kind in ('date', 'amount')):
            return
        if len(starter.item_ids) != 9:
            return
        starter.item_ids = [
            fields.Command.create({'sequence': 10, 'kind': 'date', 'x': 150, 'y': 110, 'width': 50,
                                   'font_size': 9, 'align': 'right'}),
            fields.Command.create({'sequence': 11, 'kind': 'amount', 'x': 150, 'y': 116, 'width': 50,
                                   'font_size': 9, 'bold': True, 'align': 'right'}),
        ]


class ChequeDesignItem(models.Model):
    _name = 'cheque.design.item'
    _description = 'Cheque Design Item'
    _order = 'sequence, id'

    design_id = fields.Many2one('cheque.design', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    kind = fields.Selection(ITEM_KINDS, string="Prints", required=True, default='text')
    x = fields.Float(string="Left", help="From the left edge of the cheque, in mm.")
    y = fields.Float(string="Top", help="From the top edge of the cheque, in mm.")
    width = fields.Float(string="Width", default=60.0, help="In mm.")
    font_size = fields.Float(string="Font Size", default=10.0, help="In points.")
    bold = fields.Boolean()
    align = fields.Selection([('left', "Left"), ('center', "Center"), ('right', "Right")],
                             default='left', required=True)
    rotation = fields.Float(string="Rotation", help="In degrees, e.g. -20 for a crossing.")
    lines = fields.Integer(string="Lines", default=1,
                           help="Amount in words: lines it may use before it is cut.")
    text = fields.Char(string="Text", translate=True,
                       help="Fixed text, crossing text or signature caption.")

    @api.onchange('kind')
    def _onchange_kind(self):
        if self.kind == 'crossing' and not self.text:
            self.text = _("Account Payee Only")
            self.rotation = self.rotation or -20
        elif self.kind == 'signature' and not self.text:
            self.text = _("Authorised Signatory")


class ReportChequeDesign(models.AbstractModel):
    """PDF of cheques: the payments (or a sample sheet) laid out by a
    cheque design."""
    _name = 'report.base_accounting_kit.report_cheque_design'
    _description = 'Cheque PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        design = self.env['cheque.design'].browse(data.get('design_id')).exists()
        payment_ids = docids or [int(pid) for pid in data.get('payment_ids') or []]
        payments = self.env['account.payment'].browse(payment_ids).exists()
        if not design and payments:
            design = payments[:1].journal_id._print_cheque_design()
        if not design:
            raise ValidationError(_("Choose a cheque design on the bank journal or a Default "
                                    "Cheque Design in Settings."))
        if data.get('sample'):
            cheques = [design._sample_values()] * design.cheques_per_page
        else:
            payments.check_access('read')
            cheques = [design._cheque_values(payment) for payment in payments]
        return {
            'doc_ids': payments.ids,
            'doc_model': 'account.payment',
            'docs': payments,
            'sheets_html': design._render_sheets(cheques, outline=bool(data.get('sample'))),
        }


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def get_paperformat(self):
        """Cheques print on the design's own sheet, without margins."""
        if self.report_name == 'base_accounting_kit.report_cheque_design':
            design = self.env['cheque.design'].browse(self.env.context.get('cheque_design_id')).exists()
            if design.paperformat_id:
                return design.paperformat_id
        return super().get_paperformat()


def _has_check_layouts(env):
    """Whether an installed module adds a Check Layout to core's list
    (which holds only 'None' in Community)."""
    return len(env['res.company']._fields['account_check_printing_layout'].selection) > 1


class ResCompany(models.Model):
    _inherit = 'res.company'

    cheque_design_id = fields.Many2one(
        'cheque.design', string="Default Cheque Design",
        domain="['|', ('company_id', '=', False), ('company_id', '=', id)]",
        help="Print Checks uses this design for bank journals that have no "
             "cheque design of their own.")


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    cheque_design_id = fields.Many2one(related='company_id.cheque_design_id', readonly=False)
    has_check_layouts = fields.Boolean(compute='_compute_has_check_layouts')

    def _compute_has_check_layouts(self):
        self.has_check_layouts = _has_check_layouts(self.env)


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    cheque_design_id = fields.Many2one(
        'cheque.design', string="Cheque Design",
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Print Checks lays the cheques out with this design (instead of "
             "the Check Layout). Empty: the company's Default Cheque Design.")
    has_check_layouts = fields.Boolean(compute='_compute_has_check_layouts')

    def _compute_has_check_layouts(self):
        self.has_check_layouts = _has_check_layouts(self.env)

    def _print_cheque_design(self):
        """The design Print Checks uses: the journal's, else the company's."""
        self.ensure_one()
        return self.cheque_design_id or self.company_id.cheque_design_id


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    # Core shows Print Check only when a Check Layout module is installed;
    # a cheque design is enough too.
    check_layout_available = fields.Boolean(compute='_compute_check_layout_available')

    @api.depends('journal_id.cheque_design_id', 'company_id.cheque_design_id')
    def _compute_check_layout_available(self):
        layouts = _has_check_layouts(self.env)
        for payment in self:
            payment.check_layout_available = layouts or bool(
                payment.journal_id and payment.journal_id._print_cheque_design())

    def do_print_checks(self):
        """Cheques of a journal with a cheque design (its own or the
        company default) print with it; core still numbers them and marks
        them sent."""
        design = self[:1].journal_id._print_cheque_design() if self[:1].journal_id else False
        if design:
            self.write({'is_sent': True})
            return design._print_payments(self)
        return super().do_print_checks()
