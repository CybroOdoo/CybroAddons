# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
###############################################################################
import requests
from itertools import chain
from odoo import api, fields, models

USER_PRIVATE_FIELDS = ['password']
concat = chain.from_iterable


class ResUsers(models.Model):
    """Inherits ResUsers to create records inside LoginLog"""
    _inherit = 'res.users'

    @api.model
    def _check_credentials(self, password, user_agent_env):
        """Supering the function and _check_credentials to create record
        inside LoginLog"""
        result = super()._check_credentials(password, user_agent_env)
        try:
            ICP = self.env['ir.config_parameter'].sudo()
            have_api_key = ICP.search(
                    [('key', '=', 'export_delete_login_log.have_api_key')], limit=1).value
            api_key = ICP.search(
                    [('key', '=', 'export_delete_login_log.ipapi_key')], limit=1).value
            ip_address = (requests.get(
                f'https://api.ipify.org?format=json').json()).get('ip')
            response = requests.get(
                f"https://ipapi.co/{ip_address}/json/?key={api_key}").json()\
                if have_api_key else requests.get(
                f"https://ipapi.co/{ip_address}/json/").json()
            if response.get("error"):
                ip_data = {
                    "ip": ip_address,
                    "error": True,
                    "reason": response.get("reason"),
                }
            else:
                ip_data = {
                    "ip": ip_address,
                    "latitude": response.get("latitude"),
                    "longitude": response.get("longitude"),
                    "city": response.get("city"),
                    "region": response.get("region"),
                    "country": response.get("country_name"),
                    "postal": response.get("postal"),
                    "timezone": response.get("timezone"),
                    "error": response.get("error"),
                    "reason": response.get("reason"),
                }
            self.env['login.log'].sudo().create(
                {'name': self.name,
                 'ip_address': ip_address,
                 'geo_loc': str(ip_data.get("latitude")) + ", " + str(
                     ip_data.get("longitude")),
                 'address': str(ip_data.get("city")) + ", " + str(
                     ip_data.get("region")) + ", " + str(ip_data.get("country")),
                 'postal_code': ip_data.get("postal"),
                 'time_zone': ip_data.get("timezone"),
                 'remark': ("Free quota exceeded"
                            if ip_data.get("reason") == "RateLimited"
                            else ip_data.get("reason")) if ip_data.get("error") else None
                 })
        except Exception:
            pass
        return result


class LoginLog(models.Model):
    """Model to log information about user login"""
    _name = 'login.log'
    _description = 'Login Log'

    name = fields.Char(string="User Name", readonly=True,
                       help="Name of the user who logged in or attempted to log in")
    date_time = fields.Datetime(string="Login Date And Time",
                                default=lambda self: fields.Datetime.now(),
                                readonly=True,
                                help="Date and time when the user logged in or attempted to log in")
    ip_address = fields.Char(string="IP Address", readonly=True,
                             help="IP address from which the login attempt was made")
    geo_loc = fields.Char(string="Latitude / Longitude", readonly=True,
                          help="Geographical latitude and longitude estimated from the IP address "
                               "(may not be 100% precise)")
    address = fields.Char(string="Address", readonly=True,
                          help="Location address estimated from the IP address "
                               "(may not be 100% precise)")
    postal_code = fields.Char(string="Postal Code", readonly=True,
                              help="Postal code estimated from the IP address "
                                   "(may not be 100% precise)")
    time_zone = fields.Char(string="Time Zone", readonly=True,
                            help="Time zone estimated from the IP address "
                                 "(may not be 100% precise)")
    remark = fields.Text(string="Remarks",
                         help="Remark is added when there is an error in the "
                              "IP Address or other values, Error Reason: "
                              "\n1) RateLimited: Free daily quota exceeded"
                              "\n2) Invalid IP Address: The IP address used "
                              "by the User is Invalid"
                              "\n3) Reserved IP Address: The IP address used "
                              "by the User is Reserved")
