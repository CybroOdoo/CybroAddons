# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestAssetLifecycle(AccountingKitTestCommon):
    """depreciation methods and start, imported assets, value
    decrease, partial disposal, sale through an invoice, assets from bills,
    lock dates and the asset report."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Asset = cls.env['account.asset.asset']
        cls.yearly = cls.make_category('Kit yearly', method_period=12, method_number=5)
        cls.monthly = cls.make_category('Kit monthly', method_period=1, method_number=12)

    @classmethod
    def make_category(cls, name, **vals):
        return cls.env['account.asset.category'].create(dict({
            'name': name, 'company_id': cls.company.id, 'price': 0,
            'account_asset_id': cls.kit_account('asset_fixed').id,
            'account_depreciation_id': cls.kit_account('asset_non_current').id,
            'account_depreciation_expense_id': cls.kit_account('expense_depreciation').id,
            'account_disposal_id': cls.kit_account('expense').id,
            'journal_id': cls.kit_journal('general').id,
            'method': 'linear', 'method_time': 'number', 'type': 'purchase'}, **vals))

    def make_asset(self, category, value, start, **vals):
        values = {'name': 'Kit lifecycle asset', 'category_id': category.id, 'value': value,
                  'date': start, 'company_id': self.company.id,
                  'currency_id': self.company.currency_id.id}
        values.update(self.Asset.onchange_category_id_values(category.id)['value'])
        values.update(vals)
        return self.Asset.create(values)

    @staticmethod
    def amounts(asset):
        return [round(line.amount, 2) for line in asset.depreciation_line_ids.sorted('depreciation_date')]

    # ------------------------------------------------------------------
    # methods and start
    # ------------------------------------------------------------------
    def test_declining_then_straight_line(self):
        """Declining while it gives more than the residual spread evenly over
        the entries left, then straight line; the board adds up."""
        asset = self.make_asset(self.yearly, 1000, date(self.year - 6, 3, 10),
                                method='declining_to_linear', method_progress_factor=0.4)
        asset.compute_depreciation_board()
        self.assertEqual(self.amounts(asset), [400.0, 240.0, 144.0, 108.0, 108.0])

    def test_annual_rate(self):
        """The annual rate gives the number of entries (straight line) or
        the factor of one period (declining)."""
        form = Form(self.env['account.asset.category'])
        form.name = 'Kit rate'
        form.account_asset_id = self.kit_account('asset_fixed')
        form.account_depreciation_id = self.kit_account('asset_non_current')
        form.account_depreciation_expense_id = self.kit_account('expense_depreciation')
        form.journal_id = self.kit_journal('general')
        form.method = 'linear'
        form.method_period = 12
        form.annual_rate = 20
        self.assertEqual(form.method_number, 5)
        form.method_period = 1
        self.assertEqual(form.method_number, 60)
        form.method = 'degressive'
        form.method_period = 12
        form.annual_rate = 40
        self.assertAlmostEqual(form.method_progress_factor, 0.4)
        category = form.save()
        self.assertEqual(self.Asset.onchange_category_id_values(category.id)['value']['annual_rate'], 40)

    def test_start_policy(self):
        """Start of the period (default), the acquisition date pro rata, or
        the next period: the first line's date and amount follow."""
        start = date(self.year - 2, 4, 16)
        period = self.make_asset(self.monthly, 1200, start)
        period.compute_depreciation_board()
        first = period.depreciation_line_ids.sorted('depreciation_date')[:1]
        self.assertEqual(first.depreciation_date, date(self.year - 2, 4, 1))
        self.assertEqual(period.start_policy, 'period')
        following = self.make_asset(self.monthly, 1200, start, start_next_period=True)
        following.compute_depreciation_board()
        self.assertEqual(following.start_policy, 'next_period')
        self.assertEqual(following.depreciation_line_ids.sorted('depreciation_date')[:1].depreciation_date,
                         date(self.year - 2, 5, 1))
        self.assertEqual(len(following.depreciation_line_ids), 12)
        prorata = self.make_asset(self.monthly, 1200, start)
        prorata.start_policy = 'prorata'
        self.assertTrue(prorata.prorata)
        self.assertFalse(prorata.start_next_period)
        prorata.compute_depreciation_board()
        self.assertAmount(prorata.depreciation_line_ids.sorted('depreciation_date')[:1].amount, 100 * 15 / 30)
        self.assertAmount(sum(prorata.depreciation_line_ids.mapped('amount')), 1200)

    # ------------------------------------------------------------------
    # imported assets, value decrease, partial disposal, sale
    # ------------------------------------------------------------------
    def months_back(self, months):
        return (self.today - relativedelta(months=months)).replace(day=1)

    def test_imported_asset(self):
        """Depreciation before import is not spread again: the board starts
        after the periods already depreciated, with that many entries less."""
        start = date(self.year + 1, 1, 1)
        asset = self.make_asset(self.monthly, 1200, start, imported_depreciation=300, imported_periods=3)
        asset.compute_depreciation_board()
        lines = asset.depreciation_line_ids.sorted('depreciation_date')
        self.assertEqual(len(lines), 9)
        self.assertEqual(lines[0].depreciation_date, date(self.year + 1, 4, 1))
        self.assertAmount(sum(lines.mapped('amount')), 900)
        self.assertAmount(asset.value_residual, 900)
        self.assertAmount(lines[-1].depreciated_value, 1200)

    def test_value_decrease(self):
        """A decrease credits the asset account, lowers the value and is
        spread on the board; more than the residual is refused."""
        asset = self.make_asset(self.monthly, 1200, self.months_back(3))
        asset.validate()
        residual = asset.value_residual
        impairment = self.kit_account('expense')
        wizard = self.env['asset.revaluation'].create({
            'asset_id': asset.id, 'direction': 'decrease', 'value_increase': 200,
            'account_id': impairment.id})
        wizard.action_revaluate()
        self.assertAmount(asset.value, 1000)
        self.assertAmount(asset.value_residual, residual - 200)
        move = asset.disposal_move_ids
        self.assertEqual(move.source_asset_id, asset)
        self.assertAmount(move.line_ids.filtered(lambda l: l.account_id == asset.account_asset_id).credit, 200)
        rest = asset.depreciation_line_ids.filtered(lambda l: not l.move_id)
        self.assertAmount(sum(rest.mapped('amount')), asset.value_residual)
        with self.assertRaises(UserError):
            asset._revaluate(-(asset.value_residual + 1), self.today, impairment)

    def test_partial_disposal(self):
        """Disposing of a share removes that share of the value and of the
        depreciation booked; the asset keeps running on the rest."""
        asset = self.make_asset(self.monthly, 1200, self.months_back(3))
        asset.validate()
        booked = asset._get_accumulated_depreciation()
        move = asset._dispose(self.today, percent=25)
        self.assertEqual(asset.state, 'open')
        self.assertAmount(asset.value, 900)
        self.assertAmount(asset._get_accumulated_depreciation(), booked * 0.75)
        self.assertAmount(sum(move.line_ids.mapped('debit')), sum(move.line_ids.mapped('credit')))
        self.assertAmount(move.line_ids.filtered(lambda l: l.account_id == asset.account_asset_id).credit, 300)
        rest = asset.depreciation_line_ids.filtered(lambda l: not l.move_id)
        self.assertAmount(sum(rest.mapped('amount')), asset.value_residual)
        self.assertAmount(asset.value_residual, 900 - booked * 0.75)

    def test_sale_through_invoice(self):
        """Selling through a customer invoice: the disposal entry debits the
        account the invoice credited (cleared) and books the gain/loss."""
        asset = self.make_asset(self.monthly, 1200, self.months_back(3))
        asset.validate()
        clearing = self.kit_account('income_other')
        customer = self.env['res.partner'].create({'name': 'Kit Asset Buyer'})
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': customer.id, 'invoice_date': self.today,
            'invoice_line_ids': [Command.create({'name': 'Sold asset', 'quantity': 1, 'price_unit': 1000,
                                                 'account_id': clearing.id, 'tax_ids': [Command.clear()]})]})
        invoice.action_post()
        line = invoice.invoice_line_ids
        wizard = self.env['asset.dispose'].create({'asset_id': asset.id, 'disposal_type': 'sale', 'sale_line_id': line.id})
        wizard._onchange_sale_line_id()
        self.assertAmount(wizard.sale_value, 1000)
        self.assertEqual(wizard.sale_account_id, clearing)
        wizard.action_dispose()
        self.assertEqual(asset.state, 'close')
        self.assertEqual(asset.sale_invoice_id, invoice)
        lines = self.env['account.move.line'].search([('account_id', '=', clearing.id), ('parent_state', '=', 'posted'),
                                                      ('move_id', 'in', (invoice | asset.disposal_move_ids).ids)])
        self.assertAmount(sum(lines.mapped('balance')), 0)

    # ------------------------------------------------------------------
    # assets from bills, lock dates
    # ------------------------------------------------------------------
    def bill(self, account, quantity, price):
        vendor = self.env['res.partner'].create({'name': 'Kit Asset Vendor'})
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': vendor.id, 'invoice_date': self.today,
            'invoice_line_ids': [Command.create({'name': 'Kit laptops', 'quantity': quantity, 'price_unit': price,
                                                 'account_id': account.id, 'tax_ids': [Command.clear()]})]})
        bill.action_post()
        return bill

    def test_assets_from_bill_account(self):
        """A bill line on the asset account of a model set to create from
        bill lines gives an asset without product or model on the line; one
        asset per unit when the model says so."""
        account = self.env['account.account'].create({
            'name': 'Kit IT equipment', 'code': 'KIT2181', 'account_type': 'asset_fixed'})
        model = self.make_category('Kit IT', account_asset_id=account.id, method_period=12, method_number=3,
                                   create_from_account=True)
        bill = self.bill(account, 1, 900)
        asset = self.Asset.search([('invoice_id', '=', bill.id)])
        self.assertEqual(asset.category_id, model)
        self.assertAmount(asset.value, 900)
        model.split_per_unit = True
        bill = self.bill(account, 3, 400)
        assets = self.Asset.search([('invoice_id', '=', bill.id)])
        self.assertEqual(len(assets), 3)
        self.assertEqual(sorted(assets.mapped('value')), [400.0, 400.0, 400.0])
        self.assertIn('(3/3)', ' '.join(assets.mapped('name')))
        other = self.env['account.account'].create({
            'name': 'Kit office supplies', 'code': 'KIT6100', 'account_type': 'expense'})
        bill = self.bill(other, 1, 50)
        self.assertFalse(self.Asset.search([('invoice_id', '=', bill.id)]))

    def test_lock_date(self):
        """Depreciation due in a locked period is booked on the first open
        day; disposal and value changes in a locked period are refused."""
        lock = self.today.replace(day=1) - relativedelta(days=1)
        asset = self.make_asset(self.monthly, 1200, (lock - relativedelta(months=2)).replace(day=1))
        self.company.fiscalyear_lock_date = lock
        asset.validate()
        dates = asset.depreciation_line_ids.move_id.mapped('date')
        self.assertTrue(dates)
        self.assertTrue(all(day > lock for day in dates))
        with self.assertRaises(UserError):
            asset._dispose(lock, percent=50)
        with self.assertRaises(UserError):
            asset._revaluate(100, lock, self.kit_account('equity'))

    # ------------------------------------------------------------------
    # Depreciation Summary
    # ------------------------------------------------------------------
    def movements(self, date_from, date_to, **options):
        values = {'date_preset': 'custom', 'date_from': fields.Date.to_string(date_from),
                  'date_to': fields.Date.to_string(date_to), 'unfold_all': True}
        values.update(options)
        return self.by_id(self.dyn('asset_movements').get_report(values))

    def test_asset_movements(self):
        """Value and depreciation at the start, the period's additions,
        disposals and decreases, depreciation and removals, the values at
        the end; the net value matches the asset; a later period starts
        where this one ends; models total their assets."""
        start = self.months_back(3)
        asset = self.make_asset(self.monthly, 1200, start)
        asset.validate()
        asset._revaluate(600, self.today, self.kit_account('equity'))
        asset._dispose(self.today, percent=25)
        booked = asset._get_accumulated_depreciation()
        lines = self.movements(start, self.today)
        row = lines['asset_%s' % asset.id]['columns']
        self.assertAmount(row[0], 0)
        self.assertAmount(row[1], 1800)
        self.assertAmount(row[2], 450)
        self.assertAmount(row[3], 1350)
        self.assertAmount(row[7], booked)
        self.assertAmount(row[5] - row[6], booked)
        self.assertAmount(row[8], asset.value_residual)
        model = lines['model_%s' % self.monthly.id]['columns']
        self.assertAmount(model[3], 1350)
        later = self.movements(self.today + relativedelta(days=1), self.today + relativedelta(days=2))
        row = later['asset_%s' % asset.id]['columns']
        self.assertAmount(row[0], 1350)
        self.assertAmount(row[4], booked)
        self.assertAmount(row[1] + row[2] + row[6], 0)

    def test_link_old_value_entries(self):
        """Upgrade: disposal and revaluation entries booked before the
        link existed are linked back to their asset by their reference and
        a line on the asset account, and then show in Fixed Asset
        Movements; ambiguous or unrelated entries are left alone; a second
        run links nothing."""
        start = self.months_back(2)
        revalued = self.make_asset(self.monthly, 1200, start, code='KIT-OLD-1')
        revalued.validate()
        revaluation = revalued._revaluate(300, self.today, self.kit_account('equity'))
        scrapped = self.make_asset(self.monthly, 600, start, code='KIT-OLD-2')
        scrapped.validate()
        disposal = scrapped._dispose(self.today)
        (revaluation | disposal).source_asset_id = False  # as booked by earlier versions
        twin_a = self.make_asset(self.monthly, 100, start, code='KIT-TWIN')
        self.make_asset(self.monthly, 100, start, code='KIT-TWIN')
        ambiguous = self.kit_entry(self.today, [
            (twin_a.account_asset_id, 0, 50), (self.kit_account('expense'), 50, 0)])
        ambiguous.ref = 'Disposal of KIT-TWIN'
        unrelated = self.kit_entry(self.today, [
            (self.kit_account('expense'), 10, 0), (self.kit_account('asset_cash'), 0, 10)])
        unrelated.ref = 'Disposal of KIT-OLD-1'
        self.assertEqual(self.Asset._link_old_value_entries(), 2)
        self.assertEqual(revaluation.source_asset_id, revalued)
        self.assertEqual(disposal.source_asset_id, scrapped)
        self.assertFalse(ambiguous.source_asset_id)
        self.assertFalse(unrelated.source_asset_id)
        self.assertEqual(self.Asset._link_old_value_entries(), 0)
        gone = self.movements(start, self.today)['asset_%s' % scrapped.id]['columns']
        self.assertAmount(gone[2], 600)
        self.assertAmount(gone[3], 0)

    def test_asset_movements_imported_and_closed(self):
        """Depreciation before import counts at the acquisition; a scrapped
        asset shows its disposal, and leaves the report when sold and
        scrapped assets are hidden."""
        start = self.months_back(2)
        imported = self.make_asset(self.monthly, 1200, start, imported_depreciation=600, imported_periods=6)
        imported.validate()
        scrapped = self.make_asset(self.monthly, 600, start)
        scrapped.validate()
        scrapped._dispose(self.today)
        lines = self.movements(start, self.today)
        row = lines['asset_%s' % imported.id]['columns']
        self.assertAmount(row[5], imported._get_accumulated_depreciation())
        self.assertGreaterEqual(row[5], 600)
        gone = lines['asset_%s' % scrapped.id]['columns']
        self.assertAmount(gone[2], 600)
        self.assertAmount(gone[3], 0)
        self.assertAmount(gone[7], 0)
        self.assertNotIn('asset_%s' % scrapped.id,
                         self.movements(start, self.today, include_closed=False))
        html = self.pdf_html('asset_movements', {'date_preset': 'custom',
                                                 'date_from': fields.Date.to_string(start),
                                                 'date_to': fields.Date.to_string(self.today)})
        self.assertIn('Depreciation Summary', html)
