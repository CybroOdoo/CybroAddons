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
from odoo.tools import html_escape, html_translate


class PortfolioProject(models.Model):
    _name = 'portfolio.project'
    _description = 'Portfolio Projects'
    _inherit = ['website.published.mixin', 'image.mixin']

    def _default_content(self):
        text = html_escape(self.env._("Write your project details here"))
        return """
            <p>%(text)s</p>
        """ % {"text": text}

    name = fields.Char('Project Title', required=True)
    content = fields.Html(default=lambda self: self._default_content(), translate=html_translate, sanitize=False)
    description = fields.Text()
    tag_ids = fields.Many2many("portfolio.project.tag", string="Tags")

    def _compute_website_url(self):
        res = super()._compute_website_url()
        for project in self:
            if project.id:
                project.website_url = "/project/%s" % self.env['ir.http']._slug(project)
        return res

    def action_open_form_view(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Portfolio Projects',
            'res_model': 'portfolio.project',
            'view_mode': 'form',
            'target': 'current',
            'res_id': self.id,
        }


class PortfolioProjectTag(models.Model):
    _name = 'portfolio.project.tag'
    _description = 'Portfolio Project Tag'

    name = fields.Char(required=True)
