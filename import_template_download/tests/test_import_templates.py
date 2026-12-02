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
#############################################################################
import io
import zipfile

from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools import BinaryBytes
from odoo.tools.misc import file_open

EXPECTED_TEMPLATES = {
    'sale.order': (
        'Import Template for Sales',
        '/import_template_download/static/xls/sale_order_template.xlsx',
    ),
    'purchase.order': (
        'Import Template for Purchase',
        '/import_template_download/static/xls/purchase_order_template.xlsx',
    ),
    'account.move': (
        'Import Template for Invoice/Bill',
        '/import_template_download/static/xls/invoice_bill_template.xlsx',
    ),
}


@tagged('post_install', '-at_install')
class TestImportTemplates(TransactionCase):
    """Check the import templates returned for sales, purchases and
    invoices."""

    def _get_templates(self, model, **context):
        return self.env[model].with_context(**context).get_import_templates()

    def test_templates_label_and_path(self):
        """Each model returns exactly one template with the module's label
        and file path."""
        for model, (label, path) in EXPECTED_TEMPLATES.items():
            with self.subTest(model=model):
                templates = self._get_templates(model)
                self.assertEqual(len(templates), 1)
                self.assertEqual(templates[0]['label'], label)
                self.assertEqual(templates[0]['template'], path)

    def test_templates_replace_core_templates(self):
        """The module's templates replace the standard Odoo ones."""
        for model in EXPECTED_TEMPLATES:
            with self.subTest(model=model):
                paths = [t['template'] for t in self._get_templates(model)]
                self.assertTrue(all(
                    p.startswith('/import_template_download/') for p in paths))

    def test_invoice_template_for_every_move_type(self):
        """The invoice/bill template is returned whatever the move type in
        the context."""
        for move_type in ('out_invoice', 'in_invoice', 'out_refund',
                          'in_refund', 'entry', False):
            with self.subTest(move_type=move_type):
                templates = self._get_templates(
                    'account.move', default_move_type=move_type)
                self.assertEqual(
                    templates[0]['template'],
                    EXPECTED_TEMPLATES['account.move'][1])

    def test_template_files_are_valid_xlsx(self):
        """Every template file exists and is a valid xlsx workbook."""
        for model, (_label, path) in EXPECTED_TEMPLATES.items():
            with self.subTest(model=model):
                with file_open(path.lstrip('/'), 'rb') as template_file:
                    content = template_file.read()
                self.assertTrue(content)
                with zipfile.ZipFile(io.BytesIO(content)) as workbook:
                    self.assertIn('xl/workbook.xml', workbook.namelist())

    def test_templates_available_to_non_admin_users(self):
        """Users with sales/purchase/invoicing rights get the templates."""
        user = self.env['res.users'].create({
            'name': 'Template User',
            'login': 'template_user',
            'group_ids': [(6, 0, [
                self.env.ref('sales_team.group_sale_salesman').id,
                self.env.ref('purchase.group_purchase_user').id,
                self.env.ref('account.group_account_invoice').id,
            ])],
        })
        for model, (label, _path) in EXPECTED_TEMPLATES.items():
            with self.subTest(model=model):
                templates = self.env[model].with_user(user)\
                    .get_import_templates()
                self.assertEqual(templates[0]['label'], label)

    def test_template_columns_match_model_fields(self):
        """Every column of each template is matched to a field of the model
        by the import screen, and no field is matched twice."""
        options = {
            'has_headers': True,
            'quoting': '"',
            'separator': ',',
            'float_thousand_separator': ',',
            'float_decimal_separator': '.',
            'advanced': True,
        }
        for model, (_label, path) in EXPECTED_TEMPLATES.items():
            with self.subTest(model=model):
                with file_open(path.lstrip('/'), 'rb') as template_file:
                    content = template_file.read()
                wizard = self.env['base_import.import'].create({
                    'res_model': model,
                    'file': BinaryBytes(content),
                    'file_name': path.rsplit('/', 1)[-1],
                    'file_type': 'application/vnd.openxmlformats-'
                                 'officedocument.spreadsheetml.sheet',
                })
                preview = wizard.parse_preview(dict(options))
                self.assertFalse(preview.get('error'))
                headers = preview['headers']
                matches = preview['matches']
                unmatched = [header for index, header in enumerate(headers)
                             if not matches.get(index)]
                self.assertFalse(unmatched)
                fields_paths = ['/'.join(match) for match in matches.values()]
                self.assertEqual(len(fields_paths), len(set(fields_paths)))


@tagged('post_install', '-at_install')
class TestImportTemplatesDownload(HttpCase):
    """Check that the template files can be downloaded."""

    def test_download_templates(self):
        """Each template URL is served as a file download."""
        for model, (_label, path) in EXPECTED_TEMPLATES.items():
            with self.subTest(model=model):
                response = self.url_open(path)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.content.startswith(b'PK'))
