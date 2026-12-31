##############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Jigin K (Contact : odoo@cybrosys.com)
#
#    This program is under the terms of the Odoo Proprietary License v1.0
#    (OPL-1)
#    It is forbidden to publish, distribute, sublicense, or sell copies of the
#    Software or modified copies of the Software.
#
#    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
#    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
#    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
#    IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM
#    DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
#    OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
#    USE OR OTHER DEALINGS IN THE SOFTWARE.
#
##############################################################################
{
    'name': "POS Order Types",
    'version': '20.0.1.0.0',
    'category': 'Point of Sale',
    'summary': """ Helps the salesman to specify the type of order like parcel
     delivery etc.""",
    'description': """This module helps to choose the order types in POS
     screen. You have the option to choose different order types for multiple
     Point of Sale.""",
    'author': "Cybrosys Techno Solutions",
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['pos_restaurant', 'point_of_sale'],
    'data': [
        'security/ir.access.csv',
        'views/order_type_views.xml',
        'views/pos_order_views.xml',
        'views/res_config_settings_views.xml',
        'receipt/pos_order_receipt.xml',  # needed in the backend and frontend
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'pos_order_types/static/src/app/screens/product_screen/control_buttons/control_buttons.xml',
            'pos_order_types/static/src/app/screens/product_screen/control_buttons/control_buttons.js',
            'pos_order_types/static/src/app/utils/printer/generate_printer_data.js',
        ],
        'web.assets_tests': [
            'pos_order_types/static/tests/tours/**/*',
        ],
    },
    'images': ['static/description/banner.jpg'],
    'license': 'OPL-1',
    'price': 11.15,
    'currency': 'EUR',
    'installable': True,
    'auto_install': False,
    'application': False,
}
