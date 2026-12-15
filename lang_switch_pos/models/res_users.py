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

from odoo import api, models
from odoo.exceptions import AccessError, UserError


class ResUsers(models.Model):
    """
    Extends 'res.users' with the language switch used by the POS.
    """
    _inherit = 'res.users'

    @api.model
    def language_switch(self, user_id, lang):
        """Switch the language of the current user from the POS.

        Exposed to the POS through RPC, so it only ever acts on the calling
        user and only accepts a language that is active in the database.

        :param int user_id: ID of the user whose language is switched; must be
            the calling user.
        :param str lang: Code of the language to switch to.
        :raises AccessError: if ``user_id`` is not the calling user.
        :raises UserError: if ``lang`` is not an active language.
        """
        if user_id != self.env.uid:
            raise AccessError(self.env._("You can only change your own language."))
        if not self.env['res.lang']._get_code(lang):
            raise UserError(self.env._(
                "The language %(lang)s is not active.", lang=lang))
        self.browse(user_id).lang = lang
