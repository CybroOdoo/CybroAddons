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
from odoo import api, fields, models

FREQUENCIES = [
    ('once', 'One-time'),
    ('weekly', 'Weekly'),
    ('fortnightly', 'Fortnightly'),
    ('monthly', 'Monthly'),
]

class TidynestService(models.Model):
    """A cleaning service that customers can book on the website."""
    _name = 'tidynest.service'
    _description = 'Cleaning Service'
    _order = 'sequence, id'

    name = fields.Char(string='Service Name', required=True, translate=True,
                       help='Name of the cleaning service shown to customers.')
    code = fields.Char(string='Service Code', required=True,
                       help='Short identifier of the service used in links, '
                            'for example regular or deep.')
    description = fields.Char(
        string='Short Description', translate=True,
        help='One line that describes what the service includes.')
    image = fields.Image(
        string='Service Photo', max_width=1024, max_height=1024,
        help='Photo shown on the service card of the booking form.')
    duration_label = fields.Char(
        string='Duration', translate=True,
        help='Usual duration of a visit, for example 2-3 hrs.')
    price_base = fields.Monetary(
        string='Base Price', currency_field='currency_id',
        help='Price for a studio or one-bedroom home with one bathroom.')
    price_bedroom = fields.Monetary(
        string='Extra Bedroom', currency_field='currency_id',
        help='Price added for each bedroom after the first one.')
    price_bathroom = fields.Monetary(
        string='Extra Bathroom', currency_field='currency_id',
        help='Price added for each bathroom after the first one.')
    use_bedrooms = fields.Boolean(
        string='Counts Bedrooms', default=True,
        help='Ask for the number of bedrooms. Turn it off for services that '
             'only cover the kitchen and the bathrooms.')
    allow_frequency = fields.Boolean(
        string='Repeat Visits', default=True,
        help='Let customers choose a weekly, fortnightly or monthly visit.')
    sequence = fields.Integer(
        string='Display Order', default=10,
        help='Order of the service in the booking form.')
    active = fields.Boolean(
        string='Shown in Booking', default=True,
        help='Inactive services are hidden from the booking form.')
    website_id = fields.Many2one(
        'website', string='Shown on Website', ondelete='cascade',
        help='Show the service on this website only. Leave empty to show it '
             'on every website.')
    currency_id = fields.Many2one(
        'res.currency', string='Price Currency',
        default=lambda self: self.env.company.currency_id,
        help='Currency of the prices of the service.')

    _code_unique = models.Constraint(
        'unique(code)', 'The code of a service must be unique.')

    @api.model
    def _tidynest_for_website(self, website):
        """Return the active services shown on a website."""
        return self.search([
            '|', ('website_id', '=', False), ('website_id', '=', website.id)])

    def _tidynest_quote(self, bedrooms, bathrooms, addons):
        """Compute the price lines and the total of a booking.

        The price is always computed on the server from the records, whatever
        the browser shows.

        :param bedrooms: number of bedrooms.
        :param bathrooms: number of bathrooms.
        :param addons: ``tidynest.service.addon`` records chosen.
        :return: a dictionary with ``lines`` as [label, amount] pairs and the
            ``total``.
        """
        self.ensure_one()
        lines = [[self.name, self.price_base]]
        subtotal = self.price_base
        extra_beds = max(0, bedrooms - 1) if self.use_bedrooms else 0
        if extra_beds:
            amount = extra_beds * self.price_bedroom
            subtotal += amount
            lines.append(['{} extra bedroom{}'.format(
                extra_beds, 's' if extra_beds > 1 else ''), amount])
        extra_baths = max(0, bathrooms - 1)
        if extra_baths:
            amount = extra_baths * self.price_bathroom
            subtotal += amount
            lines.append(['{} extra bathroom{}'.format(
                extra_baths, 's' if extra_baths > 1 else ''), amount])
        for addon in addons:
            subtotal += addon.price
            lines.append([addon.name, addon.price])
        return {'lines': lines, 'total': round(subtotal, 2)}

class TidynestServiceAddon(models.Model):
    """An extra that can be added to a cleaning booking."""
    _name = 'tidynest.service.addon'
    _description = 'Cleaning Add-on'
    _order = 'sequence, id'

    name = fields.Char(string='Extra Name', required=True, translate=True,
                       help='Name of the extra shown to customers.')
    price = fields.Monetary(
        string='Extra Price', currency_field='currency_id',
        help='Price added to the booking when the extra is chosen.')
    icon = fields.Char(
        string='Icon Name', default='ph-sparkle-light',
        help='Name of the Phosphor icon shown next to the extra, for '
             'example ph-oven-light.')
    sequence = fields.Integer(
        string='Display Order', default=10,
        help='Order of the extra in the booking form.')
    active = fields.Boolean(
        string='Shown in Booking', default=True,
        help='Inactive extras are hidden from the booking form.')
    website_id = fields.Many2one(
        'website', string='Shown on Website', ondelete='cascade',
        help='Show the extra on this website only. Leave empty to show it '
             'on every website.')
    currency_id = fields.Many2one(
        'res.currency', string='Price Currency',
        default=lambda self: self.env.company.currency_id,
        help='Currency of the price of the extra.')
