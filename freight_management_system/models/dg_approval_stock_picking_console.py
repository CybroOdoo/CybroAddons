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
from odoo import _, api, models
from odoo.exceptions import UserError

from .freight_access import can_maintain_dg
from .stock_picking import CUSTOMER_DOCS, DOC_FIELDS

from .dg_approval_stock_move import DG_STATES
from .freight_dg_paper import PAPER_STATES
from .freight_dg_upload import DEFAULT_LINK_DAYS, LINK_DAYS

# the papers that go with dangerous cargo, in the order they are asked for
DG_DOC_KINDS = ('dgd', 'dgun', 'dgpack')


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    @api.model
    def freight_console_bootstrap(self):
        data = super().freight_console_bootstrap()
        data['can_review_dg'] = can_maintain_dg(self.env)
        return data

    @api.model
    def freight_console_read(self, shipment_id):
        data = super().freight_console_read(shipment_id)
        shipment = self._console_shipment(shipment_id)
        data['dg_approval'] = shipment._console_dg_approval()
        if shipment.freight_is_hazardous:
            # the packaging papers are sent before the pickup too: the reviewer needs them to approve
            for kind in ('dgun', 'dgpack'):
                if data['documents'].get(kind, {}).get('status') != 'na':
                    data['documents'][kind]['can_upload'] = True
        return data

    def _console_dg_approval(self):
        self.ensure_one()
        labels = dict(DG_STATES)
        lines = self._freight_cargo_moves().filtered(lambda m: m.freight_cargo_type == 'dangerous')
        user = self.env.user
        lines_done, lines_total, papers_done, papers_total = self._freight_dg_counts()
        text = _("%(ld)s of %(lt)s line approved · %(pd)s of %(pt)s papers approved",
                 ld=lines_done, lt=lines_total, pd=papers_done, pt=papers_total) if lines else ''
        if lines and lines_done < lines_total and papers_done >= papers_total:
            text = _("All papers approved: approve the remaining dangerous goods to continue") \
                if lines_total - lines_done > 1 else _("All papers approved: approve the dangerous goods to continue")
        return {
            'status': self.freight_dg_approval_status,
            'text': text,
            'can_review': can_maintain_dg(self.env),
            'user_id': user.id,
            'lines': [dict(self._console_dg_line(m), label=labels[m.freight_dg_state]) for m in lines],
            'docs': self._console_dg_docs() if lines else [],
        }

    def _console_dg_line(self, move):
        """A dangerous line as the panel shows it: its state, the decision and what stands in the way of approving."""
        user = self.env.user
        done, total = move._freight_dg_papers_status()
        return {
            'id': move.id, 'name': move._freight_dg_name(), 'state': move.freight_dg_state,
            'reason': move.freight_dg_review_note or '', 'by': move.freight_dg_reviewed_by.name or '',
            'date': self._console_dt(move.freight_dg_reviewed_date),
            'request_upload': move.freight_dg_request_upload,
            'papers_done': done, 'papers_total': total,
            'can_approve': done >= total and move.freight_dg_state in ('to_review', 'rejected'),
            'hint': _("Approve all papers first (%(done)s of %(total)s approved)", done=done, total=total)
            if done < total else '',
            'can_undo': bool(move.freight_dg_state in ('approved', 'rejected') and move.freight_dg_reviewed_by == user),
        }

    def _console_dg_docs(self):
        """The papers of the dangerous goods: the shipment's papers and the data sheet of every dangerous line,
        each with its status, its decision and the files sent before."""
        self.ensure_one()
        user = self.env.user
        approved_all = self.freight_dg_approval_status == 'approved'
        lines = self._freight_cargo_moves().filtered(lambda m: m.freight_cargo_type == 'dangerous')
        papers = self._freight_dg_shipment_papers()
        for line in lines:
            papers |= self.env['freight.dg.paper']._get(self, 'sds', line)
        states = dict(PAPER_STATES)
        docs = []
        for paper in papers.sudo():
            filename, data = paper._file()
            versions = [{
                'id': v.id, 'filename': v.filename, 'state': v.state, 'state_label': {
                    'uploaded': _("Uploaded"), 'approved': _("Approved"), 'rejected': _("Rejected")}[v.state],
                'reason': v.reason or '', 'by': v.decided_by_id.name or '', 'date': self._console_dt(v.decided_date),
                'uploaded': self._console_dt(v.create_date), 'source': v.source,
                'uploader': v.uploaded_by_id.name or (_("The customer, via the link") if v.source == 'customer' else ''),
            } for v in paper.version_ids]
            docs.append({
                'id': paper.id, 'kind': paper.kind, 'move_id': paper.move_id.id or False, 'label': paper.label,
                'has_file': bool(data), 'filename': filename or '',
                'state': paper.state, 'state_label': states[paper.state], 'required': True,
                'locked': paper.state == 'approved' or (approved_all and bool(data)),
                'reason': paper.reason or '', 'request_new': paper.request_new_file,
                'by': paper.decided_by_id.name or '', 'date': self._console_dt(paper.decided_date),
                'can_undo': bool(paper.state in ('approved', 'rejected') and paper.decided_by_id == user),
                'versions': versions, 'download_id': paper.version_ids[:1].id or False,
            })
        return docs

    def _console_scopes(self, today_end):
        scopes = super()._console_scopes(today_end)
        if any(m.freight_dg_state == 'to_review' for m in self._freight_cargo_moves()):
            scopes.append('dg_review')
        return scopes

    @api.model
    def freight_console_dg_approve(self, shipment_id):
        shipment = self._console_shipment(shipment_id)
        shipment.action_freight_dg_approve()
        return shipment.id

    @api.model
    def freight_console_dg_reject_form(self, shipment_id):
        return self._console_shipment(shipment_id).action_freight_dg_reject_form()

    def _console_dg_move(self, move_id):
        self.ensure_one()
        move = self.move_ids.filtered(lambda m: m.id == int(move_id) and m.freight_cargo_type == 'dangerous')
        if not move:
            raise UserError(_("This is not a dangerous goods line of the shipment."))
        return move

    def _console_dg_paper(self, paper_id):
        self.ensure_one()
        paper = self.env['freight.dg.paper'].sudo().browse(int(paper_id)).exists()
        if not paper or paper.picking_id != self:
            raise UserError(_("This paper is not on the shipment."))
        return paper

    @api.model
    def freight_console_dg_line_approve(self, shipment_id, move_id):
        shipment = self._console_shipment(shipment_id)
        shipment._console_dg_move(move_id).action_freight_dg_approve()
        return shipment.id

    @api.model
    def freight_console_dg_line_reject(self, shipment_id, move_id, reason, request_upload=True):
        shipment = self._console_shipment(shipment_id)
        shipment._console_dg_move(move_id).action_freight_dg_reject(reason, request_upload)
        return shipment.id

    @api.model
    def freight_console_dg_line_undo(self, shipment_id, move_id):
        shipment = self._console_shipment(shipment_id)
        shipment._console_dg_move(move_id).action_freight_dg_undo()
        return shipment.id

    @api.model
    def freight_console_dg_paper_approve(self, shipment_id, paper_id):
        shipment = self._console_shipment(shipment_id)
        shipment._console_dg_paper(paper_id).with_env(self.env).action_approve()
        return shipment.id

    @api.model
    def freight_console_dg_paper_reject(self, shipment_id, paper_id, reason, request_new_file=True):
        shipment = self._console_shipment(shipment_id)
        shipment._console_dg_paper(paper_id).with_env(self.env).action_reject(reason, request_new_file)
        return shipment.id

    @api.model
    def freight_console_dg_paper_undo(self, shipment_id, paper_id):
        shipment = self._console_shipment(shipment_id)
        shipment._console_dg_paper(paper_id).with_env(self.env).action_undo()
        return shipment.id

    @api.model
    def freight_console_customer_doc_verify(self, shipment_id, kind, approved, reason=None):
        """The Safety Data Sheet (SDS) paper is decided like every other paper of the dangerous goods."""
        shipment = self._console_shipment(shipment_id)
        if kind == 'dgd' and shipment.freight_is_hazardous:
            paper = self.env['freight.dg.paper']._get(shipment, 'dgd').with_env(self.env)
            if approved:
                paper.action_approve()
            else:
                paper.action_reject(reason, True)
            return shipment.id
        return super().freight_console_customer_doc_verify(shipment_id, kind, approved, reason)

    # ---- the secure link to the customer
    @api.model
    def freight_console_dg_link_options(self, shipment_id):
        """What the "Request papers from customer" dialog shows."""
        shipment = self._console_shipment(shipment_id)
        papers = [p for p in shipment._console_dg_docs() if p['state'] != 'approved']
        links = self.env['freight.dg.upload.link'].sudo().search([('picking_id', '=', shipment.id)], limit=10)
        return {
            'email': shipment.owner_id.email or '', 'days': list(LINK_DAYS), 'default_days': DEFAULT_LINK_DAYS,
            'papers': [{'id': p['id'], 'label': p['label'], 'state': p['state'], 'state_label': p['state_label'],
                        'reason': p['reason'], 'checked': p['state'] in ('missing', 'rejected')} for p in papers],
            'links': [{'id': link.id, 'email': link.email or '', 'state': link.state,
                       'expires': self._console_dt(link.expires_at), 'created': self._console_dt(link.create_date),
                       'papers': ", ".join(link.paper_ids.mapped('label'))} for link in links],
        }

    @api.model
    def freight_console_dg_link_create(self, shipment_id, paper_ids, email='', message='', days=DEFAULT_LINK_DAYS):
        shipment = self._console_shipment(shipment_id)
        papers = self.env['freight.dg.paper'].sudo().browse([int(i) for i in paper_ids or []]).exists()
        link, token = self.env['freight.dg.upload.link']._create_request(shipment, papers, email, message, int(days))
        return {'id': link.id, 'url': link._url(token), 'token': token, 'expires': self._console_dt(link.expires_at)}

    @api.model
    def freight_console_dg_link_send(self, shipment_id, link_id, token):
        shipment = self._console_shipment(shipment_id)
        link = self.env['freight.dg.upload.link'].sudo().browse(int(link_id)).exists()
        if not link or link.picking_id != shipment:
            raise UserError(_("This link is not on the shipment."))
        link._send_email(token)
        return True

    @api.model
    def freight_console_dg_link_revoke(self, shipment_id, link_id):
        shipment = self._console_shipment(shipment_id)
        link = self.env['freight.dg.upload.link'].sudo().browse(int(link_id)).exists()
        if not link or link.picking_id != shipment:
            raise UserError(_("This link is not on the shipment."))
        link.action_revoke()
        return shipment.id

    @api.model
    def freight_console_dg_doc_upload(self, shipment_id, kind, filename, data):
        """Attach (or clear) a paper of the dangerous goods: the data sheet or a packaging certificate."""
        shipment = self._console_shipment(shipment_id)
        if kind not in DG_DOC_KINDS:
            raise UserError(_("Unknown dangerous goods document."))
        if any(d['locked'] for d in shipment._console_dg_docs() if d['kind'] == kind):
            raise UserError(_("This document is approved: it can no longer be replaced or removed."))
        if kind == 'dgd':
            ffile, fname = CUSTOMER_DOCS[kind]['file'], CUSTOMER_DOCS[kind]['filename']
        else:
            ffile, fname, _status = DOC_FIELDS[kind]
        if data:
            shipment._freight_validate_upload(filename, data)
        shipment.write({ffile: data or False, fname: filename if data else False})
        label = shipment._fields[ffile].string
        shipment.message_post(body=_("%(doc)s uploaded: %(file)s", doc=label, file=filename) if data
                              else _("%(doc)s removed", doc=label))
        return shipment.id

    @api.model
    def freight_console_dg_sds_upload(self, shipment_id, move_id, filename, data):
        """Attach (or clear) the safety data sheet of one dangerous cargo line."""
        shipment = self._console_shipment(shipment_id)
        move = shipment.move_ids.filtered(lambda m: m.id == int(move_id) and m.freight_cargo_type == 'dangerous')
        if not move:
            raise UserError(_("This is not a dangerous goods line of the shipment."))
        if move.freight_dg_state == 'approved' or self.env['freight.dg.paper']._get(
                shipment, 'sds', move, create=False).state == 'approved':
            raise UserError(_("This paper is approved: it can no longer be replaced or removed."))
        if data:
            shipment._freight_validate_upload(filename, data)
        move.sudo().write({'freight_sds_attachment': data or False, 'freight_sds_filename': filename if data else False})
        shipment.message_post(body=_("Safety data sheet %(action)s for %(line)s%(file)s",
                                     action=_("uploaded") if data else _("removed"), line=move._freight_dg_name(),
                                     file=f" ({filename})" if data else ""))
        return shipment.id
