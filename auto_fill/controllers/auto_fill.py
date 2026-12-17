# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Technologies (odoo@cybrosys.info)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, http
from odoo.exceptions import AccessError
from odoo.http import request


class AutoFill(http.Controller):
    """Controller for fetching matching records for auto-fill char field."""

    @http.route(["/matching/records"], type="jsonrpc", auth="user")
    def get_matching_records(self, **kwargs):
        """Fetch matching records from backend for the specified model and field.

        Args:
            **kwargs: Dictionary containing model, field, and value to search for.

        Returns:
            list: List of tuples containing distinct matching values.
        """
        model_name = str(kwargs.get("model", "")).strip()
        field_name = str(kwargs.get("field", "")).strip()
        val = str(kwargs.get("value", ""))

        if not model_name or not field_name or not val or not val.strip():
            return []

        env = getattr(request, "env", None)
        if env is None or not isinstance(env, api.Environment):
            return []

        # Map underscore to dotted model name if needed (e.g. res_partner -> res.partner)
        if model_name not in env and model_name.replace("_", ".") in env:
            model_name = model_name.replace("_", ".")

        # Strictly validate that model exists in Odoo registry
        if model_name not in env:
            return []

        Model = env[model_name]

        # Strictly validate that field exists on model
        if field_name not in Model._fields:
            return []

        field_obj = Model._fields[field_name]

        # Only allow stored char fields
        if not field_obj.store or field_obj.type != "char":
            return []

        # Verify model read access
        if hasattr(Model, "has_access"):
            if not Model.has_access("read"):
                return []
        elif hasattr(Model, "check_access_rights"):
            try:
                Model.check_access_rights("read")
            except AccessError:
                return []

        # Verify field-level read access (field groups)
        if hasattr(Model, "has_field_access"):
            if not Model.has_field_access(field_obj, "read"):
                return []
        elif hasattr(Model, "check_field_access"):
            try:
                Model.check_field_access(field_obj, "read")
            except AccessError:
                return []
        elif field_obj.groups and not (
            env.su or (hasattr(env, "user") and env.user.has_groups(field_obj.groups))
        ):
            return []

        # Query using ORM read_group which respects record rules (ir.rule)
        domain = [
            (field_name, "!=", False),
            (field_name, "ilike", val),
        ]
        try:
            records = Model.read_group(
                domain=domain,
                groupby=[field_name],
                aggregates=(),
                limit=50,
                order=f"{field_name} asc",
            )
        except (AccessError, Exception):
            return []

        seen = set()
        res = []
        for r in records:
            if isinstance(r, (tuple, list)):
                item_val = r[0] if r else None
            elif isinstance(r, dict):
                item_val = r.get(field_name)
            else:
                item_val = r
            if item_val and item_val not in seen:
                seen.add(item_val)
                res.append((item_val,))
        return res
