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
MODULE = "ai_kit_community"


def register_builtin(records, prefix):
    """Give the built-in ``records`` an external id, so their names follow the module's translations.

    Records created from Python for an optional app have no external id, and the
    translation export and the language loader only know records that have one.
    The ids are flagged as not updatable: a module upgrade must leave them alone.
    """
    records = records.filtered("key")
    if not records:
        return
    env = records.env
    # sudo: external ids and translation files are technical data no AI Kit user manages.
    ModelData = env["ir.model.data"].sudo()
    known = set(ModelData.search([
        ("module", "=", MODULE), ("model", "=", records._name), ("res_id", "in", records.ids),
    ]).mapped("res_id"))
    missing = records.filtered(lambda record: record.id not in known)
    if not missing:
        return
    ModelData._update_xmlids([
        {"xml_id": f"{MODULE}.{prefix}_{record.key}", "record": record, "noupdate": True}
        for record in missing
    ])
    langs = [code for code, _name in env["res.lang"].get_installed() if code != "en_US"]
    if langs:
        # The languages were loaded before these records existed.
        env["ir.module.module"].sudo()._load_module_terms([MODULE], langs)
