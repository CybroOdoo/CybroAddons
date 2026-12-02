# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
from datetime import datetime
from unittest.mock import Mock, patch

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestZktecoAdms(TransactionCase):
    """Test suite for ZKTeco ADMS module covering device registration, commands, and attendance sync."""

    @classmethod
    def setUpClass(cls):
        """Set up shared test data for ZKTeco attendance test cases.
        Creates a test company reference, a ZKTeco device with its serial
        number and timezone, and an employee linked to a ZKTeco user ID.
        These records are reused across the test cases in the test class."""
        super().setUpClass()
        cls.company = cls.env.company
        cls.device = cls.env['zkteco.device'].create({
            'name': 'Main Gate',
            'serial_number': 'TESTSN0001',
            'device_tz': 'Africa/Addis_Ababa',   # UTC+3, no DST
            'company_id': cls.company.id,
        })
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Abebe Bekele',
            'zkteco_user_id': '17',
            'company_id': cls.company.id,
        })

    # -------------------------------------------------------------
    # Parsing
    # -------------------------------------------------------------
    def test_device_time_converted_to_utc(self):
        """Verify that device-local time is correctly converted to UTC."""
        self.assertEqual(
            self.device._device_time_to_utc('2026-03-02 08:30:00'),
            datetime(2026, 3, 2, 5, 30, 0),
        )

    def test_tz_offset_hours(self):
        """Verify that the device timezone offset is correctly calculated."""
        self.assertEqual(self.device._tz_offset_hours(), 3)

    def test_attlog_line_split_accepts_spaces(self):
        """Verify that attendance log lines can be split using tabs or spaces."""
        tabbed = self.device._split_attlog_line('17\t2026-03-02 08:30:00\t0\t1')
        spaced = self.device._split_attlog_line('17 2026-03-02 08:30:00 0 1')
        self.assertEqual(tabbed, ['17', '2026-03-02 08:30:00', '0', '1'])
        self.assertEqual(spaced, tabbed)

    def test_handshake_contains_stamps_and_timezone(self):
        """Verify that the handshake response contains the device stamps and timezone."""
        response = self.device._handshake_response()
        self.assertIn('GET OPTION FROM: TESTSN0001', response)
        self.assertIn('ATTLOGStamp=None', response)
        self.assertIn('TimeZone=3', response)

    def test_options_payload_updates_device(self):
        """Verify that device options payload correctly updates device details."""
        self.device._process_options(
            '~DeviceName=uFace800\tFWVersion=Ver 6.60 Apr 20 2020\t'
            'UserCount=42\tFPCount=80\tFaceCount=12\tTransactionCount=1500\t'
            'IPAddress=192.168.1.201'
        )
        self.assertEqual(self.device.model_name, 'uFace800')
        self.assertEqual(self.device.firmware_version, 'Ver 6.60 Apr 20 2020')
        self.assertEqual(self.device.device_user_count, 42)
        self.assertEqual(self.device.device_log_count, 1500)
        self.assertEqual(self.device.device_ip, '192.168.1.201')

    # -------------------------------------------------------------
    # Punch processing
    # -------------------------------------------------------------
    def test_attlog_creates_attendance_pair(self):
        """Verify that paired biometric punches create a complete attendance record."""
        self.device._process_attlog(
            '17\t2026-03-02 08:30:00\t0\t1\n'
            '17\t2026-03-02 17:15:00\t1\t1\n'
        )
        logs = self.env['zkteco.attendance.log'].search(
            [('device_id', '=', self.device.id)], order='punch_time')
        self.assertEqual(len(logs), 2)
        self.assertEqual(set(logs.mapped('state')), {'done'})
        attendance = logs.attendance_id
        self.assertEqual(len(attendance), 1)
        self.assertEqual(attendance.employee_id, self.employee)
        self.assertEqual(attendance.check_in, datetime(2026, 3, 2, 5, 30))
        self.assertEqual(attendance.check_out, datetime(2026, 3, 2, 14, 15))
        self.assertEqual(attendance.in_mode, 'biometric')
        self.assertEqual(attendance.out_mode, 'biometric')

    def test_status_255_alternates(self):
        """Devices that do not label punches alternate in/out."""
        self.device._process_attlog(
            '17\t2026-03-03 08:00:00\t255\t1\n'
            '17\t2026-03-03 16:00:00\t255\t1\n'
        )
        attendance = self.env['hr.attendance'].search([
            ('employee_id', '=', self.employee.id)])
        self.assertEqual(len(attendance), 1)
        self.assertTrue(attendance.check_out)

    def test_duplicate_push_is_ignored(self):
        """Verify that duplicate attendance log pushes are ignored."""
        payload = '17\t2026-03-04 08:00:00\t0\t1\n'
        first = self.device._process_attlog(payload)
        second = self.device._process_attlog(payload)
        self.assertEqual(first, 1)
        self.assertEqual(second, 0)
        self.assertEqual(self.env['zkteco.attendance.log'].search_count([
            ('device_id', '=', self.device.id)]), 1)

    def test_unknown_pin_stays_unmapped_then_resolves(self):
        """Verify that an unknown user PIN remains unmapped until an employee is assigned."""
        self.device._process_attlog('99\t2026-03-05 08:00:00\t0\t1\n')
        log = self.env['zkteco.attendance.log'].search([
            ('device_id', '=', self.device.id), ('device_user_id', '=', '99')])
        self.assertEqual(log.state, 'unmapped')

        device_user = self.env['zkteco.device.user'].create({
            'device_id': self.device.id,
            'user_pin': '99',
            'name': 'Kebede',
        })
        other = self.env['hr.employee'].create({
            'name': 'Kebede Alemu', 'company_id': self.company.id})
        device_user.employee_id = other

        self.assertEqual(log.state, 'done')
        self.assertEqual(log.employee_id, other)
        self.assertTrue(log.attendance_id)

    def test_badge_id_is_used_as_fallback(self):
        """Verify that an employee barcode is used to map an unknown device user."""
        self.env['hr.employee'].create({
            'name': 'Selam Tesfaye',
            'barcode': 'B0042',
            'company_id': self.company.id,
        })
        self.device._process_attlog('B0042\t2026-03-06 08:00:00\t0\t1\n')
        log = self.env['zkteco.attendance.log'].search([
            ('device_user_id', '=', 'B0042')])
        self.assertEqual(log.state, 'done')
        self.assertEqual(log.employee_id.name, 'Selam Tesfaye')

    def test_checkout_without_checkin_is_flagged(self):
        """Verify that a checkout punch without an open check-in is flagged as an error."""
        self.device._process_attlog('17\t2026-03-07 17:00:00\t1\t1\n')
        log = self.env['zkteco.attendance.log'].search([
            ('punch_time', '=', datetime(2026, 3, 7, 14, 0))])
        self.assertEqual(log.state, 'error')
        self.assertTrue(log.error_message)

    def test_malformed_line_does_not_break_the_batch(self):
        """Verify that a malformed attendance line is skipped without affecting valid records."""
        count = self.device._process_attlog(
            '17\tnot-a-date\t0\t1\n'
            '17\t2026-03-08 08:00:00\t0\t1\n'
        )
        self.assertEqual(count, 1)

    # -------------------------------------------------------------
    # Device users
    # -------------------------------------------------------------
    def test_operlog_registers_and_automaps_users(self):
        """Verify that an operation log registers a device user and maps the employee."""
        count = self.device._process_operlog(
            'USER PIN=17\tName=Abebe\tPri=0\tPasswd=\tCard=123\tGrp=1\n'
            'OPLOG 4\t1\t0\t0\t2026-03-02 08:00:00\t0\n'
        )
        self.assertEqual(count, 1)
        device_user = self.env['zkteco.device.user'].search([
            ('device_id', '=', self.device.id), ('user_pin', '=', '17')])
        self.assertEqual(device_user.name, 'Abebe')
        self.assertEqual(device_user.card, '123')
        self.assertEqual(device_user.employee_id, self.employee)

    def test_device_user_mapping_wins_over_employee_field(self):
        """Verify that the device user's employee mapping takes precedence."""
        other = self.env['hr.employee'].create({
            'name': 'Hana Girma', 'company_id': self.company.id})
        self.env['zkteco.device.user'].create({
            'device_id': self.device.id,
            'user_pin': '17',
            'employee_id': other.id,
        })
        self.device._process_attlog('17\t2026-03-09 08:00:00\t0\t1\n')
        log = self.env['zkteco.attendance.log'].search([
            ('device_user_id', '=', '17')])
        self.assertEqual(log.employee_id, other)

    # -------------------------------------------------------------
    # Commands and registration
    # -------------------------------------------------------------
    def test_commands_are_popped_once_and_in_order(self):
        """Verify that queued commands are returned once and in their creation order."""
        self.device.action_cmd_fetch_users()
        self.device.action_cmd_fetch_logs()
        first = self.device._pop_next_command()
        second = self.device._pop_next_command()
        self.assertEqual(first.command, 'DATA QUERY USERINFO')
        self.assertEqual(second.command, 'DATA QUERY ATTLOG')
        self.assertEqual(first.state, 'sent')
        self.assertFalse(self.device._pop_next_command())

    def test_reset_stamps_forces_full_reupload(self):
        """Verify that resetting the attendance stamp forces a full log re-upload."""
        self.device._process_attlog('17\t2026-03-10 08:00:00\t0\t1\n', stamp='9999')
        self.assertEqual(self.device.attlog_stamp, '9999')
        self.device.action_reset_stamps()
        self.assertEqual(self.device.attlog_stamp, 'None')
        self.assertIn('ATTLOGStamp=None', self.device._handshake_response())

    def test_registration_rejects_invalid_serial(self):
        """Verify that device registration rejects invalid serial numbers."""
        Device = self.env['zkteco.device']
        self.assertFalse(Device._get_or_register(''))
        self.assertFalse(Device._get_or_register('bad serial with spaces'))
        self.assertFalse(Device._get_or_register('x' * 100))

    def test_registration_creates_inactive_device(self):
        """Verify that a new device is created inactive and approved correctly."""
        device = self.env['zkteco.device']._get_or_register('NEWSN9999')
        self.assertTrue(device)
        self.assertFalse(device.active)
        device.action_approve()
        self.assertTrue(device.active)
        self.assertEqual(device.command_ids.command, 'DATA QUERY USERINFO')

    def test_inactive_device_refuses_commands(self):
        """Verify that an inactive device cannot queue commands."""
        device = self.env['zkteco.device']._get_or_register('NEWSN8888')
        with self.assertRaises(Exception):
            device.action_cmd_fetch_logs()

    # -------------------------------------------------------------
    # ADMS setup diagnostics
    # -------------------------------------------------------------
    def _fake_response(self, status_code=200, text='ERROR: unknown or invalid SN',
                       location=None):
        """Create a mock HTTP response for testing ZKTeco device requests.
        :param status_code: HTTP status code to assign to the mock response.
        :param text: Response body text.
        :param location: Optional value for the HTTP ``Location`` header.
        :return: Mock response object with the specified status, body, and headers."""
        response = Mock()
        response.status_code = status_code
        response.text = text
        response.headers = {'Location': location} if location else {}
        return response

    def test_diagnostics_flag_a_device_that_never_reported(self):
        """Verify that diagnostics flag a device that has never contacted Odoo."""
        with patch.object(type(self.device), '_probe_iclock',
                          return_value={'icon': '✅', 'level': 'success', 'text': 'ok'}):
            report = self.device._adms_diagnostics()
        self.assertEqual(report['level'], 'danger')
        self.assertIn('never contacted', report['lines'][0]['text'])

    def test_diagnostics_catch_the_https_redirect(self):
        """The odoo.sh failure: port 80 answers a 301 the firmware ignores."""
        self.env['ir.config_parameter'].sudo().set_param(
            'web.base.url', 'https://example.odoo.com')
        with patch('odoo.addons.hr_zkteco_adms.models.zkteco_device.requests.get',
                   return_value=self._fake_response(
                       301, '', 'https://example.odoo.com/iclock/cdata')):
            probe = self.device._probe_iclock('http://example.odoo.com')
        self.assertEqual(probe['level'], 'danger')
        self.assertIn('does not follow redirects', probe['text'])

    def test_diagnostics_warn_when_only_https_answers(self):
        """Verify that diagnostics warn when the device cannot communicate over HTTPS."""
        with patch('odoo.addons.hr_zkteco_adms.models.zkteco_device.requests.get',
                   return_value=self._fake_response()):
            probe = self.device._probe_iclock('https://example.odoo.com')
        self.assertEqual(probe['level'], 'warning')
        self.assertIn('cannot do TLS', probe['text'])

    def test_diagnostics_accept_plain_http(self):
        """Verify that diagnostics accept a successful plain HTTP connection."""
        with patch('odoo.addons.hr_zkteco_adms.models.zkteco_device.requests.get',
                   return_value=self._fake_response()):
            probe = self.device._probe_iclock('http://192.168.1.50:8069')
        self.assertEqual(probe['level'], 'success')

    def test_diagnostics_explain_a_404(self):
        """404 means routing, not a dead server - say which causes to check."""
        with patch('odoo.addons.hr_zkteco_adms.models.zkteco_device.requests.get',
                   return_value=self._fake_response(404, 'Not Found')):
            probe = self.device._probe_iclock('http://10.0.20.96:8069')
        self.assertEqual(probe['level'], 'danger')
        self.assertIn('dbfilter', probe['text'])

    def test_diagnostics_reject_a_loopback_base_url(self):
        """Verify that diagnostics reject a loopback web.base.url configuration."""
        self.env['ir.config_parameter'].sudo().set_param(
            'web.base.url', 'http://localhost:8069')
        with patch.object(type(self.device), '_probe_iclock',
                          return_value={'icon': '✅', 'level': 'success', 'text': 'ok'}):
            report = self.device._adms_diagnostics()
        self.assertEqual(report['level'], 'danger')
        self.assertTrue(any('loopback' in line['text'] for line in report['lines']))

    def test_diagnostics_tell_you_to_disable_domain_name_for_an_ip(self):
        """Verify that diagnostics instruct the user to disable domain name for an IP address."""
        self.env['ir.config_parameter'].sudo().set_param(
            'web.base.url', 'http://10.0.20.96:8069')
        with patch.object(type(self.device), '_probe_iclock',
                          return_value={'icon': '✅', 'level': 'success', 'text': 'ok'}):
            report = self.device._adms_diagnostics()
        keypad = next(line for line in report['lines'] if 'Server Address' in line['text'])
        self.assertIn('Enable Domain Name = OFF', keypad['text'])

    def test_diagnostics_report_an_unreachable_server(self):
        """Verify that diagnostics report an error when the server is unreachable."""
        with patch('odoo.addons.hr_zkteco_adms.models.zkteco_device.requests.get',
                   side_effect=OSError('connection refused')):
            probe = self.device._probe_iclock('http://192.168.1.50:8069')
        self.assertEqual(probe['level'], 'danger')
        self.assertIn('unreachable', probe['text'])

    def test_diagnostics_never_raise_from_the_button(self):
        """Verify that the ADMS diagnostics button returns a notification even if the server probe fails."""
        with patch('odoo.addons.hr_zkteco_adms.models.zkteco_device.requests.get',
                   side_effect=OSError('boom')):
            action = self.device.action_check_adms_setup()
        self.assertEqual(action['tag'], 'display_notification')

    # -------------------------------------------------------------
    # Status codes and check option
    # -------------------------------------------------------------
    def test_status_code_table_overrides_direction(self):
        """A site can redefine what a code means without patching."""
        self.env['zkteco.status.code'].create({
            'code': '0', 'name': 'Gate Exit', 'punch_type': 'out',
            'company_id': self.company.id,
        })
        self.device._process_attlog(
            '17\t2026-04-01 08:00:00\t255\t1\n'   # opens
            '17\t2026-04-01 17:00:00\t0\t1\n'     # 0 now means out
        )
        attendance = self.env['hr.attendance'].search([
            ('employee_id', '=', self.employee.id)])
        self.assertEqual(len(attendance), 1)
        self.assertEqual(attendance.check_out, datetime(2026, 4, 1, 14, 0))

    def test_ignored_status_creates_no_attendance(self):
        """Verify that punches with an ignored status do not create attendance records."""
        self.env['zkteco.status.code'].create({
            'code': '9', 'name': 'Door Bell', 'punch_type': 'ignore',
            'company_id': self.company.id,
        })
        self.device._process_attlog('17\t2026-04-02 08:00:00\t9\t1\n')
        log = self.env['zkteco.attendance.log'].search([('status', '=', '9')])
        self.assertEqual(log.state, 'done')
        self.assertFalse(log.attendance_id)
        self.assertFalse(self.env['hr.attendance'].search_count([
            ('employee_id', '=', self.employee.id)]))

    def test_check_in_only_device_never_closes_attendance(self):
        """An entry-only reader must not be read as a check-out."""
        self.device.check_option = 'in'
        self.device._process_attlog(
            '17\t2026-04-03 08:00:00\t0\t1\n'
            '17\t2026-04-03 12:00:00\t1\t1\n'   # explicit out, forced to in
        )
        attendances = self.env['hr.attendance'].search([
            ('employee_id', '=', self.employee.id)])
        # Second punch tried to open a second attendance while one was open;
        # hr_attendance rejects the overlap, so the log carries the reason.
        self.assertTrue(all(not a.check_out for a in attendances))
        logs = self.env['zkteco.attendance.log'].search([
            ('device_id', '=', self.device.id)])
        self.assertNotIn('done', logs.filtered(
            lambda log: log.punch_time.hour == 9).mapped('state'))

    def test_status_label_and_colour_come_from_the_table(self):
        """Verify that the status label and color are taken from the status code table."""
        self.device._process_attlog('17\t2026-04-04 08:00:00\t0\t1\n')
        log = self.env['zkteco.attendance.log'].search([
            ('punch_time', '=', datetime(2026, 4, 4, 5, 0))])
        self.assertEqual(log.status_label, 'Check In')
        self.assertEqual(log.status_color, 'success')

    # -------------------------------------------------------------
    # Connection modes
    # -------------------------------------------------------------
    def test_adms_device_requires_a_serial(self):
        """Verify that an ADMS device cannot be created without a serial number."""
        with self.assertRaises(ValidationError):
            self.env['zkteco.device'].create({
                'name': 'No Serial', 'connection_mode': 'adms',
            })

    def test_tcp_device_requires_an_ip(self):
        """Verify that a Direct IP device cannot be created without an IP address."""
        with self.assertRaises(ValidationError):
            self.env['zkteco.device'].create({
                'name': 'No IP', 'connection_mode': 'tcp',
            })

    def test_tcp_device_needs_no_serial(self):
        """Verify that a Direct IP device can be created without a serial number."""
        device = self.env['zkteco.device'].create({
            'name': 'Gate 2', 'connection_mode': 'tcp',
            'ip_address': '192.168.1.201',
        })
        self.assertFalse(device.serial_number)
        self.assertEqual(device.port, 4370)

    def test_tcp_device_refuses_the_adms_command_queue(self):
        """Verify that a Direct IP device cannot use the ADMS command queue."""
        device = self.env['zkteco.device'].create({
            'name': 'Gate 3', 'connection_mode': 'tcp',
            'ip_address': '192.168.1.202',
        })
        with self.assertRaises(UserError):
            device.action_cmd_fetch_logs()

    def test_adms_device_refuses_tcp_actions(self):
        """Verify that an ADMS device cannot perform Direct IP actions."""
        with self.assertRaises(UserError):
            self.device.action_test_connection()

    def test_tcp_sync_time_uses_device_timezone(self):
        """Verify that action_tcp_sync_time sets device clock converted to device_tz."""
        device = self.env['zkteco.device'].create({
            'name': 'Gate TCP',
            'connection_mode': 'tcp',
            'ip_address': '192.168.1.205',
            'device_tz': 'Asia/Kolkata',
        })
        mock_conn = Mock()
        with patch.object(type(device), '_zk_session') as mock_session:
            mock_session.return_value.__enter__.return_value = mock_conn
            res = device.action_tcp_sync_time()
            self.assertEqual(res['params']['type'], 'success')
            mock_conn.set_time.assert_called_once()
            called_time = mock_conn.set_time.call_args[0][0]
            self.assertIsNone(called_time.tzinfo)

    # -------------------------------------------------------------
    # Wizards
    # -------------------------------------------------------------
    def test_fetch_wizard_queues_a_dated_range_for_adms(self):
        """Verify that the fetch wizard queues an ADMS attendance command for the selected date range."""
        wizard = self.env['zkteco.fetch.logs.wizard'].create({
            'device_ids': [(6, 0, self.device.ids)],
            'date_from': '2026-05-01',
            'date_to': '2026-05-02',
        })
        wizard.action_fetch()
        command = self.env['zkteco.device.command'].search([
            ('device_id', '=', self.device.id)], order='id desc', limit=1)
        self.assertIn('DATA QUERY ATTLOG', command.command)
        # Window is expressed in the device's own clock, not UTC.
        self.assertIn('StartTime=2026-05-01 00:00:00', command.command)
        self.assertIn('EndTime=2026-05-02 23:59:59', command.command)

    def test_fetch_wizard_rejects_a_backwards_range(self):
        """Verify that the fetch wizard rejects a date range where the end date precedes the start date."""
        with self.assertRaises(UserError):
            self.env['zkteco.fetch.logs.wizard'].create({
                'device_ids': [(6, 0, self.device.ids)],
                'date_from': '2026-05-10',
                'date_to': '2026-05-01',
            })

    def test_export_wizard_creates_and_queues_users(self):
        """Verify that the export wizard creates device users and queues update commands."""
        wizard = self.env['zkteco.export.employees.wizard'].create({
            'device_id': self.device.id,
            'employee_ids': [(6, 0, self.employee.ids)],
        })
        wizard.action_export()
        device_user = self.env['zkteco.device.user'].search([
            ('device_id', '=', self.device.id), ('user_pin', '=', '17')])
        self.assertEqual(device_user.employee_id, self.employee)
        command = self.env['zkteco.device.command'].search([
            ('device_id', '=', self.device.id)], order='id desc', limit=1)
        self.assertIn('DATA UPDATE USERINFO PIN=17', command.command)

    def test_export_wizard_reports_employees_without_a_pin(self):
        """Verify that the export wizard rejects employees without a ZKTeco user PIN."""
        nameless = self.env['hr.employee'].create({
            'name': 'No Pin', 'company_id': self.company.id})
        wizard = self.env['zkteco.export.employees.wizard'].create({
            'device_id': self.device.id,
            'employee_ids': [(6, 0, nameless.ids)],
        })
        with self.assertRaises(UserError):
            wizard.action_export()

    # -------------------------------------------------------------
    # Employee side
    # -------------------------------------------------------------
    def test_employee_sees_its_device_registrations(self):
        """Verify that the employee displays its linked device registrations and biometric template count."""
        self.env['zkteco.device.user'].create({
            'device_id': self.device.id,
            'user_pin': '17',
            'employee_id': self.employee.id,
        })
        self.assertEqual(self.employee.zkteco_device_count, 1)
        self.assertEqual(self.employee.zkteco_template_count, 0)
