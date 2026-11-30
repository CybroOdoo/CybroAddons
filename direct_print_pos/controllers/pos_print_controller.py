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
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo import http
from odoo.http import request
import base64
from printnodeapi.gateway import Gateway

class DirectPrintPOSController(http.Controller):

    @http.route('/pos/print_receipt_custom', type='json', auth='user')
    def print_receipt_custom(self, order_id=None):
        """
            Generate and print a POS receipt PDF using a custom QWeb template and PrintNode.
            This method performs the following steps:
            1. Verifies whether POS template printing is enabled via system configuration.
            2. Validates the provided POS order ID and ensures the order exists.
            3. Resolves the POS print template and renders the POS receipt PDF
               using its configured QWeb report action.
            4. Resolves the printer(s) configured on the current company:
               - Uses multiple printers if enabled.
               - Falls back to a single printer otherwise.
            5. Sends the generated PDF to PrintNode for printing as base64 data.

            :param int order_id: ID of the POS order for which the receipt is printed.
            :return: Dictionary indicating success or failure.
            :rtype: dict

            :raises ValidationError: If required configuration or printer setup is missing.
        """
        enable_pos_templates = request.env['ir.config_parameter'].sudo().get_param(
            'direct_print_pos.enable_pos_templates'
        )
        if not enable_pos_templates or enable_pos_templates == 'False':
            return {
                "success": False,
                "error": "Please enable POS template in the settings."
            }
        if not order_id:
            return {"error": "Order ID is required"}

        order = request.env['pos.order'].browse(order_id)
        if not order.exists():
            return {"error": f"Order with ID {order_id} not found"}

        # Resolve POS print template and report
        template = request.env['pos.print.template'].search([('is_default', '=', True)], limit=1)
        if not template:
            template = request.env['pos.print.template'].search([], limit=1)

        report = template.report_id if template and template.report_id else None
        if not report:
            report = request.env.ref(
                'direct_print_pos.action_report_pos_receipt_direct_print',
                raise_if_not_found=False
            )

        if not report:
            return {
                "success": False,
                "error": "No POS receipt report configured."
            }

        # Generate PDF using resolved template report
        pdf_content, _ = request.env['ir.actions.report']._render_qweb_pdf(
            report,
            [order.id]
        )
        # ------------------ PrintNode Integration ------------------
        company = request.env.company

        # Validate printer selection
        if company.multiple_printers:
            printer_ids = [rec.id_of_printer for rec in company.printers_ids]
            if not printer_ids:
                return {
                    "success": False,
                    "error": "Please select at least one printer."
                }

        else:
            if not company.available_printers_id:
                return {
                    "success": False,
                    "error": "Please select a printer."
                }
            printer_ids = [company.available_printers_id.id_of_printer]

        encoded_pdf = base64.b64encode(pdf_content).decode('utf-8')

        # Send to PrintNode
        gateway = Gateway(url='https://api.printnode.com/', apikey=company.api_key_print_node)

        for printer in printer_ids:
            gateway.PrintJob(
                printer=int(printer),
                options={"copies": 1},
                base64=encoded_pdf
            )
        return {
            "success": True
        }
