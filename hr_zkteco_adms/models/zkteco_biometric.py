# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
from odoo import api, fields, models


class ZktecoBiometricTemplate(models.Model):
    """Enrollment data read back from a terminal.

    Templates are vendor-encoded blobs, useless outside a ZKTeco device.
    They are stored so a replacement terminal can be seeded from Odoo
    instead of re-enrolling every employee at the door.
    """
    _name = 'zkteco.biometric.template'
    _description = 'ZKTeco Biometric Template'
    _order = 'device_user_id, template_type, finger_index'
    _rec_names_search = ['user_pin', 'device_user_id', 'card_number']

    device_id = fields.Many2one(
        'zkteco.device', required=True, ondelete='cascade', index=True,
        help='ZKTeco device from which this biometric template was retrieved.',
    )
    company_id = fields.Many2one(
        related='device_id.company_id', string='Company', store=True, readonly=True,
        help='Company associated with the device.',
    )
    device_user_id = fields.Many2one(
        'zkteco.device.user', required=True,
        ondelete='cascade', index=True,
        help='Device user linked to this biometric template.',
    )
    employee_id = fields.Many2one(
        related='device_user_id.employee_id', string='Employee', store=True, readonly=True,
        help='Employee associated with this biometric template.',
    )
    user_pin = fields.Char(
        related='device_user_id.user_pin', string='User PIN', store=True, readonly=True,
        help='User PIN on the biometric device.',
    )
    template_type = fields.Selection([
        ('finger', 'Fingerprint'),
        ('face', 'Face'),
        ('card', 'Card'),
    ], required=True, index=True,
       help='Biometric modality type of the template.')
    finger_index = fields.Integer(
        string='Finger', default=-1,
        help='0-9, left little finger to right little finger. -1 when the '
             'template is not a fingerprint.',
    )
    template_data = fields.Text(
        string='Template', help='Base64 of the vendor blob read from the device.',
    )
    card_number = fields.Char(
        help='Card number if this template represents an RFID/proximity card.',
    )
    size = fields.Integer(
        readonly=True,
        help='Byte size of the raw biometric template data.',
    )
    valid = fields.Boolean(
        default=True,
        help='Indicates whether the biometric template is currently valid.',
    )

    _sql_constraints = [
        ('template_uniq', 'unique (device_user_id, template_type, finger_index)',
         'This template already exists for that device user.'),
    ]

    FINGER_NAMES = [
        'Left Little', 'Left Ring', 'Left Middle', 'Left Index', 'Left Thumb',
        'Right Thumb', 'Right Index', 'Right Middle', 'Right Ring', 'Right Little',
    ]

    @api.depends('template_type', 'finger_index', 'device_user_id.display_name')
    def _compute_display_name(self):
        """Compute a descriptive name for the biometric template.
        For fingerprint templates, includes the corresponding finger name.
        For other template types, uses the configured selection label. The
        resulting name combines the device user and template type."""
        for record in self:
            if record.template_type == 'finger' and 0 <= record.finger_index < 10:
                kind = self.env._('Fingerprint (%s)', record.FINGER_NAMES[record.finger_index])
            else:
                kind = dict(self._fields['template_type'].selection).get(
                    record.template_type, '')
            record.display_name = f"{record.device_user_id.display_name or ''} - {kind}".strip(' -')
