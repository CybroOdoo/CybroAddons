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
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import io

from odoo.tests import tagged
from odoo.tools.translate import TranslationImporter

from .common import AiKitCommon

PO = """
msgid ""
msgstr ""
"Content-Type: text/plain; charset=UTF-8\\n"

#. module: ai_kit_community
#: model:ai.kit.quick.action,name:ai_kit_community.quick_action_partner_duplicates
msgid "Find duplicates"
msgstr "Trouver les doublons"

#. module: ai_kit_community
#: model:ai.kit.extract.template,name:ai_kit_community.extract_template_contact_card
msgid "Business card or contact details"
msgstr "Carte de visite ou coordonnées"
"""


@tagged("post_install", "-at_install")
class TestBuiltinTranslation(AiKitCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("fr_FR")
        cls.Action = cls.env["ai.kit.quick.action"]
        cls.Template = cls.env["ai.kit.extract.template"]

    def _load_french(self):
        importer = TranslationImporter(self.env.cr, verbose=False)
        buffer = io.BytesIO(PO.encode())
        buffer.name = "fr.po"  # the reader picks the module from the file name
        importer.load(buffer, "po", "fr_FR", module="ai_kit_community")
        importer.save()
        self.env.invalidate_all()

    def test_built_in_records_carry_an_external_id(self):
        self.Action._ensure_defaults()
        self.Template._ensure_defaults()
        self.Action.action_open_list()
        self.Template.action_open_list()
        for records, prefix in (
            (self.Action.search([("key", "!=", False)]), "quick_action"),
            (self.Template.search([("key", "!=", False)]), "extract_template"),
        ):
            self.assertTrue(records)
            for record in records:
                data = self.env["ir.model.data"].search([("model", "=", record._name), ("res_id", "=", record.id)])
                self.assertEqual(data.complete_name, f"ai_kit_community.{prefix}_{record.key}")
                self.assertTrue(data.noupdate, "A module upgrade must not remove the record.")

    def test_names_follow_the_module_translations(self):
        self.Action.action_open_list()
        self.Template.action_open_list()
        self._load_french()
        action = self.Action.search([("key", "=", "partner_duplicates")])
        template = self.Template.search([("key", "=", "contact_card")])
        self.assertEqual(action.with_context(lang="fr_FR").name, "Trouver les doublons")
        self.assertEqual(action.with_context(lang="en_US").name, "Find duplicates")
        self.assertEqual(template.with_context(lang="fr_FR").name, "Carte de visite ou coordonnées")

    def test_created_in_another_language_keeps_the_english_source(self):
        self.Action.search([("key", "=", "partner_duplicates")]).unlink()
        self.user_ai.lang = "fr_FR"
        self.Action.with_user(self.user_ai).get_for_model("res.partner")
        action = self.Action.search([("key", "=", "partner_duplicates")])
        self.assertEqual(action.with_context(lang="fr_FR").name, "Find duplicates")
        self._load_french()
        self.assertEqual(action.with_context(lang="fr_FR").name, "Trouver les doublons")

    def test_a_key_set_by_hand_gets_no_external_id(self):
        action = self.Action.create({
            "name": "Mine", "key": "ai_kit_engine", "prompt": "Hello",
            "model_id": self.env["ir.model"]._get_id("res.partner"),
        })
        self.Action.action_open_list()
        self.assertFalse(self.env["ir.model.data"].search([
            ("model", "=", action._name), ("res_id", "=", action.id),
        ]))
