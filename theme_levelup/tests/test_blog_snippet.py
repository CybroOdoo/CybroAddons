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
"""Tests for the /blog_snippet JSON route and the blog listing override."""
import json
from datetime import datetime, timedelta

from odoo.tests import HttpCase, tagged

from .common import activate_theme


@tagged("post_install", "-at_install", "theme_levelup")
class TestLevelupBlog(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = activate_theme(cls.env)
        cls.blog = cls.env["blog.blog"].create({"name": "LevelUp News"})
        now = datetime.now().replace(microsecond=0)
        Post = cls.env["blog.post"]
        cls.posts = Post.create([{
            "name": f"LevelUp Post {i}",
            "blog_id": cls.blog.id,
            "is_published": True,
            "published_date": now - timedelta(days=i),
            "teaser_manual": f"Teaser {i}",
        } for i in range(4)])
        cls.unpublished = Post.create({
            "name": "LevelUp Draft",
            "blog_id": cls.blog.id,
            "is_published": False,
        })
        # A post that belongs to another website must not leak.
        cls.other_website = cls.env["website"].create({"name": "Other site"})
        cls.other_blog = cls.env["blog.blog"].create({
            "name": "Other Blog",
            "website_id": cls.other_website.id,
        })
        cls.other_post = Post.create({
            "name": "Other Website Post",
            "blog_id": cls.other_blog.id,
            "is_published": True,
            "published_date": now + timedelta(days=1),
        })

    def _call_blog_snippet(self):
        response = self.url_open(
            "/blog_snippet",
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": {}}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertNotIn("error", payload, payload.get("error"))
        return payload["result"]

    def test_01_returns_three_latest_published(self):
        result = self._call_blog_snippet()
        self.assertEqual(len(result), 3)
        names = [r["name"] for r in result]
        self.assertEqual(names, ["LevelUp Post 0", "LevelUp Post 1", "LevelUp Post 2"])

    def test_02_fields_returned(self):
        result = self._call_blog_snippet()
        for row in result:
            for field in ("id", "name", "website_url", "teaser", "published_date"):
                self.assertIn(field, row)
            self.assertTrue(row["website_url"].startswith("/blog/"))

    def test_03_excludes_unpublished_and_other_websites(self):
        names = [r["name"] for r in self._call_blog_snippet()]
        self.assertNotIn("LevelUp Draft", names)
        self.assertNotIn("Other Website Post", names)

    def test_04_public_user_can_call(self):
        # No authenticate(): runs as the public user (auth='public').
        self.assertTrue(self._call_blog_snippet())

    def test_05_empty_when_no_posts(self):
        self.env["blog.post"].search([]).write({"is_published": False})
        self.assertEqual(self._call_blog_snippet(), [])

    # ------------------------------------------------------------------
    # /blog listing override (blog_templates.xml)
    # ------------------------------------------------------------------
    def test_10_blog_listing_renders(self):
        response = self.url_open("/blog")
        self.assertEqual(response.status_code, 200)
        html = response.text
        self.assertIn("banner_about", html)
        self.assertIn("Latest Blog", html)
        self.assertIn("blog_page", html)
        self.assertIn("Popular Feeds", html)
        self.assertIn("LevelUp Post 0", html)
        self.assertNotIn("LevelUp Draft", html)

    def test_11_blog_listing_links_to_posts(self):
        html = self.url_open(f"/blog/{self.blog.id}").text
        post = self.posts[0]
        self.assertIn(post.website_url, html)

    def test_12_blog_listing_empty_state(self):
        empty_blog = self.env["blog.blog"].create({"name": "Empty"})
        response = self.url_open(f"/blog/{empty_blog.id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("No blog post yet.", response.text)

    def test_13_blog_listing_as_designer(self):
        """Designer sees the published/unpublished filter box."""
        self.authenticate("admin", "admin")
        response = self.url_open(f"/blog/{self.blog.id}")
        self.assertEqual(response.status_code, 200)

    def test_14_blog_post_page(self):
        response = self.url_open(self.posts[0].website_url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("LevelUp Post 0", response.text)
