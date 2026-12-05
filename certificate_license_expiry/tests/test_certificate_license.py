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
from datetime import timedelta
from unittest.mock import MagicMock, patch

from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import common, tagged
from odoo.tools import mute_logger

from odoo.addons.certificate_license_expiry.controllers.certificates import (
    CertificatePortal,
    MyCertificates,
)
from odoo.addons.certificate_license_expiry.controllers.certificates_group_by import (
    CertificatesGroupBy,
)
from odoo.addons.certificate_license_expiry.controllers.certificates_search import (
    MyCertificatesSearch,
)
from odoo.addons.certificate_license_expiry.controllers.license import (
    LicensePortal,
    MyLicense,
)
from odoo.addons.certificate_license_expiry.controllers.license_group_by import (
    LicenseGroupBy,
)
from odoo.addons.certificate_license_expiry.controllers.license_search import (
    MyLicenseSearch,
)


@tagged('post_install', '-at_install')
class TestCertificateLicense(common.TransactionCase):
    """Test certificate and license lifecycle, security, and portal."""

    @classmethod
    def setUpClass(cls):
        """Set up shared partner, product, project, and user fixtures."""
        super().setUpClass()

        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Customer',
            'email': 'customer@example.com',
        })
        cls.other_partner = cls.env['res.partner'].create({
            'name': 'Other Customer',
            'email': 'other@example.com',
        })

        cls.cert_type = cls.env['certificate.type'].create({
            'certificate_type': 'ISO 9001',
        })
        cls.lic_type = cls.env['certificate.license.type'].create({
            'license_type': 'Commercial License',
        })

        cls.cert_tag = cls.env['certificate.tag'].create({
            'certificates_tags': 'Important',
        })
        cls.lic_tag = cls.env['certificate.license.tag'].create({
            'license_tag': 'Business',
        })

        cls.project = cls.env['project.project'].create({
            'name': 'Test Project',
        })
        cls.task = cls.env['project.task'].create({
            'name': 'Test Task',
            'project_id': cls.project.id,
        })

        cls.product = cls.env['product.product'].create({
            'name': 'Test Product',
        })

        cls.test_company = cls.env['res.company'].create({
            'name': 'Test Issued Company',
        })

        cls.responsible_user = cls.env['res.users'].create({
            'name': 'Responsible User',
            'login': 'responsible_user_cert_lic',
            'email': 'responsible@example.com',
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id])],
        })

        customer_group = cls.env.ref(
            'certificate_license_expiry.certificates_license_expiry_group_customer',
        )
        manager_group = cls.env.ref(
            'certificate_license_expiry.certificate_license_expiry_group_manager',
        )

        cls.customer_user = cls.env['res.users'].create({
            'name': 'Customer Access User',
            'login': 'customer_cert_lic',
            'email': 'cust_access@example.com',
            'partner_id': cls.partner.id,
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id, customer_group.id])],
        })
        cls.manager_user = cls.env['res.users'].create({
            'name': 'Manager Access User',
            'login': 'manager_cert_lic',
            'email': 'mgr_access@example.com',
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id, manager_group.id])],
        })

    def _create_certificate(self, vals=None):
        """Create a test certificate record."""
        today = fields.Date.context_today(self.env.user)
        default_vals = {
            'name': 'Test Certificate',
            'customer_id': self.partner.id,
            'certificates_types_id': self.cert_type.id,
            'start_date': today,
            'expire_date': today + timedelta(days=10),
            'issued_company_id': self.test_company.id,
            'certificates_tags_ids': [(6, 0, [self.cert_tag.id])],
            'project_id': self.project.id,
            'task_id': self.task.id,
            'product_id': self.product.id,
            'user_id': self.responsible_user.id,
            'description': 'Test Certificate Description',
            'expire_remainder_day': 5,
        }
        if vals:
            default_vals.update(vals)
        return self.env['certificate.certificate'].create(default_vals)

    def _create_license(self, vals=None):
        """Create a test license record."""
        today = fields.Date.context_today(self.env.user)
        default_vals = {
            'name': 'Test License',
            'customer_id': self.partner.id,
            'license_types_id': self.lic_type.id,
            'start_date': today,
            'expire_date': today + timedelta(days=10),
            'issued_company_id': self.test_company.id,
            'license_tags_ids': [(6, 0, [self.lic_tag.id])],
            'project_id': self.project.id,
            'task_id': self.task.id,
            'product_id': self.product.id,
            'user_id': self.responsible_user.id,
            'description': 'Test License Description',
            'expire_remainder_day': 5,
        }
        if vals:
            default_vals.update(vals)
        return self.env['certificate.license'].create(default_vals)

    def test_01_create_certificate_and_license(self):
        """Test default values, sequence generation, and tags on creation."""
        today = fields.Date.context_today(self.env.user)
        cert_vals = {
            'name': 'Immutable Cert Input',
            'customer_id': self.partner.id,
            'certificates_types_id': self.cert_type.id,
            'start_date': today,
            'expire_date': today + timedelta(days=10),
            'issued_company_id': self.test_company.id,
            'project_id': self.project.id,
            'task_id': self.task.id,
            'product_id': self.product.id,
            'description': 'Immutable Cert Desc',
        }
        cert = self.env['certificate.certificate'].create(cert_vals)
        self.assertNotIn('certificate_number', cert_vals)
        self.assertEqual(cert.state, 'new', "Initial state should be 'new'")
        self.assertNotEqual(cert.certificate_number, 'New', "Sequence number should be generated")
        self.assertTrue(
            cert.certificate_number.startswith('CER'),
            "Certificate number should match sequence format starting with CER",
        )

        lic_vals = {
            'name': 'Immutable Lic Input',
            'customer_id': self.partner.id,
            'license_types_id': self.lic_type.id,
            'start_date': today,
            'expire_date': today + timedelta(days=10),
            'issued_company_id': self.test_company.id,
            'project_id': self.project.id,
            'task_id': self.task.id,
            'product_id': self.product.id,
            'description': 'Immutable Lic Desc',
        }
        lic = self.env['certificate.license'].create(lic_vals)
        self.assertNotIn('license_number', lic_vals)
        self.assertEqual(lic.state, 'new', "Initial state should be 'new'")
        self.assertNotEqual(lic.license_number, 'New', "Sequence number should be generated")
        self.assertTrue(
            lic.license_number.startswith('LIC'),
            "License number should match sequence format starting with LIC",
        )

    def test_02_validation_and_sql_constraints(self):
        """Test date validation constraints and unique SQL constraints."""
        today = fields.Date.context_today(self.env.user)
        tomorrow = today + timedelta(days=1)
        yesterday = today - timedelta(days=1)

        with self.assertRaises(ValidationError):
            self._create_certificate({'start_date': tomorrow, 'expire_date': today})

        with self.assertRaises(ValidationError):
            self._create_license({'start_date': tomorrow, 'expire_date': today})

        with self.assertRaises(ValidationError):
            self._create_certificate({'start_date': yesterday, 'expire_date': yesterday})

        with self.assertRaises(ValidationError):
            self._create_license({'start_date': yesterday, 'expire_date': yesterday})

        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                self.env['certificate.type'].create({'certificate_type': 'ISO 9001'})

        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                self.env['certificate.tag'].create({'certificates_tags': 'Important'})

        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                self.env['certificate.license.type'].create({'license_type': 'Commercial License'})

        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                self.env['certificate.license.tag'].create({'license_tag': 'Business'})

    def test_03_active_transitions(self):
        """Test active state transitions and window actions."""
        cert = self._create_certificate()
        self.assertEqual(cert.state, 'new')
        cert.action_active_certificate()
        self.assertEqual(cert.state, 'active')

        lic = self._create_license()
        self.assertEqual(lic.state, 'new')
        lic.action_active_license()
        self.assertEqual(lic.state, 'active')

        cert_view_action = cert.action_view_active_certificates()
        self.assertEqual(cert_view_action['res_model'], 'certificate.certificate')
        self.assertEqual(cert_view_action['type'], 'ir.actions.act_window')
        self.assertEqual(cert_view_action['domain'], [('state', '=', 'active')])
        self.assertEqual(cert_view_action['context'], {'create': False})

        lic_view_action = lic.action_view_active_licenses()
        self.assertEqual(lic_view_action['res_model'], 'certificate.license')
        self.assertEqual(lic_view_action['type'], 'ir.actions.act_window')
        self.assertEqual(lic_view_action['domain'], [('state', '=', 'active')])
        self.assertEqual(lic_view_action['context'], {'create': False})

    def test_04_scheduler_expiry(self):
        """Test scheduler expiry state updates and alert emails."""
        today = fields.Date.context_today(self.env.user)

        cert_warning = self._create_certificate({
            'expire_date': today + timedelta(days=1),
            'expire_remainder_day': 2,
        })
        self.env['certificate.certificate'].certificate_expiry_action()
        self.assertEqual(cert_warning.state, 'expired_soon')

        lic_warning = self._create_license({
            'expire_date': today + timedelta(days=1),
            'expire_remainder_day': 2,
        })
        self.env['certificate.license'].license_expiry_action()
        self.assertEqual(lic_warning.state, 'expired_soon')

        cert_expired = self._create_certificate({
            'expire_date': today,
            'expire_remainder_day': 0,
        })
        initial_cert_mail_count = self.env['mail.mail'].search_count([
            ('model', '=', 'certificate.certificate'),
            ('res_id', '=', cert_expired.id),
        ])
        self.env['certificate.certificate'].certificate_expiry_action()
        self.assertEqual(cert_expired.state, 'expired')
        self.assertTrue(cert_expired.has_expired)
        self.assertEqual(
            self.env['mail.mail'].search_count([
                ('model', '=', 'certificate.certificate'),
                ('res_id', '=', cert_expired.id),
            ]),
            initial_cert_mail_count + 1,
        )

        lic_expired = self._create_license({
            'expire_date': today,
            'expire_remainder_day': 0,
        })
        initial_lic_mail_count = self.env['mail.mail'].search_count([
            ('model', '=', 'certificate.license'),
            ('res_id', '=', lic_expired.id),
        ])
        self.env['certificate.license'].license_expiry_action()
        self.assertEqual(lic_expired.state, 'expired')
        self.assertTrue(lic_expired.has_expired)
        self.assertEqual(
            self.env['mail.mail'].search_count([
                ('model', '=', 'certificate.license'),
                ('res_id', '=', lic_expired.id),
            ]),
            initial_lic_mail_count + 1,
        )

        partner_no_email = self.env['res.partner'].create({'name': 'No Email Partner'})
        cert_no_email = self._create_certificate({
            'customer_id': partner_no_email.id,
            'expire_date': today,
            'expire_remainder_day': 0,
        })
        lic_no_email = self._create_license({
            'customer_id': partner_no_email.id,
            'expire_date': today,
            'expire_remainder_day': 0,
        })
        self.env['certificate.certificate'].certificate_expiry_action()
        self.env['certificate.license'].license_expiry_action()
        self.assertEqual(cert_no_email.state, 'expired')
        self.assertEqual(lic_no_email.state, 'expired')

    def test_05_res_partner_computes_and_actions(self):
        """Test compute fields and window action methods on res.partner."""
        test_partner = self.env['res.partner'].create({
            'name': 'Partner with count test',
            'email': 'partner_count@example.com',
        })

        test_partner._compute_total_certificates_count()
        test_partner._compute_total_license_count()
        self.assertEqual(test_partner.certificate_count, 0)
        self.assertEqual(test_partner.license_count, 0)

        self._create_certificate({'customer_id': test_partner.id})
        self._create_license({'customer_id': test_partner.id})

        partners = test_partner | self.partner
        partners.invalidate_recordset(['certificate_count', 'license_count'])
        partners._compute_total_certificates_count()
        partners._compute_total_license_count()
        self.assertGreaterEqual(test_partner.certificate_count, 1)
        self.assertGreaterEqual(test_partner.license_count, 1)

        partner_as_internal_user = test_partner.with_user(self.responsible_user)
        partner_as_internal_user.invalidate_recordset(['name', 'email'])
        read_res = partner_as_internal_user.read(['name', 'email'])
        self.assertEqual(read_res[0]['name'], test_partner.name)
        partner_as_internal_user._compute_total_certificates_count()
        partner_as_internal_user._compute_total_license_count()
        with self.assertRaises(AccessError):
            _ = partner_as_internal_user.certificate_count

        cert_action = test_partner.action_show_certificates()
        self.assertEqual(cert_action['res_model'], 'certificate.certificate')
        self.assertEqual(cert_action['domain'], [('customer_id', '=', test_partner.id)])
        self.assertEqual(cert_action['context'], {'create': False})

        lic_action = test_partner.action_show_license()
        self.assertEqual(lic_action['res_model'], 'certificate.license')
        self.assertEqual(lic_action['domain'], [('customer_id', '=', test_partner.id)])
        self.assertEqual(lic_action['context'], {'create': False})

    def test_06_pdf_reports(self):
        """Test PDF report actions and QWeb report template rendering."""
        cert = self._create_certificate()
        cert_report_action = cert.with_context(
            discard_logo_check=True,
        ).action_create_certificate_pdf_report()
        self.assertEqual(cert_report_action['type'], 'ir.actions.report')
        self.assertEqual(
            cert_report_action['report_name'],
            'certificate_license_expiry.report_certificates',
        )
        cert_html = self.env['ir.ui.view']._render_template(
            'certificate_license_expiry.report_certificates',
            cert_report_action['data'],
        )
        self.assertIn(cert.certificate_number, str(cert_html))

        lic = self._create_license()
        lic_report_action = lic.with_context(
            discard_logo_check=True,
        ).action_create_license_pdf_report()
        self.assertEqual(lic_report_action['type'], 'ir.actions.report')
        self.assertEqual(
            lic_report_action['report_name'],
            'certificate_license_expiry.report_license',
        )
        lic_html = self.env['ir.ui.view']._render_template(
            'certificate_license_expiry.report_license',
            lic_report_action['data'],
        )
        self.assertIn(lic.license_number, str(lic_html))

    def test_07_ir_access_security(self):
        """Test ir.access rules isolating customer and manager access."""
        own_cert = self._create_certificate({'customer_id': self.partner.id})
        other_cert = self._create_certificate({'customer_id': self.other_partner.id})
        own_lic = self._create_license({'customer_id': self.partner.id})
        other_lic = self._create_license({'customer_id': self.other_partner.id})

        self.assertEqual(
            self.env['certificate.certificate'].with_user(self.customer_user).search([]),
            own_cert,
        )
        self.assertEqual(
            self.env['certificate.license'].with_user(self.customer_user).search([]),
            own_lic,
        )
        with self.assertRaises(AccessError):
            _ = other_cert.with_user(self.customer_user).name
        with self.assertRaises(AccessError):
            own_cert.with_user(self.customer_user).write({'name': 'Modified'})
        with self.assertRaises(AccessError):
            _ = other_lic.with_user(self.customer_user).name
        with self.assertRaises(AccessError):
            own_lic.with_user(self.customer_user).write({'name': 'Modified'})

        mgr_certs = self.env['certificate.certificate'].with_user(self.manager_user).search([])
        self.assertIn(own_cert, mgr_certs)
        self.assertIn(other_cert, mgr_certs)
        other_cert.with_user(self.manager_user).write({'name': 'Manager Updated'})
        self.assertEqual(other_cert.name, 'Manager Updated')

        mgr_lics = self.env['certificate.license'].with_user(self.manager_user).search([])
        self.assertIn(own_lic, mgr_lics)
        self.assertIn(other_lic, mgr_lics)
        other_lic.with_user(self.manager_user).write({'name': 'Manager Updated'})
        self.assertEqual(other_lic.name, 'Manager Updated')

    def test_08_portal_controllers_and_templates(self):
        """Test portal counters, list/form routes, search, and group-by."""
        cert = self._create_certificate({'customer_id': self.partner.id})
        other_cert = self._create_certificate({'customer_id': self.other_partner.id})
        lic = self._create_license({'customer_id': self.partner.id})
        other_lic = self._create_license({'customer_id': self.other_partner.id})

        cust_env = self.env(user=self.customer_user)

        mock_cert_req = MagicMock()
        mock_cert_req.env = cust_env
        mock_cert_req.render = MagicMock(return_value='rendered_cert_portal')
        mock_cert_req.redirect = MagicMock(return_value='redirect_cert_portal')
        with patch(
            'odoo.addons.certificate_license_expiry.controllers.certificates.request',
            new=mock_cert_req,
        ):
            portal_ctrl = CertificatePortal()
            self.assertEqual(
                portal_ctrl._prepare_portal_counter_values('certificate_count'),
                ('certificate.certificate', [('customer_id', '=', self.partner.id)], 'sudo'),
            )

            cert_ctrl = MyCertificates()
            res = cert_ctrl.get_my_certificates()
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.get_data(as_text=True), 'rendered_cert_portal')
            tpl, vals = mock_cert_req.render.call_args[0]
            self.assertEqual(tpl, 'certificate_license_expiry.portal_my_certificates')
            self.assertIn(cert, vals['certificates'])
            self.assertNotIn(other_cert, vals['certificates'])

            mock_cert_req.render.reset_mock()
            res_f = cert_ctrl.get_my_certificates_form(cert.id)
            self.assertEqual(res_f.status_code, 200)
            self.assertEqual(res_f.get_data(as_text=True), 'rendered_cert_portal')
            tpl_f, vals_f = mock_cert_req.render.call_args[0]
            self.assertEqual(tpl_f, 'certificate_license_expiry.certificates_portal_form_template')
            self.assertEqual(vals_f['my_certificates'], cert)

            cert_ctrl.get_my_certificates_form(other_cert.id)
            mock_cert_req.redirect.assert_called_once_with('/my/certificates')

        mock_lic_req = MagicMock()
        mock_lic_req.env = cust_env
        mock_lic_req.render = MagicMock(return_value='rendered_lic_portal')
        mock_lic_req.redirect = MagicMock(return_value='redirect_lic_portal')
        with patch(
            'odoo.addons.certificate_license_expiry.controllers.license.request',
            new=mock_lic_req,
        ):
            lic_portal_ctrl = LicensePortal()
            self.assertEqual(
                lic_portal_ctrl._prepare_portal_counter_values('license_count'),
                ('certificate.license', [('customer_id', '=', self.partner.id)], 'sudo'),
            )

            lic_ctrl = MyLicense()
            res = lic_ctrl.get_my_license()
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.get_data(as_text=True), 'rendered_lic_portal')
            tpl, vals = mock_lic_req.render.call_args[0]
            self.assertEqual(tpl, 'certificate_license_expiry.portal_my_license')
            self.assertIn(lic, vals['license'])
            self.assertNotIn(other_lic, vals['license'])

            mock_lic_req.render.reset_mock()
            res_f = lic_ctrl.get_my_license_form(lic.id)
            self.assertEqual(res_f.status_code, 200)
            self.assertEqual(res_f.get_data(as_text=True), 'rendered_lic_portal')
            tpl_f, vals_f = mock_lic_req.render.call_args[0]
            self.assertEqual(tpl_f, 'certificate_license_expiry.license_portal_form_template')
            self.assertEqual(vals_f['my_license'], lic)

            lic_ctrl.get_my_license_form(other_lic.id)
            mock_lic_req.redirect.assert_called_once_with('/my/license')

        mock_csearch_req = MagicMock()
        mock_csearch_req.env = cust_env
        with patch(
            'odoo.addons.certificate_license_expiry.controllers.certificates_search.request',
            new=mock_csearch_req,
        ):
            html = MyCertificatesSearch().certificates_search(search_value=cert.certificate_number)
            self.assertIn(cert.certificate_number, str(html))
            self.assertNotIn(other_cert.certificate_number, str(html))

        mock_cgrp_req = MagicMock()
        mock_cgrp_req.env = cust_env
        with patch(
            'odoo.addons.certificate_license_expiry.controllers.certificates_group_by.request',
            new=mock_cgrp_req,
        ):
            grp_ctrl = CertificatesGroupBy()
            html_type = grp_ctrl.certificates_group_by(search_value='1')
            self.assertIn('ISO 9001', str(html_type))
            self.assertIn(cert.certificate_number, str(html_type))
            html_tag = grp_ctrl.certificates_group_by(search_value='2')
            self.assertIn('Important', str(html_tag))

        mock_lsearch_req = MagicMock()
        mock_lsearch_req.env = cust_env
        with patch(
            'odoo.addons.certificate_license_expiry.controllers.license_search.request',
            new=mock_lsearch_req,
        ):
            html = MyLicenseSearch().license_search(search_value=lic.license_number)
            self.assertIn(lic.license_number, str(html))
            self.assertNotIn(other_lic.license_number, str(html))

        mock_lgrp_req = MagicMock()
        mock_lgrp_req.env = cust_env
        with patch(
            'odoo.addons.certificate_license_expiry.controllers.license_group_by.request',
            new=mock_lgrp_req,
        ):
            lgrp_ctrl = LicenseGroupBy()
            html_type = lgrp_ctrl.license_group_by(search_value='1')
            self.assertIn('Commercial License', str(html_type))
            self.assertIn(lic.license_number, str(html_type))
            html_tag = lgrp_ctrl.license_group_by(search_value='2')
            self.assertIn('Business', str(html_tag))

    def test_09_user_group_hierarchy(self):
        """Verify Certificates License Expiry privilege hierarchy on Users."""
        hierarchy = self.env['res.groups']._get_view_group_hierarchy()
        priv = self.env.ref(
            'certificate_license_expiry.res_groups_privilege_certificate_license',
        )
        cust = self.env.ref(
            'certificate_license_expiry.certificates_license_expiry_group_customer',
        )
        mgr = self.env.ref(
            'certificate_license_expiry.certificate_license_expiry_group_manager',
        )
        cat_names = [cat['name'] for cat in hierarchy['categories']]
        self.assertIn('Certificates License Expiry', cat_names)
        self.assertIn(priv.id, hierarchy['privileges'])
        self.assertEqual(hierarchy['privileges'][priv.id]['group_ids'], [cust.id, mgr.id])


@tagged('post_install', '-at_install')
class TestCertificateLicensePortalHttp(common.HttpCase):
    """HTTP tests verifying Odoo 20 portal pages and JSON-RPC endpoints."""

    def test_01_portal_pages_and_rpc(self):
        """Verify portal home, certificate, and license HTTP routes."""
        partner = self.env['res.partner'].create({
            'name': 'Portal HTTP Customer',
            'email': 'portal_http@example.com',
        })
        cert_type = self.env['certificate.type'].create({'certificate_type': 'HTTP Type'})
        lic_type = self.env['certificate.license.type'].create({'license_type': 'HTTP Lic Type'})
        cert_tag = self.env['certificate.tag'].create({'certificates_tags': 'HTTP Cert Tag'})
        lic_tag = self.env['certificate.license.tag'].create({'license_tag': 'HTTP Lic Tag'})
        project = self.env['project.project'].create({'name': 'HTTP Project'})
        task = self.env['project.task'].create({'name': 'HTTP Task', 'project_id': project.id})
        product = self.env['product.product'].create({'name': 'HTTP Product'})
        today = fields.Date.context_today(self.env.user)

        cert = self.env['certificate.certificate'].create({
            'name': 'HTTP Certificate',
            'customer_id': partner.id,
            'certificates_types_id': cert_type.id,
            'certificates_tags_ids': [(6, 0, [cert_tag.id])],
            'start_date': today,
            'expire_date': today + timedelta(days=5),
            'issued_company_id': self.env.company.id,
            'project_id': project.id,
            'task_id': task.id,
            'product_id': product.id,
            'description': 'HTTP Cert Desc',
        })
        lic = self.env['certificate.license'].create({
            'name': 'HTTP License',
            'customer_id': partner.id,
            'license_types_id': lic_type.id,
            'license_tags_ids': [(6, 0, [lic_tag.id])],
            'start_date': today,
            'expire_date': today + timedelta(days=5),
            'issued_company_id': self.env.company.id,
            'project_id': project.id,
            'task_id': task.id,
            'product_id': product.id,
            'description': 'HTTP Lic Desc',
        })

        portal_user = self.env['res.users'].create({
            'name': 'Portal HTTP User',
            'login': 'portal_http_cert_lic',
            'password': 'portal_http_cert_lic',
            'email': 'portal_http_user@example.com',
            'partner_id': partner.id,
            'group_ids': [(6, 0, [self.env.ref('base.group_portal').id])],
        })

        self.authenticate(portal_user.login, 'portal_http_cert_lic')

        res_home = self.url_open('/my/home')
        self.assertEqual(res_home.status_code, 200)
        self.assertIn('/my/certificates', res_home.text)
        self.assertIn('/my/license', res_home.text)

        res_certs = self.url_open('/my/certificates')
        self.assertEqual(res_certs.status_code, 200)
        self.assertIn(cert.certificate_number, res_certs.text)
        self.assertEqual(res_certs.text.count('o_portal_submenu'), 1)

        res_cert_form = self.url_open(f'/my/certificates/form/{cert.id}')
        self.assertEqual(res_cert_form.status_code, 200)
        self.assertIn(cert.certificate_number, res_cert_form.text)
        self.assertEqual(res_cert_form.text.count('o_portal_submenu'), 1)

        res_lics = self.url_open('/my/license')
        self.assertEqual(res_lics.status_code, 200)
        self.assertIn(lic.license_number, res_lics.text)
        self.assertEqual(res_lics.text.count('o_portal_submenu'), 1)

        res_lic_form = self.url_open(f'/my/license/form/{lic.id}')
        self.assertEqual(res_lic_form.status_code, 200)
        self.assertIn(lic.license_number, res_lic_form.text)
        self.assertEqual(res_lic_form.text.count('o_portal_submenu'), 1)

        rpc_search = self.make_jsonrpc_request(
            '/certificatesearch',
            {'search_value': cert.certificate_number},
        )
        self.assertIn(cert.certificate_number, rpc_search)

        rpc_group = self.make_jsonrpc_request(
            '/certificatesgroupby',
            {'search_value': '1'},
        )
        self.assertIn('HTTP Type', rpc_group)

        rpc_lic_search = self.make_jsonrpc_request(
            '/licensesearch',
            {'search_value': lic.license_number},
        )
        self.assertIn(lic.license_number, rpc_lic_search)

        rpc_lic_group = self.make_jsonrpc_request(
            '/licensegroupby',
            {'search_value': '1'},
        )
        self.assertIn('HTTP Lic Type', rpc_lic_group)

        rpc_group_tag = self.make_jsonrpc_request(
            '/certificatesgroupby',
            {'search_value': '2'},
        )
        self.assertIn('HTTP Cert Tag', rpc_group_tag)

        rpc_lic_group_tag = self.make_jsonrpc_request(
            '/licensegroupby',
            {'search_value': '2'},
        )
        self.assertIn('HTTP Lic Tag', rpc_lic_group_tag)

        rpc_empty_search = self.make_jsonrpc_request('/certificatesearch', {})
        self.assertIn(cert.certificate_number, rpc_empty_search)

        rpc_empty_lic_search = self.make_jsonrpc_request('/licensesearch', {})
        self.assertIn(lic.license_number, rpc_empty_lic_search)

        res_missing_cert = self.url_open('/my/certificates/form/999999')
        self.assertEqual(res_missing_cert.status_code, 200)
        self.assertIn('/my/certificates', res_missing_cert.url)

        res_missing_lic = self.url_open('/my/license/form/999999')
        self.assertEqual(res_missing_lic.status_code, 200)
        self.assertIn('/my/license', res_missing_lic.url)
