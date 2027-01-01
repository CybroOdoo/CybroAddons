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
"""System parameter access.

Odoo 20.0 dropped ``ir.config_parameter.get_param``/``set_param`` in favour of
typed accessors (``get_str``, ``set_str``, ``get_bool``...). These helpers keep
the module's string based semantics: a missing or empty parameter yields the
given default.
"""


def _icp(env):
    return env['ir.config_parameter'].sudo()


def get_param(env, key, default=False):
    icp = _icp(env)
    if hasattr(icp, 'get_str'):
        value = icp.get_str(key)
    else:
        value = icp.get_param(key)
    if value is None or value is False or value == '':
        return default
    return value


def get_bool(env, key):
    value = get_param(env, key)
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ('true', '1')


def set_param(env, key, value):
    icp = _icp(env)
    if value is None or value is False:
        value = ''
    if hasattr(icp, 'set_str'):
        icp.set_str(key, str(value))
    else:
        icp.set_param(key, value)


def param_setter(env):
    """Return a ``set_param(key, value)`` callable bound to ``env``."""
    return lambda key, value: set_param(env, key, value)


def param_getter(env):
    """Return a ``get_param(key, default=False)`` callable bound to ``env``."""
    return lambda key, default=False: get_param(env, key, default)
