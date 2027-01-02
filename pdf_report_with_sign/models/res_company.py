# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Abhijith CK (odoo@cybrosys.com)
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
from odoo import api, fields, models
from odoo.exceptions import ValidationError
import base64



class ResCompany(models.Model):
    """ Inherits res company for introducing signature in pdf reports """
    _inherit = 'res.company'

    signature = fields.Binary(string='Signature', help='Attach the signature here')
    signed_user_id = fields.Many2one('res.users', string='Signed By',
                                     help='Signed by whom')
    job_id = fields.Many2one('hr.job', string='Designation',
                             compute='_compute_job_id',
                             help='Designation of signed person')
    signed_time = fields.Datetime(string='Signed On', help='Signed date',
                                  default=fields.Datetime.now)

    @api.depends('signed_user_id')
    def _compute_job_id(self):
        """ Job position of the signed person """
        for company in self:
            if company.signed_user_id:
                # sudo: users without HR rights (e.g. accountants printing
                # invoices) cannot read hr.employee; only the job of the
                # signer is exposed, which is printed on every report anyway.
                hr_employee = self.env['hr.employee'].sudo().search(
                    [('user_id', '=', company.signed_user_id.id)], limit=1)
                company.job_id = hr_employee.job_id.id
            else:
                company.job_id = False

    @staticmethod
    def _signature_header(value, size=12):
        """ Return the first ``size`` raw bytes of a binary field value.

        Since Odoo 20.0 binary fields return a ``BinaryBytes`` wrapper
        holding the raw content instead of a base64 encoded string.
        """
        if isinstance(value, str):
            return base64.b64decode(value)[:size]
        if isinstance(value, (bytes, bytearray, memoryview)):
            return bytes(value)[:size]
        for attr in ('content', 'raw', 'data', 'value'):
            inner = getattr(value, attr, None)
            if callable(inner):
                try:
                    inner = inner()
                except TypeError:
                    inner = None
            if isinstance(inner, (bytes, bytearray, memoryview)):
                return bytes(inner)[:size]
        if hasattr(value, '__bytes__'):
            return bytes(value)[:size]
        if hasattr(value, 'open'):
            with value.open() as fp:
                return fp.read(size)
        if hasattr(value, 'read'):
            return value.read(size)
        if hasattr(value, '__getitem__'):
            return bytes(value[:size])
        return bytes(value)[:size]

    @api.constrains('signature')
    def _check_signature_file_type(self):
        """ Validate that uploaded signature is not a .webp file """
        for company in self:
            if company.signature:
                file_data = self._signature_header(company.signature)

                # Check for WEBP file signature
                # WEBP files have "RIFF" at bytes 0-3 and "WEBP" at bytes 8-11
                if len(file_data) >= 12:
                    if file_data[0:4] == b'RIFF' and file_data[8:12] == b'WEBP':
                        raise ValidationError(
                            'WEBP file format is not supported for signature. '
                            'Please upload an image in PNG, JPG, or other supported format.'
                        )

