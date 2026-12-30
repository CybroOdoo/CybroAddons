# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged

from .common import PharmaDispatchCommon


@tagged('post_install', '-at_install')
class TestTransportContract(PharmaDispatchCommon):
    """Transport contracts, their renewal, and crew qualification."""

    def setUp(self):
        super().setUp()
        # Contracts are QA's; the shipment steps still run as the operator.
        self.Contract = self.env['pharma.transport.contract'].with_user(self.qa_user)

    def _draft_contract(self, transporter, **vals):
        return self.Contract.create(dict({
            'transporter_id': transporter.id,
            'date_start': '2026-01-01', 'date_end': '2099-12-31',
            'service_ambient': True,
        }, **vals))

    def _sign_all(self, contract):
        contract.document_ids = self.env['ir.attachment'].with_user(self.qa_user).create(
            {'name': 'contract.pdf', 'raw': b'%PDF-1.4'})

    def _transporter(self, name):
        return self.env['res.partner'].sudo().create(
            {'name': name, 'is_company': True, 'transport_role': 'transporter'})

    def _ready(self, products=None, **vals):
        """A ready shipment with a passed checklist; ``vals`` override the
        transport data."""
        shipment = self._shipment_from(self._delivery(products or [(self.ambient, 10)]))
        return self._ready_to_dispatch(shipment, **vals)

    # ------------------------------------------------------------------
    # Contracts
    # ------------------------------------------------------------------
    def test_contract_activation_needs_signed_document(self):
        other = self._transporter('Road Movers')
        contract = self._draft_contract(other)
        self.assertTrue(contract.name.startswith('TC/'))
        with self.assertRaisesRegex(UserError, 'Attach the signed contract'):
            contract.action_activate()
        self._sign_all(contract)
        contract.action_activate()
        self.assertEqual(contract.state, 'active')
        self.assertEqual(other.transport_contract_count, 1)
        second = self._draft_contract(other)
        self._sign_all(second)
        with self.assertRaisesRegex(UserError, 'already has an active contract'):
            second.action_activate()

    def test_contract_needs_a_service_and_valid_dates(self):
        contract = self._draft_contract(self._transporter('No Service Co'),
                                        service_ambient=False)
        self._sign_all(contract)
        with self.assertRaisesRegex(UserError, 'at least one service'):
            contract.action_activate()
        with self.assertRaises(UserError):
            contract.date_end = '2025-01-01'

    def test_dispatch_blocked_without_contract(self):
        other = self._transporter('No Contract Ltd')
        driver = self._qualify(self.env['res.partner'].sudo().create(
            {'name': 'D', 'parent_id': other.id}))
        shipment = self._ready(transporter_id=other.id, driver_ids=[Command.set(driver.ids)],
                               ready_error='no active transport contract')
        self.assertFalse(shipment.transport_contract_id)
        with self.assertRaisesRegex(UserError, 'no active transport contract'):
            shipment.action_dispatch()
        # A contract activated afterwards is picked up at dispatch.
        contract = self._make_contract(other)
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')
        self.assertEqual(shipment.transport_contract_id, contract)

    def test_shipment_follows_contract_changes(self):
        """The contract shown on a shipment not yet dispatched follows the
        contracts of its transporter, without touching the shipment."""
        other = self._transporter('Late Contract Co')
        shipment = self._shipment_from(transporter_id=other.id)
        self.assertFalse(shipment.transport_contract_id)
        contract = self._make_contract(other)
        self.assertEqual(shipment.transport_contract_id, contract)
        contract.sudo().write({'state': 'terminated'})
        self.assertFalse(shipment.transport_contract_id)
        # Dispatched shipments keep the contract they travelled under.
        self.assertEqual(self._dispatched().transport_contract_id, self.contract)

    def test_contract_can_be_chosen_by_hand(self):
        """The contract field is editable before dispatch: a valid pick is kept
        through recomputes, another transporter's contract is refused."""
        shipment = self._shipment_from(transporter_id=self.carrier.id)
        self.assertEqual(shipment.transport_contract_id, self.contract)
        shipment.transport_contract_id = False
        self.assertFalse(shipment.transport_contract_id)
        shipment.transport_contract_id = self.contract
        shipment._compute_transport_contract()
        self.assertEqual(shipment.transport_contract_id, self.contract)
        other = self._transporter('Foreign Carrier')
        foreign = self._make_contract(other)
        shipment.transport_contract_id = foreign
        self.assertIn('is not an active contract of', shipment.ready_issues)
        # At dispatch the wrong contract is replaced by the transporter's own.
        shipment._compute_transport_contract()
        self.assertEqual(shipment.transport_contract_id, self.contract)
        dispatched = self._dispatched()
        with self.assertRaisesRegex(UserError, 'has been dispatched'):
            dispatched.transport_contract_id = foreign

    def test_contract_must_cover_cold_chain(self):
        self.contract.service_cold_chain = False
        shipment = self._ready([(self.cold, 10)], ready_error='does not cover')
        self.assertTrue(shipment.temperature_controlled)
        self.assertEqual(shipment.transport_contract_id, self.contract)
        with self.assertRaisesRegex(UserError, 'does not cover'):
            shipment.action_dispatch()

    def test_contract_must_cover_high_security(self):
        shipment = self._ready()
        shipment.high_security = True
        with self.assertRaisesRegex(UserError, 'does not cover'):
            shipment.action_dispatch()
        self.contract.service_high_security = True
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')

    def test_high_security_template(self):
        template = self.template.copy({'name': 'High Security', 'high_security': True})
        picking = self._delivery([(self.ambient, 10)])
        shipment = self._shipment_from(picking, checklist_template_id=template.id)
        self.assertTrue(shipment.high_security)

    def test_dispatched_shipment_keeps_its_contract(self):
        shipment = self._ready()
        shipment.action_dispatch()
        shipment.sudo().state = 'delivered'
        self.contract.sudo().state = 'terminated'
        shipment.invalidate_recordset()
        self.assertEqual(shipment.transport_contract_id, self.contract)
        self.assertEqual(self.contract.shipment_count, 1)
        self.assertEqual(self.contract.action_view_shipments()['domain'],
                         [('transport_contract_id', '=', self.contract.id)])

    def test_contract_locked_while_shipment_active(self):
        contract = self.contract.with_user(self.qa_user)
        shipment = self._ready()
        self.assertFalse(contract.in_service)
        contract.reminder_days = 10  # ready shipment: still editable
        shipment.action_dispatch()
        contract.invalidate_recordset(['in_service'])
        self.assertTrue(contract.in_service)
        for vals in ({'date_end': '2099-01-01'}, {'reminder_days': 5},
                     {'note': '<p>x</p>'}, {'service_cold_chain': True},
                     {'active': False}):
            with self.assertRaisesRegex(UserError, 'cannot be changed while shipment'):
                contract.write(vals)
        with self.assertRaisesRegex(UserError, 'cannot be changed while shipment'):
            contract.unlink()
        contract.message_post(body='Chatter stays open.')
        # Nor can it be ended: not by Terminate, the wizard, a forced status
        # or the daily expiry.
        with self.assertRaisesRegex(UserError, 'cannot be terminated while shipment'):
            contract.action_terminate()
        wizard = self.env['pharma.transport.contract.terminate'].with_user(
            self.qa_user).create({'contract_ids': contract.ids, 'reason': 'Breach'})
        with self.assertRaisesRegex(UserError, 'cannot be terminated while shipment'):
            wizard.action_confirm()
        with self.assertRaisesRegex(UserError, 'cannot be ended while shipment'):
            contract.sudo().write({'state': 'terminated'})
        Cron = self.env['pharma.transport.contract'].sudo()
        contract.sudo().date_end = fields.Date.today() - timedelta(days=1)
        Cron._cron_contract_validity()
        self.assertEqual(contract.state, 'active', 'kept until the shipment is delivered')
        # Delivered (or cancelled) shipments release the contract.
        shipment.sudo().state = 'delivered'
        contract.invalidate_recordset(['in_service'])
        self.assertFalse(contract.in_service)
        contract.reminder_days = 5
        self.assertEqual(contract.reminder_days, 5)
        Cron._cron_contract_validity()
        self.assertEqual(contract.state, 'expired')

    def test_cron_expires_and_reminds(self):
        today = fields.Date.today()
        ended = self._make_contract(self._transporter('Expiring Co'),
                                    date_start=today - timedelta(days=400),
                                    date_end=today - timedelta(days=1))
        soon = self._make_contract(self._transporter('Soon Co'),
                                   date_start=today - timedelta(days=300),
                                   date_end=today + timedelta(days=10))
        Contract = self.env['pharma.transport.contract'].sudo()  # runs as the cron user
        Contract._cron_contract_validity()
        self.assertEqual(ended.state, 'expired')
        self.assertFalse(ended.active, 'expired contracts are archived')
        self.assertEqual(len(soon.activity_ids), 1)
        Contract._cron_contract_validity()
        self.assertEqual(len(soon.activity_ids), 1, 'no duplicate reminder')

    def test_renew_creates_next_term_in_draft(self):
        other = self._transporter('Renewing Co')
        today = fields.Date.today()
        contract = self._make_contract(
            other, date_start=today - timedelta(days=300), date_end=today + timedelta(days=64),
            service_high_security=True, coverage='New Jersey', reminder_days=90)
        self._qualify(self.env['res.partner'].sudo().create({'name': 'Renewing Driver', 'parent_id': other.id}))
        Cron = self.env['pharma.transport.contract'].sudo()  # runs as the cron user
        Cron._cron_contract_validity()
        self.assertEqual(len(contract.activity_ids), 1)

        contract = contract.with_user(self.qa_user)
        with self.assertRaises(AccessError):
            contract.with_user(self.operator).action_renew()
        renewal = self.Contract.browse(contract.action_renew()['res_id'])
        self.assertEqual(renewal.state, 'draft')
        self.assertNotEqual(renewal.name, contract.name)
        self.assertEqual(renewal.renewed_from_id, contract)
        self.assertEqual(contract.renewal_id, renewal)
        # The renewal starts today, so it can be used on shipments at once.
        self.assertEqual(renewal.date_start, today)
        self.assertEqual(renewal.date_end - renewal.date_start,
                         contract.date_end - contract.date_start)
        self.assertEqual(renewal.transporter_id, other)
        self.assertTrue(renewal.service_high_security)
        self.assertEqual(renewal.coverage, 'New Jersey')
        self.assertFalse(renewal.document_ids)
        with self.assertRaisesRegex(UserError, 'already renewed'):
            contract.action_renew()

        self._sign_all(renewal)
        renewal.action_activate()
        self.assertEqual(renewal.state, 'active')
        # The renewal replaces the old contract: ended and archived.
        self.assertEqual(contract.state, 'expired')
        self.assertFalse(contract.active)
        self.assertFalse(contract.activity_ids, 'the renewal reminder is closed')
        Cron._cron_contract_validity()
        self.assertFalse(contract.activity_ids, 'no reminder once renewed')

    def test_renew_expired_contract_starts_today(self):
        today = fields.Date.today()
        contract = self._make_contract(self._transporter('Lapsed Co'),
                                       date_start=today - timedelta(days=400),
                                       date_end=today - timedelta(days=35))
        self.env['pharma.transport.contract'].sudo()._cron_contract_validity()
        self.assertFalse(contract.active)
        renewal = self.Contract.browse(
            contract.with_user(self.qa_user).action_renew()['res_id'])
        self.assertEqual(renewal.date_start, today)
        self.assertTrue(renewal.active)
        self.assertEqual(contract.renewal_id, renewal)

    def test_renewal_is_used_on_every_shipment(self):
        """One active contract serves every shipment of its transporter; its
        activated renewal replaces it on the shipments not yet dispatched,
        while a shipment on the road keeps the contract it left under."""
        on_road = self._dispatched()
        first = self._created_shipment()
        second = self._created_shipment()
        (first | second).transporter_id = self.carrier
        self.assertEqual(on_road.transport_contract_id, self.contract)
        self.assertEqual(first.transport_contract_id, self.contract)
        self.assertEqual(second.transport_contract_id, self.contract)
        renewal = self.Contract.browse(
            self.contract.with_user(self.qa_user).action_renew()['res_id'])
        self._sign_all(renewal)
        renewal.with_user(self.qa_user).action_activate()
        self.assertFalse(self.contract.active)
        self.assertEqual(self.contract.state, 'expired')
        self.assertIn('Replaced by renewal', self.contract.message_ids[:1].body)
        self.assertEqual(first.transport_contract_id, renewal)
        self.assertEqual(second.transport_contract_id, renewal)
        self.assertEqual(on_road.transport_contract_id, self.contract)

    def test_draft_contract_cannot_be_renewed(self):
        with self.assertRaisesRegex(UserError, 'Only active, expired or terminated'):
            self._draft_contract(self._transporter('Draft Co')).action_renew()

    def test_terminate_wizard(self):
        action = self.contract.with_user(self.qa_user).action_terminate()
        wizard = self.env[action['res_model']].with_user(self.qa_user).with_context(
            **action['context']).create({'reason': 'Repeated excursions'})
        wizard.action_confirm()
        self.assertEqual(self.contract.state, 'terminated')
        self.assertEqual(self.contract.termination_reason, 'Repeated excursions')
        with self.assertRaisesRegex(UserError, 'Only active contracts'):
            self.contract.action_terminate()
        renewal = self.Contract.browse(
            self.contract.with_user(self.qa_user).action_renew()['res_id'])
        self.assertEqual(renewal.state, 'draft')
        self.assertEqual(renewal.renewed_from_id, self.contract)

    # ------------------------------------------------------------------
    # Crew qualification
    # ------------------------------------------------------------------
    def test_unqualified_driver_blocks_dispatch(self):
        newcomer = self.env['res.partner'].sudo().create(
            {'name': 'New Driver', 'parent_id': self.carrier.id, 'transport_role': 'driver'})
        self.assertEqual(newcomer.transport_qualification_state, 'not_qualified')
        shipment = self._ready(driver_ids=[Command.set(newcomer.ids)], ready_error='New Driver')
        self.assertIn('New Driver', shipment.crew_issues)
        with self.assertRaisesRegex(UserError, 'not qualified'):
            shipment.action_dispatch()
        self._qualify(newcomer)
        self.assertEqual(newcomer.transport_qualification_state, 'qualified')
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')

    def test_escort_alone_cannot_drive(self):
        shipment = self._ready(driver_ids=[Command.set(self.driver_2.ids)],
                               ready_error='No qualified driver')
        with self.assertRaisesRegex(UserError, 'No qualified driver'):
            shipment.action_dispatch()

    def test_licence_must_last_until_delivery(self):
        self.driver.driving_licence_valid_until = '2098-06-30'
        shipment = self._ready(expected_delivery_date='2099-01-01 10:00:00',
                               ready_error='driving licence')
        with self.assertRaisesRegex(UserError, 'driving licence'):
            shipment.action_dispatch()

    def test_cold_chain_needs_trained_crew(self):
        self.driver.cold_chain_trained = False
        shipment = self._ready([(self.cold, 10)], ready_error='cold-chain trained')
        with self.assertRaisesRegex(UserError, 'cold-chain trained'):
            shipment.action_dispatch()

    def test_high_security_needs_background_check(self):
        self.contract.service_high_security = True
        self.driver.background_check_valid_until = '2026-06-30'  # expired
        shipment = self._ready()
        shipment.high_security = True
        with self.assertRaisesRegex(UserError, 'background check'):
            shipment.action_dispatch()
        shipment.high_security = False
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')

    def test_background_check_dates(self):
        """Done in the past, valid after it was done, and required for the
        crew of a High Security transporter."""
        future = fields.Date.today() + timedelta(days=5)
        with self.assertRaisesRegex(ValidationError, 'cannot be in the future'):
            self.driver.write({'background_check_date': future,
                               'background_check_valid_until': future + timedelta(days=5)})
        with self.assertRaisesRegex(ValidationError, 'valid until a date after'):
            self.driver.write({'background_check_date': '2026-01-01',
                               'background_check_valid_until': '2025-12-31'})
        with self.assertRaisesRegex(ValidationError, 'date the background check'):
            self.driver.write({'background_check_date': False})
        self.assertFalse(self.driver.background_check_required)
        self.contract.service_high_security = True
        self.driver.invalidate_recordset(['background_check_required'])
        self.assertTrue(self.driver.background_check_required)
        with self.assertRaisesRegex(ValidationError, 'High Security'):
            self.driver.write({'background_check_date': False,
                               'background_check_valid_until': False})

    def test_high_security_contract_needs_checked_crew(self):
        other = self._transporter('Secure Co')
        driver = self.env['res.partner'].sudo().create({
            'name': 'Unchecked Driver', 'parent_id': other.id, 'transport_role': 'driver'})
        contract = self.Contract.create({
            'transporter_id': other.id, 'date_start': fields.Date.today(),
            'date_end': fields.Date.today() + timedelta(days=365),
            'service_high_security': True,
        }).with_user(self.qa_user)
        self._sign_all(contract)
        with self.assertRaisesRegex(UserError, 'enter the background check of Unchecked Driver'):
            contract.action_activate()
        driver.write({'background_check_date': '2025-01-01',
                      'background_check_valid_until': '2025-12-31'})
        with self.assertRaisesRegex(UserError, 'no driver of Secure Co has a valid'):
            contract.action_activate()
        driver.background_check_valid_until = '2099-12-31'
        contract.action_activate()
        self.assertEqual(contract.state, 'active')

    def test_expected_delivery_in_the_past_blocks_dispatch(self):
        shipment = self._ready()
        now = fields.Datetime.now()
        shipment.write({'scheduled_date': now - timedelta(hours=3),
                        'expected_delivery_date': now - timedelta(hours=1)})
        with self.assertRaisesRegex(UserError, 'already past'):
            shipment.action_dispatch()

    def test_crew_expiry_reminder(self):
        soon = fields.Date.today() + timedelta(days=10)
        self.driver.driving_licence_valid_until = soon
        self.assertEqual(self.driver.transport_qualification_state, 'expiring')
        Contract = self.env['pharma.transport.contract'].sudo()  # runs as the cron user
        Contract._cron_contract_validity()
        reminders = self.driver.activity_ids.filtered(
            lambda a: a.summary == 'Driver qualification expiring')
        self.assertEqual(len(reminders), 1)
        self.assertEqual(reminders.date_deadline, soon)
        Contract._cron_contract_validity()
        self.assertEqual(len(self.driver.activity_ids.filtered(
            lambda a: a.summary == 'Driver qualification expiring')), 1)

    def test_transporter_is_not_crew(self):
        self.assertFalse(self.carrier.transport_qualification_state)
        self.assertEqual(self.carrier._pharma_crew_issues(fields.Date.today()),
                         ['not registered as a driver or escort'])

    def test_new_contact_has_no_transport_role(self):
        """Most contacts take no part in transport: they default to No and
        cannot crew or carry a shipment."""
        contact = self.env['res.partner'].sudo().create({'name': 'Office Clerk',
                                                         'parent_id': self.carrier.id})
        self.assertEqual(contact.transport_role, 'none')
        self.assertFalse(contact.transport_qualification_state)
        shipment = self._empty_shipment(transporter_id=self.carrier.id)
        with self.assertRaisesRegex(UserError, 'Driver or Escort role'):
            shipment.driver_ids = [Command.link(contact.id)]
