import re

from lxml import etree
from lxml.builder import E

from odoo import api, models
from odoo.exceptions import UserError

REPORT_KEY_PREFIX = 'studio_customization.report_'


class StudioReportBuilder(models.AbstractModel):
    _name = 'studio.report.builder'
    _inherit = ['studio.community.mixin']
    _description = "Studio Report Builder"

    @api.model
    def get_reports(self, model):
        """ Return the PDF reports of ``model``. """
        self._check_studio_access()
        self._get_studio_model(model)
        reports = self.env['ir.actions.report'].search([('model', '=', model)], order='name')
        return [{
            'id': report.id,
            'name': report.name,
            'report_name': report.report_name,
            'is_custom': report.report_name.startswith(REPORT_KEY_PREFIX),
        } for report in reports]

    @api.model
    def create_report(self, model, values):
        """ Create a PDF report listing ``values['fields']`` for each record. """
        self._check_studio_access()
        Model = self._get_studio_model(model)
        name = (values.get('name') or '').strip()
        if not name:
            raise UserError(self.env._("A report needs a name."))
        field_names = [fname for fname in values.get('fields') or [] if fname in Model._fields]
        if not field_names:
            raise UserError(self.env._("Select at least one field to print."))
        key = self._get_unique_key(Model)
        self.env['ir.ui.view'].with_context(lang=None).create({
            'name': key,
            'key': key,
            'type': 'qweb',
            'arch': etree.tostring(self._prepare_arch(Model, key, name, field_names), encoding='unicode'),
        })
        report = self.env['ir.actions.report'].create({
            'name': name,
            'model': model,
            'report_type': 'qweb-pdf',
            'report_name': key,
            'binding_model_id': self.env['ir.model']._get_id(model),
            'binding_type': 'report',
        })
        self._log_studio_change('report', self.env._("Report %s created", name), model=model)
        return report.id

    @api.model
    def delete_report(self, report_id):
        self._check_studio_access()
        report = self.env['ir.actions.report'].browse(report_id).exists()
        if not report or not report.report_name.startswith(REPORT_KEY_PREFIX):
            raise UserError(self.env._("Only reports created with Studio can be deleted."))
        name, model = report.name, report.model
        self.env['ir.ui.view'].search([('key', '=', report.report_name), ('type', '=', 'qweb')]).unlink()
        report.unlink()
        self._log_studio_change('report', self.env._("Report %s deleted", name), model=model)
        return True

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _get_unique_key(self, Model):
        slug = re.sub(r'[^a-z0-9]+', '_', Model._name.lower()).strip('_')
        pattern = f'{REPORT_KEY_PREFIX}{slug}%'
        existing = set(self.env['ir.ui.view'].with_context(active_test=False).search(
            [('key', '=like', pattern)],
        ).mapped('key'))
        existing.update(self.env['ir.actions.report'].search(
            [('report_name', '=like', pattern)],
        ).mapped('report_name'))
        index = 1
        while f'{REPORT_KEY_PREFIX}{slug}_{index}' in existing:
            index += 1
        return f'{REPORT_KEY_PREFIX}{slug}_{index}'

    @api.model
    def _prepare_arch(self, Model, key, title, field_names):
        """ Return a QWeb document printing one page per record, with a title
        and the selected fields as a two-column table. """
        rows = [
            E.tr(
                E.th(Model._fields[fname]._description_string(self.env), {'class': 'w-25 text-start'}),
                E.td(E.span({'t-field': f'doc.{fname}'})),
            )
            for fname in field_names
        ]
        page = E.div(
            E.h2(E.span(title), ' ', E.span({'t-field': 'doc.display_name'})),
            E.table(E.tbody(*rows), {'class': 'table table-sm mt-4'}),
            {'class': 'page'},
        )
        return E.t(
            E.t(
                E.t(
                    E.t(page, {'t-call': 'web.external_layout'}),
                    {'t-foreach': 'docs', 't-as': 'doc'},
                ),
                {'t-call': 'web.html_container'},
            ),
            {'t-name': key},
        )
