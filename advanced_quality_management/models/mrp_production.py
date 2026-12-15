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
#############################################################################
import io
import logging

from odoo import models, fields, api
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes
import qrcode
from PIL import Image, ImageDraw

_logger = logging.getLogger(__name__)


def generate_code128_b_barcode(value):
    """Generate a Code 128 (subset B) barcode image as PNG bytes."""

    start_pattern = "211214"
    stop_pattern = "2331112"
    patterns = [
        "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312",
        "132212", "221213", "221312", "231212", "112232", "122132", "122231", "113222",
        "123122", "123221", "223211", "221132", "221231", "213212", "223112", "312131",
        "311222", "321122", "321221", "312212", "322112", "322211", "212123", "212321",
        "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
        "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121",
        "313121", "211331", "231131", "213113", "213311", "213131", "311123", "311321",
        "331121", "312113", "312311", "332111", "314111", "221411", "431111", "111224",
        "111422", "121124", "121421", "141122", "141221", "112214", "112412", "122114",
        "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
        "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112",
        "421211", "212141", "214121", "412121", "111143", "111341", "131141", "114113",
        "114311", "411113", "411311", "113141", "114131", "311141", "411131", "211412",
        "211214", "211232", "2331112"
    ]
    encoded_chars = []

    for c in value:
        if 32 <= ord(c) < 127:
            encoded_chars.append(ord(c) - 32)
    checksum = 104
    for i, val in enumerate(encoded_chars):
        checksum += val * (i + 1)
    checksum_val = checksum % 103
    full_pattern = start_pattern
    for val in encoded_chars:
        full_pattern += patterns[val]
    full_pattern += patterns[checksum_val]
    full_pattern += stop_pattern

    module_width = 2
    height = 60
    quiet_zone = 10
    total_modules = sum(int(digit) for digit in full_pattern)
    image_width = total_modules * module_width + (quiet_zone * 2)
    image_height = height + 10
    image = Image.new("1", (image_width, image_height), 1)
    draw = ImageDraw.Draw(image)
    x = quiet_zone
    is_bar = True
    for digit in full_pattern:
        width = int(digit) * module_width
        if is_bar:
            draw.rectangle([x, 5, x + width - 1, 5 + height - 1], fill=0)
        x += width
        is_bar = not is_bar
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    qc_count = fields.Integer(compute='_compute_qc_count', string='Quality Checks Count',
                              help='Number of quality checks generated for this'
                                   ' manufacturing order.')
    check_ids = fields.One2many('quality.check', 'production_id',
                                string='Quality Checks',
                                help='All quality checks associated with this'
                                     ' manufacturing order.')
    mo_qr_code = fields.Binary(compute='_compute_mo_qr_code', string='MO QR Code',
                               help='Generated QR code for the Manufacturing Order name,'
                                    ' used for scanning.')
    mo_barcode = fields.Binary(compute='_compute_mo_barcode', string='MO Barcode',
                               help='Generated Code 128 barcode for the Manufacturing Order name,'
                                    ' used for scanning.')

    @api.depends('name')
    def _compute_mo_qr_code(self):
        """
        Generates the PNG QR code representing the Manufacturing Order name.
        Odoo 20 Binary fields take a BinaryValue holding the raw bytes
        (base64-encoded bytes are rejected with a TypeError).
        """
        for record in self:
            record.mo_qr_code = False
            if not record.name:
                continue
            try:
                qr = qrcode.QRCode(
                    version=1,
                    error_correction=qrcode.constants.ERROR_CORRECT_L,
                    box_size=4,
                    border=2,
                )
                qr.add_data(record.name)
                qr.make(fit=True)
                img = qr.make_image(fill_color="black", back_color="white")
                temp = io.BytesIO()
                img.save(temp, format="PNG")
            except (ValueError, OSError):
                _logger.warning("Could not generate the QR code of %s", record.name, exc_info=True)
                continue
            record.mo_qr_code = BinaryBytes(temp.getvalue(), filename=f'{record.name}_qr.png')

    @api.depends('name')
    def _compute_mo_barcode(self):
        """
        Generates the PNG Code 128 barcode representing the Manufacturing
        Order name, stored as a BinaryValue (raw PNG bytes).
        """
        for record in self:
            record.mo_barcode = False
            if not record.name:
                continue
            try:
                barcode_png = generate_code128_b_barcode(record.name)
            except (ValueError, IndexError, OSError):
                _logger.warning("Could not generate the barcode of %s", record.name, exc_info=True)
                continue
            record.mo_barcode = BinaryBytes(barcode_png, filename=f'{record.name}_barcode.png')

    def _compute_qc_count(self):
        """Compute the number of quality checks of the manufacturing order."""

        for production in self:
            production.qc_count = self.env['quality.check'].sudo().search_count([('production_id', '=', production.id)])

    def action_confirm(self):
        """Create the quality checks of the manufacturing order when it is confirmed."""

        res = super(MrpProduction, self).action_confirm()
        self._create_quality_checks()
        return res

    def action_view_qc(self):
        """Open the quality checks of the manufacturing order."""

        self.ensure_one()
        return {
            'name': self.env._('Quality Checks'),
            'type': 'ir.actions.act_window',
            'res_model': 'quality.check',
            'view_mode': 'list,form',
            'domain': [('production_id', '=', self.id)],
            'context': {'default_production_id': self.id, 'default_product_id': self.product_id.id},
        }

    def _create_quality_checks(self):
        """Create the quality checks for the manufactured product."""

        for production in self:
            existing = self.env['quality.check'].sudo().search_count([
                ('production_id', '=', production.id),
                ('product_id', '=', production.product_id.id)
            ])
            if existing > 0:
                continue

            points = self.env['quality.point'].sudo().search([
                ('picking_type_id', '=', production.picking_type_id.id),
                ('active', '=', True)
            ]).filtered(
                lambda p: not p.product_categ_ids or production.product_id.categ_id.id in p.product_categ_ids.ids)

            if points:
                for point in points:
                    self.env['quality.check'].sudo().create({
                        'point_id': point.id,
                        'product_id': production.product_id.id,
                        'production_id': production.id,
                        'team_id': point.team_id.id,
                        'user_id': point.user_id.id,
                        'state': 'draft'
                    })

    def button_mark_done(self):
        """
        Overrides the standard mark as done action to ensure all quality checks are completed.
        If any checks failed, the finished product routing is updated to a damaged location.
        """
        for production in self:
            pending_checks = self.env['quality.check'].sudo().search([
                ('production_id', '=', production.id),
                ('state', '!=', 'completed')
            ])
            if pending_checks:
                raise UserError(self.env._("You cannot mark this manufacturing order as done because there are "
                                           "pending quality checks: %s. Please complete them first.",
                                           ", ".join(pending_checks.mapped('name'))))

            failed_checks = self.env['quality.check'].sudo().search([
                ('production_id', '=', production.id),
                ('result', '=', 'fail')
            ])
            if failed_checks:
                failed_loc_param = self.env['ir.config_parameter'].sudo().get_str(
                    'advanced_quality_management.qc_failed_location_id'
                )
                failed_location = False
                if failed_loc_param:
                    failed_location = self.env['stock.location'].sudo().browse(int(failed_loc_param))

                if failed_location and failed_location.exists():
                    damaged_location = failed_location
                else:
                    damaged_location = self.env['stock.location'].sudo().search([
                        ('complete_name', '=ilike', 'WH/Stock/Damaged')
                    ], limit=1)
                    if not damaged_location:
                        parent_loc = self.env['stock.location'].sudo().search([
                            ('complete_name', '=ilike', 'WH/Stock')
                        ], limit=1)
                        if not parent_loc:
                            parent_loc = production.location_dest_id
                        damaged_location = self.env['stock.location'].sudo().create({
                            'name': 'Damaged',
                            'location_id': parent_loc.id,
                            'usage': 'internal',
                        })
                production.location_dest_id = damaged_location.id
                for move in production.move_finished_ids:
                    move.location_dest_id = damaged_location.id
                    move.move_line_ids.write({
                        'location_dest_id': damaged_location.id
                    })

        return super(MrpProduction, self).button_mark_done()
