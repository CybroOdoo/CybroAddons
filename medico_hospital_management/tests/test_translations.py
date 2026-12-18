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

import re

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged
from odoo.tools.translate import PoFileReader

# Format placeholders and markup that must survive translation unchanged:
# %s / %d / %(name)s / %%, {{ qweb }}, {name}, ${expr} and HTML/XML tags.
TOKENS = re.compile(r'%\([a-z_]+\)[sd]|%[sd%]|\{\{.*?\}\}|\{[a-z_]+\}|\$\{.*?\}|<[^>]+>')


@tagged('post_install', '-at_install')
class TestArabicTranslations(TransactionCase):

    def _check_po(self, module):
        path = f'{get_module_path(module)}/i18n/ar.po'
        rows = list(PoFileReader(path))
        self.assertTrue(rows, f"{path} has no entries")
        for row in rows:
            with self.subTest(module=module, msgid=row['src'][:60]):
                self.assertTrue(row['value'], "untranslated entry")
                self.assertEqual(
                    sorted(TOKENS.findall(row['src'])),
                    sorted(TOKENS.findall(row['value'])),
                    "placeholders/markup differ from the source",
                )

    def test_medico_hospital_management_ar_po(self):
        self._check_po('medico_hospital_management')

    def test_medico_hospital_theme_ar_po(self):
        self._check_po('medico_hospital_theme')

    def test_arabic_terms_load(self):
        """Loading Arabic yields translated hospital terms in the ORM."""
        self.env['res.lang']._activate_lang('ar_001')
        self.env['ir.module.module']._load_module_terms(['medico_hospital_management'], ['ar_001'], overwrite=True)
        model = self.env['ir.model'].with_context(lang='ar_001')._get('hospital.patient')
        self.assertNotEqual(model.name, 'Hospital Patient')
        self.assertEqual(self.env['res.lang']._lang_get('ar_001').direction, 'rtl')
