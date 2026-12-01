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
import base64
import logging
from odoo.tools import file_open
from . import controllers  # noqa: F401
from . import models  # noqa: F401

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Set the theme's logo.png as the website logo on installation."""
    try:
        with file_open(
            'theme_velora/static/src/images/logo.png', 'rb'
        ) as f:
            logo_data = base64.b64encode(f.read()).decode('utf-8')
    except (OSError, IOError) as e:
        _logger.error('theme_velora: Failed to read logo.png — %s', e)
        return

    websites = env['website'].search([])
    if not websites:
        _logger.warning('theme_velora: No website records found, logo not set.')
        return

    for website in websites:
        website.logo = logo_data
        _logger.info(
            'theme_velora: Default logo applied to website "%s" (id=%s).',
            website.name, website.id,
        )
