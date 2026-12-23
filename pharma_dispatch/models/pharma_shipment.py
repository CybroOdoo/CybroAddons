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
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command

from .dispatch_tools import internal_write, is_internal_write, shipment_validation
from .stock_picking import _unreleased_lots_message

SHIPMENT_STATES = [
    ('draft', 'Draft'),
    ('ready', 'Ready'),
    ('dispatched', 'Dispatched'),
    ('in_transit', 'In Transit'),
    # A temperature excursion on the road waits for the QA decision.
    ('on_hold', 'On Hold'),
    ('delivered', 'Delivered'),
    # Set by Stage 4 (returns and recall).
    ('returned', 'Returned'),
    ('cancel', 'Cancelled'),
]
TRANSPORT_DOC_TYPES = [
    ('lr', 'LR / GR (Lorry Receipt)'),
    ('rr', 'RR (Railway Receipt)'),
    ('awb', 'AWB (Air Waybill)'),
    ('bol', 'Bill of Lading'),
    ('other', 'Other'),
]
# Once the vehicle has left, what was loaded and how it was documented is the
# GMP record of the dispatch and is no longer edited.
LOCKED_AFTER_DISPATCH = {
    'transporter_id', 'driver_ids', 'vehicle_number',
    'transport_doc_type', 'transport_doc_number', 'transport_doc_date',
    'transport_doc_other', 'vehicle_seal_no', 'transport_reason', 'transport_mode',
    'checklist_template_id', 'company_id', 'dispatch_date', 'high_security',
    'transport_contract_id',
}
# Proof of delivery: entered while the goods travel, frozen once delivered.
POD_FIELDS = {
    'received_by', 'received_date', 'receiver_signature', 'pod_attachment_ids',
    'arrived_intact', 'receipt_note',
}
# Set only by the shipment's own buttons and flows, never typed in.
WORKFLOW_FIELDS = {
    'state', 'dispatch_date', 'delivered_date', 'challan_number',
    'excursion_decision', 'excursion_reviewed_by', 'excursion_reviewed_count',
    'auto_created', 'split_from_id',
}
EDITABLE_STATES = ('draft', 'ready')
# Shipments whose equipment is physically on the road.
ACTIVE_STATES = ('dispatched', 'in_transit', 'on_hold')
ON_THE_ROAD = ('dispatched', 'in_transit')


class PharmaShipment(models.Model):
    """One vehicle load for one customer address.

    A shipment carries the packed deliveries of a customer address, one line
    per delivery (one delivery per temperature class) with its packages and
    loggers. Packed deliveries are added to the draft shipment of the same
    address and dispatch date automatically; deliveries not packed in time
    move to a new shipment. Cold-chain deliveries need a passed pre-loading
    checklist, qualified cold boxes and loggers; logger readings are checked
    against the class range and each product against its own range.
    """
    _name = 'pharma.shipment'
    _description = 'Pharma Shipment'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'pharma.workflow.mixin']
    _order = 'id desc'

    EWAY_BILL_LIMIT = 50000.0

    name = fields.Char(
        string='Reference', required=True, copy=False, readonly=True,
        default='New', index=True, help='Shipment number, given on creation.')
    state = fields.Selection(
        selection=SHIPMENT_STATES, string='Status', default='draft',
        required=True, readonly=True, copy=False, index=True, tracking=True,
        help='Draft and Ready while loading; Dispatched and In Transit once the '
             'vehicle has left. On Hold while QA reviews a temperature '
             'excursion. Delivered with the proof of delivery.')
    company_id = fields.Many2one(
        comodel_name='res.company', required=True, index=True, readonly=True,
        default=lambda self: self.env.company, help='Company of the deliveries.')

    # ---- Customer and deliveries ----------------------------------------
    partner_id = fields.Many2one(
        comodel_name='res.partner', string='Delivery Address',
        compute='_compute_partner_id', store=True, readonly=False, precompute=True,
        index=True, tracking=True,
        help='Customer address the shipment delivers to, taken from its deliveries. '
             'Only packed deliveries to this address can be added.')
    commercial_partner_id = fields.Many2one(
        related='partner_id.commercial_partner_id', string='Customer', store=True, index=True)
    delivery_ids = fields.One2many(
        comodel_name='pharma.shipment.delivery', inverse_name='shipment_id',
        string='Deliveries', copy=False,
        help='One line per delivery order (one per temperature class) with its '
             'packages and loggers.')
    delivery_count = fields.Integer(compute='_compute_delivery_count', string='Deliveries #')
    picking_ids = fields.Many2many(
        comodel_name='stock.picking', compute='_compute_picking_ids',
        inverse='_inverse_picking_ids', search='_search_picking_ids', string='Delivery Orders',
        domain="[('picking_type_code', '=', 'outgoing'), ('pharma_selectable', '=', True),"
               " ('company_id', '=', company_id)]"
               " + ([('partner_id', '=', partner_id)] if partner_id else [])",
        help='Packed deliveries of the customer carried by the shipment, shown with '
             'their unique delivery code. A delivery alone on its own automatic '
             'shipment can be selected: it moves here and that shipment is removed.')
    origin = fields.Char(compute='_compute_picking_ids', string='Source Documents')
    order_line_ids = fields.Many2many(
        comodel_name='stock.move', compute='_compute_order_line_ids', string='Order Lines',
        help='Order lines of the selected deliveries, shown as soon as a delivery is selected.')
    split_from_id = fields.Many2one(
        comodel_name='pharma.shipment', readonly=True, copy=False, index=True,
        help='Shipment this one was split from.')
    split_count = fields.Integer(compute='_compute_split_count', string='Split Shipments')
    auto_created = fields.Boolean(
        string='Created Automatically', readonly=True, copy=False,
        help='Created automatically by an earlier version when a delivery was packed. '
             'Shipments are now created by hand; packed deliveries of their customers '
             'are added to them automatically while they are drafts.')

    # ---- Dates -----------------------------------------------------------
    scheduled_date = fields.Datetime(
        string='Scheduled Dispatch', default=fields.Datetime.now, required=True,
        tracking=True, help='Planned date and time of loading.')
    dispatch_date = fields.Datetime(
        readonly=True, copy=False, tracking=True,
        help='Date and time the vehicle left the warehouse.')
    expected_delivery_date = fields.Datetime(
        tracking=True, help='Date and time the consignment is expected at the customer.')
    delivered_date = fields.Datetime(string='Delivered On', readonly=True, copy=False, tracking=True)

    # ---- Transport -------------------------------------------------------
    transporter_id = fields.Many2one(
        comodel_name='res.partner', index=True, tracking=True,
        domain="[('parent_id', '=', False), ('transport_role', '=', 'transporter')]",
        help='Carrier moving the shipment. It needs an active transport contract '
             'covering the consignment at dispatch.')
    driver_ids = fields.Many2many(
        comodel_name='res.partner', relation='pharma_shipment_driver_rel',
        column1='shipment_id', column2='partner_id', string='Drivers / Personnel',
        domain="[('transport_role', 'in', ('driver', 'escort')), ('parent_id', '=', transporter_id)]",
        help='Drivers and escorts in the vehicle, chosen from the transporter\'s '
             'contacts with the Driver or Escort role. Their licence and training '
             'must be valid until the expected delivery.')
    transport_contract_id = fields.Many2one(
        comodel_name='pharma.transport.contract', compute='_compute_transport_contract', store=True, readonly=False,
        tracking=True, index=True,
        domain="[('transporter_id', '=', transporter_id), ('company_id', '=', company_id), "
               "('state', '=', 'active')]",
        help="The transporter's active contract on the dispatch date, filled in "
             'automatically and changeable while the shipment is draft or ready. '
             'Fixed once the shipment is dispatched.')
    crew_issues = fields.Text(compute='_compute_crew_issues')
    ready_issues = fields.Text(
        compute='_compute_ready_issues', string='Problems Before Ready',
        help='What stops the shipment from being marked ready.')
    high_security = fields.Boolean(
        compute='_compute_high_security', store=True, readonly=False, tracking=True,
        help='Controlled substances or high-value goods, set from the checklist '
             'template. The transport contract must cover high-security '
             'consignments and the crew needs a valid background check.')
    vehicle_number = fields.Char(tracking=True, help='Registration number of the vehicle.')
    transport_reason = fields.Char(
        string='Reason for Transport', required=True, tracking=True,
        default=lambda self: self.env._('Supply to Customer'),
        help='Why the goods are moving, printed on the delivery challan, '
             'e.g. supply, job work, stock transfer, supply on approval.')
    transport_mode = fields.Selection(
        selection=[('road', 'Road'), ('rail', 'Rail'), ('air', 'Air'), ('ship', 'Ship')],
        string='Mode of Transport', required=True, default='road')

    # ---- Transport documents ---------------------------------------------
    transport_doc_type = fields.Selection(
        selection=TRANSPORT_DOC_TYPES, string='Transport Document', tracking=True,
        help="Transporter's consignment note issued for this vehicle. Required at dispatch.")
    transport_doc_number = fields.Char(
        string='Document Number', copy=False, tracking=True,
        help='LR / GR, RR, AWB or bill of lading number. Required at dispatch: it '
             'usually arrives at loading.')
    transport_doc_date = fields.Date(
        string='Document Date', copy=False, tracking=True,
        help='Date of the transport document. Required at dispatch.')
    transport_doc_other = fields.Char(
        string='Other Document Type', tracking=True,
        help='Name of the document when the type is Other.')
    vehicle_seal_no = fields.Char(
        string='Vehicle Seal Number', copy=False, tracking=True,
        help='Number of the tamper-evident seal on the loaded vehicle or container. '
             'Required at dispatch.')
    eway_bill_number = fields.Char(string='E-way Bill No.', copy=False, tracking=True)
    eway_bill_date = fields.Date(string='E-way Bill Date', copy=False)
    eway_bill_valid_until = fields.Datetime(string='E-way Bill Valid Until', copy=False)
    challan_number = fields.Char(
        string='Delivery Challan No.', readonly=True, copy=False, tracking=True,
        help='Serial number of the delivery challan, given when the shipment is dispatched.')

    # ---- Contents --------------------------------------------------------
    line_ids = fields.One2many(
        comodel_name='pharma.shipment.line', inverse_name='shipment_id',
        string='Batches', copy=False,
        help='Packed batches of the deliveries, for the challan and the proof of delivery.')
    package_ids = fields.Many2many(
        comodel_name='stock.package', compute='_compute_packages', string='Packages')
    package_count = fields.Integer(compute='_compute_packages', string='Number of Packages')
    total_weight = fields.Float(
        compute='_compute_packages', string='Shipping Weight',
        help='Sum of the shipping weight of the packages.')
    note = fields.Html(string='Notes')
    currency_id = fields.Many2one(related='company_id.currency_id')
    amount_untaxed = fields.Monetary(compute='_compute_amounts', string='Taxable Value')
    amount_tax = fields.Monetary(compute='_compute_amounts', string='Tax')
    amount_total = fields.Monetary(compute='_compute_amounts', string='Consignment Value')
    eway_bill_expected = fields.Boolean(
        compute='_compute_amounts',
        help='Consignment value above the general e-way bill limit (Rs 50,000).')

    # ---- Pre-loading checklist (cold chain only) --------------------------
    checklist_template_id = fields.Many2one(
        comodel_name='pharma.dispatch.checklist.template',
        compute='_compute_checklist_template', store=True, readonly=False,
        tracking=True, ondelete='restrict',
        domain="[('company_id', 'in', (False, company_id))]",
        help='Pre-loading checklist the vehicle must pass when the shipment carries '
             'cold-chain deliveries. Taken from the delivery orders.')
    checklist_ids = fields.One2many(
        comodel_name='pharma.dispatch.checklist', inverse_name='shipment_id',
        string='Checklists', copy=False)
    checklist_id = fields.Many2one(
        comodel_name='pharma.dispatch.checklist', compute='_compute_checklist',
        string='Current Checklist')
    checklist_state = fields.Selection(
        selection=[('in_progress', 'In Progress'), ('passed', 'Passed'),
                   ('failed', 'Failed'), ('rejected', 'Vehicle Rejected'),
                   ('cancelled', 'Cancelled')],
        compute='_compute_checklist', string='Checklist')
    checklist_count = fields.Integer(compute='_compute_checklist')

    # ---- Cold chain and temperature --------------------------------------
    temperature_controlled = fields.Boolean(
        string='Cold Chain', compute='_compute_temperature_controlled', store=True,
        tracking=True,
        help='At least one delivery is of a cold-chain temperature class. Its '
             'vehicle passes the pre-loading checklist and its cold boxes travel '
             'with loggers.')
    temperature_summary = fields.Char(
        compute='_compute_temperature_controlled', store=True, string='Temperature Classes',
        help='Temperature classes on the shipment, with their ranges.')
    can_split_cold_chain = fields.Boolean(
        compute='_compute_can_split_cold_chain',
        help='The shipment mixes cold-chain and other deliveries and can still be split.')
    logger_ids = fields.Many2many(
        comodel_name='maintenance.equipment', relation='pharma_shipment_logger_rel',
        column1='shipment_id', column2='equipment_id', string='Temperature Loggers',
        compute='_compute_logger_ids', store=True,
        help='Loggers of the cold-chain deliveries.')
    cold_box_ids = fields.Many2many(
        comodel_name='stock.package', relation='pharma_shipment_cold_box_package_rel',
        column1='shipment_id', column2='package_id', string='Cold Boxes',
        compute='_compute_cold_box_ids', store=True,
        help='Packages of the shipment whose package type is a cold box: the '
             'qualified shippers the cold-chain medicines are packed in.')
    temperature_ids = fields.One2many(
        comodel_name='pharma.shipment.temperature', inverse_name='shipment_id',
        string='Temperature Log', copy=False)
    alert_count = fields.Integer(
        compute='_compute_alert_count', string='Alerts',
        help='Readings outside the range of their delivery\'s temperature class.')
    excursion_count = fields.Integer(
        compute='_compute_excursion_count', store=True, string='Excursions',
        help='Readings that put at least one product on hold: outside the '
             'product\'s own storage range.')
    held_line_ids = fields.One2many(
        comodel_name='pharma.shipment.line', compute='_compute_held_lines',
        string='Products on Hold')
    recorded_min = fields.Float(compute='_compute_temperature_summary', digits=(4, 1), string='Lowest (°C)')
    recorded_max = fields.Float(compute='_compute_temperature_summary', digits=(4, 1), string='Highest (°C)')
    excursion_decision = fields.Selection(
        selection=[('pending', 'Pending QA Review'), ('accepted', 'Accepted'),
                   ('rejected', 'Rejected')],
        compute='_compute_excursion_decision', store=True, readonly=True,
        tracking=True, copy=False,
        help='QA decision on the products put on hold by a temperature excursion.')
    excursion_reviewed_by = fields.Many2one('res.users', readonly=True, copy=False, string='Reviewed By')
    excursion_reviewed_count = fields.Integer(
        readonly=True, copy=False,
        help='Number of excursions covered by the last QA decision.')
    excursion_review_note = fields.Text(string='Review Remarks', copy=False)

    # ---- Proof of delivery -----------------------------------------------
    received_by = fields.Char(
        copy=False, tracking=True,
        help='Name and designation of the person who received the goods.')
    received_date = fields.Datetime(string='Received On', copy=False)
    receiver_signature = fields.Binary(copy=False, attachment=True)
    pod_attachment_ids = fields.Many2many(
        comodel_name='ir.attachment', relation='pharma_shipment_pod_attachment_rel',
        column1='shipment_id', column2='attachment_id', string='Signed Documents',
        copy=False, help='Scan of the signed delivery challan or customer receipt.')
    arrived_intact = fields.Selection(
        selection=[('yes', 'Yes'), ('no', 'No')], string='Arrived Intact?',
        default='yes', required=True, copy=False, tracking=True,
        help='Yes: every delivery of the shipment arrived intact. No: tick the '
             'deliveries that did not, with the reason; the others stay intact.')
    arrival_delivery_ids = fields.One2many(
        comodel_name='pharma.shipment.delivery', inverse_name='shipment_id',
        string='Condition per Delivery')
    return_picking_ids = fields.Many2many(
        comodel_name='stock.picking', compute='_compute_return_pickings', string='Returns')
    return_count = fields.Integer(compute='_compute_return_pickings')
    receipt_note = fields.Text(string='Condition on Arrival', copy=False)
    has_discrepancy = fields.Boolean(
        compute='_compute_has_discrepancy', store=True, string='Delivery Discrepancy',
        help='Shortage or damage was recorded at delivery, or a delivery did not arrive intact.')

    _transport_doc_number_uniq = models.Constraint(
        'unique(transport_doc_type, transport_doc_number, company_id)',
        'This transport document number is already used on another shipment.',
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    def _compute_split_count(self):
        """Number of shipments split from this one."""
        counts = dict(self._read_group(
            [('split_from_id', 'in', self.ids)], ['split_from_id'], ['__count']))
        for shipment in self:
            shipment.split_count = counts.get(shipment, 0)

    @api.depends('delivery_ids')
    def _compute_delivery_count(self):
        for shipment in self:
            shipment.delivery_count = len(shipment.delivery_ids)

    @api.depends('delivery_ids.picking_id', 'delivery_ids.picking_id.origin')
    def _compute_picking_ids(self):
        for shipment in self:
            pickings = shipment.delivery_ids.picking_id
            shipment.picking_ids = pickings
            origins = list(dict.fromkeys(o for o in pickings.mapped('origin') if o))
            shipment.origin = ', '.join(origins) or False

    @api.depends('picking_ids')
    def _compute_order_line_ids(self):
        for shipment in self:
            shipment.order_line_ids = shipment.picking_ids.move_ids.filtered(
                lambda m: m.state != 'cancel')

    def _search_picking_ids(self, operator, value):
        return [('delivery_ids.picking_id', operator, value)]

    def _inverse_picking_ids(self):
        """Selecting deliveries adds them; unselecting removes them (draft only)."""
        for shipment in self:
            current = shipment.delivery_ids.picking_id
            removed = current - shipment.picking_ids
            added = shipment.picking_ids - current
            if removed:
                shipment._check_deliveries_editable()
                shipment.delivery_ids.filtered(lambda d: d.picking_id in removed).unlink()
            if added:
                shipment._add_pickings(added)

    @api.depends('delivery_ids.picking_id.partner_id')
    def _compute_partner_id(self):
        """The address of the deliveries; kept when the last delivery leaves."""
        for shipment in self:
            partner = shipment.delivery_ids.picking_id.partner_id[:1]
            if partner:
                shipment.partner_id = partner
            elif not shipment.partner_id:
                shipment.partner_id = False

    @api.onchange('picking_ids')
    def _onchange_picking_ids_partner(self):
        """The selected deliveries give the address, live in the form."""
        if self.picking_ids:
            self.partner_id = self.picking_ids[0].partner_id
        elif not self.delivery_ids:
            self.partner_id = False

    @api.constrains('partner_id', 'delivery_ids')
    def _check_has_address(self):
        """A shipment has a delivery address: select its deliveries."""
        if self.filtered(lambda s: not s.partner_id):
            raise ValidationError(self.env._(
                'Select the packed deliveries of the shipment: its delivery address '
                'comes from them.'))

    @api.constrains('partner_id')
    def _check_partner_deliveries(self):
        """Changing the address cannot leave deliveries of another one behind."""
        self.delivery_ids._check_picking()

    @api.depends('transporter_id', 'dispatch_date', 'company_id')
    def _compute_transport_contract(self):
        """The contract in force on the dispatch date: today until the vehicle
        leaves, then kept as the contract the shipment travelled under."""
        Contract = self.env['pharma.transport.contract']
        for shipment in self:
            if shipment.dispatch_date and shipment.transport_contract_id:
                shipment.transport_contract_id = shipment.transport_contract_id
                continue
            if not shipment.transporter_id:
                shipment.transport_contract_id = False
                continue
            day = fields.Date.context_today(shipment, shipment.dispatch_date) \
                if shipment.dispatch_date else fields.Date.context_today(shipment)
            if shipment._contract_in_force(shipment.transport_contract_id, day):
                # Keep a contract the user picked while it is still valid.
                continue
            shipment.transport_contract_id = Contract._find_active(
                shipment.transporter_id, shipment.company_id, day)

    def _contract_in_force(self, contract, day=None):
        """Whether ``contract`` is an active contract of this shipment's
        transporter and company on ``day`` (today by default)."""
        self.ensure_one()
        day = day or fields.Date.context_today(self)
        return bool(contract) and contract.state == 'active' \
            and contract.transporter_id == self.transporter_id.commercial_partner_id \
            and contract.company_id == self.company_id \
            and contract.date_start <= day <= contract.date_end

    def _refresh_transport_contract(self):
        """Recompute the stored contract of shipments not yet dispatched, e.g.
        after a contract was activated, expired or terminated."""
        pending = self.filtered(lambda s: not s.dispatch_date)
        if pending:
            self.env.add_to_compute(self._fields['transport_contract_id'], pending)

    @api.depends('delivery_ids.picking_id.checklist_template_id', 'temperature_controlled')
    def _compute_checklist_template(self):
        """The checklist template of the deliveries, cold-chain ones first; a
        cold-chain shipment whose deliveries name none takes the company's
        first checklist template. A template picked on the shipment is kept."""
        Template = self.env['pharma.dispatch.checklist.template']
        for shipment in self:
            if shipment.checklist_template_id:
                continue
            deliveries = shipment.delivery_ids.sorted(lambda d: not d.is_cold_chain)
            template = deliveries.picking_id.checklist_template_id[:1]
            if not template and shipment.temperature_controlled:
                template = Template.search([
                    ('company_id', 'in', (False, shipment.company_id.id)),
                    ('high_security', '=', bool(shipment.high_security)),
                ], limit=1) or Template.search(
                    [('company_id', 'in', (False, shipment.company_id.id))], limit=1)
            shipment.checklist_template_id = template

    @api.depends('checklist_template_id')
    def _compute_high_security(self):
        for shipment in self:
            if shipment.checklist_template_id.high_security:
                shipment.high_security = True

    @api.depends('driver_ids', 'transporter_id', 'expected_delivery_date', 'dispatch_date',
                 'temperature_controlled', 'high_security')
    def _compute_crew_issues(self):
        for shipment in self:
            shipment.crew_issues = '\n'.join(shipment._pharma_crew_check()) or False

    def _pharma_crew_check(self):
        """Problems with the people assigned to the shipment, as lines of text."""
        self.ensure_one()
        if not self.driver_ids:
            return []
        until = fields.Date.context_today(
            self, self.expected_delivery_date or self.dispatch_date or fields.Datetime.now())
        issues = []
        if not self.driver_ids.filtered(lambda p: p.transport_role == 'driver'):
            issues.append(self.env._('No qualified driver: everyone assigned is registered as an escort.'))
        transporter = self.transporter_id.commercial_partner_id
        for person in self.driver_ids:
            problems = person._pharma_crew_issues(
                until, cold_chain=self.temperature_controlled,
                high_security=self.high_security)
            if transporter and person.commercial_partner_id != transporter:
                problems.append(self.env._('does not belong to %s', transporter.name))
            if problems:
                issues.append('%s: %s' % (person.name, '; '.join(problems)))
        return issues

    @api.depends('delivery_ids', 'delivery_ids.is_packed', 'delivery_ids.picking_id.state',
                 'delivery_ids.storage_class_id', 'line_ids', 'line_ids.lot_id.lot_status',
                 'line_ids.package_id.package_type_id.is_cold_box',
                 'transporter_id', 'transport_contract_id', 'driver_ids',
                 'expected_delivery_date', 'temperature_controlled', 'high_security')
    def _compute_ready_issues(self):
        for shipment in self:
            shipment.ready_issues = '\n'.join(
                '- ' + issue for issue in shipment._ready_issues()) or False

    def _ready_issues(self):
        """Why the loading cannot be closed yet, as lines of text: the
        deliveries must be packed and fit to travel, with a transporter and
        crew fit for them. Transport documents, seal, checklist and loggers
        are checked at dispatch."""
        self.ensure_one()
        issues = []
        if not self.delivery_ids:
            issues.append(self.env._('No deliveries: add the packed deliveries of the customer.'))
        cancelled = self.delivery_ids.picking_id.filtered(lambda p: p.state == 'cancel')
        if cancelled:
            issues.append(self.env._('Delivery order(s) %s were cancelled: remove them.',
                                     ', '.join(cancelled.mapped('name'))))
        unpacked = self.delivery_ids.filtered(
            lambda d: not d.is_packed and d.picking_id.state != 'cancel')
        if unpacked:
            issues.append(self.env._('Not packed yet: %s. Pack them, or move them to a new '
                                     'shipment with Split Shipment.',
                                     ', '.join(unpacked.picking_id.mapped('name'))))
        for picking in self.delivery_ids.picking_id.filtered(lambda p: p.state != 'cancel'):
            try:
                picking.sudo()._pharma_check_customer_eligibility(picking.name)
            except ValidationError as error:
                issues.append(str(error.args[0]).replace('\n', ' '))
        mixed = self.delivery_ids.picking_id.filtered('pharma_mixed_classes')
        if mixed:
            issues.append(self.env._('%s mix products of several temperature classes.',
                                     ', '.join(mixed.mapped('name'))))
        unclassed = self.line_ids.product_id.product_tmpl_id.filtered(
            lambda p: p.is_storage and not p.storage_category_id._pharma_temp_classes())
        if unclassed:
            issues.append(self.env._('No temperature class set for %s.',
                                     ', '.join(unclassed.mapped('display_name'))))
        unreleased = self.line_ids.lot_id.filtered(lambda lot: lot.lot_status != 'released')
        if unreleased:
            issues.append(self.env._('Batches not QA-released: %s.',
                                     ', '.join(unreleased.mapped('name'))))
        if not self.transporter_id:
            issues.append(self.env._('Select the transporter.'))
        elif not self.transport_contract_id:
            issues.append(self.env._('%s has no active transport contract.', self.transporter_id.name))
        elif not self.dispatch_date and not self._contract_in_force(self.transport_contract_id):
            issues.append(self.env._('Contract %(contract)s is not an active contract of %(transporter)s today.',
                                     contract=self.transport_contract_id.name,
                                     transporter=self.transporter_id.name))
        elif not self.transport_contract_id._covers(self):
            issues.append(self.env._('Contract %(contract)s does not cover this consignment (%(kind)s).',
                                     contract=self.transport_contract_id.name,
                                     kind=self._consignment_kind()))
        if not self.driver_ids:
            issues.append(self.env._('Assign at least one driver.'))
        else:
            busy, crew = self._busy_crew()
            if busy:
                issues.append(self._busy_crew_message(busy, crew))
        issues += self._pharma_crew_check()
        issues += self._cold_box_issues()
        return issues

    def _cold_box_issues(self):
        """Cold-chain deliveries travel only in cold boxes qualified for their class."""
        self.ensure_one()
        issues = []
        for delivery in self.delivery_ids.filtered('is_cold_chain'):
            lines = delivery.line_ids
            unboxed = lines.filtered(lambda row: not row.package_id.package_type_id.is_cold_box)
            for package in unboxed.package_id:
                if package.package_type_id:
                    why = self.env._('its type %s is not a cold box', package.package_type_id.name)
                else:
                    why = self.env._('it has no package type')
                products = unboxed.filtered(
                    lambda row, p=package: row.package_id == p).product_id
                issues.append(self.env._('%(picking)s: package %(package)s cannot carry %(products)s: '
                                         '%(why)s. Set a qualified cold box type on the package.',
                                         picking=delivery.picking_id.name, package=package.name,
                                         products=', '.join(products.mapped('display_name')),
                                         why=why))
            loose = unboxed.filtered(lambda row: not row.package_id)
            if loose:
                issues.append(self.env._('%(picking)s: pack %(products)s in a cold box.',
                                         picking=delivery.picking_id.name,
                                         products=', '.join(loose.product_id.mapped('display_name'))))
            wrong = delivery.cold_box_ids.filtered(
                lambda box, cls=delivery.storage_class_id:
                cls not in box.package_type_id.qualified_class_ids)
            if wrong:
                issues.append(self.env._('%(picking)s: cold box(es) %(boxes)s are not qualified for '
                                         'class %(cls)s.',
                                         picking=delivery.picking_id.name,
                                         boxes=', '.join(wrong.mapped('name')),
                                         cls=delivery.storage_class_id.display_name))
        return issues

    def _consignment_kind(self):
        self.ensure_one()
        kinds = [self.env._('cold chain') if self.temperature_controlled
                 else self.env._('ambient')]
        if self.high_security:
            kinds.append(self.env._('high security'))
        return ', '.join(kinds)

    @api.depends('delivery_ids.picking_id.move_line_ids.result_package_id.package_type_id.is_cold_box',
                 'delivery_ids.picking_id.move_line_ids.quantity')
    def _compute_cold_box_ids(self):
        for shipment in self:
            shipment.cold_box_ids = shipment.delivery_ids.picking_id.move_line_ids.filtered(
                'quantity').result_package_id.filtered('package_type_id.is_cold_box')

    @api.depends('delivery_ids.logger_ids')
    def _compute_logger_ids(self):
        for shipment in self:
            shipment.logger_ids = shipment.delivery_ids.logger_ids

    @api.depends('delivery_ids.picking_id.move_line_ids.result_package_id',
                 'delivery_ids.picking_id.move_line_ids.result_package_id.shipping_weight')
    def _compute_packages(self):
        for shipment in self:
            packages = shipment.delivery_ids.picking_id.move_line_ids.filtered(
                'quantity').result_package_id
            shipment.package_ids = packages
            shipment.package_count = len(packages)
            shipment.total_weight = sum(packages.mapped('shipping_weight'))

    @api.depends('line_ids.value', 'line_ids.tax_amount')
    def _compute_amounts(self):
        for shipment in self:
            untaxed = sum(shipment.line_ids.mapped('value'))
            tax = sum(shipment.line_ids.mapped('tax_amount'))
            shipment.amount_untaxed = untaxed
            shipment.amount_tax = tax
            shipment.amount_total = untaxed + tax
            shipment.eway_bill_expected = (
                shipment.currency_id.name == 'INR'
                and shipment.amount_total > self.EWAY_BILL_LIMIT)

    @api.depends('checklist_ids.state')
    def _compute_checklist(self):
        for shipment in self:
            shipment.checklist_id = shipment.checklist_ids.sorted('id', reverse=True)[:1]
            shipment.checklist_state = shipment.checklist_id.state
            shipment.checklist_count = len(shipment.checklist_ids)

    @api.depends('delivery_ids.storage_class_id', 'delivery_ids.is_cold_chain',
                 'delivery_ids.storage_class_id.pharma_temp_min',
                 'delivery_ids.storage_class_id.pharma_temp_max')
    def _compute_temperature_controlled(self):
        """Cold chain as soon as one delivery is of a cold-chain class."""
        for shipment in self:
            classes = shipment.delivery_ids.storage_class_id.sorted('pharma_temp_min')
            shipment.temperature_controlled = any(classes.mapped('pharma_cold_chain'))
            shipment.temperature_summary = ', '.join(
                '%s %s' % (cls.name, cls.pharma_range_display) for cls in classes) or False

    @api.depends('state', 'delivery_ids.is_cold_chain')
    def _compute_can_split_cold_chain(self):
        """Both cold-chain and other deliveries on a shipment not yet dispatched."""
        for shipment in self:
            cold = shipment.delivery_ids.filtered('is_cold_chain')
            shipment.can_split_cold_chain = (
                shipment.state in EDITABLE_STATES and cold and cold != shipment.delivery_ids)

    @api.depends('temperature_ids.is_excursion')
    def _compute_alert_count(self):
        for shipment in self:
            shipment.alert_count = len(shipment.temperature_ids.filtered('is_excursion'))

    @api.depends('temperature_ids.is_hold')
    def _compute_excursion_count(self):
        for shipment in self:
            shipment.excursion_count = len(shipment.temperature_ids.filtered('is_hold'))

    @api.depends('line_ids.excursion_hold')
    def _compute_held_lines(self):
        for shipment in self:
            shipment.held_line_ids = shipment.line_ids.filtered('excursion_hold')

    @api.depends('temperature_ids.temperature')
    def _compute_temperature_summary(self):
        for shipment in self:
            temps = shipment.temperature_ids.mapped('temperature')
            shipment.recorded_min = min(temps) if temps else 0.0
            shipment.recorded_max = max(temps) if temps else 0.0

    @api.depends('excursion_count', 'excursion_reviewed_count')
    def _compute_excursion_decision(self):
        """A new excursion always needs a QA decision, even after an earlier one
        was decided: a decision covers only the excursions QA has seen."""
        for shipment in self:
            if not shipment.excursion_count:
                shipment.excursion_decision = False
            elif shipment.excursion_count > shipment.excursion_reviewed_count \
                    or not shipment.excursion_decision:
                shipment.excursion_decision = 'pending'

    @api.depends('delivery_ids.return_picking_id')
    def _compute_return_pickings(self):
        for shipment in self:
            shipment.return_picking_ids = shipment.delivery_ids.return_picking_id
            shipment.return_count = len(shipment.return_picking_ids)

    def action_view_returns(self):
        """Open the returns created for damaged goods of this shipment."""
        self.ensure_one()
        returns = self.return_picking_ids
        action = {
            'name': self.env._('Returns'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'domain': [('id', 'in', returns.ids)],
            'context': {'create': False},
        }
        if len(returns) == 1:
            action.update(view_mode='form', res_id=returns.id)
        else:
            action.update(view_mode='list,form')
        return action

    @api.depends('arrived_intact', 'state', 'line_ids.shortage_qty', 'line_ids.damaged_qty')
    def _compute_has_discrepancy(self):
        for shipment in self:
            shipment.has_discrepancy = shipment.state == 'delivered' and (
                shipment.arrived_intact == 'no'
                or any(line.shortage_qty or line.damaged_qty for line in shipment.line_ids))

    # ------------------------------------------------------------------
    # Constraints and onchanges
    # ------------------------------------------------------------------
    @api.onchange('arrived_intact')
    def _onchange_arrived_intact(self):
        """Yes covers the whole shipment: no delivery stays ticked as damaged."""
        if self.arrived_intact == 'yes':
            for delivery in self.arrival_delivery_ids:
                delivery.arrival_damaged = False
                delivery.arrival_reason = False

    @api.constrains('scheduled_date', 'dispatch_date', 'expected_delivery_date')
    def _check_dates(self):
        for shipment in self:
            start = shipment.dispatch_date or shipment.scheduled_date
            if shipment.expected_delivery_date and start \
                    and shipment.expected_delivery_date < start:
                raise ValidationError(self.env._(
                    'The expected delivery date of %s is before its dispatch date.',
                    shipment.name))

    @api.constrains('dispatch_date', 'expected_delivery_date', 'received_date',
                    'transport_doc_date', 'eway_bill_date', 'eway_bill_valid_until')
    def _check_journey_dates(self):
        """The goods are received between the dispatch and the expected
        delivery; the transport documents are issued
        by the time the vehicle leaves and the e-way bill still runs when it does."""
        today = fields.Date.context_today(self)
        for shipment in self:
            dispatched = shipment.dispatch_date
            # Day of dispatch in the user's timezone, for the Date fields.
            dispatch_day = fields.Datetime.context_timestamp(shipment, dispatched).date() \
                if dispatched else today
            received = shipment.received_date
            if received:
                if not dispatched:
                    raise ValidationError(self.env._(
                        '%s has not been dispatched: it cannot have a Received On date.',
                        shipment.name))
                expected = shipment.expected_delivery_date
                if received < dispatched or (expected and received > expected):
                    raise ValidationError(self.env._(
                        'Received On of %(name)s (%(received)s) must be between its dispatch '
                        '(%(dispatched)s) and its expected delivery (%(expected)s).',
                        name=shipment.name, received=shipment._pharma_local(received),
                        dispatched=shipment._pharma_local(dispatched),
                        expected=shipment._pharma_local(expected) if expected else '-'))
            if shipment.transport_doc_date and shipment.transport_doc_date > dispatch_day:
                raise ValidationError(self.env._(
                    'The transport document of %(name)s is dated %(doc)s, after the '
                    'dispatch (%(day)s): it is issued by the time the vehicle leaves.',
                    name=shipment.name, doc=shipment.transport_doc_date, day=dispatch_day))
            if shipment.eway_bill_date:
                if shipment.eway_bill_date > dispatch_day:
                    raise ValidationError(self.env._(
                        'The e-way bill of %(name)s is dated %(date)s, after the dispatch '
                        '(%(day)s).', name=shipment.name, date=shipment.eway_bill_date,
                        day=dispatch_day))
                valid_until = shipment.eway_bill_valid_until
                if valid_until and fields.Datetime.context_timestamp(
                        shipment, valid_until).date() < shipment.eway_bill_date:
                    raise ValidationError(self.env._(
                        'The e-way bill of %s is valid until a date before the bill date.',
                        shipment.name))
            if dispatched and shipment.eway_bill_valid_until \
                    and shipment.eway_bill_valid_until < dispatched:
                raise ValidationError(self.env._(
                    'The e-way bill of %s had expired when the vehicle left.', shipment.name))

    def _pharma_local(self, value):
        """A datetime as the user reads it (their timezone), for messages."""
        return fields.Datetime.context_timestamp(self, value).strftime('%Y-%m-%d %H:%M')

    @api.constrains('driver_ids', 'transporter_id')
    def _check_driver_transporter(self):
        """Every driver must be a Driver contact of the shipment's transporter."""
        for shipment in self:
            not_drivers = shipment.driver_ids.filtered(
                lambda d: d.transport_role not in ('driver', 'escort'))
            if not_drivers:
                raise ValidationError(self.env._(
                    '%s must have the Driver or Escort role to travel with a shipment.',
                    ', '.join(not_drivers.mapped('display_name'))))
            strangers = shipment.driver_ids.filtered(
                lambda d: d.parent_id != shipment.transporter_id)
            if strangers:
                raise ValidationError(self.env._(
                    '%(drivers)s do(es) not work for transporter %(carrier)s.',
                    drivers=', '.join(strangers.mapped('display_name')),
                    carrier=shipment.transporter_id.display_name or '-'))

    def _busy_crew(self):
        """(other shipment, crew) when someone of the crew is already
        travelling: dispatched, in transit or on hold."""
        self.ensure_one()
        if not self.driver_ids:
            return self.browse(), self.driver_ids
        busy = self.sudo().search([
            ('id', '!=', self.id or 0),
            ('state', 'in', ACTIVE_STATES),
            ('driver_ids', 'in', self.driver_ids.ids),
        ], limit=1)
        return busy, busy.driver_ids & self.driver_ids

    def _busy_crew_message(self, busy, crew):
        return self.env._(
            '%(crew)s is already travelling with shipment %(other)s: a driver or '
            'escort takes one shipment at a time and is free again once it is '
            'delivered.',
            crew=', '.join(crew.mapped('display_name')), other=busy.name)

    @api.constrains('driver_ids')
    def _check_driver_availability(self):
        """A driver or escort already on the road cannot be put on another
        shipment."""
        for shipment in self:
            if shipment.state in ('delivered', 'returned', 'cancel'):
                continue
            busy, crew = shipment._busy_crew()
            if busy:
                raise ValidationError(shipment._busy_crew_message(busy, crew))

    @api.onchange('transporter_id')
    def _onchange_transporter_id(self):
        """Drop drivers who do not belong to the new transporter."""
        self.driver_ids = self.driver_ids.filtered(lambda d: d.parent_id == self.transporter_id)

    # ------------------------------------------------------------------
    # ORM
    # ------------------------------------------------------------------
    def _check_workflow_fields(self, vals):
        """Status, dates of the journey and QA decisions are set by the buttons."""
        if self.env.su or is_internal_write():
            return
        forced = WORKFLOW_FIELDS.intersection(vals)
        if forced:
            raise AccessError(self.env._(
                'The status, dispatch and delivery dates, challan number and QA '
                'excursion decision of a shipment are set by its buttons (%s).',
                ', '.join(sorted(forced))))
        if 'excursion_review_note' in vals:
            self._check_qa_user(self.env._('Only QA writes the excursion review remarks.'))

    @api.model_create_multi
    def create(self, vals_list):
        """Number the shipment."""
        for vals in vals_list:
            self._check_workflow_fields(vals)
            if not vals.get('partner_id') and vals.get('picking_ids'):
                # The address comes from the selected deliveries.
                ids = []
                for command in vals['picking_ids']:
                    if command[0] == Command.SET:
                        ids += list(command[2])
                    elif command[0] == Command.LINK:
                        ids.append(command[1])
                vals['partner_id'] = self.env['stock.picking'].browse(ids[:1]).partner_id.id
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('pharma.shipment') or 'New'
        return super().create(vals_list)

    def write(self, vals):
        """Keep the dispatch record as it was when the vehicle left."""
        self._check_workflow_fields(vals)
        locked = LOCKED_AFTER_DISPATCH.intersection(vals)
        if locked and not is_internal_write():
            left = self.filtered(lambda s: s.state not in EDITABLE_STATES + ('cancel',))
            if left:
                raise UserError(self.env._(
                    'Shipment %(names)s has been dispatched: its vehicle, '
                    'transporter, drivers, transport documents, seal and checklist '
                    'can no longer be changed.',
                    names=', '.join(left.mapped('name'))))
        if POD_FIELDS.intersection(vals) and not (self.env.su or is_internal_write()):
            closed = self.filtered(lambda s: s.state in ('delivered', 'cancel'))
            if closed:
                raise UserError(self.env._(
                    'The proof of delivery of %s is closed: it can no longer be changed.',
                    ', '.join(closed.mapped('name'))))
        if 'transporter_id' in vals and not vals['transporter_id']:
            ready = self.filtered(lambda s: s.state == 'ready')
            if ready:
                raise UserError(self.env._(
                    'Shipment %s is ready: its transporter cannot be removed. Set it '
                    'back to draft first.', ', '.join(ready.mapped('name'))))
        res = super().write(vals)
        if vals.get('arrived_intact') == 'yes':
            # One Yes marks every delivery intact.
            self.delivery_ids.filtered(
                lambda d: d.arrival_damaged or d.arrival_reason).write(
                {'arrival_damaged': False, 'arrival_reason': False})
        if 'driver_ids' in vals:
            ready = self.filtered(lambda s: s.state == 'ready' and not s.driver_ids)
            if ready:
                raise UserError(self.env._(
                    'Shipment %s is ready: it needs at least one driver. Set it '
                    'back to draft first to remove them all.', ', '.join(ready.mapped('name'))))
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        """Only a shipment still being built (or cancelled before dispatch) can be deleted."""
        if any(shipment.state not in ('draft', 'cancel') or shipment.dispatch_date
               for shipment in self):
            raise UserError(self.env._(
                'Only draft shipments can be deleted; cancel the others instead.'))

    def unlink(self):
        """Free the deliveries through the ORM so their dispatch status follows."""
        with internal_write():
            self.delivery_ids.unlink()
        return super().unlink()

    def _check_deliveries_editable(self):
        """Deliveries are added and removed while the shipment is a draft (and,
        by the split, while it is ready)."""
        allowed = ('draft', 'ready', 'cancel') if is_internal_write() else ('draft',)
        closed = self.filtered(lambda s: s.state not in allowed)
        if closed:
            raise UserError(self.env._(
                'Deliveries of shipment %s can only be added or removed while it is a draft.',
                ', '.join(closed.mapped('name'))))

    # ------------------------------------------------------------------
    # Deliveries
    # ------------------------------------------------------------------
    def _check_dispatch_user(self):
        """Dispatch steps are run by pharma users."""
        self._check_pharma_group(
            'pharmaceutical_base.group_pharma_user',
            self.env._('Only Pharma users can move a shipment through dispatch.'))

    def _check_shipment_builder(self):
        """Shipments are built by the User role (and administrators); QA reviews."""
        user = self.env.user
        if not (user.has_group('pharmaceutical_base.group_pharma_role_user')
                or user.has_group('pharmaceutical_base.group_pharma_role_admin')):
            raise AccessError(self.env._('Only pharma Users build shipments.'))

    def _check_qa_user(self, message):
        """Decisions on goods quality are QA's."""
        self._check_pharma_group('pharmaceutical_base.group_pharma_role_qa', message)

    def _add_pickings(self, pickings):
        """Put packed ``pickings`` on this draft shipment after the checks of
        the requirement: same address, packed, not on another shipment (a
        delivery alone on its own automatic draft shipment moves here, and that
        shipment is removed)."""
        self.ensure_one()
        if not (self.env.su or is_internal_write()):
            self._check_shipment_builder()
            self.check_access('write')
        pickings._pharma_check_can_ship(self)
        if self.state != 'draft':
            raise UserError(self.env._('Deliveries are added to a draft shipment only.'))
        pickings.sudo().write({'pharma_auto_join_done': True})
        moving = pickings.sudo().filtered(
            lambda p: p.pharma_shipment_id and p.pharma_shipment_id != self.sudo())
        old_shipments = moving.pharma_shipment_id
        with internal_write():
            moving.shipment_delivery_ids.filtered(
                lambda d: d.shipment_id in old_shipments).unlink()
            old_shipments.filtered(lambda s: not s.delivery_ids).unlink()
            self.env['pharma.shipment.delivery'].sudo().create([{
                'shipment_id': self.id, 'picking_id': picking.id,
            } for picking in pickings - self.delivery_ids.picking_id])
        if not self.expected_delivery_date:
            deadlines = [d for d in pickings.mapped('date_deadline') if d and d >= self.scheduled_date]
            if deadlines:
                self.expected_delivery_date = min(deadlines)
        return self

    def action_add_deliveries(self):
        """Show the customer's packed deliveries without a shipment, all ticked."""
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(self.env._('Deliveries are added to a draft shipment only.'))
        wizard = self.env['pharma.shipment.add.deliveries'].create({'shipment_id': self.id})
        wizard._load_candidates()
        return wizard._open()

    def action_open_split(self):
        """Choose the deliveries that go on a new shipment, e.g. those not
        packed in time."""
        self.ensure_one()
        if self.state not in EDITABLE_STATES:
            raise UserError(self.env._('Only a shipment not yet dispatched can be split.'))
        if len(self.delivery_ids) < 2:
            raise UserError(self.env._(
                'Shipment %s has a single delivery: there is nothing to split.', self.name))
        wizard = self.env['pharma.shipment.split'].create({
            'shipment_id': self.id,
            'line_ids': [Command.create({'delivery_id': delivery.id, 'move': not delivery.is_packed})
                         for delivery in self.delivery_ids],
        })
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Split Shipment'),
            'res_model': 'pharma.shipment.split',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_split_cold_chain(self):
        """Move every cold-chain delivery to a new shipment for a cold-chain
        vehicle; the other deliveries stay on this one."""
        self.ensure_one()
        if not self.can_split_cold_chain:
            raise UserError(self.env._(
                'Only a shipment not yet dispatched that carries both cold-chain '
                'and other deliveries can be split by cold chain.'))
        wizard = self.env['pharma.shipment.split'].create({
            'shipment_id': self.id,
            'line_ids': [Command.create({'delivery_id': delivery.id, 'move': delivery.is_cold_chain})
                         for delivery in self.delivery_ids],
        })
        return wizard.action_split()

    def action_view_split_shipments(self):
        """Open the shipments split from this one."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Split Shipments'),
            'res_model': 'pharma.shipment',
            'view_mode': 'list,form',
            'domain': [('split_from_id', '=', self.id)],
            'context': {'create': False},
        }

    def action_view_pickings(self):
        """Open the delivery orders of the shipment."""
        self.ensure_one()
        pickings = self.delivery_ids.picking_id
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Delivery Orders'),
            'res_model': 'stock.picking',
            'domain': [('id', 'in', pickings.ids)],
            'context': {'create': False},
        }
        if len(pickings) == 1:
            action.update(view_mode='form', res_id=pickings.id)
        else:
            action.update(view_mode='list,form')
        return action

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def action_ready(self):
        """Loading is complete: the shipment waits for its documents and dispatch."""
        self._check_dispatch_user()
        for shipment in self:
            if shipment.state != 'draft':
                raise UserError(self.env._('Only a draft shipment can be marked ready.'))
            issues = shipment._ready_issues()
            if issues:
                raise UserError(self.env._(
                    'Shipment %(name)s cannot be marked ready:\n%(issues)s',
                    name=shipment.name, issues='\n'.join('- ' + i for i in issues)))
            with internal_write():
                shipment.state = 'ready'
            shipment._start_checklist_if_possible()

    def action_reset_draft(self):
        """Back to loading, before dispatch."""
        self._check_dispatch_user()
        for shipment in self:
            if shipment.state not in ('ready', 'cancel'):
                raise UserError(self.env._(
                    'Only a ready or cancelled shipment can be set back to draft.'))
            if shipment.state == 'cancel' and shipment.dispatch_date:
                raise UserError(self.env._(
                    'Shipment %s already left once and cannot be reused.', shipment.name))
            if shipment.state == 'cancel':
                taken = shipment.delivery_ids.picking_id.filtered('pharma_shipment_id')
                if taken:
                    raise UserError(self.env._(
                        '%(pickings)s are on another shipment now (%(others)s): remove '
                        'them there first.',
                        pickings=', '.join(taken.mapped('name')),
                        others=', '.join(taken.pharma_shipment_id.mapped('name'))))
            with internal_write():
                shipment.state = 'draft'
            shipment.delivery_ids._sync_lines()
            shipment._cancel_checklists(self.env._(
                'shipment set back to draft: the vehicle is checked again when it is ready'))

    def action_start_checklist(self):
        """Start the pre-loading checklist of the vehicle at the dock."""
        self.ensure_one()
        self._check_dispatch_user()
        if self.state not in EDITABLE_STATES:
            raise UserError(self.env._('The checklist is done before dispatch.'))
        if not self.temperature_controlled:
            raise UserError(self.env._(
                'Shipment %s has no cold-chain delivery: it needs no pre-loading checklist.',
                self.name))
        if not self.vehicle_number:
            raise UserError(self.env._('Enter the vehicle number first.'))
        if not self.checklist_template_id:
            raise UserError(self.env._('Choose a checklist template first.'))
        if self._current_checklist():
            raise UserError(self.env._('This vehicle already has a checklist.'))
        self._cancel_checklists(self.env._(
            'the temperature classes of the shipment changed'),
            self.checklist_ids.filtered(
                lambda c: c.temperature_summary != self.temperature_summary))
        Checklist = self.env['pharma.dispatch.checklist']
        with internal_write():
            checklist = Checklist.create({
                'shipment_id': self.id,
                'template_id': self.checklist_template_id.id,
                'vehicle_number': self.vehicle_number,
                'temperature_controlled': self.temperature_controlled,
                'temperature_summary': self.temperature_summary,
                'line_ids': Checklist._prepare_lines(self.checklist_template_id, self),
            })
        return self._open_checklists(checklist)

    def _start_checklist_if_possible(self):
        """A cold-chain shipment marked ready gets its pre-loading checklist
        straight away when the vehicle and template are known."""
        self.ensure_one()
        if self.temperature_controlled and self.vehicle_number and self.checklist_template_id \
                and not self._current_checklist():
            self.action_start_checklist()

    def _current_checklist(self):
        """The open or passed checklist of this vehicle for the temperature
        classes now on the shipment (a delivery of another class added since
        needs a new checklist)."""
        self.ensure_one()
        checklist = self.checklist_id
        if checklist.state in ('in_progress', 'passed') \
                and checklist.vehicle_number == self.vehicle_number \
                and checklist.temperature_summary == self.temperature_summary:
            return checklist
        return checklist.browse()

    def _cancel_checklists(self, reason, checklists=None):
        """Checklists not closed yet (open, passed or waiting for a QA
        override) no longer count for this loading."""
        self.ensure_one()
        checklists = (self.checklist_ids if checklists is None else checklists).filtered(
            lambda c: c.state in ('in_progress', 'passed', 'failed'))
        if not checklists:
            return
        with internal_write():
            checklists.write({'state': 'cancelled'})
        for checklist in checklists:
            checklist.message_post(body=self.env._('Cancelled: %s.', reason))
        self.message_post(body=self.env._(
            'Pre-loading checklist %(names)s cancelled: %(reason)s.',
            names=', '.join(checklists.mapped('name')), reason=reason))

    def action_view_checklists(self):
        """Open the pre-loading checklists of this shipment."""
        self.ensure_one()
        return self._open_checklists(self.checklist_ids)

    def _open_checklists(self, checklists):
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Checklists'),
            'res_model': 'pharma.dispatch.checklist',
            'domain': [('id', 'in', checklists.ids)],
            'context': {'create': False},
        }
        if len(checklists) == 1:
            action.update(view_mode='form', res_id=checklists.id)
        else:
            action.update(view_mode='list,form')
        return action

    def action_dispatch(self):
        """The vehicle leaves: every dispatch check must pass first."""
        self._check_dispatch_user()
        for shipment in self:
            if shipment.state != 'ready':
                raise UserError(self.env._('Only a ready shipment can be dispatched.'))
            # Look the contract up again: it may have been activated or ended
            # since the shipment was created.
            shipment._compute_transport_contract()
            shipment._check_before_dispatch()
            shipment._validate_deliveries()
            with internal_write():
                shipment.write({
                    'state': 'dispatched',
                    'dispatch_date': fields.Datetime.now(),
                })
                if not shipment.challan_number:
                    shipment.challan_number = shipment._next_challan_number()
            shipment.message_post(body=self.env._(
                'Shipment dispatched by %(user)s on vehicle %(vehicle)s with %(carrier)s, '
                '%(doc)s %(number)s, seal %(seal)s.',
                user=self.env.user.name,
                vehicle=shipment.vehicle_number,
                carrier=shipment.transporter_id.display_name,
                doc=shipment._transport_doc_label(),
                number=shipment.transport_doc_number,
                seal=shipment.vehicle_seal_no))

    def _validate_deliveries(self):
        """The vehicle leaves with the goods: the delivery orders of the
        shipment are validated with the quantities packed on it (anything not
        packed goes to a backorder)."""
        self.ensure_one()
        pickings = self.delivery_ids.picking_id.filtered(
            lambda p: p.state not in ('done', 'cancel'))
        if not pickings:
            return
        # Everything loaded on the vehicle leaves: lines packed on the shipment
        # count as picked even if nobody ticked them, so core does not drop them.
        self.line_ids.move_line_id.sudo().filtered(lambda ml: not ml.picked).picked = True
        with shipment_validation():
            result = pickings.sudo().with_company(self.company_id).with_context(
                skip_sms=True, skip_backorder=True,
            ).button_validate()
        if isinstance(result, dict):
            # A confirmation wizard (e.g. expired batches) is not answered at dispatch.
            raise UserError(self.env._(
                'Delivery orders %(pickings)s need a decision before they can be '
                'validated (%(what)s). Fix them on the delivery orders first.',
                pickings=', '.join(pickings.mapped('name')),
                what=result.get('name') or result.get('res_model')))
        not_done = pickings.filtered(lambda p: p.state != 'done')
        if not_done:
            raise UserError(self.env._(
                'Delivery orders %s could not be validated.',
                ', '.join(not_done.mapped('name'))))
        self.message_post(body=self.env._(
            'Delivery orders validated at dispatch: %s.',
            ', '.join(pickings.mapped('name'))))

    def action_in_transit(self):
        """The shipment is on the road."""
        self._check_dispatch_user()
        for shipment in self:
            if shipment.state != 'dispatched':
                raise UserError(self.env._('Only a dispatched shipment can be set in transit.'))
            with internal_write():
                shipment.state = 'in_transit'

    def action_mark_delivered(self):
        """Close the journey with the proof of delivery entered on the
        Proof of Delivery tab."""
        self._check_dispatch_user()
        for shipment in self:
            # A shipment held for an excursion arrives once QA has decided:
            # rejected goods come back with the proof of delivery.
            if shipment.state not in ACTIVE_STATES:
                raise UserError(self.env._(
                    'Only a dispatched, in-transit or held shipment can be marked as delivered.'))
            if shipment.excursion_decision == 'pending':
                raise UserError(self.env._(
                    'QA must decide on the temperature excursion of %s first.', shipment.name))
            if not shipment.received_by:
                raise UserError(self.env._('Enter who received %s.', shipment.name))
            if not (shipment.receiver_signature or shipment.pod_attachment_ids):
                raise UserError(self.env._(
                    'Add the receiver signature or the signed delivery document of %s.',
                    shipment.name))
            if shipment.arrived_intact == 'no':
                damaged = shipment.delivery_ids.filtered('arrival_damaged')
                if not damaged:
                    raise UserError(self.env._(
                        '%s did not arrive intact: tick the deliveries that were affected.',
                        shipment.name))
                missing = damaged.filtered(lambda d: not (d.arrival_reason or '').strip())
                if missing:
                    raise UserError(self.env._(
                        'Give the reason why %s did not arrive intact.',
                        ', '.join(missing.picking_id.mapped('name'))))
                no_qty = damaged.filtered(lambda d: d.damaged_qty <= 0)
                if no_qty:
                    raise UserError(self.env._(
                        'Enter the damaged quantity of %s.',
                        ', '.join(no_qty.picking_id.mapped('name'))))
            unticked = shipment.delivery_ids.filtered(
                lambda d: d.damaged_qty > 0 and not (
                    shipment.arrived_intact == 'no' and d.arrival_damaged))
            if unticked:
                raise UserError(self.env._(
                    '%s has a damaged quantity: answer No to "Arrived Intact?" and tick '
                    'it as affected, with the reason.',
                    ', '.join(unticked.picking_id.mapped('name'))))
        now = fields.Datetime.now()
        for shipment in self:
            received = shipment.received_date or now
            with internal_write():
                shipment.write({'state': 'delivered', 'delivered_date': received,
                                'received_date': received})
            damaged = shipment.delivery_ids.filtered('arrival_damaged') \
                if shipment.arrived_intact == 'no' else shipment.delivery_ids.browse()
            for delivery in damaged:
                delivery.picking_id.message_post(body=self.env._(
                    'Did not arrive intact (shipment %(shipment)s): %(reason)s',
                    shipment=shipment.name, reason=delivery.arrival_reason))
                returned = delivery._create_damage_return()
                if returned:
                    shipment.message_post(body=self.env._(
                        'Draft return %(ret)s created for the damaged quantity of %(picking)s.',
                        ret=returned._get_html_link(), picking=delivery.picking_id.name))
            if shipment.has_discrepancy:
                shipment.message_post(body=self.env._(
                    'Delivered with a discrepancy (shortage or damage)%s. '
                    'See the Proof of Delivery tab.',
                    self.env._(': %s did not arrive intact',
                               ', '.join(damaged.picking_id.mapped('name'))) if damaged else ''))
            shipment._create_delivery_confirmations()

    def _create_delivery_confirmations(self):
        """Create a read-only Proof of Delivery record for each delivery on the shipment."""
        self.ensure_one()
        Confirmation = self.env['pharma.delivery.confirmation'].sudo()
        existing_pickings = Confirmation.search([
            ('picking_id', 'in', self.delivery_ids.picking_id.ids),
            ('shipment_id', '=', self.id),
        ]).picking_id
        vals_list = []
        for delivery in self.delivery_ids:
            picking = delivery.picking_id
            if not picking or picking in existing_pickings:
                continue
            line_vals = [
                Command.create({
                    'product_id': line.product_id.id,
                    'lot_id': line.lot_id.id if line.lot_id else False,
                    'shipped_qty': line.quantity,
                    'accepted_qty': line.received_qty,
                })
                for line in delivery.line_ids
            ]
            vals_list.append({
                'picking_id': picking.id,
                'shipment_id': self.id,
                'delivery_date': self.received_date,
                'receiver_name': self.received_by,
                'receiver_signature': self.receiver_signature,
                'attachment_ids': [Command.set(self.pod_attachment_ids.ids)],
                'arrived_intact': 'no' if delivery.arrival_damaged else self.arrived_intact,
                'arrival_reason': delivery.arrival_reason,
                'receipt_note': self.receipt_note,
                'confirmed_by_id': self.env.user.id,
                'company_id': self.company_id.id,
                'line_ids': line_vals,
            })
        if vals_list:
            Confirmation.create(vals_list)

    def action_cancel(self):
        """Cancel before the vehicle leaves: its deliveries are free again."""
        self._check_dispatch_user()
        for shipment in self:
            if shipment.state not in EDITABLE_STATES:
                raise UserError(self.env._(
                    'Only a shipment not yet dispatched can be cancelled.'))
        with internal_write():
            self.write({'state': 'cancel'})

    def _hold_for_excursion(self):
        """An excursion that puts products on hold stops the journey until QA decides."""
        on_road = self.filtered(lambda s: s.state in ON_THE_ROAD and s.excursion_decision == 'pending')
        for shipment in on_road:
            with internal_write():
                shipment.state = 'on_hold'
            shipment.message_post(body=self.env._(
                'Temperature excursion recorded in transit: %s on hold until QA accepts '
                'or rejects them.',
                ', '.join(shipment.held_line_ids.product_id.mapped('display_name'))))

    def _check_excursion_review(self):
        self._check_qa_user(self.env._('Only QA can decide on temperature excursions.'))
        if self.filtered(lambda s: s.excursion_decision != 'pending'):
            raise UserError(self.env._('There is no pending excursion to review.'))

    def action_accept_excursion(self):
        """QA releases goods exposed to an excursion: the journey continues."""
        self._check_excursion_review()
        for shipment in self:
            with internal_write():
                shipment.write({'excursion_decision': 'accepted',
                                'excursion_reviewed_by': self.env.user.id,
                                'excursion_reviewed_count': shipment.excursion_count})
                if shipment.state == 'on_hold':
                    shipment.state = 'in_transit'

    def action_reject_excursion(self):
        """QA rejects goods exposed to an excursion: they stay on hold for return."""
        self._check_excursion_review()
        if self.filtered(lambda s: not s.excursion_review_note):
            raise UserError(self.env._('Enter the review remarks before rejecting the goods.'))
        for shipment in self:
            with internal_write():
                shipment.write({'excursion_decision': 'rejected',
                                'excursion_reviewed_by': self.env.user.id,
                                'excursion_reviewed_count': shipment.excursion_count})

    # ------------------------------------------------------------------
    # Dispatch checks — other stages extend _check_before_dispatch()
    # ------------------------------------------------------------------
    def _check_before_dispatch(self):
        """Raise UserError on the first reason the shipment cannot leave."""
        self.ensure_one()
        # The customer may have been blocked, or a licence may have run out,
        # since the sale order: check again before the goods leave.
        self.delivery_ids.picking_id.sudo()._pharma_check_customer_eligibility(
            self.env._('Dispatch of %s', self.name))
        self._check_dispatch_lines()
        self._check_released_batches()
        self._check_transporter_qualified()
        self._check_vehicle_and_crew()
        self._check_transport_documents()
        self._check_preloading_checklist()
        self._check_cold_chain_equipment()
        self._check_no_pending_excursion()

    def _check_dispatch_lines(self):
        """Every delivery is live and packed."""
        if not self.delivery_ids:
            raise UserError(self.env._('Shipment %s has no deliveries.', self.name))
        cancelled = self.delivery_ids.picking_id.filtered(lambda p: p.state == 'cancel')
        if cancelled:
            raise UserError(self.env._(
                'Delivery order(s) %s were cancelled. Remove them from the shipment.',
                ', '.join(cancelled.mapped('name'))))
        unpacked = self.delivery_ids.filtered(lambda d: not d.is_packed)
        if unpacked:
            raise UserError(self.env._(
                '%(pickings)s are not packed: move them to a new shipment before '
                'dispatching %(name)s.',
                pickings=', '.join(unpacked.picking_id.mapped('name')), name=self.name))

    def _check_released_batches(self):
        """Batches recalled, held or rejected after packing must not leave."""
        unreleased = self.line_ids.lot_id.filtered(lambda lot: lot.lot_status != 'released')
        if unreleased:
            raise UserError(self.env._(
                'GMP: %(name)s carries batches that are not QA-released (recalled, on '
                'hold or rejected after packing). Do not dispatch:\n%(lots)s',
                name=self.name, lots=_unreleased_lots_message(self.env, unreleased)))

    def _check_transporter_qualified(self):
        """Only a transporter under an active contract covering the consignment
        may carry goods."""
        if not self.transporter_id:
            raise UserError(self.env._('Select the transporter of shipment %s.', self.name))
        contract = self.transport_contract_id
        if not contract:
            raise UserError(self.env._(
                '%(transporter)s has no active transport contract on the dispatch '
                'date of %(name)s.',
                transporter=self.transporter_id.name, name=self.name))
        if not contract._covers(self):
            raise UserError(self.env._(
                'Contract %(contract)s of %(transporter)s does not cover this '
                'consignment (%(kind)s).',
                contract=contract.name, transporter=self.transporter_id.name,
                kind=self._consignment_kind()))

    def _check_vehicle_and_crew(self):
        """The vehicle, its crew and the expected arrival are known before it leaves."""
        if not self.vehicle_number:
            raise UserError(self.env._('Enter the vehicle number of %s.', self.name))
        if not self.driver_ids:
            raise UserError(self.env._(
                'Assign at least one driver to %s before dispatching.', self.name))
        # Two draft shipments may share a driver: only one of them leaves.
        busy, crew = self._busy_crew()
        if busy:
            raise UserError(self._busy_crew_message(busy, crew))
        if not self.expected_delivery_date:
            raise UserError(self.env._(
                'Set the expected delivery date of %s before dispatching.', self.name))
        if self.expected_delivery_date < fields.Datetime.now():
            raise UserError(self.env._(
                'The expected delivery date of %s is already past. Update it before '
                'dispatching.', self.name))
        crew_issues = self._pharma_crew_check()
        if crew_issues:
            raise UserError(self.env._(
                'The crew of %(name)s is not qualified for this consignment:\n%(issues)s',
                name=self.name, issues='\n'.join('- ' + i for i in crew_issues)))

    def _check_transport_documents(self):
        """Transport document and seal are recorded at loading, before the vehicle leaves."""
        missing = []
        if not self.transport_doc_type:
            missing.append(self.env._('transport document type'))
        elif self.transport_doc_type == 'other' and not self.transport_doc_other:
            missing.append(self.env._('name of the other transport document'))
        if not self.transport_doc_number:
            missing.append(self.env._('transport document number'))
        if not self.transport_doc_date:
            missing.append(self.env._('transport document date'))
        if not self.vehicle_seal_no:
            missing.append(self.env._('vehicle seal number'))
        if missing:
            raise UserError(self.env._(
                'Shipment %(name)s cannot be dispatched without the %(missing)s.',
                name=self.name, missing=', '.join(missing)))

    def _check_preloading_checklist(self):
        """The vehicle of a cold-chain shipment passed its pre-loading checklist."""
        if not self.temperature_controlled:
            return
        checklist = self.checklist_id
        if not checklist or checklist.state != 'passed':
            raise UserError(self.env._(
                'The pre-loading checklist of %s has not passed: complete it (Continue '
                'Checklist) before dispatch. Splitting the shipment is not needed.', self.name))
        if checklist.vehicle_number != self.vehicle_number:
            raise UserError(self.env._(
                'The checklist of %(name)s was done on vehicle %(checked)s, but the '
                'shipment is on %(vehicle)s. Check this vehicle.',
                name=self.name, checked=checklist.vehicle_number,
                vehicle=self.vehicle_number))
        if checklist.temperature_summary != self.temperature_summary:
            raise UserError(self.env._(
                'The checklist of %(name)s was done for %(checked)s, but the shipment '
                'now carries %(classes)s. Start a new checklist.',
                name=self.name, checked=checklist.temperature_summary or '-',
                classes=self.temperature_summary or '-'))

    def _check_cold_chain_equipment(self):
        """Each cold-chain delivery travels in qualified cold boxes. Temperature
        loggers are optional; a logger that is assigned must be calibrated, and
        a logger or cold box cannot travel with two shipments at once."""
        for delivery in self.delivery_ids.filtered('is_cold_chain'):
            # Calibration is tracked by Equipment Maintenance when installed.
            if 'calibration_state' in delivery.logger_ids._fields:
                uncalibrated = delivery.logger_ids.sudo().filtered(
                    lambda logger: logger.calibration_state == 'overdue')
                if uncalibrated:
                    raise UserError(self.env._(
                        'Logger %(loggers)s of delivery %(picking)s is out of calibration: '
                        'use a calibrated logger.',
                        loggers=', '.join(uncalibrated.mapped('display_name')),
                        picking=delivery.picking_id.name))
        issues = self._cold_box_issues()
        if issues:
            raise UserError(self.env._(
                'Shipment %(name)s cannot leave:\n%(issues)s',
                name=self.name, issues='\n'.join('- ' + i for i in issues)))
        if not (self.logger_ids or self.cold_box_ids):
            return
        busy = self.sudo().search([
            ('id', '!=', self.id),
            ('state', 'in', ACTIVE_STATES),
            '|', ('logger_ids', 'in', self.logger_ids.ids),
            ('cold_box_ids', 'in', self.cold_box_ids.ids),
        ], limit=1)
        if busy:
            in_use = (busy.logger_ids & self.logger_ids).mapped('display_name') \
                + (busy.cold_box_ids & self.cold_box_ids).mapped('display_name')
            raise UserError(self.env._(
                '%(equipment)s is still travelling with shipment %(other)s.',
                equipment=', '.join(in_use), other=busy.name))

    def _check_no_pending_excursion(self):
        """Goods with an excursion QA has not decided on do not leave."""
        if self.excursion_decision == 'pending':
            raise UserError(self.env._(
                'QA must decide on the temperature excursion of %s before dispatch.', self.name))
        if self.excursion_decision == 'rejected':
            raise UserError(self.env._(
                'QA rejected the goods of %s after a temperature excursion.', self.name))

    # ------------------------------------------------------------------
    # Documents
    # ------------------------------------------------------------------
    def _transport_doc_label(self):
        self.ensure_one()
        if self.transport_doc_type == 'other':
            return self.transport_doc_other or ''
        return dict(TRANSPORT_DOC_TYPES).get(self.transport_doc_type, '')

    @api.model
    def _financial_year_start(self, day):
        """Start of the Indian financial year (1 April) holding day."""
        year = day.year if day.month >= 4 else day.year - 1
        return fields.Date.to_date('%s-04-01' % year)

    def _next_challan_number(self):
        """Serial number per financial year, e.g. DC/26-27/00001 (14 of the
        16 characters Rule 55 allows)."""
        self.ensure_one()
        day = fields.Date.context_today(self, self.dispatch_date)
        fy_start = self._financial_year_start(day)
        fy_end = fy_start.replace(year=fy_start.year + 1, day=31, month=3)
        sequence = self.env.ref('pharma_dispatch.seq_pharma_delivery_challan_fy').sudo()
        DateRange = self.env['ir.sequence.date_range'].sudo()
        if not DateRange.search_count([('sequence_id', '=', sequence.id),
                                       ('date_from', '=', fy_start)]):
            DateRange.create({'sequence_id': sequence.id, 'date_from': fy_start,
                              'date_to': fy_end, 'number_next': 1})
        number = sequence.next_by_id(sequence_date=day)
        return 'DC/%02d-%02d/%s' % (fy_start.year % 100, fy_end.year % 100, number)

    def _challan_shows_tax(self):
        self.ensure_one()
        return bool(self.line_ids.tax_ids)

    def _challan_parts(self):
        """One delivery challan per consignee address of the shipment: a list of
        dicts with the address, its batch lines, amounts, tax summary and the
        challan number (with /1, /2... when the vehicle serves several addresses)."""
        self.ensure_one()
        addresses = self.delivery_ids.picking_id.partner_id
        parts = []
        for index, address in enumerate(addresses or [self.env['res.partner']], start=1):
            lines = self.line_ids.filtered(lambda row, a=address: row.picking_id.partner_id == a) \
                if address else self.line_ids
            untaxed = sum(lines.mapped('value'))
            total = untaxed + sum(lines.mapped('tax_amount'))
            pickings = self.delivery_ids.picking_id.filtered(
                lambda p, a=address: p.partner_id == a) if address else self.delivery_ids.picking_id
            number = self.challan_number
            if number and len(addresses) > 1:
                number = '%s/%s' % (number, index)
            parts.append({
                'partner': address,
                'lines': lines,
                'pickings': pickings,
                'orders': ', '.join(dict.fromkeys(o for o in pickings.mapped('origin') if o)),
                'untaxed': untaxed,
                'total': total,
                'show_tax': bool(lines.tax_ids),
                'taxes': self._challan_tax_summary(lines),
                'words': self._challan_amount_in_words(total),
                'number': number,
            })
        return parts

    def _challan_tax_summary(self, lines=None):
        """Tax by component for the challan (e.g. CGST 6 %, SGST 6 %):
        a list of dicts with name, base and amount."""
        self.ensure_one()
        summary = {}
        for line in (self.line_ids if lines is None else lines).filtered('tax_ids'):
            for tax in line._tax_result()['taxes']:
                row = summary.setdefault(tax['id'], {'name': tax['name'], 'base': 0.0, 'amount': 0.0})
                row['base'] += tax['base']
                row['amount'] += tax['amount']
        return list(summary.values())

    def _challan_amount_in_words(self, amount=None):
        self.ensure_one()
        words = self.currency_id.amount_to_text(
            self.amount_total if amount is None else amount) or ''
        return (words[:1].upper() + words[1:] + ' only') if words else ''

    def _packing_groups(self):
        """Batches grouped by delivery and package for the packing list: a list
        of (delivery, package or empty recordset, lines), loose items last."""
        self.ensure_one()
        groups = []
        for delivery in self.delivery_ids:
            lines = delivery.line_ids
            for package in lines.package_id.sorted('complete_name'):
                groups.append((delivery, package, lines.filtered(lambda row, p=package: row.package_id == p)))
            loose = lines.filtered(lambda row: not row.package_id)
            if loose:
                groups.append((delivery, self.env['stock.package'], loose))
        return groups
