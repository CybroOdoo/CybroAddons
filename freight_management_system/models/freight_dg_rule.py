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

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .freight_dg import DG_PACKING_GROUPS, main_hazard_class

COMPAT_RESULTS = [
    ('compatible', "Compatible"),
    ('segregation', "Segregation required"),
    ('incompatible', "Incompatible"),
    ('review', "Manual review required"),
]
# the worst result of all the pairs is the status of the shipment
COMPAT_SEVERITY = {'compatible': 0, 'review': 1, 'segregation': 2, 'incompatible': 3}


def class_matches(rule_class, line_class):
    """A rule class matches a line's hazard class. Empty = any; '4' matches 4.1, 4.2...; '4.1' matches only 4.1."""
    rule_class = (rule_class or '').strip()
    if not rule_class:
        return True
    line_class = (line_class or '').strip()
    if '.' in rule_class:
        return line_class.replace(' ', '') == rule_class.replace(' ', '')
    return main_hazard_class(line_class) == main_hazard_class(rule_class)


class FreightDgSegregationRule(models.Model):
    """Which hazard classes must be kept apart, or may not travel together."""
    _name = 'freight.dg.segregation.rule'
    _description = "Dangerous Goods Segregation Rule"
    _order = 'sequence, id'

    name = fields.Char(required=True, help="For example: IMDG · class 3 with class 5.1.")
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    transport_mode_id = fields.Many2one(
        'freight.transport.mode', string="Transport Mode",
        help="The mode the rule applies to (IMDG for ocean, IATA DGR for air, ADR for road). Empty: every mode.")
    class_a = fields.Char(string="Class A", help="Hazard class of one cargo line, e.g. 3 or 4.1. Empty: any class.")
    class_b = fields.Char(string="Class B", help="Hazard class of the other cargo line. Empty: any class.")
    packing_group_a = fields.Selection(DG_PACKING_GROUPS, string="Packing Group A")
    packing_group_b = fields.Selection(DG_PACKING_GROUPS, string="Packing Group B")
    subsidiary_class = fields.Char(
        string="Subsidiary Risk", help="The rule applies when either line carries this subsidiary risk.")
    result = fields.Selection(COMPAT_RESULTS, required=True, default='segregation')
    note = fields.Text(help="The requirement, shown with the warning: separation distance, stowage, reference...")

    @api.constrains('class_a', 'class_b')
    def _check_classes(self):
        for rule in self:
            for value in (rule.class_a, rule.class_b):
                if value and not main_hazard_class(value):
                    raise ValidationError(_("%(rule)s: a hazard class is a number such as 3 or 4.1.", rule=rule.name))

    def _specificity(self):
        self.ensure_one()
        return sum(bool(v) for v in (self.transport_mode_id, self.class_a, self.class_b, self.packing_group_a,
                                     self.packing_group_b, self.subsidiary_class))

    def _matches(self, line_a, line_b, mode):
        """Does this rule apply to the pair of cargo lines on the given transport mode?"""
        self.ensure_one()
        if self.transport_mode_id and self.transport_mode_id != mode:
            return False
        for first, second in ((line_a, line_b), (line_b, line_a)):
            if not class_matches(self.class_a, first.freight_hazard_class):
                continue
            if not class_matches(self.class_b, second.freight_hazard_class):
                continue
            if self.packing_group_a and first.freight_packing_group != self.packing_group_a:
                continue
            if self.packing_group_b and second.freight_packing_group != self.packing_group_b:
                continue
            if self.subsidiary_class and not any(
                    class_matches(self.subsidiary_class, line.freight_subsidiary_risk_class)
                    and line.freight_subsidiary_risk_class for line in (line_a, line_b)):
                continue
            return True
        return False

    @api.model
    def _evaluate(self, line_a, line_b, mode):
        """The rule that decides how two dangerous lines go together on a mode, and its result.

        The most specific matching rule wins (then the lowest sequence). Without a rule nothing is
        assumed: two lines of the same UN number are the same substance (compatible), any other pair
        needs a manual review.
        """
        rules = self.search([]).filtered(lambda r: r._matches(line_a, line_b, mode))
        if rules:
            rule = rules.sorted(lambda r: (-r._specificity(), r.sequence, r.id))[0]
            return rule, rule.result
        if line_a.freight_un_number and line_a.freight_un_number == line_b.freight_un_number:
            return self.browse(), 'compatible'
        return self.browse(), 'review'


class FreightDgClass(models.Model):
    """A UN hazard class (1 to 9), so a carrier can be approved for the classes it may carry."""
    _name = 'freight.dg.class'
    _description = "Dangerous Goods Class"
    _order = 'code'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(string="Class", required=True, help="The UN class number, e.g. 3.")

    _code_uniq = models.Constraint('unique(code)', "This hazard class already exists.")

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for record in self:
            record.display_name = f"{record.code} · {record.name}"
