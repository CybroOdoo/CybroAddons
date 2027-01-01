# -*- coding: utf-8 -*-
##############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Aleena K @cybrosys(odoo@cybrosys.com)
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
import base64
import binascii
import tempfile
import io
import os
import zipfile
from odoo import fields, models
from odoo.exceptions import ValidationError


def _maybe_b64decode(data):
    """Decode base64 data; data that is not valid base64 is already raw."""
    if isinstance(data, str):
        data = data.encode()
    try:
        return base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        return bytes(data)


def _binary_to_raw(value):
    """Return the raw content of a Binary field value (BinaryValue on 20.0)."""
    if not value:
        return b''
    if isinstance(value, (str, bytes, bytearray)):
        return _maybe_b64decode(value)
    if isinstance(value, memoryview):
        return _maybe_b64decode(value.tobytes())
    for attr in ('raw', 'content', 'base64', 'b64', 'datas', 'data', 'value'):
        attr_value = getattr(value, attr, None)
        if callable(attr_value):
            try:
                attr_value = attr_value()
            except TypeError:
                continue
        if isinstance(attr_value, (str, bytes, bytearray, memoryview)):
            return _maybe_b64decode(bytes(attr_value) if isinstance(
                attr_value, memoryview) else attr_value)
    if hasattr(value, '__bytes__'):
        return _maybe_b64decode(bytes(value))
    try:
        return _maybe_b64decode(memoryview(value).tobytes())
    except TypeError:
        pass
    raise TypeError("Unsupported binary value %r (%s): %s" % (
        type(value), type(value).__mro__, dir(value)))


class ImportImage(models.TransientModel):
    _name = "import.image"
    _description = 'Import Image Wizard'

    file = fields.Binary(string="Zip", help="Binary file")
    product_template_selection = fields.Selection([
        ('name', "Name"), ('internal_reference', "Internal Reference"),
        ('barcode', "Barcode")], string="Based On", default='name',
        help="Choose what type of reference the image files are named after", )
    res_partner_selection = fields.Selection([('name', "Name")], string="Based On", default='name',
                                             help="Choose what type of reference the "
                                                  "image files are named after")
    product_product_selection = fields.Selection([('internal_reference', "Internal Reference"), ('barcode', "Barcode")],
                                                 default='internal_reference',
                                                 help="Choose what type of reference the image files are named after",
                                                 string="Based on")
    hr_employee_selection = fields.Selection([('name', "Name"), ('identification_no', "Identification No")],
                                             default="name",
                                             help="Choose what type of reference the image files are named after",
                                             string="Based on")
    model_template = fields.Selection([('product.template', "Product Template"),
                                       ('product.product', "Product Product"), ('hr.employee', "Employee"),
                                       ('res.partner', "Partner")], default='product.template',
                                      help="Choose what type of reference the image files are named after",
                                      string="Model Template", readonly=True)

    def action_import(self):
        """Function for importing images
        :type : list(str)
        :returns: action definition to open wizard view
        """
        if not self.file:
            raise ValidationError(('Please choose a zip file'))
        model = self.model_template
        file = _binary_to_raw(self.file)
        fileobject = tempfile.NamedTemporaryFile(delete=False)
        fname = fileobject.name
        fileobject.write(file)
        fileobject.close()
        main_file = open(fname, 'rb')
        try:
            with zipfile.ZipFile(main_file, 'r') as zip_file:
                path_list = []
                converted_string_list = []
                for name in zip_file.namelist():
                    path_list.append(name)
                    converted_string_list.append(zip_file.read(name))
                binary_file_list = []
                for binary_file in converted_string_list:
                    binary_file_list.append(base64.b64encode(
                        io.BytesIO(binary_file).read()).decode())
                main_file.close()
                if self.model_template == "product.template":
                    reference = self.product_template_selection
                elif self.model_template == "product.product":
                    reference = self.product_product_selection
                elif self.model_template == "res.partner":
                    reference = self.res_partner_selection
                else:
                    reference = self.hr_employee_selection
                for binary_image, record_reference \
                        in zip(binary_file_list, path_list):
                    if reference == 'name' and model != 'product.product':
                        record = self.env[model].search(
                            [('name', 'ilike', record_reference.split('.', 1)[0])])
                    if reference == 'internal_reference' \
                            and model != 'hr.employee':
                        record = self.env[model].search(
                            [('default_code', 'ilike', record_reference.split('.', 1)[0])])
                    if reference == 'barcode' and model != 'res.partner' \
                            and model != 'hr.employee':
                        record = self.env[model].search(
                            [('barcode', 'ilike', record_reference.split('.', 1)[0])])
                    if reference == 'identification_no' \
                            and model != 'res.partner' \
                            and model != 'product.product' \
                            and model != 'product.template':
                        record = self.env[model].search(
                            [('identification_id', 'ilike', record_reference.split('.', 1)[0])])
                    record.image_1920 = binary_image

            return {
                'type': 'ir.actions.client',
                'tag': 'reload',
            }
        except zipfile.BadZipfile:
            raise ValidationError(('Please upload a zip file'))
        finally:
            main_file.close()
            if os.path.exists(fname):
                os.remove(fname)
