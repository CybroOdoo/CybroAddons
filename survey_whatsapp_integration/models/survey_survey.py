# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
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
#############################################################################

from odoo import models


class SurveySurvey(models.Model):
    """ Inherit survey,so we are adding a
    wizard for sending WhatsApp messages. """
    _inherit = 'survey.survey'

    def action_whatsapp_send(self):
        """Opens a wizard for WhatsApp share"""
        return {
            'name': self.env._("WhatsApp Share"),
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'survey.whatsapp',
            'view_id': self.env.ref(
                'survey_whatsapp_integration.survey_whatsapp_view_form').id,
            'target': 'new',
            'context': {'default_survey_id': self.id}
        }
