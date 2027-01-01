# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Yadhu Shankar E (odoo@cybrosys.com)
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
###############################################################################
import logging

from odoo import api, models

try:
    from exa_py import Exa
except ImportError:
    Exa = None

_logger = logging.getLogger(__name__)

PARAM_ENABLED = 'google_search_in_odoo.google_search'
PARAM_API_KEY = 'google_search_in_odoo.ser_client_api'


def get_config_value(env, key):
    """Return the raw string value of a system parameter, or False."""
    record = env['ir.config_parameter'].sudo().search(
        [('key', '=', key)], limit=1)
    return record.value or False


def set_config_value(env, key, value):
    """Store a system parameter; falsy values remove it."""
    icp = env['ir.config_parameter'].sudo()
    record = icp.search([('key', '=', key)], limit=1)
    if value is False or value is None or value == '':
        record.unlink()
    elif record:
        record.write({'value': str(value)})
    else:
        icp.create({'key': key, 'value': str(value)})


def is_truthy(value):
    """Interpret a stored system parameter value as a boolean."""
    if not value:
        return False
    return str(value).strip().lower() not in ('', 'false', '0', 'none')


class ResUsers(models.Model):
    """Extend res.users to provide systray Google Search methods."""
    _inherit = 'res.users'

    @api.model
    def get_google_search_status(self):
        """Return whether Google Search is enabled in system settings."""
        return is_truthy(get_config_value(self.env, PARAM_ENABLED))

    @api.model
    def google_search_config(self, input_data):
        """Query the search engine using the user input and return formatted results."""
        if not input_data or not str(input_data).strip():
            return []

        if not self.get_google_search_status():
            return {'error': 'Please enable Google Search.'}

        # The systray only exists in the backend: do not let portal or
        # public users spend the company's paid search API key over RPC.
        if not self.env.user.has_group('base.group_user'):
            return {'error': 'Google Search is only available to internal users.'}

        api_key = get_config_value(self.env, PARAM_API_KEY)
        if not api_key:
            return {'error': 'Please provide API key.'}

        if Exa is None:
            _logger.error("exa-py library is not installed.")
            return {'error': 'Exa library is not installed on the server.'}

        try:
            exa = Exa(api_key.strip())
            response = exa.search(
                str(input_data).strip(),
                num_results=10,
                type="auto",
                contents={"highlights": True}
            )

            items = []
            if response and getattr(response, 'results', None):
                for result in response.results:
                    snippet = ""
                    if getattr(result, 'highlights', None):
                        snippet = " ... ".join(result.highlights)
                    elif getattr(result, 'summary', None):
                        snippet = result.summary
                    elif getattr(result, 'text', None):
                        text = result.text
                        snippet = text[:300] + "..." if len(text) > 300 else text

                    link = getattr(result, 'url', '') or ''
                    # Only allow web links: the URL is rendered as href in
                    # the systray, so e.g. javascript: URLs must be dropped.
                    if not str(link).lower().startswith(('http://', 'https://')):
                        link = ''
                    items.append({
                        'title': getattr(result, 'title', '') or '',
                        'link': link,
                        'snippet': snippet,
                    })
            return items
        except Exception as e:
            _logger.exception("Google search query failed: %s", e)
            return {'error': 'Unable to complete search. Please verify the API key and try again.'}
