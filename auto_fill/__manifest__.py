# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Technologies (odoo@cybrosys.info)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
{
    'name': "Auto Fill",
    'version': '20.0.1.0.0',
    'category': "Extra Tools",
    'summary': "Widget that suggests field values from existing records",
    'description': "Widget for auto-completing character fields based on existing record values.",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ["base", "web"],
    'assets': {
        "web.assets_backend": [
            "auto_fill/static/src/css/auto_fill.css",
            "auto_fill/static/src/js/auto_fill.js",
            "auto_fill/static/src/xml/auto_fill.xml",
        ],
    },
    'images': ["static/description/banner.jpg"],
    'license': "AGPL-3",
    'installable': True,
    'auto_install': False,
    'application': False,
}
