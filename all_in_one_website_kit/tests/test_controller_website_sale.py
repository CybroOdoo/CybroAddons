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
from unittest.mock import patch

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestWebsiteSaleController(HttpCase):
    """Test cases for WebsiteSale controller in all_in_one_website_kit."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product_tmpl = cls.env['product.template'].create({
            'name': 'Website Sale Test Product',
            'list_price': 80.0,
            'website_published': True,
        })
        cls.product = cls.product_tmpl.product_variant_ids[0]
        cls.product.barcode = '1234567890128'

        cls.attachment_binary = cls.env['ir.attachment'].create({
            'name': 'product_manual.txt',
            'raw': b'Manual content for testing.',
            'res_model': 'product.template',
            'res_id': cls.product_tmpl.id,
            'mimetype': 'text/plain',
            'public': True,
        })

        cls.attachment_url = cls.env['ir.attachment'].create({
            'name': 'external_guide',
            'type': 'url',
            'url': 'https://example.com/guide.pdf',
            'res_model': 'product.template',
            'res_id': cls.product_tmpl.id,
            'public': True,
        })

    def test_product_barcode_not_found_or_empty(self):
        """Test /shop/barcodeproduct with empty or non-existent barcode."""
        # Empty barcode
        res_empty = self.make_jsonrpc_request('/shop/barcodeproduct', {'last_code': ''})
        self.assertFalse(res_empty)

        # Missing barcode parameter
        res_none = self.make_jsonrpc_request('/shop/barcodeproduct', {})
        self.assertFalse(res_none)

        # Non-existent barcode
        res_unknown = self.make_jsonrpc_request('/shop/barcodeproduct', {'last_code': '9999999999999'})
        self.assertFalse(res_unknown)

    def test_product_barcode_success(self):
        """Test /shop/barcodeproduct with valid barcode returns action url."""
        res = self.make_jsonrpc_request('/shop/barcodeproduct', {'last_code': self.product.barcode})
        self.assertTrue(res)
        self.assertEqual(res.get('type'), 'ir.actions.act_url')
        slug = self.env['ir.http']._slug(self.product_tmpl)
        self.assertEqual(res.get('url'), f'/shop/{slug}')

    def test_product_page_attachment(self):
        """Test GET product page displays attached files."""
        slug = self.env['ir.http']._slug(self.product_tmpl)
        response = self.url_open(f'/shop/{slug}')
        self.assertEqual(response.status_code, 200)
        self.assertIn('product_manual.txt', response.text)

    def test_download_attachment_binary(self):
        """Test /attachment/download downloads binary attachment."""
        url = f'/attachment/download?attachment_id={self.attachment_binary.id}'
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Manual content for testing.', response.content)

    def test_download_attachment_url_redirect(self):
        """Test /attachment/download redirects to external URL for URL attachment."""
        url = f'/attachment/download?attachment_id={self.attachment_url.id}'
        response = self.url_open(url, allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        self.assertEqual(response.headers.get('Location'), self.attachment_url.url)

    def test_download_attachment_url_empty_not_found(self):
        """Test /attachment/download returns 404 if url attachment has empty url."""
        empty_url_att = self.env['ir.attachment'].create({
            'name': 'empty_url',
            'type': 'url',
            'url': False,
            'res_model': 'product.template',
            'res_id': self.product_tmpl.id,
            'public': True,
        })
        url = f'/attachment/download?attachment_id={empty_url_att.id}'
        response = self.url_open(url)
        self.assertEqual(response.status_code, 404)

    def test_download_attachment_invalid_id(self):
        """Test /attachment/download with invalid or non-existent id redirects to /shop."""
        # Non-existent ID
        response_nonexistent = self.url_open('/attachment/download?attachment_id=9999999', allow_redirects=False)
        self.assertIn(response_nonexistent.status_code, (302, 303))
        self.assertTrue(response_nonexistent.headers.get('Location', '').endswith('/shop'))

        # Invalid non-integer ID
        response_invalid = self.url_open('/attachment/download?attachment_id=abc', allow_redirects=False)
        self.assertIn(response_invalid.status_code, (302, 303))
        self.assertTrue(response_invalid.headers.get('Location', '').endswith('/shop'))

    def test_get_attribute_exclusion(self):
        """Test _get_attribute_exclusion method of WebsiteSale controller."""
        from odoo.addons.http_routing.tests.common import MockRequest
        from ..controllers.website_sale import WebsiteSale

        controller = WebsiteSale()
        with MockRequest(self.env):
            exclusions = controller._get_attribute_exclusion(self.product_tmpl, reference_product=self.product)
            self.assertIsInstance(exclusions, dict)

    def test_download_attachment_non_positive_id(self):
        """/attachment/download with id 0 redirects to /shop."""
        response = self.url_open('/attachment/download?attachment_id=0',
                                 allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        self.assertTrue(response.headers.get('Location', '').endswith('/shop'))

    def test_download_attachment_not_product_attachment(self):
        """Attachments not linked to a product are never served."""
        private = self.env['ir.attachment'].create({
            'name': 'secret.txt',
            'raw': b'Confidential',
            'res_model': 'res.partner',
            'res_id': self.env.user.partner_id.id,
        })
        response = self.url_open(
            f'/attachment/download?attachment_id={private.id}',
            allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        self.assertNotIn(b'Confidential', response.content)

    def test_download_attachment_unpublished_product(self):
        """Attachments of unpublished products are not served."""
        self.product_tmpl.website_published = False
        response = self.url_open(
            f'/attachment/download?attachment_id={self.attachment_binary.id}',
            allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        self.assertNotIn(b'Manual content', response.content)

    def test_download_attachment_stream_error(self):
        """A missing file on disk returns 404."""
        with patch.object(type(self.env['ir.binary']), '_get_stream_from',
                          side_effect=FileNotFoundError):
            response = self.url_open(
                f'/attachment/download?attachment_id={self.attachment_binary.id}')
        self.assertEqual(response.status_code, 404)

    def test_get_attribute_exclusion_no_variant_values(self):
        """no_variant_attribute_values in context are added to the combination."""
        from odoo.addons.http_routing.tests.common import MockRequest
        from ..controllers.website_sale import WebsiteSale

        attribute = self.env['product.attribute'].create({
            'name': 'Gift Wrap',
            'create_variant': 'no_variant',
            'value_ids': [(0, 0, {'name': 'Yes'}), (0, 0, {'name': 'No'})],
        })
        self.product_tmpl.attribute_line_ids = [(0, 0, {
            'attribute_id': attribute.id,
            'value_ids': [(6, 0, attribute.value_ids.ids)],
        })]
        ptav = self.product_tmpl.attribute_line_ids.product_template_value_ids[:1]
        reference = self.product_tmpl.product_variant_ids[:1].with_context(
            no_variant_attribute_values=ptav)

        with MockRequest(self.env):
            exclusions = WebsiteSale()._get_attribute_exclusion(
                self.product_tmpl, reference_product=reference)
        self.assertIsInstance(exclusions, dict)
