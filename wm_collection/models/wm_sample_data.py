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

from odoo import Command, api, models
from odoo.exceptions import UserError
from odoo.tools import BinaryBytes, file_open

FRENCH_PRODUCT_NAMES = {
    'wm_collection.product_used_oil': 'Huile moteur et hydraulique usagée',
    'wm_collection.product_solvents': 'Solvants de peinture usés',
    'wm_collection.product_soiled_drums': 'Fûts et chiffons souillés de peinture',
    'wm_collection.product_oil_filters': 'Filtres à huile usagés',
    'wm_collection.product_ordinary': 'Déchets non dangereux du camp',
    'wm_collection.product_plastic_bottles': 'Bouteilles plastiques collectées',
}


class WmSampleData(models.AbstractModel):
    """Company, users, and the collection side of the samples."""
    _inherit = 'wm.sample.data'

    @api.model
    def _prepare_sample_company(self):
        """Set up the untouched main company as the Dakar operator.

        Runs before the products are created, so that they get the Senegalese
        taxes. A company that was renamed keeps its settings, and nothing is
        generated in a company that already has accounting entries.
        """
        params = self.env['ir.config_parameter'].sudo()
        if params.get_str('wm_base.sample_data'):
            return
        company = self.env.ref('base.main_company')
        has_books = self.env['account.move'].sudo().search_count([('company_id', '=', company.id)], limit=1)
        params.set_str('wm_base.sample_data', 'skip' if has_books else 'load')
        if has_books or not company.name.startswith('My Company'):
            return

        french = self.env['res.lang']._activate_lang('fr_FR')
        self.env['ir.module.module'].search([('state', '=', 'installed')])._update_translations(french.code)
        xof = self.env.ref('base.XOF')
        xof.active = True
        with file_open('wm_collection/static/src/img/sample_company_logo.png', 'rb') as logo:
            logo_data = BinaryBytes(logo.read())
        company.write({
            'name': 'Teranga Valorisation Environnement SARL',
            'street': 'Lot 48, Zone Industrielle de Mbao',
            'city': 'Dakar',
            'zip': '12500',
            'state_id': False,
            'country_id': self.env.ref('base.sn').id,
            'phone': '+221 33 800 00 10',
            'email': 'contact@teranga-valorisation.example',
            'website': 'https://teranga-valorisation.example',
            'vat': False,
            'currency_id': xof.id,
            'logo': logo_data,
            # No SMS prompt or message when a delivery is validated
            'stock_text_confirmation': False,
        })
        company.partner_id.write({'lang': 'fr_FR', 'tz': 'Africa/Dakar', 'is_transporter': True})
        self.env['account.chart.template'].try_loading('sn', company)
        company.currency_id = xof
        # When accounting is installed in the same run, Odoo loads its default
        # chart at the very end and would replace the Senegalese one
        if hasattr(self.env.registry, '_auto_install_template'):
            del self.env.registry._auto_install_template
        self.env.ref('base.user_admin').tz = 'Africa/Dakar'

    @api.model
    def _load_collection_samples(self):
        """Users, an inspected truck and the used oil pickups."""
        if not self._run_once('collection'):
            return
        self._set_french_names(FRENCH_PRODUCT_NAMES)
        params = self.env['ir.config_parameter'].sudo()
        params.set_bool('wm_collection.use_facility_gate_entry', True)
        params.set_bool('wm_collection.use_hazardous_waste', True)
        self.env.ref('wm_collection.menu_wm_facility_gate_entry').active = True
        self._create_users()
        self._check_vehicle()
        self._as_manager()._build_used_oil()

    def _as_manager(self):
        """Work as the operations manager, whose name then appears on documents.

        PDFs are not generated (``wm_sample_data``): while modules are being
        installed the web server cannot supply their styles. They can be printed
        as usual afterwards.
        """
        return self.with_user(self._ref('wm_collection.user_manager')).sudo().with_context(
            lang='fr_FR', tz='Africa/Dakar', wm_sample_data=True)

    def _validate_pickings(self, pickings):
        for picking in pickings:
            picking.action_assign()
            for move in picking.move_ids:
                move.write({'quantity': move.product_uom_qty, 'picked': True})
            picking.button_validate()
            if picking.state != 'done':
                raise UserError(self.env._("Transfer %s could not be completed.", picking.name))

    def _create_users(self):
        """The driver and the operations manager. No password is set here: an
        administrator sets one before they can log in."""
        Users = self.env['res.users'].with_context(no_reset_password=True)
        driver = Users.create({
            'name': 'Moussa Diallo',
            'login': 'moussa.diallo',
            'partner_id': self._ref('wm_base.partner_driver').id,
            'lang': 'fr_FR',
            'tz': 'Africa/Dakar',
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('wm_base.group_wm_driver').id])],
        })
        self._add_xmlid('wm_collection.user_driver', driver)
        manager_groups = [
            'base.group_user', 'wm_base.group_wm_ops_manager', 'wm_base.group_wm_finance',
            'wm_base.group_wm_compliance_officer', 'stock.group_stock_manager',
            'account.group_account_invoice',
        ]
        manager = Users.create({
            'name': 'Aïssatou Ndiaye',
            'login': 'aissatou.ndiaye',
            'lang': 'fr_FR',
            'tz': 'Africa/Dakar',
            'group_ids': [Command.set([self.env.ref(group).id for group in manager_groups])],
        })
        manager.partner_id.function = "Responsable d'exploitation"
        self._add_xmlid('wm_collection.user_manager', manager)

    def _check_vehicle(self):
        """Record a passed pre-trip inspection for the truck."""
        items = self.env['wm.checklist.item'].search([('checklist_type', '=', 'pre_trip')])
        vehicle = self._ref('wm_collection.vehicle_truck')
        today = self._today()
        return self.env['wm.vehicle.maintenance.checklist'].create({
            'name': f"PRE/{vehicle.license_plate}/{today:%Y-%m-%d}",
            'vehicle_id': vehicle.id,
            'checklist_type': 'pre_trip',
            'date': today,
            'state': 'checked',
            'line_ids': [Command.create({'item_id': item.id, 'is_passed': True}) for item in items],
        })

    def _build_used_oil(self):
        oil = self._ref('wm_collection.product_used_oil')
        category = self._ref('wm_base.category_used_oil')
        day = self._today() - timedelta(days=1)

        # Pickup: six 200 L drums, 1,200 L at 0.88 kg/L
        order = self._add_xmlid('wm_collection.oil_order_done', self.env['wm.collection.order'].create({
            'partner_id': self._ref('wm_base.partner_garage_ndiambour').id,
            'collection_point_id': self._ref('wm_collection.point_garage').id,
            'vehicle_id': self._ref('wm_collection.vehicle_truck').id,
            'driver_id': self._ref('wm_base.partner_driver').id,
            'scheduled_start': self._at(day, 9),
            'scheduled_end': self._at(day, 10),
            'estimated_weight': 1056,
            'order_line_ids': [Command.create({
                'category_id': category.id, 'product_id': oil.id,
                'estimated_weight': 1056, 'weight': 1056,
            })],
        }))
        order.action_dispatch()
        order.action_start()
        order.write({'actual_start': self._at(day, 9, 5), 'actual_end': self._at(day, 9, 50)})
        order.action_complete()

        # Weighing at the facility gate
        gate = order.gate_entry_ids[:1]
        gate.write({'line_ids': [Command.create({
            'waste_category_id': category.id, 'estimated_weight': 1056, 'accepted_weight': 1056,
            'notes': '6 fûts de 200 L, plombs intacts',
        })]})
        gate.action_start_weighing()
        gate.action_process_reconciliation()

        # Inspection, then into stock
        batch = self._add_xmlid('wm_collection.oil_batch_done', order._get_linked_waste_batches()[:1])
        batch.action_start_inspection()
        inspection = batch.inspection_ids[:1]
        inspection.write({
            'quality_grade': 'grade_a', 'contamination_percentage': 1.5,
            'moisture_percentage': 3.0, 'hazard_verified': True,
            'notes': "Teneur en eau conforme. Aucune trace de PCB au test rapide.",
        })
        inspection.action_pass_inspection()
        batch.action_receive_batch()
        batch.action_move_to_stock()

        # Ready to run live: five drums at the bus depot
        self._add_xmlid('wm_collection.oil_order_live', self.env['wm.collection.order'].create({
            'partner_id': self._ref('wm_base.partner_transport_sine').id,
            'collection_point_id': self._ref('wm_collection.point_transport_sine').id,
            'vehicle_id': self._ref('wm_collection.vehicle_truck').id,
            'driver_id': self._ref('wm_base.partner_driver').id,
            'scheduled_start': self._at(self._today(), 16),
            'scheduled_end': self._at(self._today(), 17),
            'estimated_weight': 880,
            'order_line_ids': [Command.create({
                'category_id': category.id, 'product_id': oil.id, 'estimated_weight': 880,
            })],
        }))
