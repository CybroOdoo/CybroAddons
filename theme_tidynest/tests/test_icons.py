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
import re

from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open


def _read(path):
    """Return the content of a file of the module."""
    with file_open('theme_tidynest/{}'.format(path)) as source:
        return source.read()


@tagged('post_install', '-at_install')
class TestTidyNestIcons(TransactionCase):
    """Every icon the theme shows has a style rule, or it renders blank."""

    @classmethod
    def setUpClass(cls):
        """Collect the icon classes that have a rule."""
        super().setUpClass()
        cls.defined = set(re.findall(
            r'(?m)^\.(tn-[a-z0-9-]+) \{ --tn-icon:',
            _read('static/src/scss/icons.scss')))

    def test_wizard_icons_are_defined(self):
        """Test the icons that the booking script builds from short names."""
        script = _read('static/src/js/tidynest_booking.js')
        names = set(re.findall(r'\bicon\("([a-z0-9-]+)"\)', script))
        # Names passed on to the script helpers and listed with the payments.
        names |= set(re.findall(
            r'"([a-z]+(?:-[a-z]+)*-(?:light|bold|fill))"', script))
        self.assertIn('bed-light', names)
        self.assertFalse(
            {'tn-ph-{}'.format(name) for name in names} - self.defined)

    def test_extra_icons_are_defined(self):
        """Test the icons stored on the extras of the booking form."""
        addons = self.env['tidynest.service.addon'].search([])
        names = {'tn-{}'.format(addon.icon) for addon in addons if addon.icon}
        default = self.env['tidynest.service.addon'].default_get(['icon'])
        names.add('tn-{}'.format(default['icon']))
        self.assertFalse(names - self.defined)
        self.assertIn('glyph(esc(a.icon))',
                      _read('static/src/js/tidynest_booking.js'))
