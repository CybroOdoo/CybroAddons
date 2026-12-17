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
import requests
from unittest.mock import patch, Mock

from odoo.tests import TransactionCase, tagged
from odoo.exceptions import UserError


@tagged('post_install', '-at_install')
class TestInstaPost(TransactionCase):
    """Test cases for Instagram Post model."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.insta_post = cls.env['insta.post'].create({
            'name': '123456789',
            'caption': 'Old Instagram Caption',
        })

        cls.basic_token = 'IGAA_test_access_token'
        cls.graph_token = 'test_graph_access_token'

    @patch.object(requests, 'get')
    def test_action_update_post_basic_display_api(self, mock_get):
        """Test updating post using Basic Display API."""

        mock_response = Mock()
        mock_response.json.return_value = {
            'id': '123456789',
            'caption': 'Updated Basic Display Caption',
            'media_type': 'IMAGE',
            'media_url': 'https://example.com/image.jpg',
        }
        mock_get.return_value = mock_response

        self.insta_post.action_update_post(self.basic_token)

        self.assertEqual(
            self.insta_post.caption,
            'Updated Basic Display Caption'
        )

        called_url = mock_get.call_args[0][0]

        self.assertIn('graph.instagram.com', called_url)
        self.assertIn('123456789', called_url)
        self.assertIn(self.basic_token, called_url)
        self.assertEqual(mock_get.call_args[1]['timeout'], 10)

    @patch.object(requests, 'get')
    def test_action_update_post_graph_api(self, mock_get):
        """Test updating post using Graph API."""

        mock_response = Mock()
        mock_response.json.return_value = {
            'id': '123456789',
            'caption': 'Updated Graph API Caption',
            'like_count': 100,
            'comments_count': 20,
            'media_type': 'IMAGE',
        }
        mock_get.return_value = mock_response

        self.insta_post.action_update_post(self.graph_token)

        self.assertEqual(
            self.insta_post.caption,
            'Updated Graph API Caption'
        )

        called_url = mock_get.call_args[0][0]

        self.assertIn('graph.facebook.com/v19.0', called_url)
        self.assertIn('123456789', called_url)
        self.assertIn(self.graph_token, called_url)
        self.assertEqual(mock_get.call_args[1]['timeout'], 10)

    @patch.object(requests, 'get')
    def test_action_update_post_without_caption(self, mock_get):
        """Test API response without caption."""

        mock_response = Mock()
        mock_response.json.return_value = {
            'id': '123456789',
            'media_type': 'IMAGE',
            'media_url': 'https://example.com/image.jpg',
        }
        mock_get.return_value = mock_response

        old_caption = self.insta_post.caption

        self.insta_post.action_update_post(self.basic_token)

        self.assertEqual(self.insta_post.caption, old_caption)

    @patch.object(requests, 'get')
    def test_action_update_post_empty_caption(self, mock_get):
        """Test API response with empty caption."""

        mock_response = Mock()
        mock_response.json.return_value = {
            'id': '123456789',
            'caption': '',
        }
        mock_get.return_value = mock_response

        old_caption = self.insta_post.caption

        self.insta_post.action_update_post(self.basic_token)

        self.assertEqual(self.insta_post.caption, old_caption)

    @patch.object(requests, 'get')
    def test_action_update_post_api_error(self, mock_get):
        """Test handling Instagram API errors."""

        mock_response = Mock()
        mock_response.json.return_value = {
            'error': {
                'message': 'Invalid access token',
                'type': 'OAuthException',
                'code': 190,
            }
        }
        mock_get.return_value = mock_response

        with self.assertRaises(UserError):
            self.insta_post.action_update_post(self.basic_token)

    @patch.object(requests, 'get')
    def test_action_update_post_graph_api_error(self, mock_get):
        """Test handling Graph API errors."""

        mock_response = Mock()
        mock_response.json.return_value = {
            'error': {
                'message': 'Permission denied',
                'type': 'OAuthException',
                'code': 10,
            }
        }
        mock_get.return_value = mock_response

        with self.assertRaises(UserError):
            self.insta_post.action_update_post(self.graph_token)

    @patch.object(requests, 'get')
    def test_action_update_post_preserves_caption_on_error(self, mock_get):
        """Test existing caption remains unchanged on API error."""

        old_caption = self.insta_post.caption

        mock_response = Mock()
        mock_response.json.return_value = {
            'error': {
                'message': 'Access token expired',
            }
        }
        mock_get.return_value = mock_response

        with self.assertRaises(UserError):
            self.insta_post.action_update_post(self.basic_token)

        self.assertEqual(self.insta_post.caption, old_caption)

    @patch.object(requests, 'get')
    def test_action_update_post_request_called_once(self, mock_get):
        """Test that the API is called exactly once."""

        mock_response = Mock()
        mock_response.json.return_value = {
            'id': '123456789',
            'caption': 'New Caption',
        }
        mock_get.return_value = mock_response

        self.insta_post.action_update_post(self.basic_token)

        mock_get.assert_called_once()
