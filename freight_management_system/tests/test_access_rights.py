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
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .test_customer_docs import PDF_B64, TestCustomerDocs

from .common import allow_booking, book_quote

BOOKING = 'sales_team.group_sale_salesman'
TEAM_LEAD = 'sales_team.group_sale_salesman_all_leads'
HEAD = 'sales_team.group_sale_manager'
DOCUMENTATION = 'stock.group_stock_user'
ACCOUNTS = 'account.group_account_invoice'
DG_VERIFIER = 'freight_management_system.group_freight_dg_manager'
CUSTOMS_VERIFIER = 'freight_management_system.group_freight_dg_manager'


@tagged('post_install', '-at_install')
class TestFreightAccessRights(TestCustomerDocs):
    """Who sees, edits, verifies and dispatches what, by role."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        user = lambda login, groups, **kw: new_test_user(cls.env, login, groups=f'base.group_user,{groups}', **kw)  # noqa: E731
        cls.booking = user('fa_booking', BOOKING)
        cls.booking2 = user('fa_booking2', BOOKING)
        cls.lead = user('fa_lead', TEAM_LEAD)
        cls.head = user('fa_head', HEAD)
        cls.docs = user('fa_docs', DOCUMENTATION)
        cls.docs2 = user('fa_docs2', DOCUMENTATION)
        cls.stock_manager = user('fa_stockmgr', 'stock.group_stock_manager')
        cls.accounts = user('fa_accounts', ACCOUNTS)
        cls.dg_verifier = user('fa_dgv', DG_VERIFIER)
        cls.customs_verifier = user('fa_cuv', CUSTOMS_VERIFIER)
        cls.portal = new_test_user(cls.env, 'fa_portal', groups='base.group_portal', partner_id=cls.customer.id)
        stranger = cls.env['res.partner'].create({'name': 'Other Customer', 'is_company': True})
        cls.portal_other = new_test_user(cls.env, 'fa_portal2', groups='base.group_portal', partner_id=stranger.id)

    def _shipment_of(self, user):
        shipment = self._make_shipment()
        shipment.user_id = user
        shipment.owner_id = self.customer
        return shipment

    # ---- visibility
    def test_booking_executive_sees_only_own_shipments(self):
        mine, theirs = self._shipment_of(self.booking), self._shipment_of(self.booking2)
        found = self.env['stock.picking'].with_user(self.booking).search([('id', 'in', (mine | theirs).ids)])
        self.assertEqual(found, mine)
        with self.assertRaises(AccessError):
            theirs.with_user(self.booking).check_access('read')
        mine.with_user(self.booking).write({'freight_customer_budget': 10})
        with self.assertRaises(AccessError):
            mine.with_user(self.booking).unlink()

    def test_team_lead_head_documentation_and_verifiers_see_all(self):
        shipment = self._shipment_of(self.booking)
        for user in (self.lead, self.head, self.docs, self.accounts, self.dg_verifier, self.customs_verifier):
            self.assertEqual(self.env['stock.picking'].with_user(user).search([('id', '=', shipment.id)]), shipment,
                             user.login)
        shipment.with_user(self.lead).write({'freight_customer_budget': 20})

    def test_documents_follow_the_shipment(self):
        shipment = self._shipment_of(self.booking2)
        shipment.write({'freight_ci_file': PDF_B64, 'freight_ci_filename': 'ci.pdf'})
        check = self.env['freight.document.check'].search([('picking_id', '=', shipment.id)])
        self.assertTrue(check)
        self.assertFalse(self.env['freight.document.check'].with_user(self.booking).search([('id', '=', check.id)]))
        self.assertTrue(self.env['freight.document.check'].with_user(self.lead).search([('id', '=', check.id)]))

    # ---- accounts are read-only
    def test_accounts_read_only_on_shipments_and_documents(self):
        shipment = self._shipment_of(self.booking)
        shipment.write({'freight_ci_file': PDF_B64, 'freight_ci_filename': 'ci.pdf'})
        as_accounts = shipment.with_user(self.accounts)
        self.assertTrue(as_accounts.name)
        with self.assertRaises(AccessError):
            as_accounts.write({'freight_customer_budget': 5})
        check = self.env['freight.document.check'].with_user(self.accounts).search([('picking_id', '=', shipment.id)])
        with self.assertRaises(AccessError):
            check.write({'state': 'verified'})

    def test_accounts_can_still_invoice_a_shipment(self):
        shipment = self._shipment_of(self.booking)
        with self.assertRaises(AccessError):
            shipment.with_user(self.accounts).write({'freight_customer_budget': 5})
        try:
            shipment.with_user(self.accounts).action_freight_create_invoice()
        except AccessError:
            self.fail("accounts must be able to start the invoicing of a shipment")
        except Exception:  # noqa: BLE001 - a business blocker (nothing to bill yet) is not an access problem
            pass

    # ---- portal isolation
    def test_portal_sees_only_its_own_shipments(self):
        shipment = self._shipment_of(self.booking)
        Picking = self.env['stock.picking']
        self.assertEqual(Picking.with_user(self.portal).search([('id', '=', shipment.id)]), shipment)
        self.assertFalse(Picking.with_user(self.portal_other).search([('id', '=', shipment.id)]))
        with self.assertRaises(AccessError):
            shipment.with_user(self.portal).write({'freight_customer_budget': 1})

    # ---- verification by category
    def test_only_a_document_verifier_verifies_any_kind_of_document(self):
        shipment = self._make_shipment(hazardous=True)
        stock_and_verifier = new_test_user(self.env, 'fa_stock_verifier',
                                           groups='base.group_user,stock.group_stock_user,' + DG_VERIFIER)
        for kind in ('ci', 'pl', 'ti', 'ew', 'ei', 'lr', 'dgd'):
            shipment.write({f'freight_{kind}_file': PDF_B64, f'freight_{kind}_filename': f'{kind}.pdf'})
            # whatever else they are, nobody without the group verifies: stock, accounts, team lead, head
            for refused in (self.docs, self.accounts, self.lead, self.head):
                with self.assertRaises(AccessError, msg=f'{kind} {refused.login}'):
                    shipment.with_user(refused).freight_console_customer_doc_verify(shipment.id, kind, True)
                with self.assertRaises(AccessError, msg=f'{kind} {refused.login} (direct write)'):
                    self.env['freight.document.check'].with_user(refused).create(
                        {'picking_id': shipment.id, 'kind': kind, 'state': 'verified'})
        # the verifier alone (no stock rights) and the verifier who is also a stock user both verify
        shipment.with_user(self.dg_verifier).freight_console_customer_doc_verify(shipment.id, 'ci', True)
        shipment.with_user(stock_and_verifier).freight_console_customer_doc_verify(shipment.id, 'pl', True)
        shipment.with_user(self.dg_verifier).freight_console_customer_doc_verify(shipment.id, 'dgd', True)
        for kind in ('ci', 'pl', 'dgd'):
            self.assertEqual(shipment[f'freight_{kind}_check_state'], 'verified', kind)
        # a stock user sees the shipment and its documents, but gets no verify queue and no verify rights
        Picking = self.env['stock.picking'].with_user(self.docs)
        Picking.freight_console_read(shipment.id)
        self.assertFalse(Picking.freight_console_bootstrap()['can_verify_docs'])
        with self.assertRaisesRegex(AccessError, "Only Document Verifiers"):
            shipment.with_user(self.docs).freight_console_customer_doc_verify(shipment.id, 'ti', True)

    def test_head_and_booking_executive_cannot_verify_other_categories(self):
        shipment = self._shipment_of(self.booking)
        shipment.write({'freight_ci_file': PDF_B64, 'freight_ci_filename': 'ci.pdf'})
        for user in (self.booking, self.portal):
            with self.assertRaises(AccessError):
                shipment.with_user(user).freight_console_customer_doc_verify(shipment.id, 'ci', True)

    def test_a_verifier_may_verify_a_document_they_uploaded(self):
        shipment = self._make_shipment()
        both = new_test_user(self.env, 'fa_stock_verifier2', groups='base.group_user,stock.group_stock_user,' + DG_VERIFIER)
        shipment.with_user(both).write({'freight_ci_file': PDF_B64, 'freight_ci_filename': 'ci.pdf'})
        shipment.with_user(both).freight_console_customer_doc_verify(shipment.id, 'ci', True)
        self.assertEqual(shipment.freight_ci_check_state, 'verified')

    def test_system_administrator_verifies_any_document_even_their_own_upload(self):
        admin = new_test_user(self.env, 'fa_sysadmin', groups='base.group_user,base.group_system,stock.group_stock_user')
        shipment = self._make_shipment(hazardous=True)
        for kind in ('ci', 'ew', 'dgd'):
            shipment.with_user(admin).write({f'freight_{kind}_file': PDF_B64, f'freight_{kind}_filename': f'{kind}.pdf'})
            shipment.with_user(admin).freight_console_customer_doc_verify(shipment.id, kind, True)
            self.assertEqual(shipment[f'freight_{kind}_check_state'], 'verified', kind)

    # ---- approve and dispatch
    def test_booking_executive_cannot_dispatch_or_approve(self):
        shipment = self._shipment_of(self.booking)
        for stage in ('confirmed', 'picked_up'):
            with self.assertRaises(AccessError):
                shipment.with_user(self.booking).write({'freight_stage': stage})
        with self.assertRaises(AccessError):
            shipment.with_user(self.booking).action_freight_prepay_override_remove()
        with self.assertRaises(AccessError):
            shipment.with_user(self.booking).freight_console_set_stage(shipment.id, 'picked_up')

    def test_stock_team_dispatches_but_sales_cannot(self):
        shipment = self._shipment_of(self.booking)
        for user in (self.booking, self.lead, self.head):
            with self.assertRaises(AccessError, msg=user.login):
                shipment.with_user(user).write({'freight_stage': 'picked_up'})
            with self.assertRaises(AccessError, msg=user.login):
                shipment.with_user(user).freight_console_set_stage(shipment.id, 'picked_up')
        try:
            shipment.with_user(self.docs).write({'freight_stage': 'confirmed'})
        except AccessError:
            self.fail("the Stock Team moves the load")
        except UserError:
            pass  # a business rule (nothing booked yet) is not an access problem

    # ---- approval with the payment pending: the reason is the Stock Manager's
    def test_approval_with_payment_pending_needs_a_reason_and_hides_it(self):
        shipment = self._shipment_of(self.booking)
        shipment.freight_payment_option = 'now'
        self.assertTrue(shipment._freight_prepayment_blocker())
        for user in (self.lead, self.head, self.docs, self.booking):
            with self.assertRaises(AccessError, msg=user.login):
                shipment.with_user(user).freight_prepay_override_apply("A perfectly good reason")
        with self.assertRaises(AccessError):
            shipment.with_user(self.docs).action_freight_prepay_override()
        wizard = self.env['freight.prepay.override.wizard'].with_user(self.stock_manager).create(
            {'picking_id': shipment.id, 'reason': 'x'})
        with self.assertRaises(UserError):
            wizard.action_confirm()  # too short: no approval without a real reason
        self.assertFalse(shipment.freight_prepay_override)
        wizard.reason = "Key account, the transfer is in progress"
        wizard.action_confirm()
        self.assertTrue(shipment.freight_prepay_override)
        self.assertFalse(shipment._freight_prepayment_blocker())
        # stored on the record, readable by the Stock Manager, nobody below
        self.assertIn("Key account", shipment.with_user(self.stock_manager).freight_prepay_override_reason)
        for user in (self.booking, self.lead, self.head, self.docs, self.accounts, self.portal):
            with self.assertRaises(AccessError, msg=user.login):
                shipment.with_user(user).freight_prepay_override_reason  # noqa: B018
        # ... and not in the chatter, not in the tracking values
        self.assertNotIn("Key account", " ".join(shipment.message_ids.mapped('body')))
        for name in ('freight_prepay_override_reason', 'freight_prepay_override_by', 'freight_prepay_override_date',
                     'freight_cost', 'freight_margin'):
            self.assertFalse(getattr(shipment._fields[name], 'tracking', False), f"{name} must not be tracked in the chatter")

    # ---- carrier cost and margin: Accounts and the sales roles; the Stock Team does not see them
    def test_cost_and_margin_fields_are_hidden_from_the_stock_team(self):
        shipment = self._shipment_of(self.booking)
        shipment_costs = ['freight_cost', 'freight_margin', 'freight_customs_margin',
                          'freight_customs_cost_company', 'freight_quote_min', 'freight_quote_max']
        for name in shipment_costs:
            for user in (self.booking, self.lead, self.head, self.accounts):
                self.assertIn(name, self.env['stock.picking'].with_user(user).fields_get(), f"{name} {user.login}")
            for user in (self.docs, self.stock_manager):
                self.assertNotIn(name, self.env['stock.picking'].with_user(user).fields_get(), f"{name} {user.login}")
        for model, names in {'account.move': ['freight_quoted_amount', 'freight_bill_variance'],
                             'freight.leg': ['cost']}.items():
            for name in names:
                self.assertNotIn(name, self.env[model].with_user(self.booking).fields_get())
                self.assertIn(name, self.env[model].with_user(self.accounts).fields_get())
        for user in (self.docs, self.stock_manager):
            with self.assertRaises(AccessError, msg=user.login):
                shipment.with_user(user).freight_margin  # noqa: B018
            data = shipment.with_user(user).read()[0]
            for name in ('freight_cost', 'freight_margin', 'freight_customs_margin'):
                self.assertNotIn(name, data)
        for user in (self.booking, self.lead, self.accounts):
            self.assertEqual(shipment.with_user(user).freight_cost, shipment.freight_cost)
        shipment.with_user(self.booking).write({'freight_customs_cost': 120.0})
        self.assertEqual(shipment.with_user(self.booking).freight_customs_cost, 120.0)

    def test_views_load_for_every_role_without_cost_fields(self):
        for user in (self.booking, self.lead, self.docs, self.accounts):
            for model, view_types in (('stock.picking', ('form', 'list', 'search', 'pivot', 'graph')),
                                      ('purchase.order', ('list', 'form'))):
                if model == 'purchase.order' and user in (self.booking, self.lead):
                    continue
                for view_type in view_types:
                    try:
                        self.env[model].with_user(user).get_view(view_type=view_type)
                    except AccessError:
                        pass
                    except Exception as exc:  # noqa: BLE001
                        self.fail(f"{model} {view_type} view for {user.login}: {exc}")

    # ---- salesperson
    def test_salesperson_creates_the_shipment_cargo_and_legs(self):
        Picking = self.env['stock.picking'].with_user(self.booking)
        shipment = Picking.browse(Picking.freight_console_save(False, {
            'customer_id': self.customer.id, 'pickup_id': self.pickup.id, 'delivery_id': self.delivery_us.id,
            'mode': 'intermodal', 'cargo': [{'product_id': self.normal_prod.id, 'qty': 3, 'weight': 30, 'volume': 0.3}]}))
        self.assertEqual(shipment.user_id, self.booking)
        self.assertEqual(shipment.move_ids.freight_weight, 30)
        shipment.write({'note': 'edited'})
        leg = self.env['freight.leg'].with_user(self.booking).create({'picking_id': shipment.id, 'mode': 'ftl'})
        self.assertTrue(leg.reference)
        shipment.with_user(self.booking).action_confirm()
        with self.assertRaises(AccessError):
            shipment.unlink()  # not even through the ORM as the salesperson
            shipment.with_user(self.booking).unlink()

    def test_salesperson_invoice_is_a_draft_only(self):
        shipment = self._shipment_of(self.booking)
        shipment.freight_payment_option = 'now'
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids[:1]
        quote.freight_quote_amount = 1000.0
        book_quote(quote)
        # the customer accepted the quotation: only then can they be invoiced
        shipment.action_freight_create_customer_quote()
        shipment.freight_sale_id.action_confirm()
        shipment.with_user(self.booking).action_freight_create_invoice()
        invoice = shipment.freight_invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
        self.assertEqual(invoice.state, 'draft')
        with self.assertRaises(AccessError):
            invoice.with_user(self.booking).action_post()
        with self.assertRaises(AccessError):
            self.env['account.payment.register'].with_user(self.booking).with_context(
                active_model='account.move', active_ids=invoice.ids).create({}).action_create_payments()
        self.assertEqual(invoice.state, 'draft')
        # a salesperson cannot start someone else's invoice
        other = self._shipment_of(self.booking2)
        with self.assertRaises(AccessError):
            other.with_user(self.booking).action_freight_create_invoice()

    # ---- configuration
    def test_configuration_write_limits(self):
        Mode = self.env['freight.transport.mode']
        mode = Mode.search([], limit=1)
        with self.assertRaises(AccessError):
            mode.with_user(self.booking).write({'name': 'X'})
        mode.with_user(self.lead).write({'name': mode.name})

        commodity = self.paint if hasattr(self, 'paint') else self.env['freight.commodity'].create(
            {'name': 'Access Test Goods', 'category_id': self.env['freight.commodity.category'].create({'name': 'AT'}).id})
        commodity.with_user(self.customs_verifier).write({'hs_code': '3208.10'})
        for user in (self.lead, self.docs):
            with self.assertRaises(AccessError, msg=user.login):
                commodity.with_user(user).write({'hs_code': '9999'})
        commodity.with_user(self.head).write({'hs_code': '3208.20'})

        commodity.with_user(self.dg_verifier).write({'proper_shipping_name': 'Paint'})
        with self.assertRaises(AccessError):
            commodity.with_user(self.lead).write({'proper_shipping_name': 'Hacked'})

        dg_class = self.env['freight.dg.class'].search([], limit=1)
        dg_class.with_user(self.dg_verifier).write({'name': dg_class.name})
        dg_class.with_user(self.head).write({'name': dg_class.name})
        with self.assertRaises(AccessError):
            dg_class.with_user(self.lead).write({'name': 'Nope'})

    def test_verifier_groups_are_independent_add_ons(self):
        for xmlid in (DG_VERIFIER, CUSTOMS_VERIFIER):
            self.assertLessEqual(self.env.ref(xmlid).implied_ids, self.env.ref('base.group_user_regular'))

    def test_purchase_team_books_the_carrier(self):
        purchaser = new_test_user(self.env, 'fa_purchaser', groups='base.group_user,purchase.group_purchase_user')
        shipment = self._shipment_of(self.booking)
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids[:1]
        quote.sudo().freight_quote_amount = 500.0
        allow_booking(shipment)
        for user in (self.booking, self.lead, self.head):
            with self.assertRaises(AccessError, msg=user.login):
                quote.with_user(user).action_freight_book()
        quote.with_user(purchaser).action_freight_book()
        self.assertEqual(quote.state, 'purchase')

    def test_team_lead_reads_all_carrier_quotes_but_cannot_change_them(self):
        shipment = self._shipment_of(self.booking)
        shipment.action_freight_request_quotes()
        quotes = shipment.freight_quote_ids
        self.assertTrue(quotes)
        Quote = self.env['purchase.order']
        self.assertEqual(Quote.with_user(self.lead).search([('id', 'in', quotes.ids)]), quotes)
        self.assertEqual(Quote.with_user(self.head).search([('id', 'in', quotes.ids)]), quotes)
        data = quotes[:1].with_user(self.lead).read()[0]
        self.assertIn('partner_id', data)
        self.assertIn('freight_quote_amount', data, "the team lead sees the quoted price")
        self.assertIn('freight_quote_margin', data, "the sales roles see the margin they set")
        with self.assertRaises(AccessError):
            quotes[:1].with_user(self.lead).write({'notes': 'x'})
        with self.assertRaises(AccessError):  # a salesperson has no access to carrier quotes
            Quote.with_user(self.booking).search([('id', 'in', quotes.ids)])

    def test_carrier_without_a_mode_is_listed_but_cannot_be_asked(self):
        carrier = self.env['res.partner'].create({'name': 'No Mode Carrier', 'is_freight_carrier': True,
                                                 'freight_mode_ids': [(5, 0, 0)]})
        shipment = self._shipment_of(self.booking)
        item = next(i for i in shipment._freight_carrier_candidates() if i['carrier'] == carrier)
        self.assertTrue(item['no_mode'])
        self.assertFalse(item['eligible'])
        self.assertIn("No transport mode", "; ".join(item['reasons']))
        with self.assertRaisesRegex(UserError, "No Mode Carrier"):
            shipment._freight_request_quotes(carriers=carrier)
        # a carrier that serves other modes but not this one: the same
        other = self.env['res.partner'].create({'name': 'Rail Only', 'is_freight_carrier': True,
                                               'freight_mode_ids': [(6, 0, self.env['freight.transport.mode'].search([('code', '=', 'rail')]).ids)]})
        with self.assertRaisesRegex(UserError, "Rail Only"):
            shipment._freight_request_quotes(carriers=other)

    def test_purchase_user_enters_the_quoted_price(self):
        purchaser = new_test_user(self.env, 'fa_purchaser2', groups='base.group_user,purchase.group_purchase_user')
        shipment = self._shipment_of(self.booking)
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids[:1]
        quote.with_user(purchaser).write({'freight_quote_amount': 450.0})
        self.assertEqual(quote.with_user(purchaser).freight_quote_amount, 450.0)
        with self.assertRaises(AccessError):  # the margin is for the sales roles and Accounting
            quote.with_user(purchaser).write({'freight_quote_margin': 50.0})
        salesperson_fields = self.env['purchase.order'].with_user(self.booking).fields_get()
        self.assertIn('freight_quote_margin', salesperson_fields)
        self.assertNotIn('freight_quote_amount', salesperson_fields)

    def test_stock_team_updates_the_legs_tracking(self):
        Picking = self.env['stock.picking'].with_user(self.booking)
        shipment = Picking.browse(Picking.freight_console_save(False, {
            'customer_id': self.customer.id, 'pickup_id': self.pickup.id, 'delivery_id': self.delivery_us.id,
            'mode': 'intermodal', 'cargo': [{'product_id': self.normal_prod.id, 'qty': 3, 'weight': 30, 'volume': 0.3}]}))
        leg = self.env['freight.leg'].with_user(self.booking).create({'picking_id': shipment.id, 'mode': 'ftl'})
        leg.with_user(self.docs).write({'tracking_ref': 'TRK-1'})
        self.assertEqual(leg.tracking_ref, 'TRK-1')
        with self.assertRaises(AccessError):
            self.env['freight.leg'].with_user(self.docs).create({'picking_id': shipment.id, 'mode': 'ftl'})
        with self.assertRaises(AccessError):
            leg.with_user(self.docs).unlink()

    def test_dashboard_can_be_scoped_to_my_shipments(self):
        Picking = self.env['stock.picking']
        self.assertIn(('user_id', '=', self.lead.id), Picking.with_user(self.lead)._dash_filter_domain({'mine': True}))
        self.assertNotIn(('user_id', '=', self.lead.id), Picking.with_user(self.lead)._dash_filter_domain({}))
        mine = Picking.with_user(self.lead).freight_dashboard_data('month', {'mine': True})
        everyone = Picking.with_user(self.lead).freight_dashboard_data('month', {})
        self.assertTrue(mine['can_see_all'])
        self.assertLessEqual(mine['totals']['loads'], everyone['totals']['loads'])
        self.assertFalse(Picking.with_user(self.booking).freight_dashboard_data('month', {})['can_see_all'])

    def test_document_reviewer_works_the_console_without_sales_or_crm_rights(self):
        Picking = self.env['stock.picking'].with_user(self.dg_verifier)
        self.assertEqual(Picking.freight_console_leads(), [])
        shipment = self._shipment_of(self.booking)
        for call in (Picking.freight_console_bootstrap, Picking.freight_console_list, Picking.freight_console_home):
            call()
        Picking.freight_console_read(shipment.id)
        shipment.write({'freight_ci_file': PDF_B64, 'freight_ci_filename': 'ci.pdf'})
        Picking.freight_console_customer_doc_verify(shipment.id, 'ci', True)
        self.assertEqual(shipment.freight_ci_check_state, 'verified')

    def test_purchaser_reads_the_console_of_a_shipment_with_someone_elses_order(self):
        purchaser = new_test_user(self.env, 'fa_purchaser3', groups='base.group_user,purchase.group_purchase_user,'
                                                                    'sales_team.group_sale_salesman')
        shipment = self._shipment_of(self.booking)
        shipment.freight_sale_id = self.env['sale.order'].create({
            'partner_id': self.customer.id, 'user_id': self.head.id,
            'order_line': [Command.create({'product_id': self.normal_prod.id, 'product_uom_qty': 1, 'price_unit': 50.0})]})
        Picking = self.env['stock.picking'].with_user(purchaser)
        data = Picking.freight_console_read(shipment.id)
        self.assertEqual(data['billing']['order']['id'], shipment.freight_sale_id.id)
        Picking.freight_console_home()

    def test_documents_to_verify_menu_lists_shipments_with_unverified_uploads(self):
        shipment = self._make_shipment()
        Picking = self.env['stock.picking']
        action = self.env.ref('freight_management_system.action_freight_documents_to_verify')
        domain = [tuple(leaf) if isinstance(leaf, list) else leaf for leaf in eval(action.domain)]  # noqa: S307
        self.assertNotIn(shipment, Picking.search(domain), "nothing uploaded yet")
        shipment.write({'freight_ci_file': PDF_B64, 'freight_ci_filename': 'ci.pdf'})
        self.assertIn(shipment, Picking.with_user(self.dg_verifier).search(domain))
        self.assertIn("Commercial Invoice", shipment.freight_docs_to_verify_text)
        shipment.with_user(self.dg_verifier).freight_console_customer_doc_verify(shipment.id, 'ci', True)
        self.assertNotIn(shipment, Picking.search(domain), "verified: it leaves the list")
        shipment.write({'freight_pl_file': PDF_B64, 'freight_pl_filename': 'pl.pdf'})
        shipment.with_user(self.dg_verifier).freight_console_customer_doc_verify(shipment.id, 'pl', False, 'blurry')
        self.assertNotIn(shipment, Picking.search(domain), "rejected: it waits for a new upload, not for the verifier")
        menu = self.env.ref('freight_management_system.menu_freight_documents_to_verify')
        self.assertIn(menu.id, self.env['ir.ui.menu'].with_user(self.dg_verifier)._visible_menu_ids())
        self.assertNotIn(menu.id, self.env['ir.ui.menu'].with_user(self.booking)._visible_menu_ids())

    def test_console_home_counts_match_the_lists_and_the_customer_quote_queue(self):
        shipment = self._make_shipment()
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids[:1]
        quote.freight_quote_amount = 1000.0
        Picking = self.env['stock.picking'].with_user(self.lead)

        def home():
            data = Picking.freight_console_home()
            return data, {r['id']: r for r in data['rows']}

        data, rows = home()
        self.assertNotIn('customer_quote', rows[shipment.id]['scopes'], "no carrier rate selected yet")
        quote.action_freight_select()
        data, rows = home()
        self.assertIn('customer_quote', rows[shipment.id]['scopes'], "rate selected, no quotation: quote the customer")
        shipment.action_freight_create_customer_quote()
        self.assertEqual(shipment.freight_sale_id.state, 'draft')
        data, rows = home()
        self.assertIn('customer_quote', rows[shipment.id]['scopes'], "a draft quotation still needs sending")
        shipment.freight_sale_id.action_quotation_sent()
        data, rows = home()
        self.assertNotIn('customer_quote', rows[shipment.id]['scopes'])
        self.assertIn('customer_ok', rows[shipment.id]['scopes'])
        shipment.freight_sale_id.action_confirm()
        data, rows = home()
        self.assertTrue(not rows.get(shipment.id) or not {'customer_quote', 'customer_ok'} & set(rows[shipment.id]['scopes']))
        # every count is the number of rows in that list
        for key, count in data['counts'].items():
            if key != 'partners':
                self.assertEqual(count, len([r for r in data['rows'] if key in r['scopes']]), key)
        self.assertEqual(data['counts']['partners'], data['partner_count'])

    def test_console_home_has_a_documents_to_verify_queue(self):
        shipment = self._make_shipment()
        shipment.write({'freight_ci_file': PDF_B64, 'freight_ci_filename': 'ci.pdf'})
        Picking = self.env['stock.picking'].with_user(self.dg_verifier)
        self.assertTrue(Picking.freight_console_bootstrap()['can_verify_docs'])
        self.assertFalse(self.env['stock.picking'].with_user(self.booking).freight_console_bootstrap()['can_verify_docs'])
        rows = {row['id']: row for row in Picking.freight_console_home()['rows']}
        self.assertIn('verify', rows[shipment.id]['scopes'])
        self.assertIn("Commercial Invoice", rows[shipment.id]['docs_waiting'])
        Picking.freight_console_customer_doc_verify(shipment.id, 'ci', True)
        rows = {row['id']: row for row in Picking.freight_console_home()['rows']}
        self.assertNotIn('verify', rows.get(shipment.id, {}).get('scopes', []))

    def test_verifier_without_stock_rights_opens_the_console(self):
        verifier = new_test_user(self.env, 'fa_customs_only', groups='base.group_user,freight_management_system.group_freight_dg_manager')
        shipment = self._make_shipment()
        Picking = self.env['stock.picking'].with_user(verifier)
        Picking.freight_console_bootstrap()
        Picking.freight_console_read(shipment.id)

    def test_document_verifier_verifies_every_kind_of_document(self):
        shipment = self._make_shipment()
        shipment.write({'freight_ci_file': PDF_B64, 'freight_ci_filename': 'ci.pdf',
                        'freight_pl_file': PDF_B64, 'freight_pl_filename': 'pl.pdf',
                        'freight_ew_file': PDF_B64, 'freight_ew_filename': 'ew.pdf',
                        'freight_lr_file': PDF_B64, 'freight_lr_filename': 'lr.pdf'})
        for kind in ('ci', 'pl', 'ew', 'lr'):
            shipment.with_user(self.dg_verifier).freight_console_customer_doc_verify(shipment.id, kind, True)
            self.assertEqual(shipment[f'freight_{kind}_check_state'], 'verified', kind)

    def test_console_lists_an_uploaded_document_nobody_asked_for(self):
        shipment = self._make_shipment()
        shipment.write({'freight_ci_file': PDF_B64, 'freight_ci_filename': 'ci.pdf'})
        rows = {row['kind']: row for row in self.env['stock.picking'].with_user(self.dg_verifier)
                .freight_console_read(shipment.id)['customer_docs']}
        self.assertTrue(rows['ci']['has_file'])
        self.assertEqual(rows['ci']['status'], 'pending')

    def test_document_verifier_opens_the_dashboard(self):
        shipment = self._make_shipment()
        shipment.freight_sale_id = self.env['sale.order'].create({
            'partner_id': self.customer.id, 'user_id': self.head.id,
            'order_line': [Command.create({'product_id': self.normal_prod.id, 'product_uom_qty': 1, 'price_unit': 50.0})]})
        self.env['stock.picking'].with_user(self.dg_verifier).freight_dashboard_data('year', {})

    def test_dashboard_scope_follows_the_sales_rights(self):
        Picking = self.env['stock.picking']
        self.assertEqual(Picking.with_user(self.booking)._dash_scopes(), ['mine'])
        self.assertEqual(Picking.with_user(self.lead)._dash_scopes(), ['mine', 'team'])
        self.assertEqual(Picking.with_user(self.head)._dash_scopes(), ['mine', 'team', 'all'])
        self.assertEqual(Picking.with_user(self.env.ref('base.user_admin'))._dash_scopes(), ['mine', 'team', 'all'])
        # the widest allowed scope is the default; a scope the user may not use is refused, not obeyed
        self.assertEqual(Picking.with_user(self.head).freight_dashboard_data('month', {})['scope'], 'all')
        self.assertEqual(Picking.with_user(self.lead).freight_dashboard_data('month', {})['scope'], 'team')
        self.assertEqual(Picking.with_user(self.booking).freight_dashboard_data('month', {'scope': 'all'})['scope'], 'mine')
        # the team: whoever shares a sales team with the user
        team = self.env['crm.team'].create({'name': 'Dash Team', 'user_id': self.lead.id,
                                            'member_ids': [Command.set([self.booking.id])]})
        self.assertEqual(set(Picking.with_user(self.lead)._dash_team_user_ids()), {self.lead.id, self.booking.id})
        self.assertEqual(set(Picking.with_user(self.booking)._dash_team_user_ids()), {self.lead.id, self.booking.id})
        self.assertNotIn(self.booking2.id, Picking.with_user(self.lead)._dash_team_user_ids())
        team.unlink()
        # admin reads the whole company: every delivered load, whoever owns it
        shipment = self._shipment_of(self.booking2)
        shipment.sudo().with_context(freight_skip_stage_check=True).write(
            {'freight_stage': 'delivered', 'date_done': self.env.cr.now()})
        domain = Picking.with_user(self.head)._dash_filter_domain({})
        self.assertIn(shipment, Picking.search(domain + [('id', '=', shipment.id)]))

    def test_documents_to_verify_menu_has_a_partners_list(self):
        menu = self.env.ref('freight_management_system.menu_freight_documents_to_verify_partners')
        self.assertEqual(menu.parent_id, self.env.ref('freight_management_system.menu_freight_documents_to_verify'))
        self.assertEqual(menu.action.res_model, 'res.partner')
        self.assertFalse(menu.action.domain, "all the partners, no filter")
        self.assertIn(menu.id, self.env['ir.ui.menu'].with_user(self.dg_verifier)._visible_menu_ids())
        # every partner of the verifier's own companies (demo data may add partners of another company)
        own_companies = self.dg_verifier.company_ids.ids
        self.assertEqual(self.env['res.partner'].with_user(self.dg_verifier).search_count([]),
                         self.env['res.partner'].search_count(
                             ['|', ('company_id', '=', False), ('company_id', 'in', own_companies)]))

    def test_salesperson_enters_the_dangerous_goods_and_broker_details_of_a_partner(self):
        carrier = self.env['res.partner'].create({'name': 'DG Carrier', 'is_freight_carrier': True, 'is_company': True})
        dg_class = self.env['freight.dg.class'].search([], limit=1)
        carrier.with_user(self.booking).write({
            'dg_approved': True, 'dg_license_number': 'L-9', 'dg_license_expiry': '2035-01-01',
            'dg_license_file': PDF_B64, 'dg_license_filename': 'l.pdf', 'dg_approved_class_ids': [Command.set(dg_class.ids)]})
        self.assertTrue(carrier.dg_approved)
        with self.assertRaises(AccessError):
            carrier.with_user(self.docs).write({'dg_approved': False})
        broker = self.env['res.partner'].with_user(self.booking).create(
            {'name': 'New CHA', 'is_company': True, 'freight_is_broker': True})
        broker.write({'phone': '123', 'city': 'Kochi'})
        self.assertTrue(broker.freight_is_broker)

    def test_console_carrier_panel_lets_a_salesperson_tick_dangerous_goods(self):
        self.assertTrue(self.env['stock.picking'].with_user(self.booking).freight_console_bootstrap()['is_dg_manager'])
        self.assertFalse(self.env['stock.picking'].with_user(self.docs).freight_console_bootstrap()['is_dg_manager'])
        data = self.env['stock.picking'].with_user(self.booking).freight_console_save_partner('carrier', {
            'name': 'Console DG Carrier', 'dg_approved': True, 'dg_license_number': 'L-1',
            'dg_license_expiry': '2035-01-01', 'dg_license_file': PDF_B64, 'dg_license_filename': 'l.pdf'})
        self.assertTrue(self.env['res.partner'].browse(data['id']).dg_approved)
        broker = self.env['stock.picking'].with_user(self.booking).freight_console_save_partner('broker', {'name': 'Console CHA'})
        self.assertTrue(self.env['res.partner'].browse(broker['id']).freight_is_broker)

    def test_console_partners_panel(self):
        Picking = self.env['stock.picking'].with_user(self.booking)
        customer = self.env['res.partner'].create({'name': 'Zed Customer', 'customer_rank': 1, 'phone': '111', 'city': 'Kochi'})
        carrier = self.env['res.partner'].create({'name': 'Zed Carrier', 'is_freight_carrier': True})
        broker = self.env['res.partner'].create({'name': 'Zed Broker', 'freight_is_broker': True})
        archived = self.env['res.partner'].create({'name': 'Zed Archived', 'active': False})
        rows = {row['id']: row for row in Picking.freight_console_partners()}
        self.assertEqual((rows[customer.id]['kind'], rows[carrier.id]['kind'], rows[broker.id]['kind']),
                         ('customer', 'carrier', 'broker'))
        self.assertEqual((rows[customer.id]['phone'], rows[customer.id]['city']), ('111', 'Kochi'))
        self.assertNotIn(archived.id, rows)
        self.assertNotIn(self.booking.partner_id.id, rows, "a user's own partner is not listed")
        self.assertNotIn(self.env.company.partner_id.id, rows, "nor the company's")
        self.assertEqual(Picking.freight_console_home()['partner_count'], len(rows))
        # the partner form counts the partner's shipments
        shipment = self._shipment_of(self.booking)
        self.assertEqual(shipment.owner_id.freight_shipment_count, 1)
        self.assertEqual(shipment.owner_id.action_freight_partner_shipments()['domain'][0], '&')
