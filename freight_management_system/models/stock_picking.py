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
import base64
import binascii
import json
import os

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import LazyTranslate, format_date

from .freight_access import (
    DOC_VERIFIER_GROUP,
    GROUP_ACCOUNTS,
    GROUP_BOOKING,
    GROUP_DG_VERIFIER,
    GROUP_TEAM_LEAD,
    check_stock_manager,
    check_stock_user,
)
from .freight_dg import DG_MANAGER_GROUP, SHIPMENT_CARGO_TYPES, main_hazard_class
from .freight_dg_rule import COMPAT_RESULTS, COMPAT_SEVERITY

_lt = LazyTranslate(__name__)

CLEARANCE_PORT_TYPES = {
    'port': ('sea',),
    'airport': ('air',),
    'icd': ('inland',),
    'border': ('road', 'rail'),
}

FREIGHT_MODES = [
    ('ftl', "Truck FTL"),
    ('ltl', "LTL"),
    ('ocean', "Ocean"),
    ('air', "Air"),
    ('rail', "Rail"),
    ('intermodal', "Intermodal"),
    ('last_mile', "Last-mile"),
]

# The transport document each mode needs before the cargo is on its way: the file field and its name for the user.
# The carrier issues it (the airline's waybill, the lorry receipt...); intermodal has none of its own, its legs do.
TRANSPORT_DOCS = {
    'air': ('freight_awb_file', _lt("Air Waybill")),
    'ocean': ('freight_bol_file', _lt("Bill of Lading")),
    'ftl': ('freight_bol_file', _lt("Lorry Receipt")),
    'ltl': ('freight_bol_file', _lt("Lorry Receipt")),
    'rail': ('freight_bol_file', _lt("Rail Waybill")),
    'last_mile': ('freight_bol_file', _lt("Courier Receipt")),
}

# What each mode calls its tracking number (label only).
# Mirrors MODE_INFO in static/src/modes/freight_modes.js.
FREIGHT_MODE_INFO = {
    'ftl': {'ref': _lt("PRO number")},
    'ltl': {'ref': _lt("PRO number")},
    'ocean': {'ref': _lt("Bill of Lading no.")},
    'air': {'ref': _lt("Air Waybill no.")},
    'rail': {'ref': _lt("Rail waybill no.")},
    'intermodal': {'ref': _lt("Bill of Lading no.")},
    'last_mile': {'ref': _lt("Tracking no.")},
}


def freight_same_place(partner_a, label_a, partner_b, label_b):
    """Do two ends of a trip name the same place?

    They do when it is the same partner, or when the place names read alike once case and spacing are
    ignored. Used for warnings only: a trip that starts and ends in one place is rare, not impossible.
    """
    if partner_a and partner_a == partner_b:
        return True

    def norm(text):
        """A label in lower case with single spaces, to compare two places."""
        return " ".join((text or "").casefold().split())

    return bool(norm(label_a)) and norm(label_a) == norm(label_b)


FREIGHT_STAGES = [
    ('draft', "Draft"),
    ('quoting', "Quoting"),
    ('booked', "Booked"),
    ('confirmed', "Carrier Confirmed"),
    ('picked_up', "Picked Up"),
    ('in_transit', "In Transit"),
    ('out_for_delivery', "Out for Delivery"),
    ('delivered', "Delivered"),
]
STAGE_ORDER = [s[0] for s in FREIGHT_STAGES]
# stage -> milestone date field stamped when the stage is reached
STAGE_DATE_FIELDS = {
    'booked': 'freight_date_booked',
    'confirmed': 'freight_date_confirmed',
    'picked_up': 'freight_date_picked_up',
    'in_transit': 'freight_date_in_transit',
    'out_for_delivery': 'freight_date_out_for_delivery',
    'delivered': 'date_done',
}
ACTIVE_STAGES = ['booked', 'confirmed', 'picked_up', 'in_transit', 'out_for_delivery']
MOVING_STAGES = ['picked_up', 'in_transit', 'out_for_delivery']
DOC_STATUS = [('done', "Received"), ('pending', "Pending"), ('missing', "Missing"), ('na', "N/A")]
DOC_FIELDS = {
    'bol': ('freight_bol_file', 'freight_bol_filename', 'freight_bol_status'),
    'awb': ('freight_awb_file', 'freight_awb_filename', 'freight_awb_status'),
    'pod': ('freight_pod_file', 'freight_pod_filename', 'freight_pod_status'),
    'customs': ('freight_customs_file', 'freight_customs_filename', 'freight_customs_status'),
    'customs_import': ('freight_import_customs_file', 'freight_import_customs_filename',
                       'freight_import_customs_status'),
    'dgun': ('freight_dgun_file', 'freight_dgun_filename', 'freight_dgun_status'),
    'dgpack': ('freight_dgpack_file', 'freight_dgpack_filename', 'freight_dgpack_status'),
}
MAX_CUSTOMER_DOC_UPLOAD = 15 * 1024 * 1024
# the customs papers the customer sends (a copy, when their own broker clears) go through the same review
CUSTOMS_REVIEWED = ('customs', 'customs_import')
CUSTOMER_DOCS = {
    'ci': {
        'file': 'freight_ci_file',
        'filename': 'freight_ci_filename',
        'label': _lt("Commercial Invoice"),
        'description': _lt("Value and item breakdown for customs clearance."),
    },
    'pl': {
        'file': 'freight_pl_file',
        'filename': 'freight_pl_filename',
        'label': _lt("Packing List"),
        'description': _lt("Package counts, weights, and dimensions for customs."),
    },
    'ti': {
        'file': 'freight_ti_file',
        'filename': 'freight_ti_filename',
        'label': _lt("Tax Invoice / Delivery Challan"),
        'description': _lt("Tax invoice, or a delivery challan for stock transfers and non-sale movement."),
    },
    'ei': {
        'file': 'freight_ei_file',
        'filename': 'freight_ei_filename',
        'label': _lt("E-invoice (IRN / QR)"),
        'description': _lt("The e-invoice with its IRN and QR code, when your turnover is above the e-invoicing limit."),
    },
    'lr': {
        'file': 'freight_lr_file',
        'filename': 'freight_lr_filename',
        'label': _lt("Lorry Receipt / Consignment Note"),
        'description': _lt("The transporter's receipt for the goods (Railway Receipt by rail, Air Waybill by air)."),
    },
    'ew': {
        'file': 'freight_ew_file',
        'filename': 'freight_ew_filename',
        'label': _lt("E-way Bill"),
        'description': _lt("GST e-way bill for goods moving within India."),
    },
    'dgd': {
        'file': 'freight_dgd_file',
        'filename': 'freight_dgd_filename',
        'label': _lt("Safety Data Sheet (SDS)"),
        'description': _lt("The safety data sheet of the dangerous goods. The signed declaration is a separate item."),
    },
}
# Additional shipment/checklist document kinds (carrier, customs, or tracking-only) without dedicated customer upload fields.
TRACKING_DOCS = {
    'bol': {
        'file': 'freight_bol_file',
        'filename': 'freight_bol_filename',
        'label': _lt("Bill of Lading"),
        'description': _lt("Ocean bill of lading issued by the carrier."),
    },
    'awb': {
        'file': 'freight_awb_file',
        'filename': 'freight_awb_filename',
        'label': _lt("Air Waybill"),
        'description': _lt("Air waybill for air freight shipments."),
    },
    'customs': {
        'file': 'freight_customs_file',
        'filename': 'freight_customs_filename',
        'label': _lt("Shipping Bill / Export Clearance"),
        'description': _lt("Export customs declaration and clearance. When your own broker files it, send us a copy "
                           "with the Let Export Order before loading."),
    },
    'customs_import': {
        'file': 'freight_import_customs_file',
        'filename': 'freight_import_customs_filename',
        'label': _lt("Bill of Entry / Import Clearance"),
        'description': _lt("Import customs declaration and clearance."),
    },
    'coo': {
        'file': None,
        'filename': None,
        'label': _lt("Certificate of Origin"),
        'description': _lt("Certificate of origin for trade agreements or preferential tariffs."),
    },
    'export_licence': {
        'file': None,
        'filename': None,
        'label': _lt("Export Licence"),
        'description': _lt("Export licence for controlled goods."),
    },
    'insurance': {
        'file': None,
        'filename': None,
        'label': _lt("Insurance Certificate"),
        'description': _lt("Cargo insurance certificate."),
    },
    'isf': {
        'file': None,
        'filename': None,
        'label': _lt("ISF (10+2) Filing"),
        'description': _lt("Importer Security Filing checklist item for US sea imports."),
    },
    'ens': {
        'file': None,
        'filename': None,
        'label': _lt("ENS (Entry Summary Declaration)"),
        'description': _lt("Entry Summary Declaration checklist item for EU imports."),
    },
}
EU_COUNTRY_CODES = {
    'AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU', 'IE',
    'IT', 'LV', 'LT', 'LU', 'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE',
}
CUSTOMER_DOC_STATUS = [
    ('not_uploaded', "Not uploaded"),
    ('pending', "To verify"),
    ('verified', "Verified"),
    ('rejected', "Not verified"),
]
CUSTOMER_DOC_STATUS_LABELS = {
    'not_uploaded': _lt("Not uploaded"),
    'pending': _lt("To verify"),
    'verified': _lt("Verified"),
    'rejected': _lt("Not verified"),
}


class StockPicking(models.Model):
    """A freight shipment is a transfer of a freight operation type.

    Re-used standard fields:
      owner_id        -> customer (shipper / owner of the goods, consignment)
      partner_id      -> delivery address (consignee)
      scheduled_date  -> pickup date
      move_ids        -> cargo lines
      note            -> special instructions
      date_done       -> delivered date (set when the transfer is validated)
    """
    _inherit = 'stock.picking'

    is_freight = fields.Boolean(related='picking_type_id.is_freight', store=True)
    freight_mode = fields.Selection(FREIGHT_MODES, string="Mode", default='ftl', tracking=True)
    freight_stage = fields.Selection(
        FREIGHT_STAGES, string="Freight Stage", default='draft', required=True,
        tracking=True, copy=False, group_expand='_group_expand_freight_stage', index=True)
    pickup_partner_id = fields.Many2one(
        'res.partner', string="Pickup Address", tracking=True,
        help="Where the carrier collects the cargo.")
    freight_eta = fields.Datetime(string="ETA", tracking=True, copy=False,
                                  help="Expected delivery date and time.")
    freight_route = fields.Char(string="Route", compute='_compute_freight_route', store=True)
    freight_same_place_warning = fields.Char(compute='_compute_freight_same_place_warning')
    freight_tracking_ref = fields.Char(
        string="Carrier Tracking No.", copy=False, tracking=True,
        help="The carrier's own number for this load: PRO number (truck), Bill of Lading no. (ocean), "
             "Air Waybill no. (air).")
    freight_ref_label = fields.Char(compute='_compute_freight_mode_labels')
    freight_lead_id = fields.Many2one('crm.lead', string="Lead", copy=False, index='btree_not_null', tracking=True)

    # carrier & quotes
    freight_carrier_id = fields.Many2one(
        'res.partner', string="Carrier", tracking=True, copy=False,
        domain=[('is_freight_carrier', '=', True)])
    freight_quote_ids = fields.One2many('purchase.order', 'freight_shipment_id', string="Carrier Quotes")
    freight_quote_count = fields.Integer(compute='_compute_freight_quotes', compute_sudo=True)
    freight_pickup_mode = fields.Selection(
        [('collect', "We collect from the customer"), ('dropoff', "Customer drops at our warehouse")],
        string="Pickup By", default='collect', tracking=True,
        help="Collecting with our own vehicle is charged by distance and weight (see the company rates).")
    freight_pickup_contact = fields.Char(
        string="Pickup Contact", copy=False, help="The person our driver asks for at the pickup address.")
    freight_pickup_phone = fields.Char(string="Pickup Phone", copy=False)
    freight_delivery_contact = fields.Char(
        string="Delivery Contact", copy=False, help="The person who receives the cargo at the delivery address.")
    freight_delivery_phone = fields.Char(string="Delivery Phone", copy=False)
    freight_delivery_mode = fields.Selection(
        [('deliver', "We deliver to the consignee"), ('collect', "Customer collects from our warehouse")],
        string="Delivery By", default='deliver', tracking=True,
        help="Delivering with our own vehicle is charged by distance and weight (see the company rates).")
    freight_payment_option = fields.Selection(
        [('now', "Pay now"), ('partial', "Pay partial (advance + balance on delivery)"),
         ('delivery', "Pay after delivery")],
        string="Payment", default='now', tracking=True,
        help="When the customer pays: all before we ship, an advance now and the rest on delivery, or all after delivery.")
    freight_advance_percent = fields.Float(
        string="Advance %", default=50.0,
        help="Share of the customer price paid up front when the payment is partial.")
    freight_customs_by = fields.Selection(
        [('own', "We clear (own licence)"), ('broker', "Our partner broker (CHA)"),
         ('client', "Customer's own broker")],
        string="Export Customs By", default='own', tracking=True,
        help="We clear it ourselves, we subcontract to a customs broker (CHA) and coordinate, or the customer "
             "hires their own broker and we only move the cargo.")
    freight_broker_id = fields.Many2one(
        'res.partner', string="Customs Broker", tracking=True, copy=False,
        help="The customs broker (CHA) we subcontract the clearance to.")
    freight_clearance_point = fields.Selection(
        [('port', "Port"), ('airport', "Airport"), ('icd', "ICD (Inland Container Depot)"),
         ('border', "Land border"), ('other', "Other")], string="Clearance At", copy=False)
    freight_clearance_port_id = fields.Many2one(
        'freight.port', string="Clearance Place", copy=False, ondelete='restrict',
        help="Port, airport or ICD where customs clears the cargo.")
    freight_clearance_name = fields.Char(string="Clearance Place (Legacy)", copy=False,
                                         help="Legacy free-text clearance place.")
    freight_customs_fee_currency_id = fields.Many2one(
        'res.currency', string="Clearance Currency", copy=False, default=lambda self: self.env.company.currency_id,
        help="The currency of the clearance charge (Rs, $...). It is its own price: it does not follow the "
             "customer's budget currency.")
    freight_customs_fee = fields.Monetary(
        string="Clearance Charge", currency_field='freight_customs_fee_currency_id', copy=False,
        help="What the customer pays for clearance, in the clearance currency. It goes into the surcharges of "
             "every option (converted into the quotation's currency there).")
    freight_customs_cost_currency_id = fields.Many2one(
        'res.currency', string="Broker's Currency", copy=False,
        help="The currency the customs broker bills us in (a broker abroad bills in its own currency). "
             "The clearance charge to the customer stays in the customer's currency.")
    freight_customs_cost = fields.Monetary(
        string="Broker's Cost", currency_field='freight_customs_cost_currency_id', copy=False,
        help="What the customs broker charges us, in the broker's currency.")
    # import clearance: the same set of fields as the export side (``freight_customs_*``, which stay as they are)
    freight_import_customs_by = fields.Selection(
        [('own', "We clear (own licence)"), ('broker', "Our partner broker (CHA)"),
         ('client', "Customer's own broker")],
        string="Import Customs By", default='own', tracking=True,
        help="Who clears the cargo into the destination country.")
    freight_import_broker_id = fields.Many2one(
        'res.partner', string="Import Customs Broker", tracking=True, copy=False,
        help="The customs broker (CHA) at the destination.")
    freight_import_clearance_point = fields.Selection(
        [('port', "Port"), ('airport', "Airport"), ('icd', "ICD (Inland Container Depot)"),
         ('border', "Land border"), ('other', "Other")], string="Import Clearance At", copy=False)
    freight_import_clearance_port_id = fields.Many2one(
        'freight.port', string="Import Clearance Place", copy=False, ondelete='restrict',
        help="Port, airport or ICD where customs clears the cargo into the country.")
    freight_import_customs_fee_currency_id = fields.Many2one(
        'res.currency', string="Import Clearance Currency", copy=False,
        default=lambda self: self.env.company.currency_id)
    freight_import_customs_fee = fields.Monetary(
        string="Import Clearance Charge", currency_field='freight_import_customs_fee_currency_id', copy=False,
        help="What the customer pays for the import clearance.")
    freight_customs_margin = fields.Monetary(
        compute='_compute_freight_customs_margin', currency_field='currency_id', string="Clearance Margin",
        groups='account.group_account_invoice,sales_team.group_sale_salesman', compute_sudo=True,
        help="Clearance charge minus the broker's cost, in the company currency.")
    freight_customer_budget_company = fields.Monetary(compute='_compute_freight_company_values', string="Budget (company currency)",
                                                      compute_sudo=True)
    freight_customs_fee_company = fields.Monetary(compute='_compute_freight_company_values', string="Clearance Charge (company currency)",
                                                  compute_sudo=True)
    freight_customs_cost_company = fields.Monetary(compute='_compute_freight_company_values', string="Broker's Cost (company currency)",
                                                   groups='account.group_account_invoice,sales_team.group_sale_salesman', compute_sudo=True)
    freight_surcharge_total_company = fields.Monetary(compute='_compute_freight_company_values', string="Surcharges (company currency)",
                                                      compute_sudo=True)
    freight_customs_bill_count = fields.Integer(compute='_compute_freight_customs_bill_count')
    freight_surcharge_ids = fields.One2many('freight.surcharge', 'picking_id', string="Customer Surcharges", copy=True)
    freight_surcharge_total = fields.Monetary(
        compute='_compute_freight_surcharge_total', currency_field='freight_budget_currency_id',
        string="Surcharges Total", help="Added to the customer price of every carrier option.")
    freight_option_quote_ids = fields.Many2many(
        'purchase.order', compute='_compute_freight_option_quotes', string="Options for the Customer", compute_sudo=True,
        help="The whole-shipment quotes that have a customer price: what is offered to the customer.")
    freight_quote_min = fields.Monetary(compute='_compute_freight_quotes', string="Lowest Quote",
                                        groups='account.group_account_invoice,sales_team.group_sale_salesman', compute_sudo=True)
    freight_quote_max = fields.Monetary(compute='_compute_freight_quotes', string="Highest Quote",
                                        groups='account.group_account_invoice,sales_team.group_sale_salesman', compute_sudo=True)
    freight_booked_quote_id = fields.Many2one('purchase.order', compute='_compute_freight_quotes', string="Booked Quote",
                                              compute_sudo=True)
    freight_selected_quote_id = fields.Many2one(
        'purchase.order', string="Selected Quote", copy=False, ondelete='set null',
        help="The whole-shipment carrier quote offered to the customer. Nothing is confirmed with the carrier "
             "until the customer accepts: the other quotes stay open.")
    freight_legacy_flow = fields.Boolean(
        string="Legacy Flow", copy=False, readonly=True,
        help="The shipment was already booked when the 'select, accept, then book' order was introduced: the "
             "new acceptance checks do not apply to it.")
    freight_cost = fields.Monetary(compute='_compute_freight_amounts', string="Carrier Cost", store=True,
                                   groups='account.group_account_invoice,sales_team.group_sale_salesman')

    # intermodal: the shipment is a chain of legs (see freight.leg)
    freight_leg_ids = fields.One2many('freight.leg', 'picking_id', string="Legs", copy=True)
    freight_leg_count = fields.Integer(compute='_compute_freight_legs')
    freight_current_leg_id = fields.Many2one('freight.leg', compute='_compute_freight_legs', string="Current Leg")
    freight_carrier_ids = fields.Many2many('res.partner', compute='_compute_freight_legs', string="Carriers Involved")
    freight_carrier_names = fields.Char(compute='_compute_freight_legs', string="Carriers")
    freight_leg_summary = fields.Char(compute='_compute_freight_legs', string="Route by Leg",
                                      help="The modes of the legs in order, e.g. Truck FTL → Ocean → Truck FTL.")
    freight_fully_booked = fields.Boolean(
        compute='_compute_freight_legs', string="Fully Booked",
        help="A carrier is booked: for an intermodal shipment, on every leg.")
    freight_fully_selected = fields.Boolean(
        compute='_compute_freight_legs', string="Fully Selected",
        help="A carrier quote is selected for the customer: for an intermodal shipment, for every leg (or one for "
             "the whole shipment).")

    # customer side
    freight_sale_id = fields.Many2one('sale.order', string="Customer Order", copy=False, index='btree_not_null', tracking=True)
    freight_budget_currency_id = fields.Many2one(
        'res.currency', string="Budget Currency", copy=False, tracking=True,
        default=lambda self: self.env.company.currency_id,
        help="The currency the customer quoted their budget in.")
    freight_customer_budget = fields.Monetary(
        string="Customer Budget", copy=False, tracking=True, currency_field='freight_budget_currency_id',
        help="What the customer said they can spend on this shipment, if they mentioned it. Optional.")
    freight_price = fields.Monetary(compute='_compute_freight_amounts', string="Customer Price", store=True, tracking=True)
    freight_margin = fields.Monetary(compute='_compute_freight_amounts', string="Margin", store=True,
                                     groups='account.group_account_invoice,sales_team.group_sale_salesman')
    freight_invoice_ids = fields.One2many('account.move', 'freight_shipment_id', string="Invoices & Bills")
    freight_invoice_count = fields.Integer(compute='_compute_freight_invoices', compute_sudo=True)
    freight_bill_count = fields.Integer(compute='_compute_freight_invoices', compute_sudo=True)
    freight_billing_status = fields.Selection(
        [('to_quote', "No customer order"), ('to_invoice', "To invoice"),
         ('invoiced', "Invoiced"), ('paid', "Paid")],
        compute='_compute_freight_billing_status', string="Billing", store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')

    # cargo totals
    freight_total_weight = fields.Float(compute='_compute_freight_totals', string="Total Weight (kg)", store=True, tracking=True)
    freight_total_volume = fields.Float(compute='_compute_freight_totals', string="Total Volume (m³)", store=True, tracking=True)
    freight_total_packages = fields.Float(compute='_compute_freight_totals', string="Packages", store=True, tracking=True)

    # milestones
    freight_date_booked = fields.Datetime("Booked On", copy=False, readonly=True)
    freight_date_confirmed = fields.Datetime("Carrier Confirmed On", copy=False, readonly=True)
    freight_date_picked_up = fields.Datetime("Picked Up On", copy=False, readonly=True)
    freight_date_in_transit = fields.Datetime("In Transit Since", copy=False, readonly=True)
    freight_date_out_for_delivery = fields.Datetime("Out for Delivery On", copy=False, readonly=True)
    freight_is_late = fields.Boolean(compute='_compute_freight_is_late', search='_search_freight_is_late', string="Late")
    freight_invoice_ready = fields.Boolean(compute='_compute_freight_invoice_ready', string="Can Be Invoiced",
                                           help="The payment option of the shipment allows invoicing at this point.")
    freight_invoice_kind = fields.Selection(
        [('full', "Full invoice"), ('advance', "Advance invoice"), ('balance', "Balance invoice")],
        compute='_compute_freight_invoice_ready', string="Next Invoice",
        help="What the invoice button creates next, following the payment option.")
    freight_sale_state = fields.Selection(related='freight_sale_id.state', string="Customer Order Status")
    freight_next_step = fields.Char(compute='_compute_freight_next_step', string="Next Step",
                                    help="The single next thing to do on this shipment (same guidance as the console).")
    freight_late_label = fields.Char(compute='_compute_freight_is_late')

    # documents (stored as ir.attachment)
    freight_bol_file = fields.Binary("Bill of Lading", attachment=True, copy=False)
    freight_bol_filename = fields.Char(string="BOL File", copy=False, tracking=True)
    freight_awb_file = fields.Binary("Air Waybill", attachment=True, copy=False)
    freight_awb_filename = fields.Char(string="AWB File", copy=False, tracking=True)
    freight_pod_file = fields.Binary("Proof of Delivery", attachment=True, copy=False)
    freight_pod_filename = fields.Char(string="POD File", copy=False, tracking=True)
    freight_customs_file = fields.Binary("Export Customs Declaration (Shipping Bill)", attachment=True, copy=False)
    freight_customs_filename = fields.Char(string="Export Customs File", copy=False, tracking=True)
    freight_import_customs_file = fields.Binary("Import Customs Declaration (Bill of Entry)", attachment=True, copy=False)
    freight_import_customs_filename = fields.Char(string="Import Customs File", copy=False, tracking=True)
    freight_po_file = fields.Binary("Customer PO", attachment=True, copy=False)
    freight_po_filename = fields.Char(string="Customer PO File", copy=False, tracking=True)
    freight_ci_file = fields.Binary("Commercial Invoice", attachment=True, copy=False)
    freight_ci_filename = fields.Char(string="Commercial Invoice File", copy=False, tracking=True)
    freight_pl_file = fields.Binary("Packing List", attachment=True, copy=False)
    freight_pl_filename = fields.Char(string="Packing List File", copy=False, tracking=True)
    freight_ti_file = fields.Binary("Tax Invoice / Delivery Challan", attachment=True, copy=False)
    freight_ti_filename = fields.Char(string="Tax Invoice File", copy=False, tracking=True)
    freight_ei_file = fields.Binary("E-invoice", attachment=True, copy=False)
    freight_ei_filename = fields.Char(string="E-invoice File", copy=False, tracking=True)
    freight_lr_file = fields.Binary("Lorry Receipt", attachment=True, copy=False)
    freight_lr_filename = fields.Char(string="Lorry Receipt File", copy=False, tracking=True)
    freight_ew_file = fields.Binary("E-way Bill", attachment=True, copy=False)
    freight_ew_filename = fields.Char(string="E-way Bill File", copy=False, tracking=True)
    freight_dgd_file = fields.Binary("Safety Data Sheet (SDS)", attachment=True, copy=False)
    freight_dgd_filename = fields.Char(string="Dangerous Goods File", copy=False, tracking=True)
    freight_docs_due_date = fields.Date(string="Documents Due By", copy=False, tracking=True)
    freight_customer_doc_check_ids = fields.One2many(
        'freight.document.check', 'picking_id', string="Customer Document Checks", copy=False)
    freight_ci_check_state = fields.Selection(
        CUSTOMER_DOC_STATUS, compute='_compute_freight_customer_doc_states', string="Commercial Invoice Status")
    freight_ci_reject_reason = fields.Text(
        compute='_compute_freight_customer_doc_states', string="Commercial Invoice Rejection Reason")
    freight_pl_check_state = fields.Selection(
        CUSTOMER_DOC_STATUS, compute='_compute_freight_customer_doc_states', string="Packing List Status")
    freight_pl_reject_reason = fields.Text(
        compute='_compute_freight_customer_doc_states', string="Packing List Rejection Reason")
    freight_ti_check_state = fields.Selection(
        CUSTOMER_DOC_STATUS, compute='_compute_freight_customer_doc_states', string="Tax Invoice Status")
    freight_ti_reject_reason = fields.Text(
        compute='_compute_freight_customer_doc_states', string="Tax Invoice Rejection Reason")
    freight_ei_check_state = fields.Selection(
        CUSTOMER_DOC_STATUS, compute='_compute_freight_customer_doc_states', string="E-invoice Status")
    freight_ei_reject_reason = fields.Text(
        compute='_compute_freight_customer_doc_states', string="E-invoice Rejection Reason")
    freight_lr_check_state = fields.Selection(
        CUSTOMER_DOC_STATUS, compute='_compute_freight_customer_doc_states', string="Lorry Receipt Status")
    freight_lr_reject_reason = fields.Text(
        compute='_compute_freight_customer_doc_states', string="Lorry Receipt Rejection Reason")
    freight_ew_check_state = fields.Selection(
        CUSTOMER_DOC_STATUS, compute='_compute_freight_customer_doc_states', string="E-way Bill Status")
    freight_ew_reject_reason = fields.Text(
        compute='_compute_freight_customer_doc_states', string="E-way Bill Rejection Reason")
    freight_domestic_docs = fields.Boolean(
        compute='_compute_freight_domestic_docs',
        help="The shipment stays within India without customs: the domestic papers are asked for.")
    freight_dgd_check_state = fields.Selection(
        CUSTOMER_DOC_STATUS, compute='_compute_freight_customer_doc_states', string="Dangerous Goods Status")
    freight_dgd_reject_reason = fields.Text(
        compute='_compute_freight_customer_doc_states', string="Dangerous Goods Rejection Reason")
    freight_customer_docs_alert = fields.Char(
        compute='_compute_freight_customer_doc_states', string="Customer Documents Alert")
    freight_is_hazardous = fields.Boolean(compute='_compute_freight_is_hazardous', store=True)
    freight_cargo_type = fields.Selection(
        SHIPMENT_CARGO_TYPES, string="Cargo Type", compute='_compute_freight_cargo_type', store=True, index=True,
        help="Normal, dangerous goods, or mixed (both): worked out from the cargo lines. Empty until there is cargo.")
    freight_dg_line_count = fields.Integer(compute='_compute_freight_cargo_type', store=True)
    freight_dg_summary = fields.Char(compute='_compute_freight_dg_summary')
    freight_dg_compat_status = fields.Selection(
        [('na', "Not applicable")] + COMPAT_RESULTS, string="DG Compatibility", compute='_compute_freight_dg_compat')
    freight_dg_compat_text = fields.Text(string="DG Compatibility Details", compute='_compute_freight_dg_compat')
    freight_customs_required = fields.Boolean(
        compute='_compute_freight_customs_required', store=True,
        help="The cargo crosses a border: some customs clearance applies (export, import or both).")
    freight_export_customs_required = fields.Boolean(
        compute='_compute_freight_customs_required', store=True, string="Export Customs Required",
        help="The cargo leaves the company's country: it needs an export clearance (shipping bill).")
    freight_import_customs_required = fields.Boolean(
        compute='_compute_freight_customs_required', store=True, string="Import Customs Required",
        help="The cargo enters the company's country: it needs an import clearance (bill of entry).")
    freight_direction = fields.Selection(
        [('export', "Export"), ('import', "Import")], string="Direction",
        compute='_compute_freight_direction', store=True, readonly=False, copy=False, tracking=True,
        help="Export: the cargo leaves the company's country. Import: it enters it. Worked out from the pickup and "
             "delivery countries; empty when the shipment stays inside one country. It can be set by hand.")
    freight_bol_status = fields.Selection(DOC_STATUS, compute='_compute_freight_doc_status', store=True, string="BOL")
    freight_awb_status = fields.Selection(
        DOC_STATUS, compute='_compute_freight_doc_status', store=True, string="AWB",
        help="The air waybill: only for shipments that fly (N/A otherwise).")
    freight_pod_status = fields.Selection(DOC_STATUS, compute='_compute_freight_doc_status', store=True, string="POD")
    freight_customs_status = fields.Selection(DOC_STATUS, compute='_compute_freight_doc_status', store=True,
                                              string="Export Customs")
    freight_import_customs_status = fields.Selection(DOC_STATUS, compute='_compute_freight_doc_status', store=True,
                                                     string="Import Customs")

    def _group_expand_freight_stage(self, values, domain):
        # the dispatch board only shows operational columns (wireframe 1g)
        if self.env.context.get('freight_dispatch'):
            return STAGE_ORDER[STAGE_ORDER.index('booked'):]
        return list(STAGE_ORDER)

    # ------------------------------------------------------------------
    # computes
    # ------------------------------------------------------------------
    @api.depends('pickup_partner_id.city', 'pickup_partner_id.name', 'partner_id.city', 'partner_id.name')
    def _compute_freight_route(self):
        for picking in self:
            origin = picking.pickup_partner_id.city or picking.pickup_partner_id.name
            dest = picking.partner_id.city or picking.partner_id.name
            picking.freight_route = f"{origin or '?'} → {dest or '?'}" if (origin or dest) else False

    @api.depends('pickup_partner_id.city', 'pickup_partner_id.name', 'partner_id.city', 'partner_id.name')
    def _compute_freight_same_place_warning(self):
        """A warning (never an error) when the cargo is picked up and delivered in the same place."""
        for picking in self:
            pickup, delivery = picking.pickup_partner_id, picking.partner_id
            same = picking.is_freight and freight_same_place(
                pickup, pickup.city or pickup.name, delivery, delivery.city or delivery.name)
            picking.freight_same_place_warning = _(
                "The pickup and the delivery are the same place (%s). Check the addresses.",
                pickup.city or pickup.name) if same else False

    @api.onchange('freight_broker_id')
    def _onchange_freight_broker_currency(self):
        if self.freight_broker_id:
            self.freight_customs_cost_currency_id = (
                self.freight_broker_id.property_purchase_currency_id or self.freight_customs_cost_currency_id)

    @api.model
    def _freight_rate_missing(self, currency, company=None):
        """True when ``currency`` differs from the company's and has no exchange rate: Odoo would then treat it
        as 1:1 and every price in it would be wrong."""
        company = company or self.env.company
        if not currency or currency == company.currency_id:
            return False
        return not currency.sudo().rate_ids.filtered(lambda r: not r.company_id or r.company_id == company)

    @api.depends('freight_customs_fee', 'freight_customs_cost', 'freight_customs_by', 'freight_customs_cost_currency_id',
                 'freight_customs_fee_currency_id')
    def _compute_freight_customs_margin(self):
        today = fields.Date.context_today(self)
        for picking in self:
            company, target = picking.company_id, picking.company_id.currency_id
            fee = (picking.freight_customs_fee_currency_id or target)._convert(picking.freight_customs_fee, target, company, today)
            cost = (picking.freight_customs_cost_currency_id or target)._convert(picking.freight_customs_cost, target, company, today)
            picking.freight_customs_margin = fee - cost if picking.freight_customs_by == 'broker' else 0.0

    @api.depends('freight_customer_budget', 'freight_customs_fee', 'freight_customs_cost', 'freight_surcharge_total',
                 'freight_budget_currency_id', 'freight_customs_cost_currency_id', 'freight_customs_fee_currency_id', 'company_id')
    def _compute_freight_company_values(self):
        """The same amounts in the company currency: shown in small text under the field."""
        today = fields.Date.context_today(self)
        for picking in self:
            company, target = picking.company_id, picking.company_id.currency_id
            budget = picking.freight_budget_currency_id or target
            broker = picking.freight_customs_cost_currency_id or budget
            picking.freight_customer_budget_company = budget._convert(picking.freight_customer_budget, target, company, today)
            picking.freight_customs_fee_company = (picking.freight_customs_fee_currency_id or target)._convert(
                picking.freight_customs_fee, target, company, today)
            picking.freight_surcharge_total_company = budget._convert(picking.freight_surcharge_total, target, company, today)
            picking.freight_customs_cost_company = broker._convert(picking.freight_customs_cost, target, company, today)

    def _compute_freight_customs_bill_count(self):
        for picking in self:
            picking.freight_customs_bill_count = len(picking.freight_invoice_ids.filtered(
                lambda m: m.freight_customs_bill and m.state != 'cancel'))

    def _freight_check_exact_addresses(self):
        """When we collect from the customer or deliver to the consignee, the exact address is needed:
        the driver goes there and the distance charge starts from it."""
        for picking in self.filtered('is_freight'):
            for own, partner, label in (
                    (picking.freight_pickup_mode == 'collect', picking.pickup_partner_id, _("pickup")),
                    (picking.freight_delivery_mode == 'deliver', picking.partner_id, _("delivery"))):
                if not own:
                    continue
                missing = [name for name, value in ((_("street"), partner.street), (_("city"), partner.city),
                                                    (_("country"), partner.country_id)) if not value]
                if not partner or missing:
                    raise UserError(_(
                        "Enter the exact %(side)s address (%(missing)s): we %(verb)s there with our own vehicle.",
                        side=label, missing=", ".join(missing) if partner else _("street, city, country"),
                        verb=_("collect") if label == _("pickup") else _("deliver")))
        return True

    @api.onchange('freight_clearance_point')
    def _onchange_freight_clearance_point(self):
        """Clear clearance port when it does not match the selected clearance point type."""
        allowed = CLEARANCE_PORT_TYPES.get(self.freight_clearance_point)
        if allowed and self.freight_clearance_port_id and self.freight_clearance_port_id.port_type not in allowed:
            self.freight_clearance_port_id = False

    @api.constrains('freight_clearance_point', 'freight_clearance_port_id')
    def _check_clearance_port_type(self):
        """Ensure the chosen clearance port's type matches the selected Clearance At point."""
        point_labels = dict(self._fields['freight_clearance_point'].selection)
        for picking in self:
            allowed = CLEARANCE_PORT_TYPES.get(picking.freight_clearance_point)
            port = picking.freight_clearance_port_id
            if allowed and port and port.port_type not in allowed:
                port_type_label = dict(port._fields['port_type'].selection).get(port.port_type, port.port_type)
                point_label = point_labels.get(picking.freight_clearance_point, picking.freight_clearance_point)
                raise ValidationError(_(
                    "Port '%(port)s' (%(port_type)s) cannot be used when Clearance At is '%(point)s'.",
                    port=port.display_name, port_type=port_type_label, point=point_label,
                ))

    def _freight_clearance_place_label(self):
        """Return 'Name (CODE)' for the clearance port (using IATA for airports) or legacy text."""
        self.ensure_one()
        port = self.freight_clearance_port_id
        if port:
            code = port.iata_code if port.port_type == 'air' and port.iata_code else port.code or port.iata_code
            return f"{port.name} ({code})" if code else port.name
        return self.freight_clearance_name or ''

    def _freight_customs_label(self):
        """Return the formatted customs clearance summary including clearance place."""
        self.ensure_one()
        place = " ".join(filter(None, [dict(self._fields['freight_clearance_point'].selection).get(
            self.freight_clearance_point, ''), self._freight_clearance_place_label()]))
        if self.freight_customs_by == 'client':
            who = _("Customs clearance: arranged by the customer's own broker")
        elif self.freight_customs_by == 'broker':
            who = _("Customs clearance: handled by us through %s", self.freight_broker_id.name or _("our partner broker"))
        else:
            who = _("Customs clearance: handled by us")
        return f"{who} ({place})" if place else who

    def _freight_import_customs_label(self):
        """The formatted import clearance summary, with the clearance place."""
        self.ensure_one()
        port = self.freight_import_clearance_port_id
        code = port.iata_code if port and port.port_type == 'air' and port.iata_code else (port.code or port.iata_code) if port else ''
        place_name = (f"{port.name} ({code})" if code else port.name) if port else ''
        place = " ".join(filter(None, [dict(self._fields['freight_import_clearance_point'].selection).get(
            self.freight_import_clearance_point, ''), place_name]))
        if self.freight_import_customs_by == 'client':
            who = _("Import customs clearance: arranged by the customer's own broker")
        elif self.freight_import_customs_by == 'broker':
            who = _("Import customs clearance: handled by us through %s",
                    self.freight_import_broker_id.name or _("our partner broker"))
        else:
            who = _("Import customs clearance: handled by us")
        return f"{who} ({place})" if place else who

    def _freight_sync_customs_surcharge(self):
        """The clearance charge (export and import) is one surcharge line each while we handle the clearance;
        none when the customer's own broker does it."""
        Surcharge = self.env['freight.surcharge'].with_context(freight_handling_sync=True)
        product = self.env.ref('freight_management_system.product_charge_customs')
        for picking in self.filtered('is_freight'):
            sides = (
                ('customs', picking.freight_export_customs_required, picking.freight_customs_by,
                 picking.freight_customs_fee, picking.freight_customs_fee_currency_id,
                 _("Customs clearance"), picking._freight_customs_label()),
                ('customs_import', picking.freight_import_customs_required, picking.freight_import_customs_by,
                 picking.freight_import_customs_fee, picking.freight_import_customs_fee_currency_id,
                 _("Import customs clearance"), picking._freight_import_customs_label()),
            )
            for source, required, by, fee, currency, name, basis in sides:
                line = picking.freight_surcharge_ids.filtered(lambda s: s.source == source)[:1]
                if by == 'client' or fee <= 0 or not required:
                    line.unlink()
                    continue
                vals = {'amount': fee, 'currency_id': (currency or picking.company_id.currency_id).id,
                        'name': name, 'basis': basis}
                if line:
                    line.write(vals)
                else:
                    Surcharge.create(dict(vals, picking_id=picking.id, product_id=product.id, source=source))
        return True

    def action_freight_create_broker_bill(self, amount=None):
        """Record the customs broker's bill (what we pay the CHA), linked to the shipment."""
        self.ensure_one()
        if not self.env.su and self.env.user.has_group(GROUP_ACCOUNTS):
            return self.sudo().action_freight_create_broker_bill(amount)
        if self.freight_customs_by != 'broker' or not self.freight_broker_id:
            raise UserError(_("Choose \"Our partner broker\" and the broker first."))
        amount = amount if amount not in (None, '', False) else self.freight_customs_cost
        bill_currency = self.freight_customs_cost_currency_id or self.freight_budget_currency_id or self.company_id.currency_id
        if not amount or amount <= 0:
            raise UserError(_("Enter the broker's cost first."))
        product = self.env.ref('freight_management_system.product_charge_customs')
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.freight_broker_id.id,
            'invoice_date': fields.Date.context_today(self), 'ref': self.name,
            'freight_shipment_id': self.id, 'freight_customs_bill': True,
            'currency_id': bill_currency.id,
            'invoice_line_ids': [fields.Command.create({
                'product_id': product.id, 'name': _("Customs clearance · %s", self.freight_route or self.name),
                'quantity': 1, 'price_unit': amount})],
        })
        return self._freight_open_moves(bill, 'in_invoice')

    def action_freight_view_customs_bills(self):
        """Open the customs broker's bills of this shipment."""
        self.ensure_one()
        return self._freight_open_moves(self.freight_invoice_ids.filtered(
            lambda m: m.freight_customs_bill and m.state != 'cancel'), 'in_invoice')

    def _freight_split_payment(self, total):
        """(pay now, pay on delivery) for a customer price, following the shipment's payment option."""
        self.ensure_one()
        if self.freight_payment_option == 'delivery':
            return 0.0, total
        if self.freight_payment_option == 'partial':
            pct = min(max(self.freight_advance_percent, 0.0), 100.0)
            now = self.freight_budget_currency_id.round(total * pct / 100.0) if self.freight_budget_currency_id else total * pct / 100.0
            return now, total - now
        return total, 0.0

    def _freight_invoice_label(self):
        self.ensure_one()
        kind = self._freight_invoice_kind()
        if kind == 'advance':
            return _("Invoice the advance (%s%%)", f"{self.freight_advance_percent:g}")
        if kind == 'balance':
            return _("Invoice the balance")
        return _("Invoice the customer")

    def _freight_payment_label(self):
        self.ensure_one()
        if self.freight_payment_option == 'delivery':
            return _("Payment: all after delivery")
        if self.freight_payment_option == 'partial':
            return _("Payment: %(pct)s%% advance, balance on delivery", pct=f"{self.freight_advance_percent:g}")
        return _("Payment: all before shipping")

    @api.depends('freight_surcharge_ids.amount', 'freight_surcharge_ids.currency_id', 'freight_budget_currency_id')
    def _compute_freight_surcharge_total(self):
        for picking in self:
            picking.freight_surcharge_total = sum(picking.freight_surcharge_ids.mapped('amount_budget'))

    @api.depends('freight_quote_ids.state', 'freight_quote_ids.freight_leg_id', 'freight_quote_ids.freight_customer_price',
                 'freight_quote_ids.freight_lead_time')
    def _compute_freight_option_quotes(self):
        for picking in self:
            picking.freight_option_quote_ids = picking._freight_customer_options() if picking.is_freight else False

    @api.depends('freight_quote_ids.state', 'freight_quote_ids.freight_amount_company')
    def _compute_freight_quotes(self):
        for picking in self:
            quotes = picking.freight_quote_ids.filtered(lambda q: q.state != 'cancel')
            priced = quotes.filtered(lambda q: q.amount_untaxed > 0).mapped('freight_amount_company')
            picking.freight_quote_count = len(quotes)
            picking.freight_quote_min = min(priced) if priced else 0.0
            picking.freight_quote_max = max(priced) if priced else 0.0
            picking.freight_booked_quote_id = quotes.filtered(lambda q: q.state == 'purchase')[:1]

    @api.depends('freight_leg_ids.stage', 'freight_leg_ids.carrier_id', 'freight_leg_ids.mode',
                 'freight_leg_ids.booked_quote_id', 'freight_leg_ids.selected_quote_id', 'freight_selected_quote_id',
                 'freight_quote_ids.state', 'freight_quote_ids.freight_leg_id')
    def _compute_freight_legs(self):
        modes = dict(FREIGHT_MODES)
        for picking in self:
            legs = picking.freight_leg_ids
            picking.freight_leg_count = len(legs)
            picking.freight_current_leg_id = picking._freight_current_leg()
            carriers = legs.carrier_id or picking.freight_carrier_id
            picking.freight_carrier_ids = carriers
            picking.freight_carrier_names = ", ".join(carriers.mapped('name'))
            picking.freight_leg_summary = " → ".join(modes.get(line.mode, '') for line in legs) or False
            if legs:
                picking.freight_fully_booked = all(leg.booked_quote_id for leg in legs)
                picking.freight_fully_selected = bool(picking.freight_selected_quote_id) or all(
                    leg.selected_quote_id or leg.booked_quote_id for leg in legs)
            else:
                picking.freight_fully_booked = any(q.state == 'purchase' for q in picking.freight_quote_ids)
                picking.freight_fully_selected = bool(picking.freight_selected_quote_id) or picking.freight_fully_booked

    def _freight_current_leg(self):
        """The leg the cargo is on: the first one that has not arrived (the last one when all have)."""
        self.ensure_one()
        legs = self.freight_leg_ids
        return (legs.filtered(lambda line: line.stage != 'delivered') or legs)[:1]

    def _freight_stage_from_legs(self):
        """Overall stage of the shipment, from its legs.

        Before pickup the shipment is only as far along as its least advanced leg (booked
        means every leg is booked). Once cargo moves it follows the current leg, and stays
        "in transit" between legs; only the last leg can be out for delivery."""
        self.ensure_one()
        legs = self.freight_leg_ids
        indexes = [STAGE_ORDER.index(line.stage) for line in legs]
        if all(line.stage == 'delivered' for line in legs):
            return 'delivered'
        current = self._freight_current_leg()
        index = STAGE_ORDER.index(current.stage)
        if index >= STAGE_ORDER.index('picked_up') or any(line.stage == 'delivered' for line in legs):
            if current != legs[:1]:  # a previous leg has arrived: at least on its way
                index = max(index, STAGE_ORDER.index('in_transit'))
            if current != legs[-1:]:  # only the last leg can be out for delivery
                index = min(index, STAGE_ORDER.index('in_transit'))
            return STAGE_ORDER[index]
        return STAGE_ORDER[min(indexes)]

    def _freight_sync_from_legs(self):
        """Refresh stage, carrier, tracking reference and ETA of a shipment from its legs."""
        for picking in self.filtered(lambda p: p.freight_leg_ids and p.state != 'cancel'):
            current = picking._freight_current_leg()
            arrivals = [d for d in picking.freight_leg_ids.mapped('planned_end') if d]
            wanted = {
                'freight_stage': picking._freight_stage_from_legs(),
                'freight_carrier_id': current.carrier_id.id or False,
                'freight_tracking_ref': current.tracking_ref or False,
            }
            if arrivals:  # without planned arrivals the ETA stays what the user typed
                wanted['freight_eta'] = max(arrivals)
            vals = {}
            for field, value in wanted.items():
                if field == 'freight_carrier_id':
                    changed = picking.freight_carrier_id.id != value
                else:
                    changed = picking[field] != value
                if changed:
                    vals[field] = value
            if vals:
                picking.with_context(freight_leg_sync=True).write(vals)

    @api.constrains('freight_mode', 'freight_leg_ids')
    def _check_freight_legs_mode(self):
        for picking in self:
            if picking.freight_leg_ids and picking.freight_mode != 'intermodal':
                raise ValidationError(_("Only an intermodal shipment can have legs."))

    @api.depends('freight_mode')
    def _compute_freight_mode_labels(self):
        for picking in self:
            info = FREIGHT_MODE_INFO.get(picking.freight_mode) or FREIGHT_MODE_INFO['ftl']
            picking.freight_ref_label = str(info['ref'])

    @api.depends('freight_stage', 'freight_pod_file', 'freight_payment_option', 'freight_advance_percent', 'state',
                 'freight_sale_id', 'freight_sale_id.state', 'freight_invoice_ids.state', 'freight_legacy_flow')
    def _compute_freight_invoice_ready(self):
        for picking in self:
            picking.freight_invoice_ready = not picking._freight_invoice_blocker()
            picking.freight_invoice_kind = picking._freight_invoice_kind() if picking.is_freight else False

    def _freight_payment_mode(self):
        """The payment option, with a 0% / 100% advance folded into 'after delivery' / 'now'."""
        self.ensure_one()
        if self.freight_payment_option == 'partial':
            if self.freight_advance_percent <= 0:
                return 'delivery'
            if self.freight_advance_percent >= 100:
                return 'now'
        return self.freight_payment_option or 'now'

    def _freight_advance_invoiced(self):
        """The advance (down payment) of the customer order was invoiced."""
        self.ensure_one()
        order = self.freight_sale_id.sudo()  # a status only: a purchaser reads it for a shipment of someone else
        return bool(order) and any(
            line.is_downpayment and line.invoice_lines.filtered(lambda rec: rec.parent_state != 'cancel')
            for line in order.order_line)

    def _freight_invoice_kind(self):
        """What the next customer invoice is: everything, the advance, or the balance after the advance."""
        self.ensure_one()
        if self._freight_payment_mode() == 'partial':
            return 'balance' if self._freight_advance_invoiced() else 'advance'
        return 'full'

    freight_prepay_override = fields.Boolean(string="Dispatch Without Payment Allowed", copy=False, readonly=True,
                                             tracking=True)
    # the reason of the approval is the Stock Manager's: stored here, never in the chatter or a tracked field
    freight_prepay_override_reason = fields.Text(string="Reason for Dispatching Without Payment", copy=False,
                                                 readonly=True, groups='stock.group_stock_manager')
    freight_prepay_override_by = fields.Many2one('res.users', string="Allowed By", copy=False, readonly=True,
                                                 groups='stock.group_stock_manager')
    freight_prepay_override_date = fields.Datetime(string="Allowed On", copy=False, readonly=True,
                                                   groups='stock.group_stock_manager')
    freight_prepayment_message = fields.Char(compute='_compute_freight_prepayment_message')

    @api.depends('freight_invoice_ids.state', 'freight_invoice_ids.payment_state', 'freight_payment_option',
                 'freight_advance_percent', 'freight_sale_id', 'freight_prepay_override', 'freight_stage')
    def _compute_freight_prepayment_message(self):
        for picking in self:
            picking.freight_prepayment_message = (
                picking.is_freight and picking.freight_stage in ('draft', 'quoting', 'booked', 'confirmed')
                and picking._freight_prepayment_blocker()) or False

    def freight_prepay_override_apply(self, reason):
        """A Stock Manager approves that the cargo leaves before the payment, with the reason on the record."""
        self.ensure_one()
        check_stock_manager(self.env, _("approve a dispatch without the customer's payment"))
        picking = self.sudo()
        picking.write({
            'freight_prepay_override': True, 'freight_prepay_override_reason': reason,
            'freight_prepay_override_by': self.env.user.id, 'freight_prepay_override_date': fields.Datetime.now(),
        })
        # the reason stays on the record: the chatter only says that the approval was given
        picking.message_post(body=_("%s approved the dispatch without the customer's payment.", self.env.user.name),
                             subtype_xmlid='mail.mt_note')
        return True

    def action_freight_prepay_override(self):
        """Open the form where a manager gives the reason for dispatching without payment."""
        self.ensure_one()
        check_stock_manager(self.env, _("approve a dispatch without the customer's payment"))
        if not self._freight_prepayment_blocker():
            raise UserError(_("Nothing is outstanding: the shipment can be dispatched."))
        return {
            'type': 'ir.actions.act_window', 'name': _("Dispatch Without Payment"),
            'res_model': 'freight.prepay.override.wizard', 'view_mode': 'form', 'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_picking_id': self.id},
        }
        

    def action_freight_prepay_override_remove(self):
        """Take the permission back (a Team Lead or above)."""
        self.ensure_one()
        check_stock_manager(self.env, _("withdraw the approval to dispatch without payment"))
        self.sudo().write({'freight_prepay_override': False})
        self.message_post(body=_("%s withdrew the permission to dispatch without payment.", self.env.user.name),
                          subtype_xmlid='mail.mt_note')
        return True

    def _freight_prepayment_blocker(self):
        """Why the cargo cannot be dispatched yet because the customer has not paid what is due before
        shipping (False when nothing is due or it is paid): the whole price, or the advance."""
        self.ensure_one()
        picking = self.sudo()  # the Stock Team reads the payment status without accounting rights; only a message leaves
        mode = picking._freight_payment_mode()
        if mode not in ('now', 'partial') or picking.freight_prepay_override:
            return False
        order = picking.freight_sale_id
        posted = picking.freight_invoice_ids.filtered(lambda m: m.state == 'posted' and m.move_type == 'out_invoice')
        if mode == 'partial':
            posted = posted.filtered(lambda m: any(sl.is_downpayment for sl in m.invoice_line_ids.sale_line_ids))
        what = _("the advance") if mode == 'partial' else _("the payment")
        if not order or not posted:
            return _("The customer pays %(what)s before shipping: invoice it and register the payment first.", what=what)
        unpaid = posted.filtered(lambda m: m.payment_state not in ('paid', 'in_payment', 'reversed'))
        if unpaid:
            return _("The customer has not paid %(what)s yet (%(invoices)s). Register the payment before dispatching.",
                     what=what, invoices=", ".join(unpaid.mapped('name')))
        return False

    def _freight_check_prepayment(self):
        for picking in self.filtered(lambda p: p.is_freight and p.state != 'cancel'):
            blocker = picking._freight_prepayment_blocker()
            if blocker:
                raise UserError(blocker)

    def _freight_check_before_pickup(self):
        """What must be in place before the cargo is picked up: the payment in advance, and the customer's
        documents. They are not needed to quote or to confirm the order, only before the cargo moves."""
        self._freight_check_prepayment()
        for picking in self.filtered(lambda p: p.is_freight and p.state != 'cancel'):
            outstanding = picking._freight_outstanding_customer_docs()
            if outstanding:
                raise UserError(_(
                    "The customer's documents on %(shipment)s must be uploaded and verified before the pickup: %(docs)s.",
                    shipment=picking.name, docs="; ".join(outstanding)))

    def _freight_customs_blocker(self, side='export'):
        """Why the cargo cannot move on yet because the customs clearance is not in place (False when
        nothing is missing). The export clearance is needed before the cargo is in transit, the import one
        before it is delivered. Customs is needed only across a border, and not when the customer clears it."""
        self.ensure_one()
        picking = self.sudo()
        imported = side == 'import'
        required = picking.freight_import_customs_required if imported else picking.freight_export_customs_required
        by = picking.freight_import_customs_by if imported else picking.freight_customs_by
        if not picking.is_freight or not required:
            return False
        file_field = 'freight_import_customs_file' if imported else 'freight_customs_file'
        if by == 'client':
            # the customer's own broker clears it: we only need their copy of the declaration, checked, before it moves
            kind = 'customs_import' if imported else 'customs'
            check = picking.freight_customer_doc_check_ids.filtered(lambda c: c.kind == kind)[:1]
            if not picking[file_field]:
                if imported:
                    return _("The customer's broker clears the import: get a copy of the bill of entry from the customer "
                             "before the cargo is delivered.")
                return _("The customer's broker clears the export: get a copy of the shipping bill (with the Let Export "
                         "Order) from the customer before the cargo moves.")
            if check.state != 'verified':
                return _("Verify the customer's copy of the %s before the cargo moves.",
                         _("bill of entry") if imported else _("shipping bill"))
            return False
        if by == 'broker' and not (picking.freight_import_broker_id if imported else picking.freight_broker_id):
            return _("The %s customs clearance is handled through a broker: choose the customs broker before the "
                     "cargo moves.", side)
        if not picking[file_field]:
            if imported:
                return _("Import customs clearance is pending: upload the bill of entry before the cargo is delivered.")
            return _("Customs clearance is pending: upload the customs declaration before the cargo moves.")
        return False

    def _freight_border_leg(self):
        """The leg that takes the cargo across the border: the first one whose origin and destination are in
        different countries (the export papers are due before it moves, not before a leg inside the country).
        When no leg is known to cross it (places without a country), the first leg stands in for it."""
        self.ensure_one()
        legs = self.freight_leg_ids
        crossing = legs.filtered(lambda leg: leg.origin_id.country_id and leg.dest_id.country_id
                                 and leg.origin_id.country_id != leg.dest_id.country_id)
        return crossing[:1] or legs[:1]

    def _freight_check_customs(self, side='export'):
        for picking in self.filtered(lambda p: p.is_freight and p.state != 'cancel' and not p.freight_legacy_flow):
            blocker = picking._freight_customs_blocker(side)
            if blocker:
                raise UserError(blocker)

    def _freight_invoice_blocker(self):
        """Why the customer cannot be invoiced yet (False when they can), per the payment option."""
        self.ensure_one()
        if self.state == 'cancel':
            return _("The shipment is cancelled.")
        if not self._freight_accepted():
            return _("The customer has not accepted the quotation yet: confirm it first.")
        reached = STAGE_ORDER.index(self.freight_stage)
        mode = self._freight_payment_mode()
        kind = self._freight_invoice_kind()
        if mode in ('now', 'partial') and kind != 'balance':
            if reached < STAGE_ORDER.index('booked'):
                return (_("The advance is invoiced once the carrier is booked.") if kind == 'advance'
                        else _("The customer pays before shipping: invoice once the carrier is booked."))
            return False
        # pay after delivery, or the balance of a partial payment
        if self.freight_stage != 'delivered':
            return (_("The balance is invoiced on delivery.") if kind == 'balance'
                    else _("This customer is invoiced on delivery."))
        if not self.freight_pod_file:
            return _("Upload the proof of delivery (POD) before invoicing the customer.")
        return False

    def _compute_freight_next_step(self):
        for picking in self:
            step = picking._origin.id and picking.is_freight and picking._origin._console_next_action()
            picking.freight_next_step = step['label'] if step and not step.get('done') else False

    @api.depends('freight_quote_ids.state', 'freight_quote_ids.freight_amount_company', 'freight_sale_id.amount_untaxed',
                 'freight_sale_id.currency_id', 'freight_selected_quote_id', 'freight_leg_ids.selected_quote_id')
    def _compute_freight_amounts(self):
        for picking in self:
            # the carrier cost is what the selected quote(s) cost: a booked quote is the selected one, so the figure
            # does not jump at booking; before that it is the estimate the customer's price is built on
            picking.freight_cost = picking._freight_selected_cost() if picking.id or picking._origin.id else 0.0
            order = picking.freight_sale_id
            picking.freight_price = order.currency_id._convert(
                order.amount_untaxed, picking.company_id.currency_id, picking.company_id,
                (order.date_order or fields.Datetime.now()).date()) if order else 0.0
            picking.freight_margin = picking.freight_price - picking.freight_cost if picking.freight_price else 0.0

    @api.depends('freight_invoice_ids.state', 'freight_invoice_ids.move_type')
    def _compute_freight_invoices(self):
        for picking in self:
            moves = picking.freight_invoice_ids.filtered(lambda m: m.state != 'cancel')
            invoices = moves.filtered(lambda m: m.move_type in ('out_invoice', 'out_refund'))
            picking.freight_invoice_count = len(invoices)
            picking.freight_bill_count = len(moves - invoices)

    @api.depends('freight_invoice_ids.state', 'freight_invoice_ids.payment_state', 'freight_invoice_ids.move_type',
                 'freight_sale_id', 'freight_payment_option', 'freight_advance_percent')
    def _compute_freight_billing_status(self):
        for picking in self:
            moves = picking.freight_invoice_ids.filtered(lambda m: m.state != 'cancel')
            invoices = moves.filtered(lambda m: m.move_type in ('out_invoice', 'out_refund'))
            posted = invoices.filtered(lambda m: m.state == 'posted' and m.move_type == 'out_invoice')
            if not picking.freight_sale_id:
                picking.freight_billing_status = 'to_quote'
            elif not posted:
                picking.freight_billing_status = 'to_invoice'
            elif picking._freight_payment_mode() == 'partial' and not any(
                    not sl.is_downpayment for sl in posted.invoice_line_ids.sale_line_ids):
                picking.freight_billing_status = 'to_invoice'  # only the advance is billed so far
            elif all(m.payment_state in ('paid', 'in_payment', 'reversed') for m in posted):
                picking.freight_billing_status = 'paid'
            else:
                picking.freight_billing_status = 'invoiced'

    @api.depends('move_ids.freight_weight', 'move_ids.freight_volume', 'move_ids.product_uom_qty', 'move_ids.state')
    def _compute_freight_totals(self):
        for picking in self:
            moves = picking.move_ids.filtered(lambda m: m.state != 'cancel')
            picking.freight_total_weight = sum(moves.mapped('freight_weight'))
            picking.freight_total_volume = sum(moves.mapped('freight_volume'))
            picking.freight_total_packages = sum(moves.mapped('product_uom_qty'))

    @api.depends('freight_eta', 'freight_stage', 'date_done')
    def _compute_freight_is_late(self):
        now = fields.Datetime.now()
        for picking in self:
            late = bool(picking.freight_eta and picking.freight_stage in ACTIVE_STAGES and picking.freight_eta < now)
            picking.freight_is_late = late
            if late:
                hours = int((now - picking.freight_eta).total_seconds() // 3600)
                picking.freight_late_label = _("late %sh", hours) if hours < 48 else _("late %sd", hours // 24)
            else:
                picking.freight_late_label = False

    def _search_freight_is_late(self, operator, value):
        if operator != 'in':
            return NotImplemented
        domain = Domain('freight_eta', '<', fields.Datetime.now()) & Domain('freight_stage', 'in', ACTIVE_STAGES)
        if True in value and False in value:
            return Domain.TRUE
        return domain if True in value else ~domain

    @api.depends('freight_mode', 'freight_leg_ids.mode', 'pickup_partner_id.country_id', 'partner_id.country_id')
    def _freight_cargo_moves(self):
        """The live cargo lines of the shipment."""
        return self.move_ids.filtered(lambda m: m.state != 'cancel')

    @api.depends('move_ids.state', 'move_ids.freight_cargo_type')
    def _compute_freight_cargo_type(self):
        """Normal + normal is normal, dangerous + dangerous is dangerous, a bit of both is mixed."""
        for picking in self:
            types = picking._freight_cargo_moves().mapped('freight_cargo_type')
            picking.freight_dg_line_count = types.count('dangerous')
            if not any(types):
                picking.freight_cargo_type = False
            elif 'dangerous' in types:
                picking.freight_cargo_type = 'mixed' if 'normal' in types else 'dangerous'
            else:
                picking.freight_cargo_type = 'normal'

    @api.depends('freight_cargo_type', 'move_ids.state', 'move_ids.freight_cargo_type', 'move_ids.freight_un_number',
                 'move_ids.freight_weight')
    def _compute_freight_dg_summary(self):
        for picking in self:
            lines = picking._freight_cargo_moves().filtered(lambda m: m.freight_cargo_type == 'dangerous')
            if not lines:
                picking.freight_dg_summary = False
                continue
            weight = sum(lines.mapped('freight_weight'))
            un = ", ".join(dict.fromkeys(line.freight_un_number or "?" for line in lines))
            picking.freight_dg_summary = _("%(n)s dangerous line(s): %(un)s · %(kg).0f kg",
                                           n=len(lines), un=un, kg=weight)

    def _freight_transport_modes(self):
        """The transport modes of the journey: the mode of the shipment, or of each of its legs."""
        self.ensure_one()
        codes = list(dict.fromkeys(self.freight_leg_ids.mapped('mode'))) or [self.freight_mode]
        return self.env['freight.transport.mode'].search([('code', 'in', codes)])

    def _freight_dg_compat(self):
        """Can the dangerous lines go together? ``{'status', 'issues'}``; an issue is a pair on a mode.

        An issue ``blocks`` when the pair is incompatible and still in the same transport unit. Two lines
        in different units are kept apart, so any segregation or incompatibility is met.
        """
        self.ensure_one()
        lines = self._freight_cargo_moves().filtered(lambda m: m.freight_cargo_type == 'dangerous')
        issues, worst = [], 'compatible'
        if len(lines) < 2:
            return {'status': 'na', 'issues': issues}
        Rule = self.env['freight.dg.segregation.rule']
        for i, line_a in enumerate(lines):
            for line_b in lines[i + 1:]:
                apart = bool(line_a.freight_transport_unit and line_b.freight_transport_unit
                             and line_a.freight_transport_unit != line_b.freight_transport_unit)
                for mode in self._freight_transport_modes():
                    rule, result = Rule._evaluate(line_a, line_b, mode)
                    if apart and result in ('segregation', 'incompatible'):
                        continue
                    worst = max(worst, result, key=COMPAT_SEVERITY.get)
                    if result != 'compatible':
                        issues.append({
                            'lines': (line_a, line_b), 'mode': mode, 'result': result, 'rule': rule,
                            'blocks': result == 'incompatible',
                            'text': self._freight_dg_compat_message(line_a, line_b, mode, result, rule)})
        return {'status': worst, 'issues': issues}

    def _freight_dg_compat_message(self, line_a, line_b, mode, result, rule):
        pair = _("%(a)s and %(b)s", a=line_a._freight_dg_label(), b=line_b._freight_dg_label())
        note = f" {rule.note}" if rule.note else ""
        if result == 'incompatible':
            return _("%(pair)s are incompatible (%(mode)s): they cannot be loaded together. "
                     "Put them in different transport units.%(note)s", pair=pair, mode=mode.name, note=note)
        if result == 'segregation':
            return _("%(pair)s need segregation (%(mode)s).%(note)s", pair=pair, mode=mode.name, note=note)
        return _("%(pair)s: no rule for %(mode)s, review them by hand.", pair=pair, mode=mode.name)

    @api.depends('move_ids.state', 'move_ids.freight_cargo_type', 'move_ids.freight_hazard_class',
                 'move_ids.freight_subsidiary_risk_class', 'move_ids.freight_packing_group',
                 'move_ids.freight_un_number', 'move_ids.freight_transport_unit', 'freight_mode',
                 'freight_leg_ids.mode')
    def _compute_freight_dg_compat(self):
        for picking in self:
            if not picking.is_freight:
                picking.freight_dg_compat_status = 'na'
                picking.freight_dg_compat_text = False
                continue
            compat = picking._freight_dg_compat()
            picking.freight_dg_compat_status = compat['status']
            picking.freight_dg_compat_text = "\n".join(i['text'] for i in compat['issues']) or False

    @api.depends('freight_cargo_type')
    def _compute_freight_is_hazardous(self):
        for picking in self:
            picking.freight_is_hazardous = picking.freight_cargo_type in ('dangerous', 'mixed')

    @api.model
    def _freight_validate_raw_upload(self, filename, raw):
        """Validate extension, non-empty content, 15 MB limit, and magic bytes on raw bytes."""
        ext = os.path.splitext(filename or '')[1].lower()
        allowed = ('.pdf', '.png', '.jpg', '.jpeg', '.webp', '.tif', '.tiff')
        if ext not in allowed:
            raise UserError(_("Unsupported file type. Upload a PDF or image (%s).", ", ".join(allowed)))
        if not raw:
            raise UserError(_("The file is empty."))
        if len(raw) > MAX_CUSTOMER_DOC_UPLOAD:
            raise UserError(_("The file is too large (15 MB at most)."))
        magic_ok = (
            (ext == '.pdf' and raw.startswith(b'%PDF'))
            or (ext == '.png' and raw.startswith(b'\x89PNG\r\n\x1a\n'))
            or (ext in ('.jpg', '.jpeg') and raw.startswith(b'\xff\xd8\xff'))
            or (ext in ('.tif', '.tiff') and raw.startswith((b'II*\x00', b'MM\x00*')))
            or (ext == '.webp' and raw[:4] == b'RIFF' and raw[8:12] == b'WEBP')
        )
        if not magic_ok:
            raise UserError(_("File contents do not match the %s extension.", ext))
        return raw

    @api.model
    def _freight_validate_upload(self, filename, data):
        """Validate base64-encoded upload using the shared raw upload rules."""
        try:
            raw = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            raise UserError(_("The file could not be decoded."))
        return self._freight_validate_raw_upload(filename, raw)

    @api.depends('freight_customs_required', 'pickup_partner_id.country_id', 'partner_id.country_id')
    def _compute_freight_domestic_docs(self):
        india = self.env.ref('base.in', raise_if_not_found=False)
        for picking in self:
            picking.freight_domestic_docs = bool(
                india and picking.is_freight and not picking.freight_customs_required
                and picking.pickup_partner_id.country_id == india and picking.partner_id.country_id == india)

    def _freight_doc_info(self, kind):
        """Return metadata dict for a document kind from CUSTOMER_DOCS or TRACKING_DOCS."""
        return CUSTOMER_DOCS.get(kind) or TRACKING_DOCS[kind]

    def _freight_transport_doc_kinds(self):
        """Return transport document kind(s) ('bol', 'awb', 'lr') for the shipment's mode(s)."""
        self.ensure_one()
        modes = [leg.mode for leg in self.freight_leg_ids] or ([self.freight_mode] if self.freight_mode else [])
        docs = []
        for mode in modes:
            if mode == 'ocean':
                doc = 'bol'
            elif mode == 'air':
                doc = 'awb'
            elif mode in ('ftl', 'ltl', 'last_mile', 'rail'):
                doc = 'lr'
            else:
                doc = 'bol'
            if doc not in docs:
                docs.append(doc)
        return docs or ['bol']

    def _freight_required_customer_kinds(self):
        """Return ordered list of required customer document keys for this shipment."""
        self.ensure_one()
        kinds = []
        if not self.freight_customs_required:
            # Same-country (domestic): keep exact existing behaviour.
            if self.freight_domestic_docs:
                kinds.extend(['ti', 'ei', 'pl', 'ew', 'lr'])
        else:
            dest_country = self.partner_id.country_id
            origin_country = self.pickup_partner_id.country_id
            modes = set(self.freight_leg_ids.mapped('mode')) or ({self.freight_mode} if self.freight_mode else set())
            # the bill of lading and the air waybill are issued by the carrier: the customer sends only a lorry receipt
            transport_docs = [kind for kind in self._freight_transport_doc_kinds() if kind == 'lr']
            if not self.freight_direction or not origin_country or not dest_country or not self.freight_mode:
                kinds.extend(['ci', 'pl', *transport_docs])
            elif self.freight_direction == 'export':
                kinds.extend(['ci', 'pl', *transport_docs])
                # we make the Shipping Bill ourselves (own licence or our broker); only when the customer's own
                # broker files it do we ask for a copy, before the cargo is loaded
                if self.freight_customs_by == 'client':
                    kinds.append('customs')
            elif self.freight_direction == 'import':
                kinds.extend(['ci', 'pl', *transport_docs])
                if self.freight_import_customs_by == 'client':  # same rule for the Bill of Entry
                    kinds.append('customs_import')
                if dest_country.code == 'US' and 'ocean' in modes:
                    kinds.append('isf')
                elif dest_country.code in EU_COUNTRY_CODES:
                    kinds.append('ens')
        if self.freight_is_hazardous and 'dgd' not in kinds:
            kinds.append('dgd')
        return kinds

    freight_docs_data = fields.Json(compute='_compute_freight_docs_data', store=False)
    freight_docs_signature = fields.Char(
        copy=False, readonly=True, help="The list of documents the quotation note was last written for.")

    def _compute_freight_docs_data(self):
        for picking in self:
            picking.freight_docs_data = picking._freight_docs_for_customer() if picking.is_freight else {}

    def _freight_docs_for_customer(self):
        """The documents the customer has to send, and by when: shown on the shipping options and the quotation."""
        self.ensure_one()
        docs = [{'label': str(self._freight_doc_info(kind)['label']),
                 'description': str(self._freight_doc_info(kind)['description'])}
                for kind in self._freight_required_customer_kinds()]
        docs += self._freight_extra_customer_docs()
        if not docs:
            return {}
        due = format_date(self.env, self.freight_docs_due_date, lang_code=self.owner_id.lang, date_format='d MMM y') \
            if self.freight_docs_due_date else ''
        return {'due': due, 'docs': docs, 'rule': self._freight_docs_rule_text()}

    def _freight_extra_customer_docs(self):
        """Further papers the customer provides (the dangerous goods ones are added by freight_dg_compliance)."""
        return []

    def _freight_customer_docs(self):
        """Return customer document checklist rows with file metadata and review status."""
        self.ensure_one()
        checks = {c.kind: c for c in self.freight_customer_doc_check_ids}
        rows = []
        required = list(self._freight_required_customer_kinds())
        # a paper the customer sent although it was not asked for is still shown, so it can be opened and verified
        extra = [kind for kind, info in CUSTOMER_DOCS.items() if kind not in required and self[info['file']]]
        for kind in required + extra:
            info = self._freight_doc_info(kind)
            file_field = info.get('file')
            filename_field = info.get('filename')
            has_file = bool(self[file_field]) if file_field else False
            check = checks.get(kind)
            if kind in CUSTOMER_DOCS or kind in CUSTOMS_REVIEWED:
                # what the customer sends (the customs copy when their own broker clears) is reviewed like the invoice
                status = (check.state if check else 'pending') if has_file else 'not_uploaded'
            elif file_field:
                status = 'verified' if has_file else 'not_uploaded'
            else:
                status = check.state if check else 'not_uploaded'
            rows.append({
                'kind': kind,
                'label': str(info['label']),
                'description': str(info['description']),
                'file_field': file_field or '',
                'filename_field': filename_field or '',
                'filename': (self[filename_field] or '') if filename_field else '',
                'has_file': has_file,
                'status': status,
                'status_label': str(CUSTOMER_DOC_STATUS_LABELS[status]),
                'reason': (check.reason or '') if check else '',
                'reviewer': (check.user_id.name or '') if check and check.user_id else '',
                'reviewed_on': fields.Datetime.to_string(check.date) if check and check.date else '',
            })
        return rows

    @api.depends(
        'is_freight', 'state', 'freight_stage', 'freight_sale_state', 'freight_customs_required', 'freight_is_hazardous',
        'freight_domestic_docs', 'freight_ci_file', 'freight_pl_file', 'freight_ti_file', 'freight_ew_file', 'freight_ei_file', 'freight_lr_file',
        'freight_dgd_file',
        'freight_customer_doc_check_ids.state', 'freight_customer_doc_check_ids.reason',
        'freight_customer_doc_check_ids.kind',
    )
    def _compute_freight_customer_doc_states(self):
        """Compute per-document review states, rejection reasons, and the form alert banner."""
        for picking in self:
            checks = {c.kind: c for c in picking.freight_customer_doc_check_ids}
            unverified = []
            required = set(picking._freight_required_customer_kinds()) if picking.is_freight else set()
            for kind, info in CUSTOMER_DOCS.items():
                has_file = bool(picking[info['file']])
                check = checks.get(kind)
                status = (check.state if check else 'pending') if has_file else 'not_uploaded'
                picking[f'freight_{kind}_check_state'] = status
                picking[f'freight_{kind}_reject_reason'] = (
                    (check.reason or False) if (status == 'rejected' and check) else False
                )
                if kind in required and status != 'verified':
                    unverified.append(str(info['label']))
            # the papers are due before the pickup: the warning stays until the cargo is picked up
            before_pickup = picking.freight_stage in ('draft', 'quoting', 'booked', 'confirmed')
            if picking.is_freight and picking.state != 'cancel' and before_pickup and unverified:
                picking.freight_customer_docs_alert = _(
                    "Customer documents awaiting verification: %s", ", ".join(unverified))
            else:
                picking.freight_customer_docs_alert = False

    freight_docs_editable = fields.Boolean(
        compute='_compute_freight_docs_editable',
        help="The customer's documents can be uploaded and verified: from the moment the quotation is sent, "
             "until the shipment is delivered or cancelled. They are needed before the pickup.")

    @api.depends('is_freight', 'state', 'freight_sale_state')
    def _compute_freight_docs_editable(self):
        for picking in self:
            picking.freight_docs_editable = (
                picking.is_freight and picking.state not in ('done', 'cancel')
                and picking.freight_sale_state in ('sent', 'sale'))

    freight_docs_to_verify = fields.Boolean(
        string="Documents to Verify", compute='_compute_freight_docs_to_verify',
        search='_search_freight_docs_to_verify',
        help="A customer document has been uploaded and nobody has verified or rejected it yet.")

    freight_docs_to_verify_text = fields.Char(
        string="Waiting for Verification", compute='_compute_freight_docs_to_verify',
        help="The uploaded customer documents nobody has verified or rejected yet.")

    @api.depends('is_freight', 'state', 'freight_customer_doc_check_ids.state',
                 *[info['filename'] for info in CUSTOMER_DOCS.values()], *[info['file'] for info in CUSTOMER_DOCS.values()])
    def _compute_freight_docs_to_verify(self):
        for picking in self:
            waiting = [str(info['label']) for kind, info in CUSTOMER_DOCS.items()
                       if picking[f'freight_{kind}_check_state'] == 'pending'] if picking.is_freight else []
            picking.freight_docs_to_verify = bool(waiting) and picking.state != 'cancel'
            picking.freight_docs_to_verify_text = ", ".join(waiting)

    def _search_freight_docs_to_verify(self, operator, value):
        """Shipments with an uploaded customer document that is still waiting for its verifier."""
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise UserError(_("Unsupported search on the documents to verify."))
        waiting = Domain.OR([
            Domain(info['filename'], '!=', False)
            & Domain('freight_customer_doc_check_ids', 'not any', [('kind', '=', kind), ('state', '!=', 'pending')])
            for kind, info in CUSTOMER_DOCS.items()])
        domain = Domain('is_freight', '=', True) & Domain('state', '!=', 'cancel') & waiting
        return domain if (operator == '=') == value else ~domain

    def _freight_check_can_verify(self, kind):
        """Only Document Verifiers verify documents, whatever their other groups (an uploader may verify their own)."""
        self.ensure_one()
        # the superuser and the system administrator approve any document
        if self.env.su or self.env.user.has_group('base.group_system'):
            return
        if not self.env.user.has_group(DOC_VERIFIER_GROUP.get(kind, GROUP_DG_VERIFIER)):
            raise AccessError(_("Only Document Verifiers can verify documents."))

    def _freight_open_reject_wizard(self, kind):
        """Open the transient rejection reason wizard for a customer document."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Mark Document Not Verified"),
            'res_model': 'freight.document.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_picking_id': self.id, 'default_kind': kind},
        }

    def action_freight_verify_ci(self):
        """Mark the Commercial Invoice verified from the backend form."""
        self.ensure_one()
        return self.freight_console_customer_doc_verify(self.id, 'ci', True)

    def action_freight_reject_ci(self):
        """Open the rejection reason wizard for the Commercial Invoice."""
        return self._freight_open_reject_wizard('ci')

    def action_freight_verify_pl(self):
        """Mark the Packing List verified from the backend form."""
        self.ensure_one()
        return self.freight_console_customer_doc_verify(self.id, 'pl', True)

    def action_freight_reject_pl(self):
        """Open the rejection reason wizard for the Packing List."""
        return self._freight_open_reject_wizard('pl')

    def action_freight_verify_ti(self):
        """Mark the Tax Invoice / Delivery Challan verified."""
        self.ensure_one()
        return self.freight_console_customer_doc_verify(self.id, 'ti', True)

    def action_freight_reject_ti(self):
        """Ask why the Tax Invoice / Delivery Challan is not verified."""
        return self._freight_open_reject_wizard('ti')

    def action_freight_verify_ei(self):
        """Mark the E-invoice verified."""
        self.ensure_one()
        return self.freight_console_customer_doc_verify(self.id, 'ei', True)

    def action_freight_reject_ei(self):
        """Ask why the E-invoice is not verified."""
        return self._freight_open_reject_wizard('ei')

    def action_freight_verify_lr(self):
        """Mark the Lorry Receipt / Consignment Note verified."""
        self.ensure_one()
        return self.freight_console_customer_doc_verify(self.id, 'lr', True)

    def action_freight_reject_lr(self):
        """Ask why the Lorry Receipt / Consignment Note is not verified."""
        return self._freight_open_reject_wizard('lr')

    def action_freight_verify_ew(self):
        """Mark the E-way Bill verified."""
        self.ensure_one()
        return self.freight_console_customer_doc_verify(self.id, 'ew', True)

    def action_freight_reject_ew(self):
        """Ask why the E-way Bill is not verified."""
        return self._freight_open_reject_wizard('ew')

    def action_freight_verify_dgd(self):
        """Mark the Safety Data Sheet (SDS) verified from the backend form."""
        self.ensure_one()
        return self.freight_console_customer_doc_verify(self.id, 'dgd', True)

    def action_freight_reject_dgd(self):
        """Open the rejection reason wizard for the Safety Data Sheet (SDS)."""
        return self._freight_open_reject_wizard('dgd')

    def _freight_missing_customer_docs(self):
        """Return names of required customer documents that are not yet verified."""
        self.ensure_one()
        checks = {c.kind: c for c in self.freight_customer_doc_check_ids}
        missing = []
        for kind in self._freight_required_customer_kinds():
            if kind not in CUSTOMER_DOCS:
                continue
            info = CUSTOMER_DOCS[kind]
            has_file = bool(self[info['file']])
            check = checks.get(kind)
            if not has_file or not check or check.state != 'verified':
                missing.append(str(info['label']))
        return missing

    def _freight_outstanding_customer_docs(self):
        """Required documents that are not Verified yet, each with where it stands (for the user messages)."""
        self.ensure_one()
        verified = self.freight_customer_doc_check_ids.filtered(lambda c: c.state == 'verified').mapped('kind')
        labels = {'not_uploaded': _("missing"), 'pending': _("to verify"), 'rejected': _("not verified")}
        out = []
        for row in self._freight_customer_docs():
            if row['kind'] not in CUSTOMER_DOCS:
                continue
            if row['kind'] not in verified or not row['has_file']:
                status = row['status'] if row['status'] in labels else 'not_uploaded'
                out.append(f"{row['label']} ({labels[status]})")
        # papers added by other modules (dangerous goods) follow their own rule
        known = {r['label'] for r in self._freight_customer_docs()}
        for label in self._freight_missing_customer_docs():
            if label not in known:
                out.append(f"{label} ({_('missing')})")
        return out

    def _freight_docs_signature(self):
        """The documents asked from the customer, as one string, to see when the list changes."""
        self.ensure_one()
        return json.dumps([self._freight_required_customer_kinds(),
                           [doc['label'] for doc in self._freight_extra_customer_docs()]])

    def _freight_resync_docs(self):
        """Rewrite the documents note of the quotation when the list of required documents changed since it was
        written (a change of customs side, direction, mode, legs or dangerous cargo)."""
        for picking in self.filtered('is_freight'):
            signature = picking._freight_docs_signature()
            if signature != picking.freight_docs_signature:
                picking.sudo().with_context(mail_notrack=True).write({'freight_docs_signature': signature})
                picking._freight_sync_docs_note()

    def _freight_sync_docs_note(self):
        """Keep exactly one "Documents required from you by <date>" note on the open customer quotation."""
        for picking in self:
            order = picking.freight_sale_id
            if not picking.is_freight or not order or order.state not in ('draft', 'sent'):
                continue
            notes = order.order_line.filtered('freight_docs_note')
            data = picking._freight_docs_for_customer()
            if not data:
                notes.unlink()
                continue
            labels = ", ".join(d['label'] for d in data['docs'])
            text = (_("Documents required from you by %(date)s: %(docs)s", date=data['due'], docs=labels) if data['due']
                    else _("Documents required from you: %(docs)s", docs=labels))
            if notes:
                notes[1:].unlink()
                if notes[0].name != text:
                    notes[0].name = text
            else:
                last = max(order.order_line.mapped('sequence') or [0]) + 1
                order.order_line = [fields.Command.create({
                    'display_type': 'line_note', 'name': text, 'freight_docs_note': True, 'sequence': last})]

    @api.constrains('freight_pickup_mode', 'freight_delivery_mode')
    def _check_freight_warehouse_modes(self):
        """Dropping the cargo at our warehouse, or collecting it there, needs the Freight Warehouse module."""
        if 'freight.warehouse.zone' in self.env:
            return
        for picking in self.filtered('is_freight'):
            if picking.freight_pickup_mode == 'dropoff' or picking.freight_delivery_mode == 'collect':
                raise ValidationError(_("Dropping the cargo at our warehouse, or collecting it there, needs the "
                                        "Freight Warehouse module: install it first."))

    @api.depends('freight_mode', 'pickup_partner_id.country_id', 'partner_id.country_id', 'company_id.country_id')
    def _compute_freight_customs_required(self):
        """Export clearance: the cargo leaves the company's country. Import clearance: it enters it.

        Without a company country the old rule stays: any border crossing needs the (export) clearance. When a
        country of the shipment is missing, sea and air shipments are guessed to be international exports."""
        for picking in self:
            origin, dest = picking.pickup_partner_id.country_id, picking.partner_id.country_id
            home = picking.company_id.country_id
            by_sea_or_air = picking.freight_mode in ('ocean', 'air') or any(
                leg.mode in ('ocean', 'air') for leg in picking.freight_leg_ids)
            export = imported = False
            if origin and dest:
                if not home:
                    export = origin != dest
                else:
                    export = origin == home and dest != home
                    imported = dest == home and origin != home
            else:
                export = by_sea_or_air
            picking.freight_export_customs_required = export
            picking.freight_import_customs_required = imported
            picking.freight_customs_required = bool(origin and dest and origin != dest) or export or imported

    @api.depends('freight_export_customs_required', 'freight_import_customs_required')
    def _compute_freight_direction(self):
        """The side of the border the company is on, from the same country rules as the customs clearances."""
        for picking in self:
            if picking.freight_import_customs_required:
                picking.freight_direction = 'import'
            elif picking.freight_export_customs_required:
                picking.freight_direction = 'export'
            else:
                picking.freight_direction = False

    @api.depends('freight_stage', 'freight_bol_file', 'freight_awb_file', 'freight_mode', 'freight_leg_ids.mode',
                 'freight_pod_file', 'freight_customs_file',
                 'freight_import_customs_file', 'freight_export_customs_required', 'freight_import_customs_required',
                 'freight_customs_by', 'freight_import_customs_by')
    def _compute_freight_doc_status(self):
        for picking in self:
            reached = STAGE_ORDER.index(picking.freight_stage)
            # BOL is expected once the cargo is picked up, POD once delivered
            # (cargo that only flies has the air waybill instead)
            modes = picking.freight_leg_ids.mapped('mode') or [picking.freight_mode]
            picking.freight_bol_status = 'na' if set(modes) == {'air'} else 'done' if picking.freight_bol_file else (
                'missing' if reached >= STAGE_ORDER.index('picked_up') else 'pending')
            # the air waybill is issued by the airline at handover: only for cargo that flies
            flies = 'air' in modes
            picking.freight_awb_status = 'na' if not flies else 'done' if picking.freight_awb_file else (
                'missing' if reached >= STAGE_ORDER.index('picked_up') else 'pending')
            picking.freight_pod_status = 'done' if picking.freight_pod_file else (
                'missing' if picking.freight_stage == 'delivered' else 'pending')
            # the export clearance is due before the cargo is on its way, the import one before delivery
            if not picking.freight_export_customs_required or picking.freight_customs_by == 'client':
                picking.freight_customs_status = 'na'
            else:
                picking.freight_customs_status = 'done' if picking.freight_customs_file else (
                    'missing' if reached >= STAGE_ORDER.index('in_transit') else 'pending')
            if not picking.freight_import_customs_required or picking.freight_import_customs_by == 'client':
                picking.freight_import_customs_status = 'na'
            else:
                picking.freight_import_customs_status = 'done' if picking.freight_import_customs_file else (
                    'missing' if reached >= STAGE_ORDER.index('out_for_delivery') else 'pending')

    @api.constrains('freight_eta', 'scheduled_date', 'is_freight')
    def _check_freight_dates(self):
        """Ensure ETA is not earlier than the Pickup Date (ETD)."""
        for picking in self:
            if picking.is_freight and picking.scheduled_date and picking.freight_eta and picking.freight_eta < picking.scheduled_date:
                raise ValidationError(_("ETA cannot be earlier than the Pickup Date (ETD)."))

    @api.constrains('freight_advance_percent', 'freight_customs_fee', 'freight_customs_cost',
                    'freight_customer_budget')
    def _check_freight_amounts(self):
        """The advance is a percentage; the budget and the customs money cannot be negative."""
        for picking in self.filtered('is_freight'):
            if not 0 <= picking.freight_advance_percent <= 100:
                raise ValidationError(_("The advance must be between 0% and 100%."))
            if min(picking.freight_customs_fee, picking.freight_customs_cost, picking.freight_customer_budget) < 0:
                raise ValidationError(_("The customer budget and the customs fee and cost cannot be negative."))

    @api.constrains('freight_docs_due_date', 'scheduled_date', 'is_freight')
    def _check_freight_docs_due_date(self):
        """Ensure the customer documents due date is not later than the Pickup Date."""
        for picking in self:
            if picking.is_freight and picking.freight_docs_due_date and picking.scheduled_date:
                if picking.freight_docs_due_date > picking.scheduled_date.date():
                    raise ValidationError(_("Documents due date cannot be later than the Pickup Date."))

    @api.constrains('pickup_partner_id', 'partner_id', 'is_freight')
    def _check_freight_addresses(self):
        """Ensure Pickup Address and Delivery Address are not the same partner."""
        for picking in self:
            if picking.is_freight and picking.pickup_partner_id and picking.partner_id and picking.pickup_partner_id == picking.partner_id:
                raise ValidationError(_("Pickup Address and Delivery Address cannot be the same."))

    # ------------------------------------------------------------------
    # stage machine
    # ------------------------------------------------------------------
    @api.model
    def default_get(self, fields):
        """A shipment created from the freight menu starts with the freight operation type."""
        res = super().default_get(fields)
        if self.env.context.get('freight_shipment') and 'picking_type_id' in fields and not res.get('picking_type_id'):
            res['picking_type_id'] = self._get_freight_picking_type().id
        return res

    @api.model
    def _get_freight_picking_type(self):
        picking_type = self.env['stock.picking.type'].search(
            [('is_freight', '=', True), ('company_id', 'in', [self.env.company.id, False])], limit=1)
        if not picking_type:
            raise UserError(_("No freight operation type is configured for %s.", self.env.company.name))
        return picking_type

    @api.model_create_multi
    def create(self, vals_list):
        """Default the payment terms and the budget currency from the customer before creating."""
        for vals in vals_list:
            if vals.get('owner_id') and 'freight_payment_option' not in vals:
                vals['freight_payment_option'] = self._freight_default_payment(vals['owner_id'])
        for vals in vals_list:
            if vals.get('owner_id') and not vals.get('freight_budget_currency_id'):
                owner = self.env['res.partner'].browse(vals['owner_id'])
                currency = owner.property_product_pricelist.currency_id or owner.country_id.currency_id
                # only a currency that can be converted: without an exchange rate the prices would be 1:1
                if currency and not self._freight_rate_missing(currency):
                    vals['freight_budget_currency_id'] = currency.id
        pickings = super().create(vals_list)
        pickings.filtered('is_freight')._freight_sync_handling_surcharges()
        return pickings

    @api.model
    def _freight_default_payment(self, owner_id):
        """New shipments are paid on delivery; the salesperson changes the payment option per shipment."""
        return 'delivery'

    @api.onchange('owner_id')
    def _onchange_freight_owner_payment(self):
        if self.owner_id and self.is_freight:
            self.freight_payment_option = self._freight_default_payment(self.owner_id.id)

    def _freight_warehouse_partner(self):
        """Where the customer drops off or collects: the warehouse of the operation type, else the
        company's first warehouse, else the company's own address."""
        self.ensure_one()
        warehouse = self.picking_type_id.warehouse_id or self.env['stock.warehouse'].search(
            [('company_id', '=', self.company_id.id)], limit=1)
        return warehouse.partner_id or self.company_id.partner_id

    @api.model
    def _freight_partner_km(self, a, b):
        """Straight-line km between two partners (None when either has no coordinates)."""
        def point(partner):
            """The coordinates of a partner, or nothing when they are unknown."""
            if not partner or not (partner.partner_latitude or partner.partner_longitude):
                return None
            return {'lat': partner.partner_latitude, 'lon': partner.partner_longitude}
        return self._console_distance_km(point(a), point(b))

    def _freight_sync_handling_surcharges(self):
        """Keep the collection / delivery surcharges in line with the route: when our own vehicle
        collects or delivers, distance x rate per km + weight x rate per kg (never below the minimum);
        when the customer drops off or collects themselves there is nothing to charge."""
        Surcharge = self.env['freight.surcharge'].with_context(freight_handling_sync=True)
        for picking in self.filtered(lambda p: p.is_freight and p.state not in ('done', 'cancel')
                                     and p.freight_stage not in ('delivered',)):
            company = picking.company_id
            warehouse = picking._freight_warehouse_partner()
            sides = (
                ('collect', picking.freight_pickup_mode == 'collect', picking.pickup_partner_id, warehouse,
                 'freight_management_system.product_charge_collection', _("Collection from %s", picking.pickup_partner_id.city
                                                                  or picking.pickup_partner_id.name or "")),
                ('deliver', picking.freight_delivery_mode == 'deliver', warehouse, picking.partner_id,
                 'freight_management_system.product_charge_outbound', _("Delivery to %s", picking.partner_id.city
                                                                 or picking.partner_id.name or "")),
            )
            for source, own_vehicle, start, end, xmlid, label in sides:
                line = picking.freight_surcharge_ids.filtered(lambda s: s.source == source)[:1]
                km = picking._freight_partner_km(start, end) if own_vehicle else None
                weight = picking.freight_total_weight
                amount = 0.0
                if own_vehicle:
                    amount = (km or 0) * company.freight_rate_per_km + weight * company.freight_rate_per_kg
                    if amount:
                        amount = max(amount, company.freight_min_handling_charge)
                if not own_vehicle or not amount:
                    if line and not line.locked:
                        line.unlink()
                    continue
                weight_part = _("%(kg)s kg x %(rate)s", kg=weight, rate=company.freight_rate_per_kg)
                basis = (_("%(km)s km x %(rate)s + %(weight)s", km=km, rate=company.freight_rate_per_km, weight=weight_part)
                         if km is not None else _("distance unknown (no coordinates), %s", weight_part))
                if amount == company.freight_min_handling_charge:
                    basis = _("%s, minimum charge", basis)
                if line:
                    if not line.locked:
                        line.with_context(freight_handling_sync=True).write(
                            {'amount': amount, 'basis': basis, 'name': label,
                             'currency_id': company.currency_id.id})
                else:
                    Surcharge.create({
                        'picking_id': picking.id, 'product_id': self.env.ref(xmlid).id, 'name': label,
                        'amount': amount, 'source': source, 'basis': basis, 'currency_id': company.currency_id.id})
        self.filtered(lambda p: p.state not in ('done', 'cancel') and p.freight_stage != 'delivered')._freight_sync_customs_surcharge()
        return True

    def action_freight_recalculate_handling(self):
        """Take hand-edited handling charges back to the calculated amount."""
        for picking in self:
            # a hand-edited amount is taken back to the calculated one
            picking.freight_surcharge_ids.filtered(lambda s: s.source != 'manual').write({'locked': False})
        self._freight_sync_handling_surcharges()
        return True

    freight_book_override = fields.Boolean(string="Booking Before Acceptance Allowed", copy=False, readonly=True,
                                           tracking=True)
    # the reason of the approval is the Stock Manager's: stored here, never in the chatter or a tracked field
    freight_book_override_reason = fields.Text(string="Reason for Booking Before Acceptance", copy=False,
                                               readonly=True, groups='stock.group_stock_manager')
    freight_book_override_by = fields.Many2one('res.users', string="Booking Allowed By", copy=False, readonly=True,
                                               groups='stock.group_stock_manager')
    freight_book_override_date = fields.Datetime(string="Booking Allowed On", copy=False, readonly=True,
                                                 groups='stock.group_stock_manager')

    def _freight_accepted(self):
        """The customer accepted the quotation: the customer order is confirmed (shipments that were already
        under way before this rule existed count as accepted)."""
        self.ensure_one()
        if self.freight_legacy_flow:
            return True
        order = self.sudo().freight_sale_id
        return bool(order) and order.state in ('sale', 'done')

    def _freight_check_accepted(self, what):
        """Raise unless the customer accepted the quotation (or a Stock Manager allowed to go ahead without)."""
        for picking in self.filtered(lambda p: p.is_freight and p.state != 'cancel'):
            if not picking._freight_accepted() and not picking.sudo().freight_book_override:
                raise UserError(_("The customer has not accepted the quotation yet, so %s is not possible. "
                                  "Confirm the customer's order first.", what))

    def freight_book_override_apply(self, reason):
        """A Stock Manager lets the carrier be booked before the customer accepts, with the reason on the record."""
        self.ensure_one()
        check_stock_manager(self.env, _("approve booking the carrier before the customer accepts"))
        picking = self.sudo()
        picking.write({
            'freight_book_override': True, 'freight_book_override_reason': reason,
            'freight_book_override_by': self.env.user.id, 'freight_book_override_date': fields.Datetime.now(),
        })
        picking.message_post(body=_("%s approved booking the carrier before the customer's acceptance.",
                                    self.env.user.name), subtype_xmlid='mail.mt_note')
        return True

    def action_freight_book_override(self):
        """Open the form where a manager gives the reason for booking before the customer accepts."""
        self.ensure_one()
        check_stock_manager(self.env, _("approve booking the carrier before the customer accepts"))
        if self._freight_accepted():
            raise UserError(_("The customer already accepted the quotation: the carrier can be booked."))
        return {
            'type': 'ir.actions.act_window', 'name': _("Book Before Customer Acceptance"),
            'res_model': 'freight.book.override.wizard', 'view_mode': 'form', 'views': [(False, 'form')],
            'target': 'new', 'context': {'default_picking_id': self.id},
        }

    def action_freight_book_override_remove(self):
        """Take the permission back (a Stock Manager)."""
        self.ensure_one()
        check_stock_manager(self.env, _("withdraw the approval to book before the customer accepts"))
        self.sudo().write({'freight_book_override': False})
        self.message_post(body=_("%s withdrew the permission to book before the customer's acceptance.",
                                 self.env.user.name), subtype_xmlid='mail.mt_note')
        return True

    def _freight_missing_transport_doc(self, mode=None):
        """The name of the transport document of the mode when it is not uploaded yet, else False."""
        self.ensure_one()
        field, label = TRANSPORT_DOCS.get(mode or self.freight_mode, (None, None))
        if field and not self.sudo()[field]:
            return str(label)
        return False

    def _freight_check_transport_doc(self, mode=None, leg=None):
        """The cargo is not on its way without its transport document (shipments of the old flow are not held)."""
        self.ensure_one()
        if self.freight_legacy_flow:
            return
        missing = self._freight_missing_transport_doc(mode)
        if missing and leg:
            raise UserError(_("Upload the %(doc)s before %(leg)s is in transit.", doc=missing, leg=leg))
        if missing:
            raise UserError(_("Upload the %s before the cargo is in transit.", missing))

    def _freight_check_stage_change(self, stage, vals=None):
        """The rules every move of a shipment's stage obeys, whether it comes from a form button, the console or
        an RPC call: no going back, a carrier is booked first, one step at a time, the customer has accepted.

        Legs have their own check (``freight.leg._check_stage_change``); a shipment that follows its legs, an
        install or a migration skips this one."""
        context = self.env.context
        # a context key can come from a client: only the system itself (superuser) may skip the rules
        if self.env.su and (context.get('install_mode') or context.get('freight_skip_stage_check')):
            return
        vals = vals or {}
        new = STAGE_ORDER.index(stage)
        for picking in self.filtered('is_freight'):
            if picking.freight_stage == stage:
                continue
            if context.get('freight_leg_sync') and picking.freight_leg_ids and picking._freight_stage_from_legs() == stage:
                continue  # the shipment follows its legs, which checked the move themselves
            current = STAGE_ORDER.index(picking.freight_stage)
            if picking.state == 'done':
                raise UserError(_("%s is already delivered and closed.", picking.name))
            if new < current:
                raise UserError(_("%(name)s cannot go back from %(old)s to %(new)s.", name=picking.name,
                                  old=dict(FREIGHT_STAGES)[picking.freight_stage], new=dict(FREIGHT_STAGES)[stage]))
            allowed = {current + 1}
            if picking.freight_stage == 'draft':
                allowed.add(STAGE_ORDER.index('booked'))  # booking a carrier does not need a quoting round first
            if picking.freight_stage == 'in_transit':
                allowed.add(STAGE_ORDER.index('delivered'))  # out for delivery may be skipped
            if new not in allowed:
                raise UserError(_(
                    "%(name)s is %(old)s: the next step is %(next)s, it cannot jump to %(new)s.", name=picking.name,
                    old=dict(FREIGHT_STAGES)[picking.freight_stage], next=dict(FREIGHT_STAGES)[STAGE_ORDER[current + 1]],
                    new=dict(FREIGHT_STAGES)[stage]))
            if new >= STAGE_ORDER.index('booked'):
                carrier = vals['freight_carrier_id'] if 'freight_carrier_id' in vals else picking.freight_carrier_id.id
                if not carrier and not picking.sudo().freight_quote_ids.filtered(lambda q: q.state == 'purchase'):
                    raise UserError(_("Book a carrier for %s first.", picking.name))
                picking._freight_check_cargo()
            if stage == 'delivered' and not picking.move_ids:
                raise UserError(_("Add cargo before marking %s delivered.", picking.name))
            if new >= STAGE_ORDER.index('confirmed'):
                picking._freight_check_accepted(_("confirming the carrier or dispatching"))
            if new >= STAGE_ORDER.index('in_transit'):
                picking._freight_check_transport_doc()

    def write(self, vals):
        """Keep the dispatch permission safe, check the stage change and stamp the milestone dates."""
        if vals.keys() & {'freight_prepay_override', 'freight_prepay_override_reason', 'freight_prepay_override_by',
                          'freight_prepay_override_date'} and not self.env.su:
            raise UserError(_("Use the \"Dispatch without payment\" button: it asks for the reason."))
        if vals.keys() & {'freight_book_override', 'freight_book_override_reason', 'freight_book_override_by',
                          'freight_book_override_date', 'freight_legacy_flow'} and not self.env.su:
            raise UserError(_("Use the \"Book Before Acceptance\" button: it asks for the reason."))
        for ffile, fname in (('freight_customs_file', 'freight_customs_filename'),
                             ('freight_import_customs_file', 'freight_import_customs_filename')):
            if vals.get(ffile) and vals.get(fname):
                self._freight_validate_upload(vals[fname], vals[ffile])
        stage = vals.get('freight_stage')
        if stage and stage not in STAGE_ORDER:
            raise UserError(_("Unknown stage."))
        if stage and not self.env.context.get('freight_leg_sync'):
            for picking in self.filtered('freight_leg_ids'):
                if picking.freight_stage != stage:
                    raise UserError(_("%s has legs: its stage follows them. Update the current leg instead.",
                                      picking.name))
        if stage and STAGE_ORDER.index(stage) >= STAGE_ORDER.index('confirmed') and any(
                p.is_freight and p.freight_stage != stage for p in self):
            check_stock_user(self.env, _("confirm the carrier or dispatch a shipment"))
        if stage:
            # one place for every rule of a stage change: the form, the console and RPC calls all come here
            self._freight_check_stage_change(stage, vals)
        if stage and STAGE_ORDER.index(stage) >= STAGE_ORDER.index('picked_up'):
            # the cargo only leaves once the customer paid what is due before shipping
            self.filtered(lambda p: STAGE_ORDER.index(p.freight_stage) < STAGE_ORDER.index('picked_up'))._freight_check_before_pickup()
        if stage and not self.env.context.get('freight_carrier_report') and not self.env.context.get('freight_leg_sync'):
            # the cargo only moves on once the customs clearance is in place: the export papers before it is
            # in transit, the import papers before it is delivered; a carrier reporting what already happened on
            # the road is not held back by our paperwork
            new_index = STAGE_ORDER.index(stage)
            export_at, import_at = STAGE_ORDER.index('in_transit'), STAGE_ORDER.index('out_for_delivery')
            if new_index >= export_at:
                self.filtered(lambda p: STAGE_ORDER.index(p.freight_stage) < export_at)._freight_check_customs('export')
            if new_index >= import_at:
                self.filtered(lambda p: STAGE_ORDER.index(p.freight_stage) < import_at)._freight_check_customs('import')
        if stage:
            now = fields.Datetime.now()
            new_index = STAGE_ORDER.index(stage)
            # stamp every milestone up to the new stage that has no date yet
            for picking in self:
                stamp = {}
                for code, date_field in STAGE_DATE_FIELDS.items():
                    if code != 'delivered' and STAGE_ORDER.index(code) <= new_index and not picking[date_field]:
                        stamp[date_field] = now
                if stamp:
                    super(StockPicking, picking).write(stamp)
        res = super().write(vals)
        if vals.keys() & {'freight_docs_due_date', 'freight_sale_id'}:
            self.filtered('is_freight')._freight_sync_docs_note()
        # anything that changes the documents asked from the customer: the note follows (computed fields included)
        if vals.keys() & {'freight_customs_required', 'freight_customs_by', 'freight_import_customs_by',
                          'freight_direction', 'freight_mode', 'freight_is_hazardous', 'pickup_partner_id',
                          'partner_id', 'freight_leg_ids', 'move_ids'}:
            self._freight_resync_docs()
        if stage:
            freight = self.filtered('is_freight')
            if stage in ACTIVE_STAGES:
                freight.filtered(lambda p: p.state == 'draft' and p.move_ids).action_confirm()
            if stage == 'delivered':
                freight._freight_validate()
        if {'freight_pickup_mode', 'freight_delivery_mode', 'pickup_partner_id', 'partner_id', 'picking_type_id',
            'freight_customs_by', 'freight_customs_fee', 'freight_customs_fee_currency_id', 'freight_broker_id', 'freight_clearance_point',
            'freight_clearance_port_id', 'freight_clearance_name', 'freight_import_customs_by',
            'freight_import_customs_fee', 'freight_import_customs_fee_currency_id', 'freight_import_broker_id',
            'freight_import_clearance_point', 'freight_import_clearance_port_id'} & vals.keys():
            self._freight_sync_handling_surcharges()
        sync_triggers = {'freight_mode', 'freight_direction', 'pickup_partner_id', 'partner_id', 'owner_id', 'move_ids'}
        if sync_triggers & vals.keys():
            self._freight_sync_to_lead(changed_fields=vals.keys())
        reviewed_docs = {**CUSTOMER_DOCS, **{kind: TRACKING_DOCS[kind] for kind in CUSTOMS_REVIEWED}}
        changed_doc_kinds = [kind for kind, info in reviewed_docs.items() if info['file'] in vals]
        if changed_doc_kinds:
            checks = self.env['freight.document.check'].search([
                ('picking_id', 'in', self.ids),
                ('kind', 'in', changed_doc_kinds),
            ])
            if checks:
                checks.write({'state': 'pending', 'reason': False, 'user_id': False, 'date': False})
            # remember who uploaded each file: they cannot verify it themselves
            Check = self.env['freight.document.check'].sudo()
            for picking in self:
                for kind in changed_doc_kinds:
                    if not vals.get(reviewed_docs[kind]['file']):
                        continue
                    check = Check.search([('picking_id', '=', picking.id), ('kind', '=', kind)], limit=1)
                    if check:
                        check.uploaded_by_id = self.env.user
                    else:
                        Check.create({'picking_id': picking.id, 'kind': kind, 'uploaded_by_id': self.env.user.id})
        return res

    @api.model
    def _freight_partner_to_place(self, partner):
        """Return (label, place_dict) for syncing a shipment address back to a lead."""
        if not partner:
            return False, False
        parts = []
        for part in (partner.name, partner.city, partner.country_id.name):
            if part and part not in parts:
                parts.append(part)
        place = {
            'name': partner.name or '',
            'street': partner.street or '',
            'city': partner.city or '',
            'zip': partner.zip or '',
            'state': partner.state_id.name or '',
            'country_code': partner.country_id.code or '',
        }
        return ", ".join(parts) or False, place

    def _freight_format_cargo_html(self):
        """Build a concise HTML summary of non-cancelled cargo lines for the linked lead."""
        self.ensure_one()
        moves = self.move_ids.filtered(lambda m: m.state != 'cancel')
        if not moves:
            return False
        items = []
        for move in moves:
            qty = int(move.product_uom_qty) if move.product_uom_qty == int(move.product_uom_qty) else move.product_uom_qty
            unit = move.freight_package_type_id.name or move.uom_id.name or ''
            commodity = move.freight_commodity_id.name or move.product_id.display_name or ''
            label = f"{qty} {unit} {commodity}".strip() if unit else f"{qty} × {commodity}".strip()
            metrics = []
            if move.freight_weight:
                metrics.append(f"{move.freight_weight:g} kg")
            if move.freight_volume:
                metrics.append(f"{move.freight_volume:g} m³")
            detail = f" ({', '.join(metrics)})" if metrics else ""
            items.append(Markup("<li>%s%s</li>") % (label, detail))
        return Markup("<ul>%s</ul>") % Markup().join(items)

    def _freight_sync_to_lead(self, changed_fields=None, sync_cargo=False):
        """Push shipment updates back to the originating CRM lead."""
        fields_set = set(changed_fields or ())
        if 'move_ids' in fields_set:
            sync_cargo = True
        for picking in self.filtered(lambda p: p.is_freight and p.freight_lead_id):
            lead = picking.freight_lead_id.sudo()  # a system sync: the user may have no CRM rights
            lead_vals = {}
            if 'freight_mode' in fields_set and lead.freight_mode != picking.freight_mode:
                lead_vals['freight_mode'] = picking.freight_mode
            if 'freight_direction' in fields_set and lead.freight_direction != picking.freight_direction:
                lead_vals['freight_direction'] = picking.freight_direction
            if 'pickup_partner_id' in fields_set:
                label, place = self._freight_partner_to_place(picking.pickup_partner_id)
                if lead.freight_origin != label:
                    lead_vals['freight_origin'] = label
                if lead.freight_origin_place != place:
                    lead_vals['freight_origin_place'] = place
            if 'partner_id' in fields_set:
                label, place = self._freight_partner_to_place(picking.partner_id)
                if lead.freight_destination != label:
                    lead_vals['freight_destination'] = label
                if lead.freight_destination_place != place:
                    lead_vals['freight_destination_place'] = place
            if 'owner_id' in fields_set and picking.owner_id and lead.partner_id != picking.owner_id:
                lead_vals['partner_id'] = picking.owner_id.id
            if sync_cargo:
                cargo_html = picking._freight_format_cargo_html()
                if lead.freight_cargo != cargo_html:
                    lead_vals['freight_cargo'] = cargo_html
            if lead_vals:
                lead.with_context(freight_sync_from_shipment=True).write(lead_vals)

    def _freight_validate(self):
        """Validate the transfer when the cargo is delivered (date_done = delivered date)."""
        for picking in self.filtered(lambda p: p.state not in ('done', 'cancel')):
            if not picking.move_ids:
                continue
            if picking.state == 'draft':
                picking.action_confirm()
            for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
                # what really goes to the consignee (the warehouse module delivers what it received)
                move.quantity = move._freight_delivered_qty()
                move.picked = move.quantity > 0
            picking.with_context(skip_backorder=True, picking_ids_not_to_backorder=picking.ids,
                                 skip_sms=True, skip_sanity_check=False).button_validate()

    def _freight_check_cargo(self):
        """A shipment needs cargo before a carrier is booked or the load moves."""
        for picking in self:
            if not picking.move_ids.filtered(lambda m: m.state != 'cancel'):
                raise UserError(_("Add the cargo to %s first: a shipment without cargo lines cannot be booked or dispatched.",
                                  picking.name))

    def _freight_set_stage(self, stage):
        # with legs the stage follows them: the request moves the leg the cargo is on
        legged = self.filtered('freight_leg_ids')
        for picking in legged:
            picking._freight_current_leg().action_set_stage(stage)
        (self - legged).write({'freight_stage': stage})
        return True

    def action_freight_advance_leg(self):
        """Move the leg the cargo is on to its next stage."""
        self.ensure_one()
        leg = self._freight_current_leg()
        if not leg:
            raise UserError(_("This shipment has no legs."))
        return leg.action_advance()

    def action_freight_carrier_confirmed(self):
        """Mark the carrier confirmed."""
        return self._freight_set_stage('confirmed')

    def action_freight_picked_up(self):
        """Mark the cargo picked up (needs the customer's payment when they pay before shipping)."""
        return self._freight_set_stage('picked_up')

    def action_freight_in_transit(self):
        """Mark the cargo in transit."""
        return self._freight_set_stage('in_transit')

    def action_freight_out_for_delivery(self):
        """Mark the cargo out for delivery."""
        return self._freight_set_stage('out_for_delivery')

    def action_freight_delivered(self):
        """Mark the cargo delivered."""
        return self._freight_set_stage('delivered')

    def action_cancel(self):
        """Restrict freight shipment cancellation to pre-pickup stages."""
        for picking in self.filtered('is_freight'):
            if picking.freight_stage not in ('draft', 'quoting', 'booked', 'confirmed'):
                raise UserError(_("Shipments can only be cancelled before pickup."))
        return super().action_cancel()

    # ------------------------------------------------------------------
    # carrier quotes (purchase.order)
    # ------------------------------------------------------------------
    def action_freight_choose_carriers(self):
        """Open the carrier selection: who to ask for a quote (per leg for an intermodal shipment)."""
        self.ensure_one()
        return self.env['freight.quote.request.wizard']._open(self)

    def action_freight_request_quotes(self):
        """Create one RFQ per eligible freight carrier not asked yet (per leg for an intermodal shipment)."""
        self.ensure_one()
        if self.freight_leg_ids:
            # every leg that is not booked yet is priced on its own
            orders = self.env['purchase.order']
            for leg in self.freight_leg_ids.filtered(lambda line: not line.booked_quote_id):
                orders |= self._freight_request_quotes(leg)
            # ... and a carrier may also take the whole journey: one price for every leg
            if not self.freight_fully_booked:
                orders |= self._freight_request_quotes()
            if not orders:
                raise UserError(_("No eligible carrier is left to ask on any open leg. "
                                  "Use Choose Carriers to pick others, or add carriers under Freight › Carriers."))
            return self.action_freight_view_quotes()
        if not self._freight_request_quotes():
            raise UserError(_("No eligible carrier is left to ask. "
                              "Use Choose Carriers to pick others, or add carriers under Freight › Carriers."))
        return self.action_freight_view_quotes()

    def _freight_quote_countries(self, leg=None):
        """(origin, destination) countries a quote request covers; empty when not known."""
        self.ensure_one()
        origin, dest = self.pickup_partner_id.country_id, self.partner_id.country_id
        if not leg:
            return origin, dest
        legs = self.freight_leg_ids
        leg_origin = leg.origin_id.country_id or (origin if leg == legs[:1] else self.env['res.country'])
        leg_dest = leg.dest_id.country_id or (dest if leg == legs[-1:] else self.env['res.country'])
        return leg_origin, leg_dest

    def freight_dg_lines_text(self):
        """One readable line per dangerous cargo line, for the carrier: UN number, name, class, group, weight."""
        self.ensure_one()
        texts = []
        for line in self._freight_cargo_moves().filtered(lambda m: m.freight_cargo_type == 'dangerous'):
            parts = [line._freight_dg_label()]
            if line.freight_hazard_class:
                parts.append(_("class %s", line.freight_hazard_class))
            if line.freight_subsidiary_risk_class:
                parts.append(_("subsidiary risk %s", line.freight_subsidiary_risk_class))
            if line.freight_packing_group:
                parts.append(_("packing group %s", line.freight_packing_group))
            if line.freight_flash_point:
                parts.append(_("flash point %.1f °C", line.freight_flash_point))
            if line.freight_is_limited_quantity:
                parts.append(_("limited quantity"))
            if line.freight_is_excepted_quantity:
                parts.append(_("excepted quantity"))
            parts.append(f"{line.freight_weight:g} kg")
            texts.append(" · ".join(parts))
        return texts

    def freight_normal_lines_text(self):
        """One readable line per normal cargo line: name and weight."""
        self.ensure_one()
        return [f"{line.product_id.display_name} {line.freight_weight:g} kg"
                for line in self._freight_cargo_moves().filtered(lambda m: m.freight_cargo_type != 'dangerous')]

    def _freight_dg_requirements(self, modes):
        """What a carrier must be approved for to carry this shipment's dangerous goods; ``None`` for normal cargo."""
        self.ensure_one()
        lines = self._freight_cargo_moves().filtered(lambda m: m.freight_cargo_type == 'dangerous')
        if not lines:
            return None
        classes = {main_hazard_class(line.freight_hazard_class) for line in lines} - {''}
        return {'classes': classes, 'modes': set(modes)}

    def _freight_carrier_candidates(self, leg=None, through=None):
        """Every freight carrier assessed for a quote request on the shipment (or one of its legs).

        Preferred carriers come first, then the eligible ones, then by rating. Each item:
        ``carrier``, ``eligible``, ``locked`` (no dangerous goods approval), ``asked`` (already has a live
        request), ``preferred``, ``reasons`` and ``warnings``.
        """
        self.ensure_one()
        leg = leg or self.env['freight.leg']
        if through is None:
            through = not leg and bool(self.freight_leg_ids)
        if leg:
            modes = {leg.mode}
        elif through:
            modes = set(self.freight_leg_ids.mapped('mode'))
        else:
            modes = {self.freight_mode}
        origin, dest = self._freight_quote_countries(leg)
        dg = self._freight_dg_requirements(modes)
        asked = self.freight_quote_ids.filtered(lambda q: q.state != 'cancel' and q.freight_leg_id == leg).partner_id
        Partner = self.env['res.partner']
        min_rating = Partner._freight_min_rating()
        items = []
        for carrier in Partner.search([('is_freight_carrier', '=', True)]):
            item = carrier._freight_carrier_assessment(
                modes, origin, dest, through=through, min_rating=min_rating, dg=dg)
            item.update(carrier=carrier, asked=carrier in asked, preferred=carrier.freight_preferred)
            items.append(item)
        items.sort(key=lambda i: (not i['preferred'], not i['eligible'], -i['carrier'].freight_rating,
                                  i['carrier'].name or ''))
        return items

    def _freight_check_coverage(self, carriers, leg=None, through=None):
        """Raise a UserError naming each carrier that does not cover the shipment (or leg) route, and why."""
        self.ensure_one()
        leg = leg or self.env['freight.leg']
        if through is None:
            through = not leg and bool(self.freight_leg_ids)
        modes = {leg.mode} if leg else set(self.freight_leg_ids.mapped('mode')) if through else {self.freight_mode}
        origin, dest = self._freight_quote_countries(leg)
        problems = []
        for carrier in carriers:
            reasons = carrier._freight_coverage_reasons(modes, origin, dest, through=through)
            if reasons:
                problems.append(_("%(carrier)s: %(reasons)s", carrier=carrier.name, reasons="; ".join(reasons)))
        if problems:
            raise UserError(_("These carriers cannot be used for this route:\n%s", "\n".join(problems)))

    def _freight_request_quotes(self, leg=None, carriers=None, overrides=None):
        """RFQs for the shipment or one of its legs; returns the orders created.

        Without ``carriers`` it asks every eligible carrier not asked yet. With ``carriers`` it asks
        exactly those (any carrier the user picked), still skipping the ones already asked. A carrier
        without dangerous goods approval is only asked when it is in ``overrides``, which needs a dangerous goods manager.
        """
        self.ensure_one()
        leg = leg or self.env['freight.leg']
        candidates = {c['carrier'].id: c for c in self._freight_carrier_candidates(leg)}
        if carriers is None:
            carriers = self.env['res.partner'].browse(
                [cid for cid, c in candidates.items() if c['eligible'] and not c['asked']])
        else:
            carriers = carriers.filtered(lambda c: c.id in candidates and not candidates[c.id]['asked'])
            self._freight_check_coverage(carriers, leg)
            no_mode = carriers.filtered(lambda c: candidates[c.id]['no_mode'])
            if no_mode:
                raise UserError(_("%s has no transport mode. Set the modes it serves on the carrier first.",
                                  ", ".join(no_mode.mapped('name'))))
            overrides = overrides or self.env['res.partner']
            locked = carriers.filtered(lambda c: candidates[c.id]['locked'])
            if locked - overrides:
                raise UserError(_("%s cannot be asked without an override (not approved for the dangerous goods).",
                                  ", ".join((locked - overrides).mapped('name'))))
            if locked and not (self.env.su or self.env.user.has_group(DG_MANAGER_GROUP)):
                raise AccessError(_("Only a Dangerous Goods Manager can override a carrier's dangerous goods approval."))
            if locked:
                self.message_post(body=_("Override: quotes requested from %s despite the missing dangerous goods "
                                         "approval.", ", ".join(locked.mapped('name'))))
        if not carriers:
            return self.env['purchase.order']
        PurchaseOrder = self.env['purchase.order']
        orders = PurchaseOrder.create([PurchaseOrder._freight_quote_values(self, carrier, leg) for carrier in carriers])
        # each carrier gets a link to its request in the carrier portal
        orders._freight_notify_carrier('freight_management_system.mail_template_freight_quote_request')
        if leg:
            if leg.stage == 'draft':
                leg.stage = 'quoting'
        elif self.freight_leg_ids:
            # a whole-shipment quote: the legs move on when one is asked
            self.freight_leg_ids.filtered(lambda line: line.stage == 'draft').write({'stage': 'quoting'})
        elif self.freight_stage == 'draft':
            self.freight_stage = 'quoting'
        return orders

    def _freight_options(self):
        """The ways to carry an intermodal shipment, with their cost and margin.

        - ``through``: one carrier takes every leg (its cheapest quote without a leg);
        - ``legs``: each leg goes to its own carrier (the cheapest priced quote of every leg).

        An option is ``complete`` when it covers the whole journey. The margin is the customer
        price minus the cost, known once there is a customer quotation. ``best`` marks the
        complete option that costs least (so the one that leaves the most margin)."""
        self.ensure_one()
        legs = self.freight_leg_ids
        if not legs:
            return []

        def pick(quotes):
            """The booked quote, else the cheapest priced open quote of the group."""
            booked = quotes.filtered(lambda q: q.state == 'purchase')
            return booked[:1] or quotes.filtered(lambda q: q.state in ('draft', 'sent') and q.amount_untaxed > 0).sorted(
                lambda q: (q.freight_amount_company, q.freight_transit_days or 999))[:1]

        options = []
        through_quotes = self.freight_quote_ids.filtered(lambda q: not q.freight_leg_id)
        leg_booked = legs.quote_ids.filtered(lambda q: q.state == 'purchase')
        through_booked = through_quotes.filtered(lambda q: q.state == 'purchase')
        through = pick(through_quotes)
        if through and not leg_booked:
            options.append({'kind': 'through', 'quotes': through, 'cost': through.freight_amount_company,
                            'complete': True, 'booked': bool(through_booked),
                            'transit': through.freight_transit_days})
        picks, missing = self.env['purchase.order'], 0
        if not through_booked:
            for leg in legs:
                quote = pick(leg.quote_ids)
                if quote:
                    picks |= quote
                else:
                    missing += 1
            if picks:
                options.append({'kind': 'legs', 'quotes': picks, 'cost': sum(picks.mapped('freight_amount_company')),
                                'complete': not missing, 'missing': missing,
                                'booked': all(q.state == 'purchase' for q in picks) and not missing,
                                'transit': sum(picks.mapped('freight_transit_days'))})
        for option in options:
            chosen = self._freight_selected_quotes()
            option['selected'] = bool(chosen) and chosen == option['quotes']
            option['margin'] = self.freight_price - option['cost'] if self.freight_price else False
        complete = [o for o in options if o['complete']]
        best = min(complete, key=lambda o: o['cost'], default=None)
        for option in options:
            option['best'] = option is best
        return options

    def action_freight_book_option(self, kind=None):
        """Take an option of ``_freight_options``: the given one, else the best (lowest cost, most margin).

        Before the customer accepts the quotation the option is only *selected*: it becomes the carrier cost
        behind the customer's price and no carrier is confirmed. Once the customer accepted, it is booked."""
        self.ensure_one()
        options = self._freight_options()
        option = next((o for o in options if o['kind'] == kind), None) if kind else next(
            (o for o in options if o['best']), None)
        if not option:
            raise UserError(_("There is no complete offer to select yet: price the whole shipment, or every leg."))
        if not option['complete']:
            raise UserError(_("%s leg(s) have no price yet, so offering leg by leg is not possible.", option['missing']))
        open_quotes = option['quotes'].filtered(lambda q: q.state in ('draft', 'sent'))
        if self._freight_accepted() or self.freight_book_override:
            for quote in open_quotes:
                quote.action_freight_book()
        else:
            for quote in option['quotes']:
                quote.action_freight_select()
        return self.action_freight_open()

    def action_freight_view_quotes(self):
        """Open the carrier quotes of this shipment."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Quotes · %s", self.freight_route or self.name),
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'views': [(self.env.ref('freight_management_system.view_freight_quote_list').id, 'list'), (False, 'form')],
            'domain': [('freight_shipment_id', '=', self.id)],
            'context': {'default_freight_shipment_id': self.id, 'create': True},
        }

    # ------------------------------------------------------------------
    # customer side (sale.order / account.move)
    # ------------------------------------------------------------------
    def _freight_selected_quotes(self):
        """The carrier quotes behind the customer's price: the selected one (or one per leg); a booked quote
        counts as selected."""
        self.ensure_one()
        picking = self.sudo()
        if picking.freight_selected_quote_id:
            return picking.freight_selected_quote_id
        if picking.freight_leg_ids:
            quotes = self.env['purchase.order']
            for leg in picking.freight_leg_ids:
                quotes |= leg.selected_quote_id or leg.booked_quote_id
            return quotes
        return picking.freight_booked_quote_id

    def _freight_selected_cost(self):
        """What the selected quotes cost us, in the company currency."""
        self.ensure_one()
        return sum(self._freight_selected_quotes().sudo().mapped('freight_amount_company'))

    def _freight_line_haul_price(self, quote_currency=None):
        """The line-haul price of the customer quotation: the selected carrier cost plus the margin set on it."""
        self.ensure_one()
        quote_currency = quote_currency or self.freight_budget_currency_id or self.company_id.currency_id
        line_haul = self.env.ref('freight_management_system.product_charge_line_haul')
        cost = self._freight_selected_cost()
        today = fields.Date.context_today(self)
        return (self.company_id.currency_id._convert(cost, quote_currency, self.company_id, today)
                if cost else line_haul.lst_price) + self._freight_selected_margin()

    def _freight_refresh_quote_price(self, previous=None):
        """After another carrier quote is selected, the draft customer quotation follows its price.

        A price the user typed by hand stays: only a line still at the price of the previously selected quote
        (``previous``, as ``_freight_line_haul_price`` gave it before the change) or at the product's list
        price is updated."""
        line_haul = self.env.ref('freight_management_system.product_charge_line_haul')
        for picking in self.filtered(lambda p: p.freight_fully_selected):
            order = picking.sudo().freight_sale_id
            if not order or order.state not in ('draft', 'sent'):
                continue
            line = order.order_line.filtered(lambda rec: rec.product_id == line_haul)[:1]
            if not line:
                continue
            rounding = order.currency_id.rounding or 0.01
            untouched = [0.0, line_haul.lst_price] + ([previous] if previous is not None else [])
            if any(abs(line.price_unit - value) < rounding for value in untouched):
                line.price_unit = picking._freight_line_haul_price(order.currency_id)

    def _freight_auto_quote(self):
        """Selecting the last carrier rate quotes the customer straight away: selected cost + margin + surcharges.

        It never blocks the selection: when the quotation cannot be made yet (cargo awaiting dangerous-goods
        approval, a missing exchange rate...), the reason is posted on the shipment and the "Quote the customer"
        button stays available."""
        self.ensure_one()
        if self.freight_sale_id or not self.freight_fully_selected or not self.owner_id:
            return False
        try:
            with self.env.cr.savepoint():
                self.action_freight_create_customer_quote()
        except UserError as error:
            self.message_post(body=_("The customer quotation was not created automatically: %s", error.args[0]),
                              subtype_xmlid='mail.mt_note')
            return False
        return True

    def action_freight_create_customer_quote(self):
        """Quote the customer once a carrier rate is selected: the price starts from the selected carrier cost.

        Nothing is confirmed with the carrier here: that happens when the customer accepts the quotation."""
        self.ensure_one()
        if self.freight_sale_id:
            return self.action_freight_view_sale()
        if not self.owner_id:
            raise UserError(_("Set the customer of the shipment first."))
        if not self.freight_fully_selected:
            if self.freight_leg_ids:
                raise UserError(_("Select a carrier rate on every leg first: the customer gets one quotation for the "
                                  "whole shipment, built from the cost of all legs."))
            raise UserError(_("Select a carrier rate first: the customer quotation starts from the carrier's price."))
        line_haul = self.env.ref('freight_management_system.product_charge_line_haul')
        quote_currency = self.freight_budget_currency_id or self.company_id.currency_id
        missing = [c.name for c in (quote_currency | self._freight_selected_quotes().sudo().currency_id
                                    | self.freight_customs_cost_currency_id)
                   if self._freight_rate_missing(c, self.company_id)]
        if missing:
            raise UserError(_("There is no exchange rate for %s. Add it in Accounting > Configuration > Currencies "
                              "first: the quotation converts every price into the customer's currency.", ", ".join(missing)))
        pricelist = self._freight_pricelist_for(quote_currency)
        today = fields.Date.context_today(self)
        order = self.env['sale.order'].create({
            'partner_id': self.owner_id.id,
            'origin': self.name,
            **({'pricelist_id': pricelist.id} if pricelist else {}),
            'opportunity_id': self.freight_lead_id.id,
            'order_line': [fields.Command.create({
                'product_id': line_haul.id,
                'name': f"{line_haul.name} · {self.freight_route or ''} ({dict(FREIGHT_MODES).get(self.freight_mode, '')})",
                'product_uom_qty': 1,
                # what the selected carrier charges, plus the margin set on its quote (the user can still change it)
                'price_unit': self._freight_line_haul_price(quote_currency),
            })],
        })
        # the shipment's surcharges (fuel, customs, planned storage...) come along as their own lines
        if order.currency_id != quote_currency:
            order.currency_id = quote_currency
        order.order_line = [fields.Command.create({
            'product_id': surcharge.product_id.id,
            'name': surcharge.name or surcharge.product_id.display_name,
            'product_uom_qty': 1,
            'price_unit': surcharge.currency_id._convert(surcharge.amount, order.currency_id, order.company_id, today),
        }) for surcharge in self.freight_surcharge_ids]
        order.note = (order.note or '') + (f"\n{self._freight_payment_label()}")
        if 'prepayment_percent' in order._fields:
            order.prepayment_percent = {'now': 1.0, 'partial': min(max(self.freight_advance_percent, 0.0), 100.0) / 100.0,
                                        'delivery': 0.0}[self.freight_payment_option]
        self.freight_sale_id = order
        self._freight_lock_cargo()
        self._freight_lock_route()
        self._freight_sync_docs_note()
        return self.action_freight_view_sale()

    def _freight_pricelist_for(self, currency):
        """The customer's pricelist when it is in ``currency``, else any public pricelist in it."""
        self.ensure_one()
        own = self.owner_id.property_product_pricelist
        if own and own.currency_id == currency:
            return own
        return self.env['product.pricelist'].search([('currency_id', '=', currency.id)], limit=1)

    def action_freight_set_quote_currency(self, currency_id):
        """Show the customer quotation in another currency (the customer's own, USD...): the prices are
        converted at today's rate, and what was typed on the lines stays proportionate."""
        self.ensure_one()
        currency = self.env['res.currency'].browse(int(currency_id)).exists()
        if not currency:
            raise UserError(_("Choose a currency."))
        order = self.freight_sale_id
        if order and order.state not in ('draft', 'sent'):
            raise UserError(_("The customer already confirmed the quotation: its currency can no longer change."))
        old = self.freight_budget_currency_id or self.company_id.currency_id
        if currency == old:
            return self.id
        if self._freight_rate_missing(currency, self.company_id) or self._freight_rate_missing(old, self.company_id):
            raise UserError(_("There is no exchange rate for %s. Add it in Accounting > Configuration > Currencies first.",
                              (currency if self._freight_rate_missing(currency, self.company_id) else old).name))
        today = fields.Date.context_today(self)

        def convert(amount):
            """An amount of the old quotation currency in the new one, at today's rate."""
            return old._convert(amount, currency, self.company_id, today)

        vals = {'freight_budget_currency_id': currency.id}
        # surcharges and margins keep the currency they were typed in: only the sum is shown in the new one
        self.write(vals)
        if order:
            pricelist = self._freight_pricelist_for(currency)
            ratio_lines = [(line, convert(line.price_unit)) for line in order.order_line if not line.display_type]
            order.write({'currency_id': currency.id, **({'pricelist_id': pricelist.id} if pricelist else {})})
            for line, price in ratio_lines:
                line.price_unit = price
        self.message_post(body=_("Quotation currency changed from %s to %s.", old.name, currency.name))
        return self.id

    def _freight_selected_margin(self):
        """The margin entered on the selected carrier quote(s), in the customer order's currency."""
        self.ensure_one()
        currency = self.freight_budget_currency_id or self.currency_id
        total = 0.0
        for quote in self._freight_selected_quotes().sudo():
            if quote.freight_quote_margin:
                margin_currency = quote.freight_quote_margin_currency_id or currency
                total += margin_currency._convert(quote.freight_quote_margin, currency, self.company_id,
                                                  fields.Date.context_today(self))
        return total

    def _freight_booked_margin(self):
        """Old name of ``_freight_selected_margin`` (a booked quote counts as selected)."""
        return self._freight_selected_margin()

    def action_freight_send_customer_quote(self):
        """E-mail the customer quotation (Odoo's standard send wizard)."""
        self.ensure_one()
        if self._freight_required_customer_kinds() and not self.freight_docs_due_date:
            raise UserError(_("Set the Documents Due By date before sending the quotation to the customer."))
        if not self.freight_sale_id:
            self.action_freight_create_customer_quote()
        self._freight_sync_docs_note()
        return self.freight_sale_id.action_quotation_send()

    def _freight_book_selected(self):
        """Book the carrier quote(s) selected for the customer, once their order is confirmed.

        When booking fails (a carrier that cannot take the cargo, a missing paper...) the order stays confirmed
        and a note on the shipment says what to do."""
        for picking in self.filtered('is_freight'):
            for quote in picking._freight_selected_quotes().sudo().filtered(lambda q: q.state in ('draft', 'sent')):
                try:
                    with self.env.cr.savepoint():
                        quote.action_freight_book()
                except UserError as error:
                    picking.message_post(body=_(
                        "The customer accepted the quotation, but the carrier %(carrier)s could not be booked "
                        "automatically: %(error)s Fix it and book the carrier by hand.",
                        carrier=quote.partner_id.name, error=error.args[0] if error.args else ''),
                        subtype_xmlid='mail.mt_note')

    def action_freight_customer_accepted(self):
        """The customer agreed to the quotation: confirm the customer order."""
        for picking in self:
            if not picking.freight_sale_id:
                raise UserError(_("Create the customer quotation first."))
            if picking.freight_sale_id.state in ('draft', 'sent'):
                # confirming the order also books the selected carrier quote(s) (see sale.order.action_confirm)
                picking.freight_sale_id.action_confirm()
        return True

    def action_freight_view_sale(self):
        """Open the customer quotation or order."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'res_id': self.freight_sale_id.id,
        }

    def _freight_salesperson_bills(self):
        """A salesperson may start the draft invoice of their own shipment (a Team Lead of any shipment)."""
        user = self.env.user
        return user.has_group(GROUP_BOOKING) and (self.user_id == user or user.has_group(GROUP_TEAM_LEAD))

    def action_freight_create_invoice(self):
        """Billing unlocks when the customer's invoicing policy allows it (booking, pickup or delivery)."""
        self.ensure_one()
        self.check_access('read')  # not even the blocker's message of a shipment the user may not see
        if not self.env.su and (self.env.user.has_group(GROUP_ACCOUNTS) or self._freight_salesperson_bills()):
            # Accounts bill a shipment they otherwise only read; a salesperson only makes the DRAFT invoice of a
            # shipment they own (posting and paying stay with Accounts: the method never posts)
            return self.sudo().action_freight_create_invoice()
        blocker = self._freight_invoice_blocker()
        if blocker:
            raise UserError(blocker)
        order = self.freight_sale_id
        if not order or order.state not in ('sale', 'done'):
            # the invoice never accepts the quotation for the customer
            raise UserError(_("The customer has not accepted the quotation yet: confirm it first."))
        kind = self._freight_invoice_kind()
        if kind == 'advance':
            wizard = self.env['sale.advance.payment.inv'].with_context(
                active_model='sale.order', active_ids=order.ids).create({
                    'advance_payment_method': 'percentage',
                    'amount': self.freight_advance_percent,
                    'sale_order_ids': [fields.Command.set(order.ids)],
                })
            invoices = wizard._create_invoices(order)
        else:
            invoices = order._create_invoices(final=True)
        invoices.freight_shipment_id = self
        return self._freight_open_moves(invoices, 'out_invoice')

    def action_freight_view_invoices(self):
        """Open the customer invoices of this shipment."""
        self.ensure_one()
        moves = self.freight_invoice_ids.filtered(lambda m: m.move_type in ('out_invoice', 'out_refund'))
        return self._freight_open_moves(moves, 'out_invoice')

    def action_freight_view_bills(self):
        """Open the carrier and broker bills of this shipment."""
        self.ensure_one()
        moves = self.freight_invoice_ids.filtered(lambda m: m.move_type in ('in_invoice', 'in_refund'))
        return self._freight_open_moves(moves, 'in_invoice')

    def _freight_open_moves(self, moves, move_type):
        action = {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'name': _("Invoices") if move_type == 'out_invoice' else _("Carrier Bills"),
            'domain': [('id', 'in', moves.ids)],
            'context': {'default_move_type': move_type, 'default_freight_shipment_id': self.id},
            'view_mode': 'list,form',
        }
        if len(moves) == 1:
            action.update(view_mode='form', res_id=moves.id)
        return action

    def action_freight_view_lead(self):
        """Open the lead this shipment came from."""
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'crm.lead',
                'view_mode': 'form', 'res_id': self.freight_lead_id.id}

    def action_freight_open(self):
        """Open this shipment's form."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'views': [(self.env.ref('freight_management_system.view_freight_shipment_form').id, 'form')],
            'res_id': self.id,
            'context': {'freight_shipment': True},
        }
