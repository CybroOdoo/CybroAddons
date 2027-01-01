from odoo import fields, models


class RecyclingOrderTreatment(models.Model):
    _inherit = 'recycling.order'

    treatment_method = fields.Selection([
        ('recycling', 'Recycling / Material Recovery'),
        ('incineration', 'Incineration (Energy Recovery)'),
        ('landfill', 'Landfill Disposal'),
        ('composting', 'Composting'),
        ('anaerobic_digestion', 'Anaerobic Digestion'),
        ('chemical_treatment', 'Chemical / Thermal Treatment'),
        ('final_destruction', 'Final Destruction'),
    ], string='Treatment Method', default='recycling', required=True, tracking=True)

    disposal_facility_id = fields.Many2one(
        'wm.disposal.facility',
        string='Treatment / Disposal Facility',
        tracking=True,
    )
    destruction_date = fields.Datetime(
        string='Treatment / Destruction Date',
        tracking=True,
    )
    destroyed_weight = fields.Float(
        string='Treated / Destroyed Weight (kg)',
        tracking=True,
    )
    witness_name = fields.Char(
        string='Supervisor / Witness',
        tracking=True,
    )
    destruction_certificate_ref = fields.Char(
        string='Certificate of Destruction Ref.',
        tracking=True,
    )
    destruction_certificate_file = fields.Binary(
        string='Certificate Document',
        attachment=True,
    )
    destruction_certificate_filename = fields.Char(string='Certificate Filename')
    treatment_notes = fields.Text(string='Treatment / Destruction Notes')

    def action_done(self):
        res = super().action_done()
        now = fields.Datetime.now()
        for order in self:
            if order.treatment_method != 'recycling':
                vals = {}
                if not order.destruction_date:
                    vals['destruction_date'] = now
                if not order.destroyed_weight and order.input_qty:
                    vals['destroyed_weight'] = order.input_qty
                if vals:
                    order.write(vals)
                method_label = dict(order._fields['treatment_method'].selection).get(order.treatment_method, '')
                order.message_post(
                    body=self.env._(
                        "Treatment completed: %(method)s (Weight: %(weight).2f kg).",
                        method=method_label,
                        weight=order.destroyed_weight or order.input_qty,
                    )
                )
        return res
