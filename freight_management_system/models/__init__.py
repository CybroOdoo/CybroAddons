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
from . import account_move
from . import crm_lead
from . import freight_book_override_wizard
from . import freight_cargo_lock
from . import freight_cargo_types
from . import freight_cargo_unlock
from . import freight_commodity
from . import freight_demo
from . import freight_dg_compliance
from . import freight_dg_rule
from . import freight_docs_late
from . import freight_document_check
from . import freight_document_reject_wizard
from . import freight_leg
from . import freight_options_page
from . import freight_port
from . import freight_prepay_override_wizard
from . import freight_replan_wizard
from . import freight_report
from . import freight_route_lock
from . import freight_surcharge
from . import freight_transport_mode
from . import purchase_order
from . import purchase_order_portal
from . import res_config_settings
from . import res_partner
from . import res_partner_places
from . import sale_order
from . import stock_move
from . import stock_picking
from . import stock_picking_console
from . import stock_picking_dashboard
from . import stock_picking_type

# the dangerous goods approval: loaded last, so its overrides wrap the ones above
from . import dg_approval_stock_move
from . import freight_dg_paper
from . import freight_dg_upload
from . import freight_dg_reject_wizard
from . import dg_approval_stock_picking
from . import dg_approval_purchase_order
from . import dg_approval_freight_leg
from . import dg_approval_stock_picking_console
from . import dg_approval_demo
