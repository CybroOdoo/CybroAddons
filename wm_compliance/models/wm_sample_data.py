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

from odoo import Command, api, models


class WmSampleData(models.AbstractModel):
    """Hazardous waste manifests, one completed and one draft."""
    _inherit = 'wm.sample.data'

    @api.model
    def _load_compliance_samples(self):
        if self._run_once('compliance'):
            self._as_manager()._build_hazardous_manifest()

    def _build_hazardous_manifest(self):
        done = self._add_xmlid('wm_compliance.manifest_done', self._create_manifest([
            ('wm_base.category_solvents', 'wm_collection.product_solvents', 640, '4 fûts de 200 L, étiquetés « Inflammable »'),
            ('wm_base.category_soiled_packaging', 'wm_collection.product_soiled_drums', 180, '12 fûts vides et 2 sacs de chiffons'),
        ]))
        done.action_submit()
        done.action_collect()
        done.action_dispose()

        # Ready to run live
        self._add_xmlid('wm_compliance.manifest_live', self._create_manifest([
            ('wm_base.category_solvents', 'wm_collection.product_solvents', 480, '3 fûts de 200 L, étiquetés « Inflammable »'),
            ('wm_base.category_soiled_packaging', 'wm_collection.product_soiled_drums', 95, '6 fûts vides et 1 sac de chiffons'),
        ]))

    def _create_manifest(self, lines):
        return self.env['wm.compliance.manifest'].create({
            'generator_id': self._ref('wm_base.partner_peintures').id,
            'transporter_id': self.env.ref('base.main_company').partner_id.id,
            'disposal_facility_id': self._ref('wm_base.facility_diamniadio').id,
            'transport_mode': 'road',
            'manifest_date': self._today(),
            'compliance_code_ids': [Command.set([self._ref('wm_compliance.code_y6').id, self._ref('wm_compliance.code_y12').id])],
            'line_ids': [Command.create({
                'waste_category_id': self._ref(category).id,
                'product_id': self._ref(product).id,
                'quantity': quantity,
                'uom_id': self.env.ref('uom.product_uom_kgm').id,
                'notes': notes,
            }) for category, product, quantity, notes in lines],
        })
