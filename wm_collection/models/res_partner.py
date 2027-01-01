from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    wm_notification_channel = fields.Selection([
        ('none', 'None'),
        ('sms', 'SMS'),
        ('whatsapp', 'WhatsApp'),
        ('both', 'SMS & WhatsApp'),
    ], string='Collection Notification Channel', default='none')
    wm_notification_phone = fields.Char(
        string='Notification Phone / WhatsApp',
        help='Optional phone number for waste collection alerts. Falls back to Mobile or Phone if empty.',
    )
    wm_notify_arrival = fields.Boolean(string='Notify on Arrival', default=True)
    wm_notify_completion = fields.Boolean(string='Notify on Completion', default=True)
    wm_notify_missed = fields.Boolean(string='Notify on Missed Pickup', default=True)
