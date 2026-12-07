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
from odoo import http
from odoo.http import request


def _image_b64(product):
    """Return the product thumbnail as a base64 string usable in a data URI.

    Since 20.0 binary fields hold a BinaryValue instead of base64 bytes.
    """
    image = product.image_128
    return image.to_base64() if image else False


def _pick_count_quant(quants):
    """Return the single quant a barcode count applies to, preferring loose stock.

    A product (or lot) can have several quants in one location, one per
    package; counting must land on one of them, not on all at once.
    """
    return quants.filtered(lambda quant: not quant.package_id)[:1] or quants[:1]


def _adjustment_card(quant):
    """Values of an inventory adjustment card for the given quant."""
    return {
        'type': 'product',
        'id': quant.id,
        'location': quant.location_id.complete_name,
        'location_id': quant.location_id.id,
        'image': _image_b64(quant.product_id),
        'product': quant.product_id.id,
        'product_code': quant.product_id.default_code,
        'product_name': quant.product_id.name,
        'lot_id': quant.lot_id.name or False,
        'package': quant.package_id.name or False,
        'uom': quant.uom_id.name,
        'quantity': quant.quantity,
        'inv_quantity': quant.inventory_quantity,
    }


class CustomBarcode(http.Controller):
    """
    In the class CustomBarcode checking the product/location/operation type/ batch
    while scanning a barcode.
    """

    @property
    def barcode_model(self):
        """
        Provides access to the 'barcode.management' model in Odoo.
        """
        return request.env["barcode.management"]

    @http.route('/barcode/barcode-scanned', type='jsonrpc', auth='user')
    def barcode_scanned_operation(self, barcode, picking_id, batch_id=False):
        """
        Handles the barcode scanning operation for a given stock picking operation.
        """
        return self.barcode_model.search_barcode_in_models(barcode, picking_id, batch_id)

    @http.route('/barcode/main-barcode', type='jsonrpc')
    def product_barcode(self, code, company_id):
        """
        Resolves a scanned barcode to a product, location, or operation type and
        returns structured data for the barcode dashboard.

        If the barcode matches a product, product details are returned.
        If it matches a location, an internal stock transfer is automatically
        created with that location as the source. If it matches an operation type,
        a new transfer is created for that operation type.
        """
        barcode_product = request.env['product.product'].search([('barcode', '=', code)])
        barcode_location = request.env['stock.location'].search([('barcode', '=', code)])
        barcode_picking_type = request.env['stock.picking.type'].search([('barcode', '=', code)])
        data = {
            'type': 'no_data',
        }
        if barcode_product:
            data = {
                'id': barcode_product.id,
                'type': 'product',
                'name': barcode_product.name,
                'stock_list_view_id': request.env.ref(
                    'barcode_for_community.view_stock_quant_barcode_list').id,
            }
        elif barcode_location:
            picking_type = request.env['stock.picking.type'].search([('code', '=', 'internal'),
                                                                     ('company_id', '=', company_id)], limit=1)
            if not picking_type:
                # No active internal operation type (e.g. storage locations disabled)
                return data
            stock_transfer = request.env['stock.picking'].create({
                'picking_type_id': picking_type.id,
                'location_id': barcode_location.id,
                'location_dest_id': picking_type.default_location_dest_id.id or barcode_location.id,
                'with_barcode': True,
                'source_location_scanned': True,
            })

            data = {
                'location_id': barcode_location.id,
                'location_name': barcode_location.complete_name,
                'type': 'location',
                'stock_transfer_id': stock_transfer.id,
                'stock_transfer_name': stock_transfer.name
            }
        elif barcode_picking_type:
            stock_transfer = request.env['stock.picking'].create({
                'picking_type_id': barcode_picking_type.id,
                'location_id': barcode_picking_type.default_location_src_id.id if barcode_picking_type.
                default_location_src_id else request.env.ref('stock.stock_location_suppliers').id,
                'location_dest_id': barcode_picking_type.default_location_dest_id.id if barcode_picking_type.
                default_location_dest_id else request.env.ref('stock.stock_location_customers').id,
                'with_barcode': True
            })
            data = {
                'type': 'operation_type',
                'stock_transfer_id': stock_transfer.id,
                'stock_transfer_name': stock_transfer.name
            }
        return data

    @http.route('/inventory_commands', type='jsonrpc')
    def print_pdf_for_inventory_commands(self, code, id):
        """
        Function For printing delivery slip or operation report or performing
        'action_record_components' action
        """
        obj = request.env['stock.picking'].browse(int(id))
        if code == 'action_slip':
            return request.env.ref('stock.action_report_delivery').report_action(obj)
        elif code == 'action_picking':
            return request.env.ref('stock.action_report_picking').report_action(obj)
        elif code == 'print_batch':
            return request.env.ref('stock.action_report_picking_batch').report_action(
                request.env['stock.picking.batch'].browse(int(id)))
        return True

    @http.route('/barcode-location/product-barcode', type='jsonrpc')
    def product_location_barcode(self, code, location_id, destination, pick_id):
        """
        Resolves a scanned barcode for the barcode transfer view and returns the
        corresponding stock move or location record.

        Searches locations, product packaging, and products by barcode. For a
        matching product, the appropriate stock move is looked up or created in
        the given picking. The response encodes the barcode result type and the
        relevant record details.
        """
        barcode_location = request.env['stock.location'].search([('barcode', '=', code)])
        barcode_product = request.env['product.product'].search([('barcode', '=', code)])
        barcode_package = request.env['product.uom'].search([('barcode', '=', code)], limit=1)
        if barcode_location:
            data = {
                'type': 'location',
                'id': barcode_location.id,
                'name': barcode_location.complete_name
            }
        elif barcode_package:
            stock_move = request.env['stock.move'].search([('picking_id', '=', int(pick_id)),
                                                           ('product_id', '=', barcode_package.product_id.id)])
            if stock_move:
                stock_move.done_quantity += int(barcode_package.uom_id._compute_quantity(
                    1, barcode_package.product_id.uom_id))
                data = {
                    'type': 'exist_product',
                    'id': stock_move.id,
                    'quantity': stock_move.done_quantity,
                    'move_lines': stock_move.move_line_ids.read()
                }
            else:
                data = {
                    'type': 'no_package'
                }
        elif barcode_product:
            if barcode_product.is_storable:
                stock_move = request.env['stock.move'].search([('picking_id', '=', int(pick_id)),
                                                               ('product_id', '=', barcode_product.id)])
                if stock_move:
                    if barcode_product.tracking == 'serial':
                        move_lines_without_serial = stock_move.move_line_ids.filtered(
                            lambda line: not line.lot_name)

                        if move_lines_without_serial:
                            data = {
                                'type': 'exist_product_serial',
                                'id': stock_move.id,
                                'move_lines': stock_move.move_line_ids.read()
                            }
                        else:
                            request.env['stock.move.line'].create({
                                'move_id': stock_move.id,
                                'product_id': barcode_product.id,
                                'quantity': 1,
                                'location_id': stock_move.location_id.id,
                                'location_dest_id': stock_move.location_dest_id.id,
                            })
                            data = {
                                'type': 'exist_product_serial',
                                'id': stock_move.id,
                                'move_lines': stock_move.move_line_ids.read()
                            }

                    elif barcode_product.tracking == 'lot':
                        move_lines_without_lot = stock_move.move_line_ids.filtered(
                            lambda line: not line.lot_name)

                        if move_lines_without_lot:
                            data = {
                                'type': 'exist_product_lot',
                                'id': stock_move.id,
                                'move_lines': stock_move.move_line_ids.read()
                            }
                        else:
                            request.env['stock.move.line'].create({
                                'move_id': stock_move.id,
                                'product_id': barcode_product.id,
                                'quantity': 1,
                                'location_id': stock_move.location_id.id,
                                'location_dest_id': stock_move.location_dest_id.id,
                            })
                            data = {
                                'type': 'exist_product_lot',
                                'id': stock_move.id,
                                'move_lines': stock_move.move_line_ids.read()
                            }

                    else:
                        stock_move.done_quantity += 1
                        stock_move.with_barcode = True
                        data = {
                            'type': 'exist_product',
                            'id': stock_move.id,
                            'quantity': stock_move.done_quantity,
                            'move_lines': stock_move.move_line_ids.read()
                        }
                else:
                    picking = request.env['stock.picking'].browse(int(pick_id))
                    previous_moves_count = len(picking.move_ids)
                    picking.sudo().write({
                        'move_ids': [(0, 0, {
                            'product_id': barcode_product.id,
                            'quantity': 1,
                            'done_quantity': 1,
                            'with_barcode': True,
                            'location_id': location_id,
                            'location_dest_id': destination,
                            'description_picking': barcode_product.default_code + ' ' + barcode_product.name if barcode_product.default_code else barcode_product.name,
                        })]
                    })
                    stock_move = picking.move_ids[-1] if len(
                        picking.move_ids) > previous_moves_count else None
                    if barcode_product.tracking == 'serial':
                        move_lines_without_serial = stock_move.move_line_ids.filtered(
                            lambda line: not line.lot_name)

                        if move_lines_without_serial:
                            type = 'exist_product_serial'
                        else:
                            type = 'exist_product_serial'

                    elif barcode_product.tracking == 'lot':
                        move_lines_without_lot = stock_move.move_line_ids.filtered(lambda line: not line.lot_name)

                        if move_lines_without_lot:
                            type = 'exist_product_lot'

                        else:
                            type = 'exist_product_lot'

                    else:
                        type = 'product'

                    data = {
                        'type': type,
                        'id': stock_move.id,
                        'image': _image_b64(stock_move.product_id),
                        'product_code': stock_move.product_id.default_code,
                        'product_name': stock_move.product_id.name,
                        'quantity': stock_move.done_quantity,
                        'source': stock_move.location_id.complete_name,
                        'source_id': stock_move.location_id.id,
                        'destination': stock_move.location_dest_id.complete_name,
                        'destination_id': stock_move.location_dest_id.id,
                        'product_uom_qty': stock_move.product_uom_qty,
                        'next_serial_number': stock_move.next_serial,
                        'next_serial_count': stock_move.next_serial_count,
                        'tracking': stock_move.product_id.tracking or 'none',
                        'operation_type': stock_move.picking_type_id.code,
                        'move_line_ids': stock_move.move_line_ids.read(),
                        'line_quantity': int(
                            sum(stock_move.move_line_ids.filtered(lambda move: move.lot_serial_name)
                                .mapped('quantity'))),
                        'line_quant_int': int(
                            sum(stock_move.move_line_ids.filtered(lambda move: move.lot_serial_name)
                                .mapped('quantity'))),
                    }
            else:
                data = {
                    'type': 'not_storable',
                    'name': barcode_product.name,
                }
        else:
            data = {
                'type': False
            }
        return data

    def get_move_data(self, move_id, show_zero=True):
        """Return formatted stock move data for barcode operations."""
        return {
            'id': move_id.id,
            'res_model': "stock.move",
            'product': move_id.product_id.id,
            'product_name': move_id.product_id.name,
            'image': _image_b64(move_id.product_id),
            'product_code': move_id.product_id.default_code,
            'quantity': move_id.quantity if move_id.done_quantity else 0,
            'processed_quantity': move_id.quantity,
            'line_quantity': int(sum(move_id.move_line_ids.filtered(
                lambda move: move.lot_serial_name).mapped('quantity'))) if not show_zero else 0,
            'line_quant_int': int(sum(move_id.move_line_ids.filtered(
                lambda move: move.lot_serial_name).mapped('quantity'))),
            'destination': move_id.location_dest_id.complete_name,
            'source': move_id.location_id.complete_name,
            'source_id': move_id.location_id.id,
            'destination_id': move_id.location_dest_id.id,
            'next_serial_number': move_id.next_serial,
            'next_serial_count': move_id.next_serial_count,
            'product_uom_qty': move_id.product_uom_qty,
            'tracking': move_id.product_id.tracking or 'none',
            'operation_type': move_id.picking_type_id.code,
            'move_line_ids': move_id.move_line_ids.read(),
            'lot_name': "",
            'package_name': "",
            'overall_qty': 0

        }

    def get_move_line_data(self, line_id):
        """Return formatted stock move line data for barcode operations."""
        return {
            'id': line_id.id,
            'product': line_id.product_id.id,
            'res_model': "stock.move.line",
            'overall_qty': line_id.move_id.quantity,
            'product_name': line_id.product_id.name,
            'image': _image_b64(line_id.product_id),
            'product_code': line_id.product_id.default_code,
            'quantity': line_id.quantity if line_id.move_id.done_quantity else 0,
            'processed_quantity': line_id.quantity,
            'demand_quantity': line_id.move_id.quantity,
            'line_quantity': line_id.quantity,
            'line_quant_int': line_id.quantity,
            'destination': line_id.location_dest_id.complete_name,
            'source': line_id.location_id.complete_name,
            'source_id': line_id.location_id.id,
            'destination_id': line_id.location_dest_id.id,
            'next_serial_number': line_id.move_id.next_serial,
            'next_serial_count': line_id.move_id.next_serial_count,
            'product_uom_qty': line_id.move_id.product_uom_qty,
            'tracking': line_id.product_id.tracking or 'none',
            'operation_type': line_id.move_id.picking_type_id.code,
            'lot_name': line_id.lot_id.name,
            'package_name': line_id.result_package_id.name,
            'line_ids': line_id.read(),
        }

    @http.route('/barcode-location/get-product-data', type='jsonrpc')
    def product_stock_move_barcode(self, pick_id):
        """
        Retrieves product data for stock moves or move lines based on a given picking ID.

        This method fetches product information associated with stock moves or move lines in a stock picking.
        If the picking or specific moves within it are set to use barcode scanning (i.e., `with_barcode` is `True`),
        it retrieves detailed move line data via `get_move_line_data`. Otherwise, it returns general stock move
        data through `get_move_data`.
        """
        picking_id = request.env["stock.picking"].browse(int(pick_id))
        if picking_id.with_barcode:
            return [self.get_move_line_data(line_id) for line_id in
                    request.env['stock.move'].search([('picking_id', '=', int(pick_id))]).mapped("move_line_ids").sorted(key=lambda line: line.write_date)]
        else:
            records = []
            move_ids = request.env['stock.move'].search([('picking_id', '=', int(pick_id))])
            for move_id in move_ids:
                if move_id.with_barcode:
                    for line_id in move_id.move_line_ids:
                        records.append(self.get_move_line_data(line_id))
                else:
                    records.append(self.get_move_data(move_id))

            return records

    @http.route('/barcode-location/product-barcode-confirm', type='jsonrpc')
    def stock_picking_done(self, pick_id):
        """
        calling the method '_action_done' from 'stock.picking' while clicking
        confirm button in the barcode transfer view
        """
        # Let the operation type's backorder setting apply (Ask / Always / Never)
        return request.env['stock.picking'].browse(int(pick_id)).action_barcode_validate()

    @http.route('/barcode-adjustment/product-barcode', type='jsonrpc')
    def product_adjustment_barcode(self, code, location):
        """
        Getting data for scanned barcode item from the Barcode products view and
        return the corresponding record in 'stock.quant'.

        A scanned product or lot is counted on the existing quant of that
        product, lot and location (loose stock first), so applying the count
        corrects the on-hand quantity. A new quant is only created when the
        location holds no stock of it yet.
        """
        Quant = request.env['stock.quant']
        barcode_location = request.env['stock.location'].search([('barcode', '=', code)], limit=1)
        barcode_product = request.env['product.product'].search([('barcode', '=', code)], limit=1)
        barcode_lot = request.env['stock.lot'].search([('name', '=', code)], limit=1)
        if barcode_location:
            return {
                'type': 'location',
                'name': barcode_location.complete_name,
                'id': barcode_location.id
            }
        if barcode_product:
            product, lot = barcode_product, request.env['stock.lot']
        elif barcode_lot:
            product, lot = barcode_lot.product_id, barcode_lot
        else:
            return {'type': False}
        if not product.is_storable:
            return {
                'type': 'not_storable',
                'name': product.name
            }
        if not location:
            location = request.env['stock.picking.type'].search(
                [('code', '=', 'incoming'), ('company_id', '=', request.env.company.id)],
                limit=1).default_location_dest_id.id
        domain = [('product_id', '=', product.id), ('location_id', '=', location),
                  ('lot_id', '=', lot.id or False)]
        counted_quant = _pick_count_quant(Quant.search(
            domain + [('inventory_quantity_set', '=', True), ('created_custom_barcode', '=', True)]))
        if counted_quant:
            data = {
                'type': 'exist_product',
                'id': counted_quant.id,
                'lot_id': lot.name or False,
                'location_id': counted_quant.location_id.complete_name,
            }
            if product.tracking == 'serial':
                data['error'] = True
            else:
                counted_quant.inventory_quantity += 1
                data['error'] = False
            data['quantity'] = counted_quant.inventory_quantity
            return data
        quant = _pick_count_quant(Quant.search(domain))
        if quant:
            # Start the count from the scan, unless a count is already in progress
            quant.write({
                'inventory_quantity': quant.inventory_quantity + 1 if quant.inventory_quantity_set else 1,
                'inventory_quantity_set': True,
                'created_custom_barcode': True,
            })
        else:
            quant = Quant.create({
                'product_id': product.id,
                'location_id': location,
                'lot_id': lot.id or False,
                'quantity': 0,
                'inventory_quantity': 1,
                'inventory_diff_quantity': 1,
                'inventory_quantity_set': True,
                'created_custom_barcode': True
            })
        return _adjustment_card(quant)

    @http.route('/barcode/batch-barcode', type='jsonrpc')
    def get_batch_transfer(self, code, id, picking_type, locations):
        """
        Getting data for scanned barcode item from the Barcode batch view and
        return the corresponding record in 'stock.picking.batch'.
        """
        barcode_product = request.env['product.product'].search([('barcode', '=', code)])
        barcode_location = request.env['stock.location'].search([('barcode', '=', code)])
        if barcode_product and locations:

            data = locations
            move_id = request.env['stock.move'].create({
                'picking_id': int(data.get('pick_id')),
                'description_picking': barcode_product.name,
                'location_id': int(data.get('location_id')),
                'location_dest_id': int(data.get('location_dest_id')),
                'product_id': barcode_product.id,
                'uom_id': barcode_product.uom_id.id,
                'product_uom_qty': 1,
                'state': 'assigned',
                'quantity': 1
            })
            request.env['stock.move.line'].create({
                'move_id': move_id.id,
                'picking_id': int(id),
                'quantity_product_uom': move_id.product_uom_qty,
                'product_id': move_id.product_id.id,
                'uom_id': move_id.uom_id.id,
                'location_id': move_id.location_id.id,
                'location_dest_id': move_id.location_dest_id.id,
                'state': 'assigned',
                'batch_id': int(id)
            })

            data = {
                'move_line': request.env['stock.move.line'].search_read([
                    ('batch_id', '=', int(id)), ('product_id', '=', barcode_product.id)],
                    ["id", "product_id", "quantity_product_uom", "location_id", "location_dest_id", "picking_id",
                     "quantity_product_uom"])[0],
                'type': 'new_lines'
            } if locations else {'type': 'no_location'}
        elif barcode_location:
            picking_id = request.env['stock.picking'].search([('batch_id', '=', int(id))], limit=1)
            data = {
                'type': 'location',
                'location_id': barcode_location.id if picking_type == 'outgoing' else picking_id.location_id.id,
                'location_dest_id': barcode_location.id if picking_type == 'incoming' else
                picking_id.location_dest_id.id,
                'pick_id': picking_id.id
            }
        else:
            data = False
        return data

    @http.route('/barcode-batch/location-package', type='jsonrpc')
    def get_group_stock_tracking_lot(self, ):
        """
        Checking if the storage locations and batch is enabled or not.
        """
        return {
            'package': request.env.user.has_group('stock.group_tracking_lot'),
            'location': request.env.user.has_group('stock.group_stock_multi_locations')
        }

    @http.route('/barcode-batch/action_put_in_pack', type='jsonrpc')
    def action_package(self, id):
        """
        calling the method 'action_put_in_pack' from 'stock.picking.batch' while
        clicking confirm button in the barcode batch view
        """
        return request.env['stock.picking.batch'].browse(int(id)).action_put_in_pack()

    @http.route('/barcode-batch/action_validate', type='jsonrpc')
    def action_validate(self, id):
        """
        calling the method 'action_done' from 'stock.picking.batch' while
        clicking confirm button in the barcode batch view
        """
        return request.env['stock.picking.batch'].browse(int(id)).action_done()

    @http.route('/barcode-adjustment/get_adjustment_stock_data', type='jsonrpc')
    def get_adjustment_stock_data(self):
        """
        Function for getting the data for the inventory adjustment
        """
        return [{
            **_adjustment_card(stock),
            'value': False,
        } for stock in request.env['stock.quant'].search(
            ['&', ('inventory_quantity_set', '=', True), ('created_custom_barcode', '=', True), '|',
             ('user_id', '=', request.env.user.id), ('user_id', '=', False)])]

    @http.route('/barcode-adjustment/cancel_stock_quant', type='jsonrpc')
    def cancel_stock_quant(self, quant_ids):
        """
        calling the method 'action_set_inventory_quantity_to_zero' from
        'stock.quant' while clicking delete button in the barcode product views.
        """
        request.env['stock.quant'].browse(quant_ids).action_clear_inventory_quantity()
        return True

    @http.route('/barcode-adjustment/apply_multiple_inventory', type='jsonrpc')
    def apply_multiple_inventory(self, quant_ids):
        """
        calling the method 'action_apply_inventory' from 'stock.quant' while
        clicking apply button in the barcode product views.
        """
        return request.env['stock.quant'].browse(quant_ids).action_apply_inventory()
