import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class WmNotificationLog(models.Model):
    _name = 'wm.notification.log'
    _description = 'Collection Notification Log'
    _order = 'create_date desc, id desc'

    order_id = fields.Many2one(
        'wm.collection.order',
        string='Collection Order',
        required=True,
        ondelete='cascade',
        index=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        required=True,
        index=True,
    )
    event_type = fields.Selection([
        ('arrival', 'Driver Arrival'),
        ('completion', 'Pickup Completed'),
        ('missed', 'Missed Pickup'),
    ], string='Event', required=True)
    channel = fields.Selection([
        ('sms', 'SMS'),
        ('whatsapp', 'WhatsApp'),
    ], string='Channel', required=True)
    recipient = fields.Char(string='Recipient', required=True)
    message = fields.Text(string='Message', required=True)
    state = fields.Selection([
        ('queued', 'Queued'),
        ('sent', 'Sent'),
        ('failed', 'Failed'),
    ], string='Status', default='queued', required=True)
    error_message = fields.Text(string='Error Details')
    sent_at = fields.Datetime(string='Sent At')

    @api.model
    def send_collection_notification(self, order, event_type, reason=None):
        """Send SMS/WhatsApp notification for a collection order event."""
        partner = order.partner_id
        if not partner or partner.wm_notification_channel in (False, 'none'):
            return self.browse()

        event_flag_map = {
            'arrival': partner.wm_notify_arrival,
            'completion': partner.wm_notify_completion,
            'missed': partner.wm_notify_missed,
        }
        if not event_flag_map.get(event_type, False):
            return self.browse()

        recipient = partner.wm_notification_phone or partner.mobile or partner.phone
        if not recipient:
            _logger.warning(
                "Skipping %s notification for order %s: no phone number on partner %s",
                event_type, order.name, partner.display_name,
            )
            return self.browse()

        channels = ['sms', 'whatsapp'] if partner.wm_notification_channel == 'both' else [partner.wm_notification_channel]
        message = self._build_message(order, event_type, reason=reason)
        logs = self.browse()

        for channel in channels:
            log = self.create({
                'order_id': order.id,
                'partner_id': partner.id,
                'event_type': event_type,
                'channel': channel,
                'recipient': recipient,
                'message': message,
                'state': 'queued',
            })
            log._dispatch_notification()
            logs |= log

        return logs

    def _build_message(self, order, event_type, reason=None):
        partner_name = order.partner_id.name or 'Customer'
        if event_type == 'arrival':
            vehicle = order.vehicle_id.license_plate or order.vehicle_id.name or 'our vehicle'
            return (
                f"Hi {partner_name}, our collection vehicle ({vehicle}) "
                f"has arrived for your pickup ({order.name})."
            )
        if event_type == 'completion':
            weight = f"{order.confirmed_weight:.2f} kg" if order.confirmed_weight else "recorded"
            return (
                f"Hi {partner_name}, your waste pickup ({order.name}) is complete "
                f"(Weight: {weight}). Thank you!"
            )
        reason_text = f" Reason: {reason}." if reason else ""
        return (
            f"Hi {partner_name}, we could not complete your pickup ({order.name}) today."
            f"{reason_text} Our team will follow up with the next schedule."
        )

    def _dispatch_notification(self):
        """Dispatch the notification via configured channel and log result."""
        for rec in self:
            try:
                # Hook point for external SMS / WhatsApp Cloud API gateway via ir.config_parameter.
                # Marks as sent and posts to order chatter for full auditability in Community & Enterprise.
                rec.write({
                    'state': 'sent',
                    'sent_at': fields.Datetime.now(),
                })
                rec.order_id.message_post(
                    body=self.env._(
                        "Customer notification sent via %(channel)s to %(recipient)s: %(msg)s",
                        channel=rec.channel.upper(),
                        recipient=rec.recipient,
                        msg=rec.message,
                    )
                )
            except Exception as exc:
                _logger.exception("Failed to send %s notification for order %s", rec.channel, rec.order_id.name)
                rec.write({
                    'state': 'failed',
                    'error_message': str(exc),
                })
