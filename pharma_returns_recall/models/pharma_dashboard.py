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
from odoo import api, models

# A recall in one of these states is running.
RECALL_OPEN_STATES = ['under_evaluation', 'initiated', 'recovery', 'qa_decision']
COMPLAINT_OPEN_STATES = ['new', 'in_review']


class PharmaDashboard(models.AbstractModel):
    """Recall and complaint figures of the pharma overview dashboard."""
    _inherit = 'pharma.dashboard'

    @api.model
    def _pd_collect_returns_recall(self, data, p):
        if self._pd_can('pharma.recall', 'pharma.recall.customer'):
            self._pd_recalls(data, p)
        if self._pd_can('pharma.complaint'):
            self._pd_complaints(data, p)

    @api.model
    def _pd_recalls(self, data, p):
        _ = self.env._
        Recall = self.env['pharma.recall']

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.recall', domain, res_id=res_id,
                xmlid='pharma_returns_recall.pharma_recall_action')

        open_domain = [('state', 'in', RECALL_OPEN_STATES)]
        recalls = Recall.search(open_domain, order='create_date asc')
        classes = dict(Recall._fields['recall_class']._description_selection(self.env))
        states = dict(Recall._fields['state']._description_selection(self.env))
        # On a single page a list of recalls would repeat the attention
        # queue row for row, so recalls are a Now tile plus one queue row
        # each, carrying the recovery and customer-response progress.
        self._pd_now(
            data, 10, self.env._('Recalls In Progress'), len(recalls),
            action(self.env._('Recalls In Progress'), open_domain))
        for recall in recalls:
            lines = recall.customer_ids
            delivered = sum(lines.mapped('delivered_qty'))
            unaccounted = sum(lines.mapped('unaccounted_qty'))
            recovery = round((delivered - unaccounted) * 100 / delivered) \
                if delivered else None
            answered = len(lines.filtered(
                lambda line: line.acknowledgement_status
                in ('acknowledged', 'already_reconciled')))
            self._pd_attention(
                data, p, self.env._('RECALL'),
                'danger' if recall.recall_class == 'class_1' else 'warn',
                self.env._('%(name)s — %(recall_class)s, %(state)s, %(recovery)s recovered, '
                  '%(answered)s of %(total)s customers answered',
                  name=recall.display_name,
                  recall_class=classes.get(recall.recall_class) or self.env._('Unclassified'),
                  state=states.get(recall.state, recall.state),
                  recovery='%d%%' % recovery if recovery is not None else self.env._('nothing'),
                  answered=answered, total=len(lines)),
                action(recall.display_name, res_id=recall.id),
                since=recall.create_date, action_label=self.env._('Follow up'))

    @api.model
    def _pd_complaints(self, data, p):
        _ = self.env._
        Complaint = self.env['pharma.complaint']

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.complaint', domain, res_id=res_id,
                xmlid='pharma_returns_recall.pharma_complaint_action')

        open_domain = [('state', 'in', COMPLAINT_OPEN_STATES)]
        critical = open_domain + [('classification', '=', 'critical')]
        overdue = open_domain + [('response_deadline', '<', p['today'])]

        for complaint in Complaint.search(
                overdue, order='response_deadline asc', limit=5):
            self._pd_attention(
                data, p, self.env._('OVERDUE'),
                'danger' if complaint.classification == 'critical' else 'warn',
                self.env._('%(name)s — complaint from %(partner)s past its response deadline',
                  name=complaint.display_name,
                  partner=complaint.partner_id.display_name or self.env._('unknown customer')),
                action(complaint.display_name, res_id=complaint.id),
                since=complaint.response_deadline, kind='overdue',
                action_label=self.env._('Reply'))

        self._pd_widget(
            data, 'compliance', 15, 'stats', self.env._('Customer complaints'),
            size='third', stack=True, items=[
                self._pd_stat(
                    self.env._('Open'), Complaint.search_count(open_domain),
                    action=action(self.env._('Open complaints'), open_domain)),
                self._pd_stat(
                    self.env._('Critical, open'), Complaint.search_count(critical),
                    level='danger', action=action(self.env._('Critical complaints'), critical)),
            ])

        upcoming = open_domain + [
            ('response_deadline', '>=', p['today']),
            ('response_deadline', '<=', p['in7'])]
        for complaint in Complaint.search(
                upcoming, order='response_deadline asc', limit=8):
            self._pd_due(
                data, p, self.env._('%s — complaint response', complaint.display_name),
                complaint.response_deadline,
                action(complaint.display_name, res_id=complaint.id),
                kind=self.env._('Complaint'))
