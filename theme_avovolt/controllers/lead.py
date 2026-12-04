# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
"""Public lead intake for Avovolt booking and membership requests."""

import re
from datetime import date

# pylint: disable=import-error
from odoo import http
from odoo.http import request


MEMBERSHIP_PLANS = {
    "essential": ("Essential", 24, 0, 0),
    "avolt": ("Avolt", 18, 499, 4990),
    "prime": ("Avolt Prime", 14, 1299, 12990),
}


def _clean_values(values, limits):
    """Return bounded, whitespace-normalized string values."""
    return {
        key: " ".join(values.get(key, "").split())[:limit]
        if isinstance(values.get(key, ""), str) else ""
        for key, limit in limits.items()
    }


def _contact_details(values):
    """Validate and normalize the shared contact fields."""
    contact = _clean_values(values, {"name": 120, "phone": 20, "email": 254})
    valid = (
        len(contact["name"]) >= 2
        and re.fullmatch(r"[6-9]\d{9}", contact["phone"])
        and re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]{2,}", contact["email"])
    )
    return contact if valid else None


def _valid_booking(booking, amounts):
    """Check normalized booking fields and the preview estimate."""
    valid_location = all(
        booking[key]
        for key in (
            "station", "station_id", "city", "area", "connector",
            "connector_kind", "reference",
        )
    )
    valid_schedule = (
        bool(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", booking["time"]))
        and amounts["duration"] in {30, 45, 60, 90, 120, 180, 240}
    )
    valid_amounts = all((
        0 <= amounts["total"] <= 100000,
        0 <= amounts["kwh"] <= 10000,
        0 <= amounts["rate"] <= 1000,
        0 <= amounts["fee"] <= 10000,
        0 < amounts["connector_kw"] <= 1000,
    ))
    valid_total = (
        abs(amounts["kwh"] * amounts["rate"] + amounts["fee"] - amounts["total"]) <= 0.05
    )
    try:
        date.fromisoformat(booking["arrival"])
    except ValueError:
        return False
    return valid_location and valid_schedule and valid_amounts and valid_total


def _booking_lead_details(values):
    """Validate booking data and format it for the CRM lead."""
    booking = _clean_values(values, {
        "station": 160, "station_id": 40, "city": 100, "area": 160, "pin": 12,
        "arrival": 10, "time": 5, "connector": 80, "connector_kind": 80,
        "vehicle": 120, "reference": 30,
    })
    try:
        amounts = {
            "duration": int(values.get("duration")),
            "total": float(values.get("estimated_total")),
            "kwh": float(values.get("estimated_kwh")),
            "rate": float(values.get("energy_rate")),
            "fee": float(values.get("booking_fee")),
            "connector_kw": float(values.get("connector_kw")),
        }
    except (TypeError, ValueError):
        return None
    if not _valid_booking(booking, amounts):
        return None

    location = f"{booking['area']}, {booking['city']}"
    if booking["pin"]:
        location = f"{location} {booking['pin']}"
    title = f"AvoVolt charging request · {booking['station']} · {booking['reference']}"
    details = [
        "Request type: Charging spot booking",
        f"Reference: {booking['reference']}",
        f"Station: {booking['station']} ({booking['station_id']})",
        f"Location: {location}",
        f"Arrival: {booking['arrival']} at {booking['time']}",
        f"Duration: {amounts['duration']} minutes",
        f"Connector: {booking['connector']} · {booking['connector_kind']} · "
        f"{amounts['connector_kw']:g} kW",
        f"Energy estimate: {amounts['kwh']:g} kWh at ₹{amounts['rate']:g}/kWh",
        f"Booking fee: ₹{amounts['fee']:.2f}",
        f"Estimated total: ₹{amounts['total']:.2f} (preview estimate)",
        f"Vehicle: {booking['vehicle'] or 'Not provided'}",
        "This is a booking request only; no station slot is reserved "
        "and no payment is collected.",
    ]
    return title, details


def _membership_lead_details(values):
    """Validate membership selections and format them for the CRM lead."""
    membership = _clean_values(values, {"plan": 20, "billing": 20, "vehicle": 120})
    if membership["plan"] not in MEMBERSHIP_PLANS:
        return None
    if membership["billing"] not in {"Monthly", "Yearly"}:
        return None

    plan, rate, monthly_fee, yearly_fee = MEMBERSHIP_PLANS[membership["plan"]]
    fee = yearly_fee if membership["billing"] == "Yearly" else monthly_fee
    title = f"AvoVolt membership request · {plan}"
    details = [
        "Request type: Membership",
        f"Plan: {plan}",
        f"Billing: {membership['billing']}",
        f"Membership fee: ₹{fee:.2f}",
        f"Charging rate: ₹{rate:.2f}/kWh",
        f"Vehicle: {membership['vehicle'] or 'Not provided'}",
        "This is a membership request only; no membership is activated "
        "and no payment is collected.",
    ]
    return title, details


def create_lead_from_values(env, values):
    """Validate a public request and store it as a CRM lead.

    Kept separate from the route so it can run on any environment.
    """
    if not isinstance(values, dict):
        return {"success": False, "error": "Invalid request."}

    contact = _contact_details(values)
    if not contact:
        return {"success": False, "error": "Please provide valid contact details."}

    kind = values.get("kind")
    details = _booking_lead_details(values) if kind == "booking" else None
    if kind == "membership":
        details = _membership_lead_details(values)
    if not details:
        return {"success": False, "error": "Please review the request details."}

    title, description = details
    lead = env["crm.lead"].sudo().create({
        "name": title,
        "type": "lead",
        "contact_name": contact["name"],
        "phone": contact["phone"],
        "email_from": contact["email"],
        "description": "\n".join(
            description + [
                f"Contact name: {contact['name']}",
                f"Phone: {contact['phone']}",
                f"Email: {contact['email']}",
            ]
        ),
    })
    return {"success": bool(lead)}


class AvovoltLeadController(http.Controller):  # pylint: disable=too-few-public-methods
    """Turn website booking and membership requests into CRM leads."""

    @http.route(
        "/avovolt/lead",
        type="jsonrpc",
        auth="public",
        methods=["POST"],
        website=True,
    )
    def create_lead(self, values=None):
        """Create a CRM lead from a public booking or membership request."""
        return create_lead_from_values(request.env, values)