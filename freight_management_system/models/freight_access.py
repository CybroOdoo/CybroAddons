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
from odoo import _
from odoo.exceptions import AccessError

GROUP_BOOKING = 'sales_team.group_sale_salesman'
GROUP_TEAM_LEAD = 'sales_team.group_sale_salesman_all_leads'
GROUP_HEAD = 'sales_team.group_sale_manager'
GROUP_DOCUMENTATION = 'stock.group_stock_user'
GROUP_STOCK_MANAGER = 'stock.group_stock_manager'
GROUP_PURCHASE = 'purchase.group_purchase_user'
GROUP_ACCOUNTS = 'account.group_account_invoice'
GROUP_DG_VERIFIER = 'freight_management_system.group_freight_dg_manager'
GROUP_CUSTOMS_VERIFIER = GROUP_DG_VERIFIER  # one Document Verifier group does both

# Only the Document Verifier group verifies a document, whatever the kind and whatever other groups the user has
# (the system administrator is the one exception, see ``_freight_check_can_verify``)
DOC_VERIFIER_GROUP = {
    kind: GROUP_DG_VERIFIER
    for kind in ('ci', 'pl', 'ti', 'ei', 'ew', 'lr', 'bol', 'awb', 'pod', 'customs', 'customs_import', 'dgd', 'dgun', 'dgpack')
}


def has_group(env, xmlid):
    """Whether the current user is in the group (the superuser always is, for the system's own writes)."""
    return env.su or env.user.has_group(xmlid)


def require_group(env, xmlid, message):
    """Raise an AccessError with ``message`` unless the current user is in the group (or above it)."""
    if not has_group(env, xmlid):
        raise AccessError(message)


def can_maintain_dg(env):
    """DG classes, UN numbers and the DG details of a commodity: the Document Verifier and the Head."""
    return has_group(env, GROUP_DG_VERIFIER) or has_group(env, GROUP_HEAD)


def can_maintain_carrier_dg(env):
    """A carrier's dangerous goods approval (licence, classes, modes): the salesperson who deals with the carrier,
    the Document Verifier and the Head."""
    return can_maintain_dg(env) or has_group(env, GROUP_BOOKING)


def can_maintain_customs(env):
    """HS codes and customs master data: the Document Verifier and the Head."""
    return has_group(env, GROUP_CUSTOMS_VERIFIER) or has_group(env, GROUP_HEAD)


def check_team_lead(env, what):
    """Approving a carrier, dispatching and overriding are for the Team Lead and above."""
    require_group(env, GROUP_TEAM_LEAD, _("Only a Team Lead can %s.", what))


def is_finance(env):
    """Cost, margin and profit are for Accounts only (the superuser reads them for the system's own work)."""
    return has_group(env, GROUP_ACCOUNTS)


def can_see_cost(env):
    """Carrier cost and the margin on a shipment: Accounts and the sales roles (who set the margin)."""
    return has_group(env, GROUP_ACCOUNTS) or has_group(env, GROUP_BOOKING)


def can_verify_any_document(env):
    """Whether the user may verify documents: a Document Verifier (or the system administrator)."""
    return has_group(env, GROUP_DG_VERIFIER) or env.user.has_group('base.group_system')


def check_stock_user(env, what):
    """The operational flow (booking the carrier, dispatching, moving the load) is the Stock Team's."""
    require_group(env, GROUP_DOCUMENTATION, _("Only the Stock Team can %s.", what))


def check_can_book(env):
    """Booking a carrier (confirming its quote) is for the Purchase team and the Stock Team."""
    if not (has_group(env, GROUP_PURCHASE) or has_group(env, GROUP_DOCUMENTATION)):
        raise AccessError(_("Only the Purchase or Stock team can book a carrier."))


def check_stock_manager(env, what):
    """Approving a shipment with the payment pending is for a Stock Manager."""
    require_group(env, GROUP_STOCK_MANAGER, _("Only a Stock Manager can %s.", what))


def secret(env, record, field_name):
    """The value of a cost or margin field for Accounts, zero for everybody else (the field itself is
    protected by its ``groups``, so reading it directly as a non-finance user is an access error)."""
    return record.sudo()[field_name] if can_see_cost(env) else 0.0


def secret_sum(env, records, field_name):
    """The total of a cost or margin field over the records, for Accounts only."""
    return sum(records.sudo().mapped(field_name)) if can_see_cost(env) else 0.0
