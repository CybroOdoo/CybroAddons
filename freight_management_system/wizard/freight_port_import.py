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
from odoo import fields, models
from odoo.exceptions import UserError

from ..models.freight_access import check_stock_manager


class FreightPortImport(models.TransientModel):
    """Wizard to import and refresh world ports and airports from UN/LOCODE and OurAirports."""

    _name = 'freight.port.import'
    _description = 'Import World Ports and Airports'

    import_sea = fields.Boolean(string='Seaports', default=True, help="UN/LOCODE locations with a port function.")
    import_inland = fields.Boolean(
        string='Inland Depots / ICDs', help="UN/LOCODE multimodal terminals (inland container depots, dry ports).")
    import_air = fields.Boolean(
        string='Airports', default=True, help="OurAirports: open large and medium airports with an IATA code.")
    include_small_airports = fields.Boolean(help="Also import small airports that have an IATA code.")
    country_ids = fields.Many2many(
        'res.country', string='Countries',
        help="Leave empty to import the whole world (about 17,000 seaports and 4,500 airports).")
    overwrite = fields.Boolean(
        string='Refresh Existing Records',
        help="Overwrite names, cities and coordinates of ports already in the database. "
             "Otherwise only their empty fields are filled.")

    def action_import(self):
        """Import selected port and airport types and show a summary notification."""
        self.ensure_one()
        check_stock_manager(self.env, self.env._("import ports and airports"))
        port_types = [
            port_type for port_type, selected in (
                ('sea', self.import_sea), ('inland', self.import_inland), ('air', self.import_air),
            ) if selected
        ]
        if not port_types:
            raise UserError(self.env._("Select at least one type of location to import."))
        result = self.env['freight.port']._sync_world_ports(
            port_types,
            countries=self.country_ids,
            include_small_airports=self.include_small_airports,
            overwrite=self.overwrite,
        )
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'title': self.env._("Ports and airports imported"),
                'message': self.env._(
                    "%(created)s created, %(updated)s updated.", created=result['created'], updated=result['updated']),
                'next': self.env['ir.actions.act_window']._for_xml_id('freight_management_system.freight_port_action'),
            },
        }

