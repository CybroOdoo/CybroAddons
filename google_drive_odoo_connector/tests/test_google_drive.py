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

import base64
from datetime import timedelta
import json
from unittest.mock import MagicMock, patch
import requests
from werkzeug.exceptions import Forbidden
import werkzeug.utils

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.http import Response
from odoo.tests.common import TransactionCase, tagged
import odoo.addons.google_drive_odoo_connector.controllers.main as main_controller
from odoo.addons.google_drive_odoo_connector.controllers.main import GoogleDriveController


@tagged('post_install', '-at_install')
class TestGoogleDriveConnector(TransactionCase):
    """Test suite covering Google Drive accounts, attachments, and sync workflows."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.account = cls.env['google.drive.account'].create({
            'name': 'Test Google Account',
            'client_id': 'test_client_id_001',
            'client_secret': 'test_client_secret_xyz',
            'keep_local_copy': True,
        })
        cls.attachment = cls.env['ir.attachment'].with_context(no_google_upload=True).create({
            'name': 'document.txt',
            'datas': base64.b64encode(b'Sample test content for Google Drive'),
            'mimetype': 'text/plain',
            'res_model': 'res.partner',
            'res_id': cls.env.user.partner_id.id,
        })

    def test_01_account_setup_and_connect(self):
        """Test account creation and connect action redirect URL."""
        self.assertEqual(self.account.state, 'draft')
        redirect_uri = self.account._get_redirect_uri()
        self.assertTrue(redirect_uri.endswith('/google_drive/oauth/callback'))

        action = self.account.action_connect()
        self.assertEqual(action.get('type'), 'ir.actions.act_url')
        self.assertIn('accounts.google.com', action.get('url'))
        self.assertIn(self.account.client_id, action.get('url'))

    @patch('requests.post')
    def test_02_exchange_authorization_code_success(self, mock_post):
        """Test exchanging OAuth authorization code for access and refresh tokens."""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            'access_token': 'new_access_token_123',
            'refresh_token': 'new_refresh_token_456',
            'expires_in': 3600,
        }
        mock_post.return_value = mock_resp

        self.account.exchange_authorization_code('test_auth_code')
        self.assertEqual(self.account.state, 'connected')
        self.assertEqual(self.account.access_token, 'new_access_token_123')
        self.assertEqual(self.account.refresh_token, 'new_refresh_token_456')
        self.assertTrue(self.account.token_expiry > fields.Datetime.now())

    @patch('requests.post')
    def test_03_exchange_authorization_code_failure(self, mock_post):
        """Test handling failed OAuth authorization code exchange."""
        mock_resp = MagicMock()
        mock_resp.status_code = 400
        mock_resp.text = 'Invalid authorization code'
        mock_post.return_value = mock_resp

        with self.assertRaises(UserError):
            self.account.exchange_authorization_code('bad_code')

    @patch('requests.post')
    def test_04_refresh_access_token(self, mock_post):
        """Test token refresh logic with valid tokens, invalid grant, and network errors."""
        self.account.refresh_token = False
        with self.assertRaises(UserError):
            self.account._refresh_access_token(raise_on_error=True)
        self.assertFalse(self.account._refresh_access_token(raise_on_error=False))

        # Successful refresh
        self.account.refresh_token = 'refresh_abc'
        mock_resp_success = MagicMock()
        mock_resp_success.status_code = 200
        mock_resp_success.json.return_value = {
            'access_token': 'refreshed_access_token',
            'expires_in': 3600,
        }
        mock_post.return_value = mock_resp_success
        result = self.account._refresh_access_token()
        self.assertTrue(result)
        self.assertEqual(self.account.access_token, 'refreshed_access_token')
        self.assertEqual(self.account.state, 'connected')

        # Revoked / invalid_grant token
        mock_resp_revoked = MagicMock()
        mock_resp_revoked.status_code = 400
        mock_resp_revoked.json.return_value = {'error': 'invalid_grant'}
        mock_resp_revoked.text = 'Token has expired or was revoked'
        mock_post.return_value = mock_resp_revoked

        # Calling with raise_on_error=False sets state='error' and returns False
        result_revoked = self.account._refresh_access_token(raise_on_error=False)
        self.assertFalse(result_revoked)
        self.assertEqual(self.account.state, 'error')
        self.assertFalse(self.account.access_token)

        # Calling with raise_on_error=True raises UserError
        with self.assertRaises(UserError):
            self.account._refresh_access_token(raise_on_error=True)

        # Network error
        mock_post.side_effect = requests.exceptions.ConnectionError('Network unreachable')
        with self.assertRaises(UserError):
            self.account._refresh_access_token(raise_on_error=True)
        self.assertFalse(self.account._refresh_access_token(raise_on_error=False))

    @patch(
        'odoo.addons.google_drive_odoo_connector.models.google_drive_account.'
        'GoogleDriveAccount._refresh_access_token'
    )
    def test_05_get_headers(self, mock_refresh):
        """Test constructing authorization headers and automatic refresh when expired."""
        mock_refresh.return_value = True
        self.account.access_token = 'current_token'
        self.account.token_expiry = fields.Datetime.now() + timedelta(hours=1)

        headers = self.account._get_headers()
        self.assertEqual(headers, {'Authorization': 'Bearer current_token'})

        # Expired token triggers refresh
        self.account.token_expiry = fields.Datetime.now() - timedelta(minutes=5)
        headers_refreshed = self.account._get_headers()
        self.assertTrue(mock_refresh.called)
        self.assertEqual(headers_refreshed, {'Authorization': 'Bearer current_token'})

        # Refresh failure with raise_on_error
        mock_refresh.return_value = False
        self.account.access_token = False
        self.assertFalse(self.account._get_headers(raise_on_error=False))

        mock_refresh.side_effect = UserError("Token error")
        with self.assertRaises(UserError):
            self.account._get_headers(raise_on_error=True)

    @patch('requests.get')
    def test_06_action_test_connection(self, mock_get):
        """Test API connection test action with success, API error, and connection exceptions."""
        self.account.access_token = 'test_token'
        self.account.token_expiry = fields.Datetime.now() + timedelta(hours=1)

        # Success 200
        mock_resp_success = MagicMock()
        mock_resp_success.status_code = 200
        mock_get.return_value = mock_resp_success

        result = self.account.action_test_connection()
        self.assertEqual(self.account.state, 'connected')
        self.assertEqual(result.get('type'), 'ir.actions.client')
        self.assertEqual(result.get('tag'), 'display_notification')

        # API Error 401
        mock_resp_err = MagicMock()
        mock_resp_err.status_code = 401
        mock_resp_err.json.return_value = {'error': {'message': 'Invalid Credentials'}}
        mock_get.return_value = mock_resp_err
        with self.assertRaises(UserError):
            self.account.action_test_connection()

        # Network Exception
        mock_get.side_effect = requests.exceptions.ConnectionError('Failed to connect')
        with self.assertRaises(UserError):
            self.account.action_test_connection()

    @patch('requests.get')
    def test_07_download_file(self, mock_get):
        """Test binary file downloading from Google Drive."""
        self.account.access_token = 'test_token'
        self.account.token_expiry = fields.Datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b'Sample Google Drive binary payload'
        mock_get.return_value = mock_resp

        content = self.account.download_file('drive_file_id_123')
        self.assertEqual(content, b'Sample Google Drive binary payload')
        mock_resp.raise_for_status.assert_called_once()

    def test_08_ir_attachment_eligibility_and_filters(self):
        """Test checking sync eligibility across different attachment types and models."""
        self.assertTrue(self.attachment._is_eligible_for_google_sync())

        # Already synced
        self.attachment.is_google_synced = True
        self.assertFalse(self.attachment._is_eligible_for_google_sync())
        self.attachment.is_google_synced = False

        # URL attachment
        self.attachment.type = 'url'
        self.assertFalse(self.attachment._is_eligible_for_google_sync())
        self.attachment.type = 'binary'

        # System model attachment
        self.attachment.res_model = 'ir.ui.view'
        self.assertFalse(self.attachment._is_eligible_for_google_sync())
        self.attachment.res_model = 'res.partner'

        # Static web assets
        self.attachment.name = '/web/static/src/bundle.js'
        self.assertFalse(self.attachment._is_eligible_for_google_sync())
        self.attachment.name = 'document.txt'

        # Public attachment without model
        self.attachment.public = True
        self.attachment.res_model = False
        self.assertFalse(self.attachment._is_eligible_for_google_sync())
        self.attachment.public = False
        self.attachment.res_model = 'res.partner'

        # Skip context checks
        self.assertTrue(self.attachment.with_context(no_google_upload=True)._should_skip_google_sync())
        self.assertTrue(self.attachment.with_context(install_mode=True)._should_skip_google_sync())
        clean_att = self.attachment.with_context(
            no_google_upload=False,
            install_mode=False,
            import_compat=False,
            module=False,
            tracking_disable=False,
            test_queue_job=False,
            init=False,
            update_custom_views=False,
        )
        self.assertFalse(clean_att._should_skip_google_sync())

    def test_09_get_google_account_resolution(self):
        """Test finding connected Google Drive account."""
        self.account.state = 'draft'
        with self.assertRaises(UserError):
            self.attachment._get_google_account(raise_if_not_found=True)
        self.assertFalse(self.attachment._get_google_account(raise_if_not_found=False))

        self.account.state = 'connected'
        found = self.attachment._get_google_account()
        self.assertEqual(found.id, self.account.id)

    @patch('requests.get')
    @patch('requests.post')
    def test_10_upload_and_sync_workflow(self, mock_post, mock_get):
        """Test uploading attachment to Google Drive and creating google.drive.attachment record."""
        self.account.write({
            'state': 'connected',
            'access_token': 'test_token',
            'token_expiry': fields.Datetime.now() + timedelta(hours=1),
            'drive_folder_id': 'folder_99',
            'keep_local_copy': False,
        })

        mock_post_resp = MagicMock()
        mock_post_resp.status_code = 200
        mock_post_resp.json.return_value = {
            'id': 'g_file_id_555',
            'name': 'document.txt',
            'webViewLink': 'https://drive.google.com/file/d/555/view',
            'size': 1234,
            'thumbnailLink': 'https://drive.google.com/thumb/555',
        }
        mock_post.return_value = mock_post_resp

        mock_get_resp = MagicMock()
        mock_get_resp.status_code = 200
        mock_get_resp.json.return_value = {'thumbnailLink': 'https://drive.google.com/thumb/555=s400'}
        mock_get_resp.content = b'fake_image_content'
        mock_get.return_value = mock_get_resp

        self.attachment.action_upload_to_google()
        self.assertTrue(self.attachment.is_google_synced)
        self.assertEqual(self.attachment.google_file_id, 'g_file_id_555')
        self.assertEqual(self.attachment.google_file_url, 'https://drive.google.com/file/d/555/view')
        # Local copy cleared because keep_local_copy is False
        self.assertFalse(self.attachment.datas)

        # Verify linked google.drive.attachment record
        g_att = self.env['google.drive.attachment'].search([
            ('attachment_id', '=', self.attachment.id)
        ], limit=1)
        self.assertTrue(g_att)
        self.assertEqual(g_att.state, 'synced')
        self.assertEqual(g_att.google_file_id, 'g_file_id_555')

    def test_11_attachment_actions(self):
        """Test attachment open URL and download actions."""
        # Open URL
        self.attachment.google_file_url = False
        with self.assertRaises(UserError):
            self.attachment.action_open_google_drive()

        self.attachment.google_file_url = 'https://drive.google.com/file/d/abc/view'
        act_open = self.attachment.action_open_google_drive()
        self.assertEqual(act_open.get('type'), 'ir.actions.act_url')
        self.assertEqual(act_open.get('url'), self.attachment.google_file_url)

        # Download from Google Drive
        self.account.state = 'connected'
        self.attachment.google_file_id = 'file_abc'
        with patch.object(type(self.account), 'download_file', return_value=b'Downloaded binary'):
            act_dl = self.attachment.action_download_from_google()
            self.assertEqual(act_dl.get('type'), 'ir.actions.act_url')
            self.assertIn(f'/web/content/{self.attachment.id}', act_dl.get('url'))

        # Download via google.drive.attachment
        g_att = self.env['google.drive.attachment'].create({
            'attachment_id': self.attachment.id,
            'google_file_id': 'file_abc',
            'state': 'synced',
        })
        with patch.object(type(self.account), 'download_file', return_value=b'Downloaded binary 2'):
            act_g_dl = g_att.action_download_from_google()
            self.assertEqual(act_g_dl.get('type'), 'ir.actions.act_url')

    def test_12_http_stream_fallback(self):
        """Test _to_http_stream dynamically streaming file content from Google Drive."""
        self.account.state = 'connected'
        self.attachment.google_file_id = 'stream_file_id'
        # Explicitly clear store_fname and db_datas so it enters Google Drive stream branch
        self.env.cr.execute(
            "UPDATE ir_attachment SET store_fname = NULL, db_datas = NULL WHERE id = %s",
            (self.attachment.id,)
        )
        self.attachment.invalidate_recordset(['store_fname', 'db_datas', 'datas'])

        # Create valid synced record so streaming is authorized
        self.env['google.drive.attachment'].create({
            'attachment_id': self.attachment.id,
            'google_file_id': 'stream_file_id',
            'state': 'synced',
        })

        target = (
            'odoo.addons.google_drive_odoo_connector.models.google_drive_account.'
            'GoogleDriveAccount.download_file'
        )
        with patch(target, return_value=b'Streamed content'):
            stream = self.attachment._to_http_stream()
            self.assertEqual(stream.type, 'data')
            self.assertEqual(stream.data, b'Streamed content')

    def test_13_controller_oauth_callback(self):
        """Test controller OAuth callback endpoint validation and behavior."""
        mock_req = MagicMock()
        mock_req.make_response.side_effect = lambda msg: Response(msg)
        mock_req.redirect.side_effect = lambda url: werkzeug.utils.redirect(url)
        mock_req.env = self.env
        mock_user = MagicMock()
        mock_user.has_group.return_value = True
        mock_req.env.user = mock_user

        original_request = main_controller.request
        main_controller.request = mock_req
        try:
            controller = GoogleDriveController()

            # Error response
            resp_err = controller.oauth_callback(error='access_denied')
            self.assertIn(b'access_denied', resp_err.data)

            # Missing code
            resp_no_code = controller.oauth_callback(state='123')
            self.assertIn(b'Authorization code is missing', resp_no_code.data)

            # Missing state
            resp_no_state = controller.oauth_callback(code='auth_code')
            self.assertIn(b'State parameter is missing', resp_no_state.data)

            # Invalid state format
            resp_bad_state = controller.oauth_callback(code='auth_code', state='not_json')
            self.assertIn(b'Invalid state', resp_bad_state.data)

            # Non-existent record ID
            bad_rec_state = json.dumps({'id': 999999, 'csrf_token': 'dummy_token'})
            resp_non_exist = controller.oauth_callback(code='auth_code', state=bad_rec_state)
            self.assertIn(b'Invalid Google Drive account', resp_non_exist.data)

            # Invalid CSRF token
            bad_csrf_state = json.dumps({'id': self.account.id, 'csrf_token': 'wrong_token'})
            with self.assertRaises(Forbidden):
                controller.oauth_callback(code='auth_code', state=bad_csrf_state)

            # Non-system user
            valid_state = json.dumps({'id': self.account.id, 'csrf_token': self.account._get_csrf_token()})
            mock_user.has_group.return_value = False
            with self.assertRaises(Forbidden):
                controller.oauth_callback(code='auth_code', state=valid_state)
            mock_user.has_group.return_value = True

            # Valid exchange
            with patch.object(type(self.account), 'exchange_authorization_code') as mock_exchange:
                resp_success = controller.oauth_callback(code='valid_code', state=valid_state)
                self.assertTrue(mock_exchange.called)
                self.assertEqual(resp_success.status_code, 302)
                self.assertTrue(
                    resp_success.location.endswith(f'/odoo/google.drive.account/{self.account.id}')
                )
        finally:
            main_controller.request = original_request

    def test_14_controller_thumbnail(self):
        """Test controller thumbnail streaming endpoint."""
        mock_req = MagicMock()
        mock_req.not_found.side_effect = lambda: Response('Not Found', status=404)
        mock_req.env = self.env

        original_request = main_controller.request
        main_controller.request = mock_req
        try:
            controller = GoogleDriveController()

            # Non-existent record
            resp_404 = controller.google_drive_thumbnail(999999)
            self.assertEqual(resp_404.status_code, 404)

            # Record with binary thumbnail_data
            sample_b64 = base64.b64encode(b'fake_png_data').decode('utf-8')
            g_att = self.env['google.drive.attachment'].create({
                'attachment_id': self.attachment.id,
                'thumbnail_data': sample_b64,
            })
            resp_binary = controller.google_drive_thumbnail(g_att.id)
            self.assertEqual(resp_binary.status_code, 200)
            self.assertEqual(resp_binary.data, b'fake_png_data')

            # Non-system user cannot access thumbnail via route
            portal_user = self.env.ref('base.public_user')
            mock_unauth_req = MagicMock()
            mock_unauth_req.env = self.env(user=portal_user)
            main_controller.request = mock_unauth_req
            with self.assertRaises(Forbidden):
                controller.google_drive_thumbnail(g_att.id)
            main_controller.request = mock_req

            # Fallback placeholder
            g_att_empty = self.env['google.drive.attachment'].create({
                'attachment_id': self.attachment.id,
            })
            resp_placeholder = controller.google_drive_thumbnail(g_att_empty.id)
            self.assertEqual(resp_placeholder.status_code, 200)
            self.assertEqual(resp_placeholder.content_type, 'image/png')

            # External or alt=media thumbnail_url must not trigger an external request or leak a token
            self.assertFalse(self.env['google.drive.attachment']._is_valid_thumbnail_url(None))
            for bad_url in (
                'https://evil.example.com/steal',
                'https://www.googleapis.com/drive/v3/files/secret?alt=media',
                'https://drive.google.com/uc?id=123&export=download',
                'http://lh3.googleusercontent.com/insecure',
            ):
                g_att_bad = self.env['google.drive.attachment'].create({
                    'attachment_id': self.attachment.id,
                    'thumbnail_url': bad_url,
                })
                with patch('requests.get') as mock_get:
                    resp_bad = controller.google_drive_thumbnail(g_att_bad.id)
                    mock_get.assert_not_called()
                    self.assertEqual(resp_bad.status_code, 200)
                    self.assertEqual(resp_bad.content_type, 'image/png')

            # Valid Google thumbnail_url is fetched without Authorization header
            g_att_url = self.env['google.drive.attachment'].create({
                'attachment_id': self.attachment.id,
                'thumbnail_url': 'https://lh3.googleusercontent.com/drive-storage/thumb123',
            })
            with patch('requests.get') as mock_get:
                mock_thumb_resp = MagicMock()
                mock_thumb_resp.status_code = 200
                mock_thumb_resp.content = b'proxied_google_thumb'
                mock_thumb_resp.headers = {'Content-Type': 'image/jpeg'}
                mock_get.return_value = mock_thumb_resp

                resp_url = controller.google_drive_thumbnail(g_att_url.id)
                self.assertEqual(resp_url.status_code, 200)
                self.assertEqual(resp_url.data, b'proxied_google_thumb')
                self.assertEqual(resp_url.content_type, 'image/jpeg')
                _, kwargs = mock_get.call_args
                self.assertNotIn('headers', kwargs)
                self.assertFalse(kwargs.get('allow_redirects'))

                # Non-image response falls back to placeholder PNG
                mock_thumb_resp.headers = {'Content-Type': 'application/json'}
                resp_non_img = controller.google_drive_thumbnail(g_att_url.id)
                self.assertEqual(resp_non_img.content_type, 'image/png')
                self.assertNotEqual(resp_non_img.data, b'proxied_google_thumb')
        finally:
            main_controller.request = original_request

    @patch('requests.post')
    def test_15_image_attachment_thumbnail_generation(self, mock_post):
        """Test local image thumbnail creation during Google Drive sync."""
        self.account.write({
            'state': 'connected',
            'access_token': 'token_xyz',
            'token_expiry': fields.Datetime.now() + timedelta(hours=1),
        })
        # 1x1 valid PNG image
        tiny_png = base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='
        )
        img_attachment = self.env['ir.attachment'].with_context(no_google_upload=True).create({
            'name': 'sample.png',
            'raw': tiny_png,
            'mimetype': 'image/png',
            'res_model': 'res.partner',
            'res_id': self.env.user.partner_id.id,
        })

        mock_post_resp = MagicMock()
        mock_post_resp.status_code = 200
        mock_post_resp.json.return_value = {
            'id': 'g_img_999',
            'name': 'sample.png',
            'webViewLink': 'https://drive.google.com/sample_img',
            'size': len(tiny_png),
            'mimeType': 'image/png',
            'thumbnailLink': 'https://drive.google.com/thumb_img',
        }
        mock_post.return_value = mock_post_resp

        img_attachment._sync_to_google_drive()
        self.assertTrue(img_attachment.is_google_synced)
        self.assertEqual(img_attachment.google_file_id, 'g_img_999')

        g_record = self.env['google.drive.attachment'].search([
            ('attachment_id', '=', img_attachment.id)
        ], limit=1)
        self.assertTrue(g_record)
        self.assertTrue(g_record.thumbnail_data)

    @patch('requests.post')
    def test_16_upload_failure_and_exception_handling(self, mock_post):
        """Test _upload_to_google_drive error responses and network exceptions."""
        self.account.write({
            'state': 'connected',
            'access_token': 'test_token',
            'token_expiry': fields.Datetime.now() + timedelta(hours=1),
        })

        # Non-200 status code
        mock_resp_fail = MagicMock()
        mock_resp_fail.status_code = 400
        mock_resp_fail.text = 'Bad Upload'
        mock_post.return_value = mock_resp_fail
        res_fail = self.attachment._upload_to_google_drive()
        self.assertFalse(res_fail)

        # Exception raised
        mock_post.side_effect = requests.exceptions.RequestException('Upload timeout')
        res_exc = self.attachment._upload_to_google_drive()
        self.assertFalse(res_exc)

    def test_17_sync_to_google_drive_already_synced_or_draft(self):
        """Test _sync_to_google_drive skips when already synced or account not connected."""
        self.attachment.google_file_id = 'already_synced_id'
        self.attachment._sync_to_google_drive()
        self.assertEqual(self.attachment.google_file_id, 'already_synced_id')

        self.attachment.google_file_id = False
        self.account.state = 'draft'
        self.attachment._sync_to_google_drive()
        self.assertFalse(self.attachment.google_file_id)

    def test_18_action_upload_to_google_skips_synced(self):
        """Test action_upload_to_google loops correctly and skips synced records."""
        self.attachment.google_file_id = 'existing_file_id'
        # Calling upload should not re-upload
        self.attachment.action_upload_to_google()
        self.assertEqual(self.attachment.google_file_id, 'existing_file_id')

    @patch('requests.get')
    @patch('requests.post')
    def test_19_create_and_write_hooks(self, mock_post, mock_get):
        """Test attachment create and write triggers postcommit Google Drive sync."""
        self.account.state = 'connected'
        self.account.access_token = 'token_abc'
        self.account.token_expiry = fields.Datetime.now() + timedelta(hours=1)
        mock_get_resp = MagicMock()
        mock_get_resp.status_code = 200
        mock_get_resp.json.return_value = {}
        mock_get.return_value = mock_get_resp
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            'id': 'deferred_gdrive_id',
            'webViewLink': 'https://drive.google.com/file/d/deferred_gdrive_id/view',
            'size': 9,
        }
        mock_post.return_value = mock_resp

        att = self.env['ir.attachment'].create({
            'name': 'test_hook.txt',
            'datas': base64.b64encode(b'hook data'),
        })
        self.assertTrue(att.id)
        self.assertEqual(base64.b64decode(att.datas), b'hook data')

        # Run registered postcommit callbacks to verify deferred sync execution
        with patch('odoo.addons.google_drive_odoo_connector.models.ir_attachment.Registry') as mock_registry:
            mock_cursor_ctx = MagicMock()
            mock_cursor_ctx.__enter__.return_value = self.env.cr
            mock_cursor_ctx.__exit__.return_value = None
            mock_registry.return_value.cursor.return_value = mock_cursor_ctx

            self.env.cr.postcommit.run()

        att.invalidate_recordset(['google_file_id', 'is_google_synced'])
        self.assertEqual(att.google_file_id, 'deferred_gdrive_id')
        self.assertTrue(att.is_google_synced)

        # Write-triggered deferred sync when updating datas
        write_att_id = self.env['ir.attachment'].with_context(no_google_upload=True).create({
            'name': 'test_write_hook.txt',
            'datas': False,
        }).id
        write_att = self.env['ir.attachment'].browse(write_att_id)
        mock_write_resp = MagicMock()
        mock_write_resp.status_code = 200
        mock_write_resp.json.return_value = {
            'id': 'deferred_write_gdrive_id',
            'webViewLink': 'https://drive.google.com/file/d/deferred_write_gdrive_id/view',
            'size': 12,
        }
        mock_post.return_value = mock_write_resp
        write_att.write({'datas': base64.b64encode(b'updated data')})

        with patch('odoo.addons.google_drive_odoo_connector.models.ir_attachment.Registry') as mock_registry:
            mock_cursor_ctx = MagicMock()
            mock_cursor_ctx.__enter__.return_value = self.env.cr
            mock_cursor_ctx.__exit__.return_value = None
            mock_registry.return_value.cursor.return_value = mock_cursor_ctx

            self.env.cr.postcommit.run()

        write_att.invalidate_recordset(['google_file_id', 'is_google_synced'])
        self.assertEqual(write_att.google_file_id, 'deferred_write_gdrive_id')
        self.assertTrue(write_att.is_google_synced)

    @patch('requests.post')
    def test_20_refresh_token_other_error(self, mock_post):
        """Test _refresh_access_token with error codes other than invalid_grant."""
        self.account.refresh_token = 'refresh_abc'
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_resp.json.return_value = {'error': 'unauthorized_client'}
        mock_resp.text = 'Unauthorized client'
        mock_post.return_value = mock_resp

        with self.assertRaises(UserError):
            self.account._refresh_access_token(raise_on_error=True)
        self.assertFalse(self.account._refresh_access_token(raise_on_error=False))

    @patch('requests.get')
    def test_21_test_connection_json_parse_error(self, mock_get):
        """Test action_test_connection when response returns non-JSON error text."""
        self.account.access_token = 'valid_token'
        self.account.token_expiry = fields.Datetime.now() + timedelta(hours=1)

        mock_resp = MagicMock()
        mock_resp.status_code = 502
        mock_resp.json.side_effect = ValueError('Invalid JSON')
        mock_resp.text = '502 Bad Gateway'
        mock_get.return_value = mock_resp

        with self.assertRaises(UserError):
            self.account.action_test_connection()

    def test_22_upload_content_variations(self):
        """Test _upload_to_google_drive with string datas, png detection, and empty content."""
        # Empty content
        empty_att = self.env['ir.attachment'].with_context(no_google_upload=True).create({
            'name': 'empty.txt',
            'datas': False,
            'raw': False,
        })
        self.assertFalse(empty_att._upload_to_google_drive())

        # String datas and png mimetype fallback
        str_att = self.env['ir.attachment'].with_context(no_google_upload=True).create({
            'name': 'image_test.png',
            'datas': base64.b64encode(b'sample png text').decode('ascii'),
            'mimetype': 'application/octet-stream',
        })
        self.account.state = 'connected'
        self.account.access_token = 'token_abc'
        self.account.token_expiry = fields.Datetime.now() + timedelta(hours=1)
        with patch('requests.post') as mock_post:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {'id': 'str_png_id', 'size': 15, 'webViewLink': 'http://url'}
            mock_post.return_value = mock_resp
            result = str_att._upload_to_google_drive()
            self.assertEqual(result.get('id'), 'str_png_id')

    def test_23_download_action_early_returns(self):
        """Test early returns of download actions when IDs or accounts are missing."""
        # ir.attachment download without google_file_id
        att = self.env['ir.attachment'].with_context(no_google_upload=True).create({'name': 'nodl.txt'})
        self.assertFalse(att.action_download_from_google())

        # ir.attachment download without connected account
        att.google_file_id = 'test_id'
        self.account.state = 'draft'
        self.assertFalse(att.action_download_from_google())

        # google.drive.attachment download without google_file_id
        g_att = self.env['google.drive.attachment'].create({'google_file_id': False})
        self.assertFalse(g_att.action_download_from_google())

        # google.drive.attachment download without connected account
        g_att.google_file_id = 'test_id'
        self.assertFalse(g_att.action_download_from_google())

    def test_24_get_headers_no_token_user_error(self):
        """Test _get_headers raises UserError when the token is missing after refresh."""
        self.account.access_token = False
        self.account.token_expiry = fields.Datetime.now() + timedelta(hours=1)
        with self.assertRaises(UserError):
            self.account._get_headers(raise_on_error=True)

    def test_25_attachment_security_restrictions(self):
        """Test that regular non-system users cannot set or tamper with google_file_id."""
        user = self.env['res.users'].create({
            'name': 'Test Internal User',
            'login': 'test_internal_user',
            'groups_id': [(6, 0, [self.env.ref('base.group_user').id])],
        })
        # Cannot set google_file_id on create
        with self.assertRaises(AccessError):
            self.env['ir.attachment'].with_user(user).create({
                'name': 'tampered_create.txt',
                'datas': base64.b64encode(b'sample'),
                'google_file_id': 'malicious_drive_id',
            })

        # Cannot modify google_file_id on write
        normal_att = self.env['ir.attachment'].with_user(user).create({
            'name': 'normal_file.txt',
            'datas': base64.b64encode(b'sample'),
        })
        with self.assertRaises(AccessError):
            normal_att.with_user(user).write({
                'google_file_id': 'malicious_drive_id',
            })

        # Non-system users cannot access google.drive.attachment (restricted to base.group_system)
        g_att = self.env['google.drive.attachment'].sudo().create({
            'attachment_id': normal_att.id,
            'google_file_id': 'safe_file_id',
            'state': 'synced',
        })
        with self.assertRaises(AccessError):
            g_att.with_user(user).read(['google_file_id'])
        with self.assertRaises(AccessError):
            self.env['google.drive.attachment'].with_user(user).search([])
        with self.assertRaises(AccessError):
            self.env['google.drive.attachment'].with_user(user).create({
                'thumbnail_url': 'https://evil.example.com/steal',
            })
        with self.assertRaises(AccessError):
            g_att.with_user(user).write({
                'thumbnail_url': 'https://evil.example.com/steal',
            })
        with self.assertRaises(AccessError):
            g_att.with_user(user).unlink()

        # System user can read and manage google.drive.attachment
        admin_read = g_att.read(['google_file_id'])
        self.assertEqual(admin_read[0]['google_file_id'], 'safe_file_id')
