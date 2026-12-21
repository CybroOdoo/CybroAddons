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
from collections import OrderedDict
from urllib.parse import urlencode

from odoo import _, http
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.http import request
from odoo.tools import LazyTranslate

from odoo.addons.freight_management_system.models.purchase_order_portal import CARRIER_STAGES
from odoo.addons.portal.controllers import portal
from odoo.addons.portal.controllers.portal import pager as portal_pager

_lt = LazyTranslate(__name__)


def _job_base_domain(partner):
    """Freight jobs (quote requests) of the carrier the portal user belongs to."""
    return [('freight_shipment_id', '!=', False), ('partner_id', 'child_of', partner.commercial_partner_id.id)]


JOB_FILTERS = {
    'requests': {'label': _lt("Waiting for my price"), 'domain': [('state', 'in', ('draft', 'sent'))]},
    'loads': {'label': _lt("Booked loads"), 'domain': [('state', '=', 'purchase'),
                                                     ('freight_job_delivered', '=', False)]},
    'done': {'label': _lt("Delivered"), 'domain': [('state', '=', 'purchase'),
                                                 ('freight_job_delivered', '=', True)]},
    'all': {'label': _lt("All"), 'domain': []},
}


class FreightCarrierPortal(portal.CustomerPortal):

    """Carrier portal: the freight carriers see their quote requests and jobs, and answer from the website."""
    def _prepare_portal_counter_values(self, counter):
        partner = request.env.user.partner_id
        if counter == 'freight_request_count':
            return 'purchase.order', _job_base_domain(partner) + JOB_FILTERS['requests']['domain'], 'sudo'
        if counter == 'freight_load_count':
            return 'purchase.order', _job_base_domain(partner) + JOB_FILTERS['loads']['domain'], 'sudo'
        return super()._prepare_portal_counter_values(counter)

    # ------------------------------------------------------------------
    # list
    # ------------------------------------------------------------------
    @http.route(['/my/freight/jobs', '/my/freight/jobs/page/<int:page>'], type='http', auth='user', website=True)
    def freight_portal_jobs(self, page=1, filterby='requests', **kw):
        """List the carrier's requests and jobs, filtered by what needs their attention."""
        values = self._prepare_portal_layout_values()
        filterby = filterby if filterby in JOB_FILTERS else 'requests'
        Order = request.env['purchase.order'].sudo()
        domain = _job_base_domain(request.env.user.partner_id) + JOB_FILTERS[filterby]['domain']
        count = Order.search_count(domain)
        pager = portal_pager(url='/my/freight/jobs', url_args={'filterby': filterby}, total=count,
                             page=page, step=self._items_per_page)
        jobs = Order.search(domain, order='create_date desc, id desc', limit=self._items_per_page,
                            offset=pager['offset'])
        request.session['my_freight_jobs_history'] = jobs.ids[:100]
        values.update({
            'jobs': jobs,
            'page_name': 'freight_jobs',
            'pager': pager,
            'default_url': '/my/freight/jobs',
            'searchbar_filters': OrderedDict((k, v) for k, v in JOB_FILTERS.items()),
            'filterby': filterby,
        })
        return request.render('freight_management_system.portal_freight_jobs', values)

    # ------------------------------------------------------------------
    # job page
    # ------------------------------------------------------------------
    def _freight_job(self, order_id, access_token):
        order = self._document_check_access('purchase.order', order_id, access_token=access_token)
        if not order.freight_shipment_id:
            raise MissingError(_("This document does not exist."))
        return order

    def _freight_author(self, order):
        """Who the carrier's actions are logged as: the logged-in contact, or the carrier on a token link."""
        user = request.env.user
        return order.partner_id if user._is_public() else user.partner_id

    @http.route(['/my/freight/job/<int:order_id>'], type='http', auth='public', website=True)
    def freight_portal_job(self, order_id, access_token=None, message=None, error=None, **kw):
        """Show one request or job, with the actions the carrier can take on it now."""
        try:
            order = self._freight_job(order_id, access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        values = self._freight_job_values(order, access_token)
        values.update({'message': message, 'error': error})
        values = self._get_page_view_values(order, access_token, values, 'my_freight_jobs_history', False, **kw)
        return request.render('freight_management_system.portal_freight_job', values)

    def _freight_job_values(self, order, access_token):
        shipment = order.freight_shipment_id
        leg = order.freight_leg_id
        stages = dict(shipment._fields['freight_stage']._description_selection(request.env))
        status = order._freight_portal_status()
        booked = status in ('booked', 'done')
        reached = order._freight_portal_stage()
        # an intermodal job is one leg: its own route, dates, reference and status
        eta = leg.planned_end if leg else shipment.freight_eta
        waiting = leg._previous_legs_pending()[:1] if leg else shipment.env['freight.leg']
        return {
            'page_name': 'freight_job',
            'job': order,
            'shipment': shipment,
            'leg': leg,
            'route': (leg.route if leg else shipment.freight_route) or order.name,
            'origin': leg.origin_id if leg else shipment.pickup_partner_id,
            'destination': leg.dest_id if leg else shipment.partner_id,
            'start_date': leg.planned_start if leg else shipment.scheduled_date,
            'eta': eta,
            'ref_label': leg.ref_label if leg else shipment.freight_ref_label,
            'tracking_ref': (leg.tracking_ref if leg else shipment.freight_tracking_ref) or '',
            'waiting_for': waiting,
            'status': status,
            'booked': booked,
            'mode_label': dict(shipment._fields['freight_mode']._description_selection(request.env)).get(
                leg.mode if leg else shipment.freight_mode, ''),
            'cargo': shipment.move_ids.filtered(lambda m: m.state != 'cancel'),
            'next_stages': [(s, stages[s]) for s in order._freight_portal_next_stages()],
            'timeline': [(s, stages[s], CARRIER_STAGES.index(s) <= CARRIER_STAGES.index(reached) if reached in CARRIER_STAGES else False)
                         for s in CARRIER_STAGES],
            'can_bill': order._freight_portal_can_bill(),
            'bills': order._freight_portal_bills(),
            'token': access_token or '',
            'eta_input': (eta and eta.strftime('%Y-%m-%dT%H:%M')) or '',
        }

    def _freight_post(self, order_id, access_token, run, success):
        """Run a carrier action and come back to the job page with a message."""
        try:
            order = self._freight_job(order_id, access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        url = order.get_portal_url() if access_token else order.access_url
        try:
            run(order, self._freight_author(order))
        except UserError as e:
            request.env.cr.rollback()
            return self._freight_redirect(url, error=str(e))
        return self._freight_redirect(url, message=success)

    @staticmethod
    def _freight_redirect(url, **params):
        sep = '&' if '?' in url else '?'
        return request.redirect(f"{url}{sep}{urlencode(params)}#freight_job")

    @staticmethod
    def _freight_file(upload):
        if not upload or not getattr(upload, 'filename', None):
            return None, None
        return upload.filename, upload.read()

    @http.route('/my/freight/job/<int:order_id>/quote', type='http', auth='public', methods=['POST'], website=True)
    def freight_portal_quote(self, order_id, access_token=None, amount=None, transit_days=None, note=None, **kw):
        """The carrier sends its price and transit time for a request."""
        return self._freight_post(order_id, access_token,
                                  lambda o, a: o.freight_portal_submit_quote(amount, transit_days, note, a),
                                  _("Thank you, your price was sent."))

    @http.route('/my/freight/job/<int:order_id>/decline', type='http', auth='public', methods=['POST'], website=True)
    def freight_portal_decline(self, order_id, access_token=None, reason=None, **kw):
        """The carrier declines a request, with the reason."""
        return self._freight_post(order_id, access_token,
                                  lambda o, a: o.freight_portal_decline(reason, a),
                                  _("Request declined. Thank you for letting us know."))

    @http.route('/my/freight/job/<int:order_id>/status', type='http', auth='public', methods=['POST'], website=True)
    def freight_portal_status(self, order_id, access_token=None, stage=None, **kw):
        """The carrier reports the next status of a booked load (picked up, in transit...)."""
        return self._freight_post(order_id, access_token,
                                  lambda o, a: o.freight_portal_set_stage(stage, a),
                                  _("Status updated."))

    @http.route('/my/freight/job/<int:order_id>/tracking', type='http', auth='public', methods=['POST'], website=True)
    def freight_portal_tracking(self, order_id, access_token=None, eta=None, tracking_ref=None, **kw):
        """The carrier updates the expected arrival and the tracking number of a load."""
        return self._freight_post(order_id, access_token,
                                  lambda o, a: o.freight_portal_update_tracking(eta, tracking_ref, a),
                                  _("Tracking saved."))

    @http.route('/my/freight/job/<int:order_id>/document', type='http', auth='public', methods=['POST'], website=True)
    def freight_portal_document(self, order_id, access_token=None, kind=None, file=None, **kw):
        """The carrier uploads a document of the job (bill of lading, proof of delivery...)."""
        filename, data = self._freight_file(file)
        return self._freight_post(order_id, access_token,
                                  lambda o, a: o.freight_portal_upload(kind, filename, data, a),
                                  _("Document uploaded."))

    @http.route('/my/freight/job/<int:order_id>/bill', type='http', auth='public', methods=['POST'], website=True)
    def freight_portal_bill(self, order_id, access_token=None, amount=None, reference=None, file=None, **kw):
        """The carrier sends its bill for a delivered job."""
        filename, data = self._freight_file(file)
        return self._freight_post(order_id, access_token,
                                  lambda o, a: o.freight_portal_submit_bill(amount, reference, filename, data, a),
                                  _("Invoice received. We will process it shortly."))
