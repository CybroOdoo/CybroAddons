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
from unittest.mock import patch, Mock

import requests

from odoo.tests import TransactionCase, tagged
from odoo.exceptions import UserError


@tagged('post_install', '-at_install')
class TestInstaProfile(TransactionCase):
    """Test cases for Instagram Profile model."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.profile_model = cls.env['insta.profile']
        cls.post_model = cls.env['insta.post']

    def setUp(self):
        super().setUp()

        self.profile = self.profile_model.create({
            'access_token': 'IGAA_test_access_token',
        })

        self.graph_token = 'test_graph_access_token'

    def mock_response(self, content, status_code=200):
        """Create a mocked API response."""

        response = Mock()
        response.json.return_value = content
        response.status_code = status_code
        return response

    # ---------------------------------------------------------
    # ACTION FETCH TEST CASES
    # ---------------------------------------------------------

    @patch('requests.get')
    def test_action_fetch_basic_api(self, mock_get):
        """Test fetching Instagram profile using Basic Display API."""

        mock_get.return_value = self.mock_response({
            'id': '123456',
            'username': 'test_instagram',
            'account_type': 'PERSONAL',
        })

        self.profile.action_fetch()

        self.assertEqual(self.profile.username, 'test_instagram')
        self.assertEqual(self.profile.account_id, '123456')
        self.assertEqual(self.profile.name, 'test_instagram')

        self.assertIn(
            'graph.instagram.com/me',
            mock_get.call_args[0][0]
        )

        self.assertEqual(mock_get.call_args[1]['timeout'], 10)

    @patch('requests.get')
    def test_action_fetch_basic_api_error(self, mock_get):
        """Test Basic Display API error response."""

        mock_get.return_value = self.mock_response({
            'error': {
                'message': 'Invalid access token',
                'code': 190,
            }
        })

        with self.assertRaises(UserError):
            self.profile.action_fetch()

    @patch('requests.get')
    def test_action_fetch_basic_api_without_username(self, mock_get):
        """Test Basic API response without username."""

        mock_get.return_value = self.mock_response({
            'id': '123456',
        })

        self.profile.action_fetch()

        self.assertEqual(self.profile.account_id, '123456')

    @patch('requests.get')
    def test_action_fetch_graph_api(self, mock_get):
        """Test fetching Instagram Business profile."""

        self.profile.access_token = self.graph_token

        page_response = self.mock_response({
            'data': [
                {'id': 'facebook_page_123'}
            ]
        })

        business_account_response = self.mock_response({
            'instagram_business_account': {
                'id': 'instagram_123',
            }
        })

        profile_response = self.mock_response({
            'id': 'instagram_123',
            'name': 'Test Business',
            'username': 'test_business',
            'profile_picture_url': 'https://example.com/profile.jpg',
        })

        image_response = Mock()
        image_response.content = b'test_image_data'
        image_response.raise_for_status.return_value = None

        mock_get.side_effect = [
            page_response,
            business_account_response,
            profile_response,
            image_response,
        ]

        self.profile.action_fetch()

        self.assertEqual(self.profile.name, 'Test Business')
        self.assertEqual(self.profile.username, 'test_business')
        self.assertEqual(self.profile.account_id, 'instagram_123')

        self.assertEqual(
            bytes(self.profile.profile_image_url),
            b'test_image_data'
        )

        self.assertEqual(mock_get.call_count, 4)

    @patch('requests.get')
    def test_action_fetch_graph_api_without_profile_image(self, mock_get):
        """Test Graph API response without profile image."""

        self.profile.access_token = self.graph_token

        mock_get.side_effect = [
            self.mock_response({
                'data': [{'id': 'page_123'}]
            }),
            self.mock_response({
                'instagram_business_account': {
                    'id': 'instagram_123'
                }
            }),
            self.mock_response({
                'id': 'instagram_123',
                'name': 'Test Business',
                'username': 'test_business',
            }),
        ]

        self.profile.action_fetch()

        self.assertEqual(self.profile.name, 'Test Business')
        self.assertEqual(self.profile.username, 'test_business')
        self.assertFalse(self.profile.profile_image_url)

    @patch('requests.get')
    def test_action_fetch_graph_api_no_pages(self, mock_get):
        """Test Graph API when no Facebook pages are available."""

        self.profile.access_token = self.graph_token

        mock_get.return_value = self.mock_response({
            'data': []
        })

        with self.assertRaises(UserError):
            self.profile.action_fetch()

    @patch('requests.get')
    def test_action_fetch_graph_api_no_instagram_account(self, mock_get):
        """Test when Facebook page has no linked Instagram account."""

        self.profile.access_token = self.graph_token

        mock_get.side_effect = [
            self.mock_response({
                'data': [{'id': 'page_123'}]
            }),
            self.mock_response({
                'id': 'page_123',
            }),
        ]

        with self.assertRaises(UserError):
            self.profile.action_fetch()

    @patch('requests.get')
    def test_action_fetch_graph_api_error(self, mock_get):
        """Test Graph API error response."""

        self.profile.access_token = self.graph_token

        mock_get.return_value = self.mock_response({
            'error': {
                'message': 'Invalid access token',
                'code': 190,
            }
        })

        with self.assertRaises(UserError):
            self.profile.action_fetch()

    # ---------------------------------------------------------
    # DOWNLOAD POST IMAGE TEST CASES
    # ---------------------------------------------------------

    @patch('requests.get')
    def test_download_post_image_success(self, mock_get):
        """Test successfully downloading and saving a post image."""

        post = self.post_model.create({
            'name': 'post_123',
            'profile_id': self.profile.id,
        })

        image_content = b'test_instagram_image'

        response = Mock()
        response.content = image_content
        response.headers = {
            'Content-Type': 'image/jpeg',
        }
        response.raise_for_status.return_value = None

        mock_get.return_value = response

        self.profile._download_post_image(
            post,
            'https://example.com/image.jpg'
        )

        self.assertEqual(
            bytes(post.post_image),
            image_content
        )

        mock_get.assert_called_once_with(
            'https://example.com/image.jpg',
            timeout=20
        )

    def test_download_post_image_without_url(self):
        """Test downloading an image without providing URL."""

        post = self.post_model.create({
            'name': 'post_123',
            'profile_id': self.profile.id,
        })

        self.profile._download_post_image(post, None)

        self.assertFalse(post.post_image)

    @patch('requests.get')
    def test_download_post_image_invalid_content_type(self, mock_get):
        """Test response when URL does not return an image."""

        post = self.post_model.create({
            'name': 'post_123',
            'profile_id': self.profile.id,
        })

        response = Mock()
        response.headers = {
            'Content-Type': 'text/html',
        }
        response.content = b'Not an image'
        mock_get.return_value = response

        self.profile._download_post_image(
            post,
            'https://example.com/file'
        )

        self.assertFalse(post.post_image)

    @patch('requests.get')
    def test_download_post_image_request_exception(self, mock_get):
        """Test handling image download request exceptions."""

        post = self.post_model.create({
            'name': 'post_123',
            'profile_id': self.profile.id,
        })

        mock_get.side_effect = requests.exceptions.Timeout(
            'Connection timed out'
        )

        self.profile._download_post_image(
            post,
            'https://example.com/image.jpg'
        )

        self.assertFalse(post.post_image)

    @patch('requests.get')
    def test_download_post_image_http_error(self, mock_get):
        """Test handling HTTP errors during image download."""

        post = self.post_model.create({
            'name': 'post_123',
            'profile_id': self.profile.id,
        })

        response = Mock()
        response.headers = {
            'Content-Type': 'image/jpeg',
        }

        response.raise_for_status.side_effect = (
            requests.exceptions.HTTPError('404 Not Found')
        )

        mock_get.return_value = response

        self.profile._download_post_image(
            post,
            'https://example.com/missing.jpg'
        )

        self.assertFalse(post.post_image)

    # ---------------------------------------------------------
    # ACTION GET POST TEST CASES
    # ---------------------------------------------------------

    @patch('requests.get')
    def test_action_get_post_basic_api(self, mock_get):
        """Test fetching Instagram posts using Basic Display API."""

        post_response = self.mock_response({
            'data': [
                {
                    'id': 'post_123',
                    'caption': 'Test Instagram Post',
                    'media_type': 'IMAGE',
                    'media_url': 'https://example.com/post.jpg',
                }
            ]
        })

        image_response = Mock()
        image_response.content = b'test_post_image'
        image_response.headers = {
            'Content-Type': 'image/jpeg',
        }
        image_response.raise_for_status.return_value = None

        mock_get.side_effect = [
            post_response,
            image_response,
        ]

        self.profile.action_get_post()

        post = self.post_model.search([
            ('name', '=', 'post_123'),
        ], limit=1)

        self.assertTrue(post)
        self.assertEqual(post.caption, 'Test Instagram Post')
        self.assertEqual(post.profile_id, self.profile)
        self.assertTrue(post.post_image)
        self.assertEqual(mock_get.call_count, 2)

    @patch('requests.get')
    def test_action_get_post_graph_api(self, mock_get):
        """Test fetching Instagram posts using Graph API."""

        self.profile.access_token = self.graph_token
        self.profile.account_id = 'instagram_123'

        image_response = Mock()
        image_response.content = b'graph_image'
        image_response.headers = {
            'Content-Type': 'image/jpeg',
        }
        image_response.raise_for_status.return_value = None

        mock_get.side_effect = [
            self.mock_response({
                'data': [
                    {'id': 'post_456'}
                ]
            }),
            self.mock_response({
                'id': 'post_456',
                'caption': 'Graph API Post',
                'media_type': 'IMAGE',
                'media_url': 'https://example.com/post.jpg',
            }),
            image_response,
        ]

        self.profile.action_get_post()

        post = self.post_model.search([
            ('name', '=', 'post_456'),
        ], limit=1)

        self.assertTrue(post)
        self.assertEqual(post.caption, 'Graph API Post')
        self.assertEqual(post.profile_id, self.profile)
        self.assertTrue(post.post_image)
        self.assertEqual(mock_get.call_count, 3)

    @patch('requests.get')
    def test_action_get_post_without_data(self, mock_get):
        """Test API response without posts."""

        mock_get.return_value = self.mock_response({
            'data': []
        })

        self.profile.action_get_post()

        self.assertFalse(
            self.post_model.search([
                ('profile_id', '=', self.profile.id),
            ])
        )

    @patch('requests.get')
    def test_action_get_post_api_error(self, mock_get):
        """Test Instagram API error while fetching posts."""

        mock_get.return_value = self.mock_response({
            'error': {
                'message': 'Invalid access token',
                'code': 190,
            }
        })

        with self.assertRaises(UserError):
            self.profile.action_get_post()

    @patch('requests.get')
    def test_action_get_post_duplicate(self, mock_get):
        """Test that existing posts are not duplicated."""

        self.post_model.create({
            'name': 'existing_post',
            'profile_id': self.profile.id,
        })

        mock_get.return_value = self.mock_response({
            'data': [
                {
                    'id': 'existing_post',
                    'caption': 'Updated Caption',
                    'media_type': 'IMAGE',
                    'media_url': 'https://example.com/image.jpg',
                }
            ]
        })

        self.profile.action_get_post()

        posts = self.post_model.search([
            ('name', '=', 'existing_post'),
        ])

        self.assertEqual(len(posts), 1)

    @patch('requests.get')
    def test_action_get_post_video(self, mock_get):
        """Test that video posts are not created."""

        mock_get.return_value = self.mock_response({
            'data': [
                {
                    'id': 'video_123',
                    'caption': 'Instagram Video',
                    'media_type': 'VIDEO',
                    'media_url': 'https://example.com/video.mp4',
                }
            ]
        })

        self.profile.action_get_post()

        post = self.post_model.search([
            ('name', '=', 'video_123'),
        ])

        self.assertFalse(post)

    @patch('requests.get')
    def test_action_get_post_carousel_album(self, mock_get):
        """Test creating carousel album post."""

        post_response = self.mock_response({
            'data': [
                {
                    'id': 'carousel_123',
                    'caption': 'Instagram Carousel',
                    'media_type': 'CAROUSEL_ALBUM',
                    'media_url': 'https://example.com/carousel.jpg',
                }
            ]
        })

        image_response = Mock()
        image_response.content = b'carousel_image_data'
        image_response.headers = {
            'Content-Type': 'image/jpeg',
        }
        image_response.raise_for_status.return_value = None

        mock_get.side_effect = [
            post_response,
            image_response,
        ]

        self.profile.action_get_post()

        post = self.post_model.search([
            ('name', '=', 'carousel_123'),
        ], limit=1)

        self.assertTrue(post)
        self.assertEqual(post.caption, 'Instagram Carousel')
        self.assertEqual(post.profile_id, self.profile)

        self.assertEqual(
            bytes(post.post_image),
            b'carousel_image_data'
        )

        self.assertEqual(mock_get.call_count, 2)
