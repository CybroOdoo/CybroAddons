# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
"""Preserve Bake House website menu URLs when a theme is copied."""

# pylint: disable=import-error
from odoo import models


class ThemeWebsiteMenu(models.Model):  # pylint: disable=too-few-public-methods
    """Keep external page links intact while copying theme menus."""

    _inherit = 'theme.website.menu'

    def _convert_to_base_model(self, website, **kwargs):
        """Keep menu URLs that point at a page the theme does not own.

        ``website.menu.url`` is not stored: it is computed from ``page_id`` /
        ``manual_url`` through an inverse. The base implementation returns both
        ``url`` and ``page_id`` in one dict, and ``ir.module.module._update_records``
        applies it with ``find.update(...)``, which assigns the keys one after
        another. So ``url = '/contactus'`` runs the inverse, which correctly
        resolves Odoo's own contact page, and the ``page_id = False`` that
        follows immediately wipes it again — leaving the menu on ``'#'``.

        It only bites menus pointing at a page the theme does not ship itself,
        which here is Contact. Dropping the explicit ``False`` lets the inverse
        stand; menus that do carry a page keep it untouched.

        Without this the Contact entry reverts to a dead ``#`` link on every
        module upgrade, not just on install.
        """
        vals = super()._convert_to_base_model(website, **kwargs)
        if vals and not vals.get('page_id') and vals.get('url') not in (False, '', '#'):
            vals.pop('page_id', None)
        return vals
