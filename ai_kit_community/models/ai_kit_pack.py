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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import statistics
from collections import Counter
from datetime import timedelta

from odoo import api, fields, models

from .ai_kit_toolbox import ToolError

MATCH_FIELDS = (
    ("email_normalized", "same e-mail address"),
    ("phone_sanitized", "same phone number"),
    ("vat", "same tax number"),
)
MAX_DUPLICATES = 10
MAX_DEALS = 30
OPEN_PAYMENT_STATES = ("not_paid", "partial")


class AiKitPack(models.AbstractModel):
    """Figures and checks of the business packs.

    Everything is computed by the ORM with the rights of the current user; the
    model only words the result. A method is usable while the app it reads from
    is installed, which callers check with ``model in env``.
    """

    _name = "ai.kit.pack"
    _description = "AI Kit Business Packs"

    # ------------------------------------------------------------------
    # Contacts and leads
    # ------------------------------------------------------------------

    @api.model
    def _find_duplicates(self, record, usable):
        """Records that look like ``record``: ``[{"id", "name", "reasons"}]``."""
        record.ensure_one()
        Model = record.browse()
        found = {}

        def remember(matches, reason):
            for match in matches:
                found.setdefault(match.id, {"id": match.id, "name": match.display_name, "reasons": []})
                found[match.id]["reasons"].append(reason)

        for name, reason in MATCH_FIELDS:
            if name in usable and usable[name].get("store") and record[name]:
                remember(Model.search([(name, "=", record[name]), ("id", "!=", record.id)], limit=MAX_DUPLICATES), reason)
        rec_name = Model._rec_name
        if rec_name and rec_name in usable and usable[rec_name].get("store") and record[rec_name]:
            remember(
                Model.search([(rec_name, "=ilike", record[rec_name]), ("id", "!=", record.id)], limit=MAX_DUPLICATES),
                "same name",
            )
        rows = sorted(found.values(), key=lambda row: -len(row["reasons"]))[:MAX_DUPLICATES]
        contacts = []
        if record._name != "res.partner" and "email_normalized" in usable and record["email_normalized"]:
            Partner = self.env["res.partner"]
            if Partner.has_access("read"):
                contacts = [
                    {"id": partner.id, "name": partner.display_name}
                    for partner in Partner.search([("email_normalized", "=", record["email_normalized"])], limit=5)
                ]
        return {"duplicates": rows, "existing_contacts": contacts}

    @api.model
    def _stalled_deals(self, days=14, only_mine=False):
        """Open opportunities nobody touched for ``days`` days and with nothing planned."""
        Lead = self.env["crm.lead"]
        days = min(max(int(days or 14), 1), 365)
        cutoff = fields.Datetime.now() - timedelta(days=days)
        domain = [
            ("type", "=", "opportunity"), ("won_status", "=", "pending"),
            ("write_date", "<", cutoff), ("activity_ids", "=", False),
        ]
        if only_mine:
            domain.append(("user_id", "=", self.env.uid))
        [(count, revenue)] = Lead._read_group(domain, aggregates=["__count", "expected_revenue:sum"])
        now = fields.Datetime.now()
        deals = [
            {
                "id": lead.id,
                "name": lead.name,
                "customer": lead.partner_id.display_name or lead.partner_name or "",
                "salesperson": lead.user_id.name or "",
                "stage": lead.stage_id.name or "",
                "expected_revenue": lead.expected_revenue,
                "days_without_update": (now - lead.write_date).days,
            }
            for lead in Lead.search(domain, order="expected_revenue desc, id", limit=MAX_DEALS)
        ]
        return {
            "days": days,
            "count": count,
            "expected_revenue_at_stake": revenue or 0.0,
            "currency": self.env.company.currency_id.name,
            "deals": deals,
        }

    # ------------------------------------------------------------------
    # Accounting
    # ------------------------------------------------------------------

    @api.model
    def _accounting_summary(self, date_from, date_to):
        """Invoicing figures of a period, in the company currency."""
        try:
            date_from = fields.Date.to_date(str(date_from)[:10])
            date_to = fields.Date.to_date(str(date_to)[:10])
        except ValueError:
            raise ToolError("Dates must be YYYY-MM-DD.") from None
        if not date_from or not date_to or date_from > date_to:
            raise ToolError("date_from must be on or before date_to.")
        Move = self.env["account.move"]
        today = fields.Date.context_today(self)
        posted = [("state", "=", "posted"), ("company_id", "in", self.env.companies.ids)]
        period = [*posted, ("invoice_date", ">=", date_from), ("invoice_date", "<=", date_to)]

        def totals(domain, field):
            [(count, amount)] = Move._read_group(domain, aggregates=["__count", f"{field}:sum"])
            return {"count": count, "amount": round(abs(amount or 0.0), 2)}

        sales = [("move_type", "in", ("out_invoice", "out_refund"))]
        purchases = [("move_type", "in", ("in_invoice", "in_refund"))]
        still_open = [("payment_state", "in", OPEN_PAYMENT_STATES)]
        late = [("invoice_date_due", "<", today)]
        best = Move._read_group(
            [*period, *sales], ["partner_id"], ["amount_untaxed_signed:sum"],
            order="amount_untaxed_signed:sum desc", limit=5,
        )
        return {
            "period": {"from": str(date_from), "to": str(date_to)},
            "currency": self.env.company.currency_id.name,
            "invoiced_untaxed": totals([*period, *sales], "amount_untaxed_signed"),
            "billed_by_vendors_untaxed": totals([*period, *purchases], "amount_untaxed_signed"),
            "customers_owe_now": totals([*posted, *sales, *still_open], "amount_residual_signed"),
            "customers_overdue_now": totals([*posted, *sales, *still_open, *late], "amount_residual_signed"),
            "owed_to_vendors_now": totals([*posted, *purchases, *still_open], "amount_residual_signed"),
            "best_customers": [
                {"customer": partner.display_name or "", "invoiced_untaxed": round(amount or 0.0, 2)}
                for partner, amount in best
            ],
        }

    @api.model
    def _overdue_invoices(self, limit=30):
        """Customer invoices past their due date, oldest first."""
        Move = self.env["account.move"]
        today = fields.Date.context_today(self)
        domain = [
            ("state", "=", "posted"), ("move_type", "=", "out_invoice"),
            ("payment_state", "in", OPEN_PAYMENT_STATES), ("invoice_date_due", "<", today),
            ("company_id", "in", self.env.companies.ids),
        ]
        [(count, amount)] = Move._read_group(domain, aggregates=["__count", "amount_residual_signed:sum"])
        return {
            "count": count,
            "amount_overdue": round(amount or 0.0, 2),
            "currency": self.env.company.currency_id.name,
            "invoices": [
                {
                    "id": move.id,
                    "number": move.name,
                    "customer": move.partner_id.display_name or "",
                    "due": str(move.invoice_date_due),
                    "days_late": (today - move.invoice_date_due).days,
                    "amount_due": move.amount_residual,
                    "currency": move.currency_id.name,
                }
                for move in Move.search(domain, order="invoice_date_due, id", limit=limit)
            ],
        }

    @api.model
    def _matching_orders(self, bill):
        """Purchase orders a vendor bill most likely belongs to."""
        if "purchase.order" not in self.env or not self.env["purchase.order"].has_access("read"):
            return []
        Order = self.env["purchase.order"]
        references = [value for value in (bill.invoice_origin, bill.ref) if value]
        if not references or not bill.partner_id:
            return []
        domain = [
            ("partner_id", "child_of", bill.partner_id.commercial_partner_id.id),
            "|", ("name", "in", references), ("partner_ref", "in", references),
        ]
        return [
            {"id": order.id, "number": order.name, "total": order.amount_total, "billing": order.invoice_status}
            for order in Order.search(domain, limit=5)
        ]

    @api.model
    def _check_bill(self, bill):
        """Warnings and suggestions for a vendor bill."""
        bill.ensure_one()
        if bill.move_type not in ("in_invoice", "in_refund", "in_receipt"):
            raise ToolError("This document is not a vendor bill.")
        Move = self.env["account.move"]
        Line = self.env["account.move.line"]
        flags = []
        vendor = bill.partner_id.commercial_partner_id
        same_vendor = [
            ("partner_id", "child_of", vendor.id), ("move_type", "=", bill.move_type),
            ("id", "!=", bill.id), ("state", "!=", "cancel"),
        ] if vendor else None
        duplicates = Move.browse()
        if same_vendor:
            if bill.ref:
                duplicates |= Move.search([*same_vendor, ("ref", "=ilike", bill.ref)], limit=5)
            if bill.invoice_date and bill.amount_total:
                duplicates |= Move.search([
                    *same_vendor, ("invoice_date", "=", bill.invoice_date), ("amount_total", "=", bill.amount_total),
                ], limit=5)
        if duplicates:
            flags.append(f"Possible duplicate of {', '.join(move.name or f'draft #{move.id}' for move in duplicates)}.")
        history = Move.search([*same_vendor, ("state", "=", "posted")], order="invoice_date desc, id desc", limit=24) if same_vendor else Move
        amounts = history.mapped("amount_total")
        if len(amounts) >= 4 and bill.amount_total:
            mean = statistics.fmean(amounts)
            deviation = statistics.pstdev(amounts)
            if bill.amount_total > mean + 3 * deviation and bill.amount_total > 1.5 * max(amounts):
                flags.append(
                    f"The amount ({bill.amount_total:.2f}) is far above this vendor's usual bills "
                    f"(average {mean:.2f}, highest {max(amounts):.2f})."
                )
        product_lines = bill.invoice_line_ids.filtered(lambda line: line.display_type == "product")
        untaxed = product_lines.filtered(lambda line: not line.tax_ids)
        history_lines = Line.search([
            ("move_id", "in", history.ids), ("display_type", "=", "product"),
        ], limit=200) if history else Line
        if untaxed and history_lines and sum(1 for line in history_lines if line.tax_ids) > len(history_lines) / 2:
            flags.append(f"{len(untaxed)} line(s) have no tax although this vendor's bills usually do.")
        today = fields.Date.context_today(self)
        if bill.invoice_date and bill.invoice_date > today:
            flags.append("The bill date is in the future.")
        if bill.invoice_date and bill.invoice_date_due and bill.invoice_date_due < bill.invoice_date:
            flags.append("The due date is before the bill date.")
        if not bill.ref:
            flags.append("The vendor reference is empty, so duplicates are harder to catch.")
        accounts = Counter(history_lines.mapped("account_id"))
        taxes = Counter(tax for line in history_lines for tax in line.tax_ids)
        return {
            "bill": {"id": bill.id, "number": bill.name or "", "vendor": vendor.display_name or "", "total": bill.amount_total},
            "warnings": flags,
            "purchase_orders": self._matching_orders(bill),
            "usual_accounts": [
                {"id": account.id, "name": account.display_name, "lines": count}
                for account, count in accounts.most_common(3)
            ],
            "usual_taxes": [{"id": tax.id, "name": tax.display_name, "lines": count} for tax, count in taxes.most_common(3)],
            "lines": [
                {
                    "id": line.id, "label": line.name or "", "account": line.account_id.display_name or "",
                    "taxes": line.tax_ids.mapped("display_name"),
                }
                for line in product_lines[:40]
            ],
        }
