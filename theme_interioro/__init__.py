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
from odoo.tools import BinaryBytes, file_open

from . import controllers, models

DEMO_IMAGES = {
    'product_01': 'static/src/img/products/pro1.jpg',
    'product_02': 'static/src/img/products/pro2.jpg',
    'product_03': 'static/src/img/products/pro3.jpg',
    'product_04': 'static/src/img/about/abt4.jpg',
    'product_05': 'static/src/img/products/pro5.jpg',
    'product_06': 'static/src/img/banner/home1.jpg',
    'service_01': 'static/src/img/products/pro3.jpg',
    'service_02': 'static/src/img/services/office.jpg',
    'service_03': 'static/src/img/services/bedroom.jpg',
    'service_04': 'static/src/img/products/pro5.jpg',
    'service_05': 'static/src/img/services/kitchen.jpg',
    'service_06': 'static/src/img/services/bathroom.jpg',
}


def post_init_hook(env):
    """Attach the bundled images to the demo products and services."""
    for xmlid, path in DEMO_IMAGES.items():
        record = env.ref(f'theme_interioro.{xmlid}', raise_if_not_found=False)
        if record:
            with file_open(f'theme_interioro/{path}', 'rb') as image_file:
                record.image = BinaryBytes(image_file.read())
