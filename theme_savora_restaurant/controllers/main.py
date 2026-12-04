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
from datetime import datetime, timedelta
import re

import pytz

from odoo import http
from odoo.http import request


class SavoraController(http.Controller):

    @http.route(['/gallery'], type='http', auth="public", website=True)
    def savora_gallery(self, **post):
        """
        Renders the Gallery page.
        """
        page = request.env['website.page'].sudo().search([('url', '=', '/gallery')], limit=1)
        return request.render("theme_savora_restaurant.savora_gallery_page", {'main_object': page})

    @http.route(['/menu'], type='http', auth="public", website=True)
    def savora_menu(self, **post):
        """
        Renders the Dinner Menu Page with dynamic products from ALL eCommerce categories.
        """
        Category = request.env['product.public.category']
        Product = request.env['product.template']
        prod_sudo = Product.sudo()
        categories = Category.sudo().search([('parent_id', '=', False), ('website_id', 'in', [False, request.env.website.id])], order='sequence, id')
        menu_data = []
        for categ in categories:
            products = prod_sudo.search([
                ('public_categ_ids', 'child_of', categ.id),
                ('website_id', 'in', [False, request.env.website.id]),
                ('website_published', '=', True),
                ('sale_ok', '=', True),
            ], order='website_sequence, id')
            if products:
                menu_data.append({
                    'category': categ,
                    'products': products,
                })
        values = {
            'menu_data': menu_data,
            'main_object': request.env['website.page'].sudo().search([('url', '=', '/menu')], limit=1),
        }
        return request.render("theme_savora_restaurant.savora_menu_page", values)

    @http.route(['/story'], type='http', auth="public", website=True)
    def savora_story(self, **post):
        """
        Renders the dedicated Our Story Page.
        """
        page = request.env['website.page'].sudo().search([('url', '=', '/story')], limit=1)
        return request.render("theme_savora_restaurant.savora_story_page", {'main_object': page})

    @http.route(['/reservations'], type='http', auth="public", website=True)
    def savora_reservations(self, **post):
        """
        Renders the custom Reservation Experience System page.
        """
        page = request.env['website.page'].sudo().search([('url', '=', '/reservations')], limit=1)
        return request.render("theme_savora_restaurant.savora_reservation_page", {'main_object': page})

    @http.route(['/reviews'], type='http', auth="public", website=True)
    def savora_reviews(self, **post):
        """
        Renders the dynamic Review Page.
        """
        current_website = request.env.website or request.env['website'].search([], limit=1)
        reviews = request.env['theme.restaurant.review'].sudo().search([
            ('active', '=', True),
            ('is_published', '=', True),
            '|', ('website_id', '=', False), ('website_id', '=', current_website.id if current_website else False),
        ], order='review_date desc, sequence asc, id desc')
        review_count = len(reviews)
        average_rating = round(sum(reviews.mapped('rating')) / review_count, 1) if review_count else 0.0
        values = {
            'reviews': reviews,
            'review_count': review_count,
            'average_rating': average_rating,
            'summary_note': (
                f"BASED ON {review_count} GUEST REVIEWS"
                if review_count else
                "NO GUEST REVIEWS PUBLISHED YET"
            ),
            'main_object': request.env['website.page'].sudo().search([('url', '=', '/reviews')], limit=1),
        }
        return request.render("theme_savora_restaurant.savora_reviews_page", values)

    @http.route(['/reviews/submit'], type='http', auth="public", methods=['POST'], website=True, csrf=True)
    def submit_review(self, **post):
        """
        Handles review submission.
        """
        name = (post.get('name') or '').strip()
        try:
            rating = int(post.get('rating', 5))
        except (TypeError, ValueError):
            return request.redirect('/reviews?error=invalid')
        review_text = (post.get('review_text') or '').strip()
        if not name or not review_text or not 1 <= rating <= 5:
            return request.redirect('/reviews?error=invalid')
        current_website = request.env.website or request.env['website'].search([], limit=1)
        if len(name) > 200 or len(review_text) > 5000:
            return request.redirect('/reviews?error=invalid')
        if not self._allow_submission('review', 30):
            return request.redirect('/reviews?error=invalid')
        request.env['theme.restaurant.review'].sudo().create({
            'name': name,
            'rating': rating,
            'review_text': review_text,
            'is_published': False,
            'website_id': current_website.id if current_website else False,
        })
        return request.redirect('/reviews?submitted=1')

    @http.route(
            ['/reservations/get_slots'],
            type='jsonrpc',
            auth="public",
            website=True
        )
    def get_slots(self, date_str, **kwargs):
        """
        Fetch available reservation slots dynamically
        from Website Settings.
        """
        try:
            day = datetime.strptime(date_str, '%Y-%m-%d')
        except (TypeError, ValueError):
            return {'error': 'Invalid date format'}
        icp = request.env['ir.config_parameter'].sudo()
        start_time = icp.get_float(
            'restaurant.reservation_start_time',
            default=17.0
        )
        end_time = icp.get_float(
            'restaurant.reservation_end_time',
            default=23.0
        )
        interval = icp.get_int(
            'restaurant.reservation_slot_interval',
            default=30
        )
        if not 0 <= start_time < end_time < 24 or interval <= 0:
            return {'error': 'Invalid reservation schedule'}
        start_dt = day.replace(
            hour=int(start_time),
            minute=int((start_time % 1) * 60),
            second=0
        )
        end_dt = day.replace(
            hour=int(end_time),
            minute=int((end_time % 1) * 60),
            second=0
        )
        base_slots = []
        current_slot = start_dt
        while current_slot <= end_dt:
            base_slots.append(
                current_slot.strftime('%I:%M %p')
            )

            current_slot += timedelta(minutes=interval)
        day_start = day.replace(
            hour=0,
            minute=0,
            second=0
        )
        day_end = day.replace(
            hour=23,
            minute=59,
            second=59
        )
        timezone = pytz.timezone(request.env.website.sudo().company_id.partner_id.tz or 'UTC')
        utc_start = timezone.localize(day_start).astimezone(pytz.UTC).replace(tzinfo=None)
        utc_end = timezone.localize(day_end).astimezone(pytz.UTC).replace(tzinfo=None)
        existing_events = request.env[
            'calendar.event'
        ].sudo().search([
            ('stop', '>', utc_start),
            ('start', '<=', utc_end),
            ('savora_website_id', '=', request.env.website.id),
        ])

        available_times = []
        for slot in base_slots:
            local = datetime.strptime(f'{date_str} {slot}', '%Y-%m-%d %I:%M %p')
            start = timezone.localize(local).astimezone(pytz.UTC).replace(tzinfo=None)
            if start > datetime.utcnow() and not any(
                event.start < start + timedelta(hours=1.5) and event.stop > start
                for event in existing_events
            ):
                available_times.append(slot)
        return {
            'available_times': available_times
        }

    def _allow_submission(self, kind, seconds):
        key = f'savora_{kind}_last_submission'
        now = datetime.utcnow().timestamp()
        if now - request.session.get(key, 0) < seconds:
            return False
        request.session[key] = now
        return True

    @http.route(['/reservations/submit'], type='jsonrpc', auth='public', website=True)
    def submit_reservation(self, **kwargs):
        """Validate a guest booking before creating a calendar event."""
        if not request.validate_csrf(kwargs.get('csrf_token', '')):
            return {'error': 'Please reload the page and try again.'}
        name = str(kwargs.get('name') or '').strip()
        email = str(kwargs.get('email') or '').strip()
        phone = str(kwargs.get('phone') or '').strip()
        notes = str(kwargs.get('notes') or '').strip()
        try:
            guests = int(kwargs.get('party_size', 0))
            local = datetime.strptime(f"{kwargs.get('date')} {kwargs.get('time')}", '%Y-%m-%d %I:%M %p')
        except (ValueError, TypeError):
            return {'error': 'Please enter a valid date, time and party size.'}
        if (not name or len(name) > 200 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email)
                or len(email) > 254 or len(phone) > 50 or len(notes) > 2000 or not 1 <= guests <= 9):
            return {'error': 'Please check your contact details and party size.'}
        if not self._allow_submission('reservation', 10):
            return {'error': 'Please wait before submitting another reservation.'}
        # Serialize availability checks and writes for this website.
        request.env.cr.execute('SELECT pg_advisory_xact_lock(%s, %s)', (193576, request.env.website.id))
        slots = self.get_slots(kwargs['date'])
        if kwargs['time'] not in slots.get('available_times', []):
            return {'error': 'This time is no longer available. Please select another slot.'}
        timezone = pytz.timezone(request.env.website.sudo().company_id.partner_id.tz or 'UTC')
        start = timezone.localize(local).astimezone(pytz.UTC).replace(tzinfo=None)
        event = request.env['calendar.event'].sudo().with_context(no_mail_to_attendees=True).create({
            'name': f'Reservation for {name} ({guests} guests)',
            'start': start, 'stop': start + timedelta(hours=1.5), 'allday': False,
            'savora_website_id': request.env.website.id,
            'description': f'Guests: {guests}\nNotes: {notes}\nPhone: {phone}\nEmail: {email}',
            'partner_ids': [(4, request.env.user.partner_id.id)] if not request.env.user._is_public() else [],
        })
        return {'success': True, 'reference': f'SAV-{event.id:06d}', 'event_id': event.id}
