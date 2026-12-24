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
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AiKitUserKey(models.Model):
    _name = "ai.kit.user.key"
    _description = "AI Kit Personal API Key"
    _rec_name = "provider_id"

    user_id = fields.Many2one(
        "res.users", required=True, ondelete="cascade", index=True,
        default=lambda self: self.env.user,
    )
    provider_id = fields.Many2one(
        "ai.kit.provider", required=True, ondelete="cascade",
        domain="[('allow_personal_keys', '=', True)]",
    )
    api_key = fields.Char(string="Stored Key", groups="base.group_system", copy=False)
    new_api_key = fields.Char(
        string="API Key", compute="_compute_new_api_key", readonly=False,
        help="Type a key to store it. A stored key is never displayed again.",
    )
    has_api_key = fields.Boolean(string="Key Stored", compute="_compute_has_api_key", compute_sudo=True)

    _user_provider_uniq = models.Constraint(
        "UNIQUE (user_id, provider_id)", "You already have a key for this provider.",
    )

    def _compute_new_api_key(self):
        self.new_api_key = False

    @api.depends("api_key")
    def _compute_has_api_key(self):
        for key in self:
            key.has_api_key = bool(key.api_key)

    @api.model_create_multi
    def create(self, vals_list):
        new_keys = [vals.pop("new_api_key", None) for vals in vals_list]
        keys = super().create(vals_list)
        for key, new_key in zip(keys, new_keys):
            key._store_api_key(new_key)
        return keys

    def write(self, vals):
        new_key = vals.pop("new_api_key", None)
        result = super().write(vals)
        if new_key:
            # Writing the key requires the same rights as any other change to the record.
            self.check_access("write")
            for key in self:
                key._store_api_key(new_key)
        return result

    def _store_api_key(self, new_key):
        self.ensure_one()
        if new_key:
            # sudo: the stored key is write-only for its owner, who cannot access the field.
            self.sudo().api_key = new_key

    @api.constrains("provider_id")
    def _check_provider_id(self):
        for key in self:
            if not key.provider_id.allow_personal_keys:
                raise ValidationError(self.env._(
                    "Provider %s does not accept personal keys.", key.provider_id.name,
                ))
