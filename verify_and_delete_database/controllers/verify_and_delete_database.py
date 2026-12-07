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

from lxml import html

from odoo.addons.web.controllers import database
from odoo.tools.misc import file_open

MODULE_STATIC = "/verify_and_delete_database/static/src/public"


def add_delete_confirmation(page):
    """Change the Odoo database manager page so that the Delete dialog asks
    for the database name again.

    The page is produced by Odoo itself, so every other part of it (icons,
    forms, languages, ...) stays exactly as in the installed Odoo version.

    :param str page: the rendered database manager page
    :return: the page with the name confirmation added
    :rtype: str
    """
    tree = html.document_fromstring(page)
    footers = tree.xpath(
        "//div[contains(@class, 'o_database_delete')]"
        "//div[contains(@class, 'modal-footer')]")
    if not footers:
        # Unknown page layout: leave it untouched.
        return page
    with file_open(
            "verify_and_delete_database/static/src/public/"
            "delete_confirm_footer.html", "r") as fd:
        new_footer = html.fragment_fromstring(fd.read())
    footer = footers[0]
    for child in list(footer):
        footer.remove(child)
    footer.text = None
    footer.append(new_footer)

    head = tree.find("head")
    if head is not None:
        head.append(html.fromstring(
            '<link rel="stylesheet" href="%s/delete_confirm.css"/>'
            % MODULE_STATIC))
        head.append(html.fromstring(
            '<script src="%s/delete_confirm.js"></script>' % MODULE_STATIC))
    return html.tostring(tree, encoding="unicode", method="html")


if not getattr(database._render_template, "_verify_delete_patched", False):
    _core_render_template = database._render_template

    def _render_template(**d):
        return add_delete_confirmation(_core_render_template(**d))

    _render_template._verify_delete_patched = True
    # The Database controller looks up _render_template in its module, so
    # replacing it here also covers the error pages of the other actions.
    database._render_template = _render_template
