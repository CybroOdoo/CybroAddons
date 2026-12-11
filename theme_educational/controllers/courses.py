# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo import http
from odoo.http import request
from odoo.addons.website_slides.controllers.main import WebsiteSlides


class SlidesTagFilterController(WebsiteSlides):
    """Keep track of the recently viewed courses.

    In V20 the "all courses" page is merged in ``/slides``, which already
    handles tag filters and pagination, so only the tracking is kept here.
    """

    RECENTLY_VIEWED_KEY = 'recently_viewed_slides'
    RECENTLY_VIEWED_LIMIT = 5

    def _get_recently_viewed_channel_ids(self):
        """Return the recently viewed channel ids stored in the session."""
        raw_ids = request.session.get(self.RECENTLY_VIEWED_KEY, [])
        if isinstance(raw_ids, str):
            raw_ids = raw_ids.split(',')
        if not isinstance(raw_ids, (list, tuple)):
            return []
        return [int(value) for value in raw_ids if str(value).isdigit()]

    def _update_recently_viewed_slides(self, channel_id):
        """Store the latest viewed channel ids in the session."""
        channel_ids = [
            cid for cid in self._get_recently_viewed_channel_ids() if cid != channel_id
        ]
        channel_ids.insert(0, channel_id)
        request.session[self.RECENTLY_VIEWED_KEY] = channel_ids[:self.RECENTLY_VIEWED_LIMIT]

    @http.route()
    def channel(self, channel=False, **kwargs):
        channel_id = channel.id if channel else kwargs.get('channel_id')
        if channel_id:
            self._update_recently_viewed_slides(int(channel_id))
        return super().channel(channel=channel, **kwargs)

    @http.route()
    def slide_view(self, slide, **kwargs):
        if slide.channel_id:
            self._update_recently_viewed_slides(slide.channel_id.id)
        return super().slide_view(slide, **kwargs)

    def slides_channel_values(self, *args, **kwargs):
        """Expose the recently viewed courses to the courses page."""
        values = super().slides_channel_values(*args, **kwargs)
        values['recently_viewed_channels'] = request.env['slide.channel'].browse(
            self._get_recently_viewed_channel_ids()
        ).exists()
        return values