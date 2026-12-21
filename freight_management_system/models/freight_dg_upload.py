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

import base64
import hashlib
import os
import re
import secrets
import socket
import struct
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from .freight_dg_paper import PAPER_HELP, SHIPMENT_PAPERS

LINK_DAYS = (3, 7, 14)
DEFAULT_LINK_DAYS = 7
MAX_PUBLIC_UPLOAD = 20 * 1024 * 1024
PUBLIC_TYPES = {  # what the file contains -> the extensions it may carry
    'pdf': ('.pdf',), 'png': ('.png',), 'jpeg': ('.jpg', '.jpeg')}
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def detect_type(raw):
    """What a file is, by its first bytes (never by its name)."""
    if raw.startswith(b'%PDF-'):
        return 'pdf'
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if raw.startswith(b'\xff\xd8\xff'):
        return 'jpeg'
    return False


def validate_public_file(filename, raw):
    """Refuse a file that is empty, too big, not a PDF/JPG/PNG by its content, or named as another type."""
    if not raw:
        raise UserError(_("The file is empty."))
    if len(raw) > MAX_PUBLIC_UPLOAD:
        raise UserError(_("The file is too large (20 MB at most)."))
    kind = detect_type(raw)
    if not kind:
        raise UserError(_("Only PDF, JPG or PNG files are accepted."))
    ext = os.path.splitext(filename or '')[1].lower()
    if ext not in PUBLIC_TYPES[kind]:
        raise UserError(_("The file is not what its name says (%s): send a PDF, JPG or PNG.", ext or _("no extension")))
    return kind


def clean_filename(filename):
    name = os.path.basename((filename or '').replace('\\', '/')).strip()
    return re.sub(r'[^\w.\- ()]', '_', name)[:120] or 'document'


def scan_for_malware(env, raw):
    """Scan with ClamAV when it is set up (``FREIGHT_CLAMD_SOCKET`` or the system parameter
    ``freight_management_system.clamd_socket``: a unix socket path or ``host:port``). Returns ``True`` when the file was
    scanned and clean, ``False`` when no scanner is set up. A scanner that is set up but cannot answer refuses the
    file: nothing unscanned is accepted."""
    target = os.environ.get('FREIGHT_CLAMD_SOCKET') or env['ir.config_parameter'].sudo().get_str(
        'freight_management_system.clamd_socket')
    if not target:
        return False
    try:
        if ':' in target and not target.startswith('/'):
            host, port = target.rsplit(':', 1)
            sock = socket.create_connection((host, int(port)), timeout=20)
        else:
            sock = socket.socket(socket.AF_UNIX)
            sock.settimeout(20)
            sock.connect(target)
        with sock:
            sock.sendall(b'zINSTREAM\0')
            for start in range(0, len(raw), 65536):
                chunk = raw[start:start + 65536]
                sock.sendall(struct.pack('!I', len(chunk)) + chunk)
            sock.sendall(struct.pack('!I', 0))
            answer = sock.recv(4096).decode(errors='replace')
    except (OSError, ValueError):
        raise UserError(_("The file could not be checked for viruses just now. Please try again in a few minutes."))
    if 'FOUND' in answer:
        raise UserError(_("The file was refused: it may contain a virus."))
    if 'OK' not in answer:
        raise UserError(_("The file could not be checked for viruses just now. Please try again in a few minutes."))
    return True


class FreightUploadHit(models.Model):
    """One request to a public endpoint, kept for a day to count how many an address makes."""
    _name = 'freight.upload.hit'
    _description = "Public Upload Request"

    key = fields.Char(required=True, index=True)

    @api.model
    def _allow(self, key, limit, window=600):
        """Count a request on ``key``; False when it already made ``limit`` of them in the last ``window`` seconds."""
        since = fields.Datetime.now() - timedelta(seconds=window)
        hits = self.sudo()
        if hits.search_count([('key', '=', key), ('create_date', '>=', since)]) >= limit:
            return False
        hits.create({'key': key})
        return True

    @api.autovacuum
    def _gc_hits(self):
        self.sudo().search([('create_date', '<', fields.Datetime.now() - timedelta(days=1))]).unlink()


class FreightDgUploadLink(models.Model):
    _name = 'freight.dg.upload.link'
    _description = "Dangerous Goods Upload Link"
    _order = 'id desc'

    picking_id = fields.Many2one('stock.picking', string="Shipment", required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='picking_id.company_id', store=True, index=True)
    token_hash = fields.Char(required=True, index=True, copy=False, groups='base.group_system')
    paper_ids = fields.Many2many('freight.dg.paper', string="Papers Asked For")
    email = fields.Char(string="Customer E-mail")
    message = fields.Text()
    expires_at = fields.Datetime(required=True)
    revoked = fields.Boolean(readonly=True)
    revoked_by_id = fields.Many2one('res.users', readonly=True)
    revoked_date = fields.Datetime(readonly=True)
    used_date = fields.Datetime(string="Used On", readonly=True, help="When the customer sent their files.")
    sent_date = fields.Datetime(string="E-mailed On", readonly=True)
    last_access = fields.Datetime(readonly=True)
    state = fields.Selection([('active', "Active"), ('used', "Used"), ('expired', "Expired"), ('revoked', "Revoked")],
                             compute='_compute_state')

    _token_uniq = models.Constraint('unique(token_hash)', "The link already exists.")

    @api.depends('revoked', 'used_date', 'expires_at')
    def _compute_state(self):
        now = fields.Datetime.now()
        for link in self:
            link.state = ('revoked' if link.revoked else 'used' if link.used_date
                          else 'expired' if link.expires_at <= now else 'active')

    # ------------------------------------------------------------------
    @staticmethod
    def _hash(token):
        return hashlib.sha256((token or '').encode()).hexdigest()

    @api.model
    def _from_token(self, token):
        """The link a token opens (or nothing): the token is compared by its hash."""
        if not token or len(token) > 100:
            return self.browse()
        return self.sudo().search([('token_hash', '=', self._hash(token))], limit=1)

    def _public_base_url(self):
        self.ensure_one()
        base = os.environ.get('FREIGHT_PUBLIC_BASE_URL') or self.env['ir.config_parameter'].sudo().get_str(
            'freight_management_system.public_base_url') or self.picking_id.get_base_url()
        return base.rstrip('/')

    def _url(self, token):
        return f"{self._public_base_url()}/upload/{token}"

    @api.model
    def _create_request(self, picking, papers, email='', message='', days=DEFAULT_LINK_DAYS):
        """A new link for the papers of a shipment: ``(link, token)``. The token is only known now."""
        picking.ensure_one()
        picking.check_access('write')
        if days not in LINK_DAYS:
            raise UserError(_("Choose 3, 7 or 14 days."))
        papers = papers.sudo().filtered(lambda p: p.picking_id == picking and p.state != 'approved')
        if not papers:
            raise UserError(_("Choose at least one paper that is not approved yet."))
        email = (email or '').strip()
        if email and not EMAIL_RE.match(email):
            raise UserError(_("The e-mail address is not valid."))
        token = secrets.token_urlsafe(32)  # 256 bits
        link = self.sudo().create({
            'picking_id': picking.id, 'paper_ids': [(6, 0, papers.ids)], 'email': email,
            'message': (message or '').strip()[:2000] or False, 'token_hash': self._hash(token),
            'expires_at': fields.Datetime.now() + timedelta(days=days)})
        picking.sudo().message_post(body=_(
            "%(user)s created a link for the customer to upload: %(docs)s (valid %(days)s days).",
            user=self.env.user.name, docs=", ".join(papers.mapped('label')), days=days))
        return link, token

    def action_revoke(self):
        for link in self:
            link.picking_id.check_access('write')
            if link.state != 'active':
                continue
            link.sudo().write({'revoked': True, 'revoked_by_id': self.env.user.id,
                               'revoked_date': fields.Datetime.now()})
            link.picking_id.sudo().message_post(body=_("%s revoked the upload link.", self.env.user.name))
        return True

    def _send_email(self, token):
        """E-mail the customer the link (the token must be the one this link was made with)."""
        self.ensure_one()
        self.picking_id.check_access('write')
        if self._hash(token) != self.token_hash:
            raise AccessError(_("This is not the link's token."))
        if self.state != 'active':
            raise UserError(_("The link is no longer active."))
        if not self.email:
            raise UserError(_("Enter the customer's e-mail address."))
        template = self.env.ref('freight_management_system.mail_template_freight_dg_upload')
        template.sudo().with_context(upload_url=self._url(token)).send_mail(
            self.id, force_send=False, email_values={'email_to': self.email})
        self.sudo().sent_date = fields.Datetime.now()
        self.picking_id.sudo().message_post(body=_("The upload link was e-mailed to %s.", self.email))
        return True

    # ------------------------------------------------------------------
    # what the public page shows and does
    # ------------------------------------------------------------------
    def _page_papers(self):
        """The papers of the page: ``[{paper, label, help, state, reason, accepted}]`` (no internal notes)."""
        self.ensure_one()
        rows = []
        for paper in self.paper_ids.sudo():
            rows.append({
                'id': paper.id, 'label': paper.label, 'help': PAPER_HELP[paper.kind], 'state': paper.state,
                'accepted': paper.state == 'approved',
                'reason': paper.reason if paper.state == 'rejected' else '',
                'filename': paper.version_ids[:1].filename if paper.state in ('uploaded', 'approved') else ''})
        return rows

    def _cargo_summary(self):
        """What the customer sees of the cargo: pieces, commodity, class, UN number and weight, no prices."""
        self.ensure_one()
        return [{
            'pieces': int(m.product_uom_qty) if m.product_uom_qty == int(m.product_uom_qty) else m.product_uom_qty,
            'package': m.freight_package_type_id.name or '', 'commodity': m.product_id.display_name,
            'hazard_class': m.freight_hazard_class or '', 'un_number': m.freight_un_number or '',
            'weight': m.freight_weight} for m in self.picking_id.sudo()._freight_cargo_moves().filtered(
                lambda m: m.freight_cargo_type == 'dangerous')]

    def _receive(self, files):
        """Store the files the customer sent (``{paper id: (filename, raw)}``) and tell the reviewers."""
        self.ensure_one()
        picking = self.picking_id.sudo()
        papers = self.paper_ids.sudo().filtered(lambda p: p.state != 'approved' and p.id in files)
        if not papers:
            raise UserError(_("Choose a file to send."))
        scanned = False
        for paper in papers:
            filename, raw = files[paper.id]
            validate_public_file(filename, raw)
            scanned = scan_for_malware(self.env, raw) or scanned
        done = []
        for paper in papers:
            filename, raw = files[paper.id]
            data = base64.b64encode(raw).decode()
            name = clean_filename(filename)
            picking_ctx = picking.with_context(freight_dg_source='customer')
            if paper.kind == 'sds':
                paper.move_id.sudo().with_context(freight_dg_source='customer').write(
                    {'freight_sds_attachment': data, 'freight_sds_filename': name})
            else:
                ffile, fname = SHIPMENT_PAPERS[paper.kind]
                picking_ctx.write({ffile: data, fname: name})
            done.append(paper.label)
        self.sudo().used_date = fields.Datetime.now()
        reviewers = picking._freight_dg_reviewers()
        picking.message_post(
            body=_("Uploaded by customer via link: %(docs)s.%(scan)s", docs=", ".join(done),
                   scan="" if scanned else " " + _("(no virus scanner is set up: the files were checked by type only)")),
            partner_ids=reviewers.partner_id.ids, subtype_xmlid='mail.mt_comment')
        picking._freight_dg_request_review()
        return done
