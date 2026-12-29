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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCineverseWebsite(TransactionCase):
    """Check essential website, movie filtering, and poster behavior."""

    def test_website_pages_are_published(self):
        """Core CineVerse pages exist, use their routes, and are published."""
        expected_pages = {
            "cineverse_movies_page": "/now-showing",
            "cineverse_showtimes_page": "/showtimes",
            "cineverse_vip_page": "/vip",
            "cineverse_gallery_page": "/gallery",
        }
        for xmlid, route in expected_pages.items():
            page = self.env.ref(f"theme_cineverse.{xmlid}")
            self.assertEqual(page.url, route)
            self.assertTrue(page.is_published)

    def test_movie_helper_filters_orders_and_limits_records(self):
        """Website helper returns active movies for a status in sequence order."""
        website = self.env["website"].search([], limit=1)
        movies = self.env["cineverse.movie"].create([
            {
                "name": "CineVerse Test Movie Later",
                "status": "now_showing",
                "sequence": -5,
            },
            {
                "name": "CineVerse Test Movie Earlier",
                "status": "now_showing",
                "sequence": -10,
            },
            {
                "name": "CineVerse Test Upcoming Movie",
                "status": "upcoming",
                "sequence": -20,
            },
            {
                "name": "CineVerse Test Inactive Movie",
                "status": "now_showing",
                "active": False,
                "sequence": -20,
            },
        ])

        result = website.get_cineverse_movies(status="now_showing", limit=1)

        self.assertEqual(len(result), 1)
        self.assertEqual(result, movies[1])
        all_now_showing = website.get_cineverse_movies(status="now_showing")
        self.assertIn(movies[0], all_now_showing)
        self.assertIn(movies[1], all_now_showing)
        self.assertNotIn(movies[2], all_now_showing)
        self.assertNotIn(movies[3], all_now_showing)

    def test_movie_poster_uses_configured_url(self):
        """Movie poster helper returns the configured image URL."""
        movie = self.env["cineverse.movie"].create({
            "name": "CineVerse Poster Test",
            "image_url": "https://example.com/cineverse-poster.jpg",
        })
        self.assertEqual(
            movie.get_poster_url(),
            "https://example.com/cineverse-poster.jpg",
        )
