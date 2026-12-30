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
import base64
import csv
import hashlib
import io
import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    import openpyxl
except ImportError:
    openpyxl = None

from odoo import Command, api, fields, models
from odoo.addons.base.models.res_partner import _tz_get
from odoo.exceptions import UserError
from odoo.tools import float_compare

_logger = logging.getLogger(__name__)


class PharmaColdReadingImportWizard(models.TransientModel):
    """Wizard to upload and import temperature readings from data logger CSV files."""
    _name = 'pharma.cold.reading.import.wizard'
    _description = 'Import Cold Chain Logger Readings'

    point_id = fields.Many2one(
        comodel_name='pharma.cold.monitoring.point',
        domain="['|', ('point_type', '!=', 'transit'), ('transit_status', '!=', 'close')]",
        string='Monitoring Point',
        required=True,
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Shipment / Transfer',
        help='Linked delivery order or shipment when uploading in-transit logger data.',
    )
    logger_id = fields.Many2one(
        comodel_name='maintenance.equipment',
        domain="['|', ('pharma_is_temp_logger', '=', True), ('pharma_logger_type', '!=', False)]",
        string='Temperature Logger / Probe',
        help='Logger that produced this file. Defaults to monitoring point logger.',
    )
    file = fields.Binary(
        string='Logger File (CSV)',
        required=True,
        help='Upload a CSV file exported from the temperature data logger.',
    )
    filename = fields.Char()
    time_column = fields.Char(
        string='Timestamp Column',
        default='Time',
        required=True,
        help='Header title of the column containing reading timestamps.',
    )
    temp_column = fields.Char(
        string='Temperature Column',
        default='Temperature',
        required=True,
        help='Header title of the column containing temperature values.',
    )
    date_format = fields.Char(
        string='Date/Time Format',
        default='%Y-%m-%d %H:%M:%S',
        required=True,
        help='Fixed Python strptime format for timestamps (e.g. %%Y-%%m-%%d %%H:%%M:%%S).',
    )
    timezone = fields.Selection(
        selection=_tz_get,
        string='File Timezone',
        default=lambda self: self.env.user.tz or 'UTC',
        required=True,
        help='Local timezone of timestamps inside the uploaded file; converted to UTC on import.',
    )
    temp_unit = fields.Selection(
        selection=[('c', 'Celsius (°C)'), ('f', 'Fahrenheit (°F)')],
        string='Temperature Unit',
        default='c',
        required=True,
        help='Unit of temperature values inside the uploaded file. Fahrenheit values are converted to °C.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            logger = self.env['maintenance.equipment'].browse(vals.get('logger_id'))
            if not logger and vals.get('point_id'):
                logger = self.env['pharma.cold.monitoring.point'].browse(vals['point_id']).logger_id
            if logger:
                if 'date_format' not in vals and logger.pharma_logger_date_format:
                    vals['date_format'] = logger.pharma_logger_date_format
                if 'timezone' not in vals and logger.pharma_logger_tz:
                    vals['timezone'] = logger.pharma_logger_tz
                if 'temp_unit' not in vals and logger.pharma_logger_temp_unit:
                    vals['temp_unit'] = logger.pharma_logger_temp_unit
        return super().create(vals_list)

    @api.onchange('point_id', 'logger_id')
    def _onchange_point_or_logger(self):
        if self.point_id and not self.logger_id:
            self.logger_id = self.point_id.logger_id
        logger = self.logger_id or self.point_id.logger_id
        if logger:
            if logger.pharma_logger_date_format:
                self.date_format = logger.pharma_logger_date_format
            if logger.pharma_logger_tz:
                self.timezone = logger.pharma_logger_tz
            if logger.pharma_logger_temp_unit:
                self.temp_unit = logger.pharma_logger_temp_unit

    def _get_raw_file_bytes(self, data):
        """Intelligently retrieves the raw binary or text bytes, handling BinaryValue, raw, and base64 payloads."""
        if not data:
            return b''
        if hasattr(data, 'content'):
            data = data.content
        elif not isinstance(data, (bytes, bytearray)):
            try:
                data = bytes(data)
            except Exception:
                if isinstance(data, str):
                    data = data.encode('utf-8')
                else:
                    return b''

        # If data is already an Excel or PDF file
        if data.startswith(b'PK\x03\x04') or data.startswith(b'%PDF'):
            return data

        # Check if data is already raw readable text (e.g. CSV)
        try:
            sample = data.decode('utf-8-sig')
            first_line = sample.split('\n')[0]
            if (',' in first_line or ';' in first_line or '\t' in first_line) and any(c.isalnum() for c in first_line):
                return data
        except Exception:
            _logger.debug("Raw data could not be parsed as text")

        # If not already raw text or Excel/PDF, attempt base64 decode
        try:
            decoded = base64.b64decode(data)
            return decoded
        except Exception:
            return data

    def _check_logging_intervals(self, readings_to_create, logger):
        """Checks consecutive reading timestamps against the logger's configured interval.

        Returns a list of human-readable gap descriptions when any gap exceeds the
        configured logging interval plus a small clock-drift tolerance.
        """
        interval = (logger.pharma_logger_interval_min if logger and logger.pharma_logger_interval_min else 0)
        if not interval or interval <= 0:
            return []
        max_allowed = interval + max(2.0, interval * 0.1)
        warnings = []

        # Check gap between last previously recorded reading and first reading in this file
        prev_time = self.point_id.last_reading_on
        for rec in readings_to_create:
            cur_time = rec['read_on']
            if prev_time and cur_time > prev_time:
                gap_mins = (cur_time - prev_time).total_seconds() / 60.0
                if gap_mins > max_allowed:
                    warnings.append(
                        f"• {prev_time.strftime('%Y-%m-%d %H:%M')} → {cur_time.strftime('%Y-%m-%d %H:%M')} "
                        f"({gap_mins:.1f} min, expected ≤ {interval} min)"
                    )
            prev_time = cur_time
        return warnings

    def _open_clash_wizard(self, clashes, existing_values, new_count):
        """Open the warning listing the file readings that clash with recorded ones.

        :param list clashes: reading values of the file at already recorded times.
        :param dict existing_values: recorded temperature by reading time.
        :param int new_count: number of file readings at times not recorded yet.
        """
        limits = self.point_id._get_effective_limits()
        temp_min, temp_max = limits.get('temp_min'), limits.get('temp_max')
        wizard = self.env['pharma.cold.reading.clash.wizard'].create({
            'import_wizard_id': self.id,
            'new_count': new_count,
            'line_ids': [Command.create({
                'read_on': clash['read_on'],
                'existing_value': existing_values[clash['read_on']],
                'new_value': clash['value'],
                'is_out_of_range': (
                    (temp_min is not None and temp_min is not False and clash['value'] < temp_min)
                    or (temp_max is not None and temp_max is not False and clash['value'] > temp_max)
                ),
            }) for clash in clashes],
        })
        return {
            'name': self.env._('Possible Wrong Logger File'),
            'type': 'ir.actions.act_window',
            'res_model': 'pharma.cold.reading.clash.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_import(self):
        """Processes the CSV or Excel (.xlsx) file, validates calibration, creates readings and triggers evaluation."""
        self.ensure_one()
        if self.picking_id and (self.picking_id.state in ('done', 'cancel') or self.picking_id.pharma_logger_stop_time):
            raise UserError(self.env._(
                "Transfer '%s' is already closed or packed (logger stopped). Logger data cannot be imported after completion.",
                self.picking_id.name,
            ))
        logger = self.logger_id or self.point_id.logger_id
        if logger:
            logger._pharma_check_logger_calibration()

        if not self.file:
            raise UserError(self.env._("Please select a file to import."))

        raw_bytes = self._get_raw_file_bytes(self.file)
        if raw_bytes.startswith(b'%PDF') or (self.filename and self.filename.lower().endswith('.pdf')):
            raise UserError(self.env._(
                "The uploaded file is a PDF document. "
                "Please upload a CSV (.csv) or Excel (.xlsx) file exported from your temperature data logger."
            ))

        # Prevent re-importing the exact same logger file
        file_hash = hashlib.sha256(raw_bytes).hexdigest()
        duplicate_domain = [('file_checksum', '=', file_hash)]
        if self.picking_id:
            duplicate_domain.append(('picking_id', '=', self.picking_id.id))
        elif self.point_id:
            duplicate_domain.append(('point_id', '=', self.point_id.id))
        if self.env['pharma.temperature.reading'].search(duplicate_domain, limit=1):
            target_name = self.picking_id.name if self.picking_id else self.point_id.name
            raise UserError(self.env._(
                "This logger file '%(file)s' has already been imported for %(target)s.\n"
                "Re-importing the same file is blocked to prevent duplicate temperature readings.",
                file=self.filename or 'Logger File',
                target=target_name,
            ))

        headers = []
        row_dicts = []

        is_excel = raw_bytes.startswith(b'PK\x03\x04') or (self.filename and self.filename.lower().endswith(('.xlsx', '.xlsm')))
        if is_excel:
            if not openpyxl:
                raise UserError(self.env._("Python library 'openpyxl' is required to parse Excel files. Please upload a .csv file instead."))
            try:
                wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
                ws = wb.active
                rows = list(ws.iter_rows(values_only=True))
                if not rows or not rows[0]:
                    raise UserError(self.env._("The uploaded Excel spreadsheet is empty."))
                headers = [str(c).strip() if c is not None else '' for c in rows[0]]
                for r in rows[1:]:
                    if any(c is not None for c in r):
                        row_dicts.append(dict(zip(headers, r)))
            except Exception as e:
                raise UserError(self.env._("Failed to parse Excel file: %s", str(e)))
        else:
            try:
                content = raw_bytes.decode('utf-8-sig')
            except UnicodeDecodeError:
                try:
                    content = raw_bytes.decode('utf-16')
                except UnicodeDecodeError:
                    try:
                        content = raw_bytes.decode('latin1')
                    except Exception as e:
                        raise UserError(self.env._("Failed to decode uploaded file: %s", str(e)))

            # Normalize newlines: converts Windows \r\n and Mac \r into standard \n to prevent csv parser errors
            content = content.replace('\r\n', '\n').replace('\r', '\n')

            # Determine delimiter (comma, semicolon, or tab)
            first_line = content.split('\n')[0] if content else ''
            delimiter = ','
            if ';' in first_line and ',' not in first_line:
                delimiter = ';'
            elif '\t' in first_line and ',' not in first_line:
                delimiter = '\t'

            reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)
            if not reader.fieldnames:
                raise UserError(self.env._("The uploaded file does not contain valid CSV data."))
            headers = [f.strip(' "\'') for f in reader.fieldnames if f]
            row_dicts = list(reader)

        time_col = self.time_column.strip()
        temp_col = self.temp_column.strip()

        # Build lookup map for header matching (case-insensitive & stripped)
        field_map = {h.lower(): h for h in headers}

        actual_time_col = field_map.get(time_col.lower())
        if not actual_time_col:
            # Common aliases for timestamp
            for alias in ['reading time', 'reading_time', 'time', 'timestamp', 'date', 'datetime', 'read_on', 'measurement time']:
                if alias in field_map:
                    actual_time_col = field_map[alias]
                    break

        actual_temp_col = field_map.get(temp_col.lower())
        if not actual_temp_col:
            # Common aliases for temperature
            for alias in ['temperature (°c)', 'temperature (c)', 'temperature(°c)', 'temperature', 'temp (°c)', 'temp', 'value']:
                if alias in field_map:
                    actual_temp_col = field_map[alias]
                    break

        if not actual_time_col or not actual_temp_col:
            raise UserError(self.env._(
                "Could not find required columns in file.\n"
                "Looking for: Time column '%(tcol)s' and Temperature column '%(tempcol)s'.\n"
                "Available columns in your file: %(cols)s",
                tcol=time_col, tempcol=temp_col, cols=', '.join(f"'{h}'" for h in headers if h)
            ))

        readings_to_create = []
        fmt = (self.date_format or (logger.pharma_logger_date_format if logger else '') or '%Y-%m-%d %H:%M:%S').strip()
        tz_name = self.timezone or (logger.pharma_logger_tz if logger else False) or self.env.user.tz or 'UTC'
        try:
            local_tz = ZoneInfo(tz_name)
        except ZoneInfoNotFoundError as exc:
            raise UserError(self.env._("Invalid timezone '%s'.", tz_name)) from exc
        utc_tz = ZoneInfo('UTC')
        temp_unit = self.temp_unit or (logger.pharma_logger_temp_unit if logger else 'c') or 'c'

        for row in row_dicts:
            raw_time = row.get(actual_time_col)
            raw_temp = row.get(actual_temp_col)
            if raw_time is None or raw_temp is None or raw_time == '' or raw_temp == '':
                continue

            # Parse datetime strictly using the configured format (no ambiguous dd/mm vs mm/dd guessing)
            if isinstance(raw_time, datetime):
                dt = raw_time
            elif isinstance(raw_time, date):
                dt = datetime.combine(raw_time, datetime.min.time())
            else:
                str_time = str(raw_time).strip()
                try:
                    dt = datetime.strptime(str_time, fmt)
                except ValueError as exc:
                    raise UserError(self.env._(
                        "Could not parse timestamp '%(time)s' with configured format '%(fmt)s'.",
                        time=str_time, fmt=fmt
                    )) from exc

            # Convert local timestamp to naive UTC datetime for Odoo storage
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=local_tz)
            dt = dt.astimezone(utc_tz).replace(tzinfo=None)

            # Parse float temperature and convert °F -> °C when needed
            if isinstance(raw_temp, (int, float)):
                val = float(raw_temp)
            else:
                clean_temp = (
                    str(raw_temp)
                    .replace('°C', '').replace('°F', '')
                    .replace('C', '').replace('F', '')
                    .replace(',', '.')
                    .strip()
                )
                try:
                    val = float(clean_temp)
                except ValueError as exc:
                    raise UserError(self.env._("Invalid temperature value: '%s'", raw_temp)) from exc

            if temp_unit == 'f':
                val = round((val - 32.0) * 5.0 / 9.0, 2)

            readings_to_create.append({
                'point_id': self.point_id.id,
                'logger_id': logger.id if logger else False,
                'read_on': dt,
                'value': val,
                'origin': 'file',
                'import_ref': self.filename or 'Logger Import',
                'file_checksum': file_hash,
                'picking_id': self.picking_id.id if self.picking_id else False,
            })

        if not readings_to_create:
            raise UserError(self.env._("No valid data rows found in the uploaded file."))

        # Sort chronologically so sequential tolerance & interval checks work accurately
        readings_to_create.sort(key=lambda r: r['read_on'])

        # Readings already recorded for this monitoring point at the same times.
        # The same value again is a cumulative export and is skipped quietly; a
        # different value means the file may be from another logger or delivery.
        existing_values = {
            reading.read_on: reading.value
            for reading in self.env['pharma.temperature.reading'].search([
                ('point_id', '=', self.point_id.id),
                ('read_on', 'in', [r['read_on'] for r in readings_to_create]),
            ])
        }
        clashes = [
            r for r in readings_to_create
            if r['read_on'] in existing_values
            and float_compare(r['value'], existing_values[r['read_on']], precision_digits=2)
        ]
        if existing_values:
            readings_to_create = [r for r in readings_to_create if r['read_on'] not in existing_values]
        if clashes and not self.env.context.get('pharma_confirm_reading_clash'):
            return self._open_clash_wizard(clashes, existing_values, len(readings_to_create))
        if not readings_to_create:
            raise UserError(self.env._(
                "All timestamps in '%(file)s' have already been recorded for %(point)s.",
                file=self.filename or 'Logger File',
                point=self.point_id.name,
            ))

        # Check logging interval compliance against the logger's configured interval
        gap_warnings = self._check_logging_intervals(readings_to_create, logger)

        # Create readings
        created = self.env['pharma.temperature.reading'].create(readings_to_create)

        if gap_warnings:
            warning_msg = self.env._(
                "Logger file '%(file)s' imported with %(count)d interval gap(s) exceeding "
                "configured logging interval (%(interval)d min):\n%(gaps)s",
                file=self.filename or 'Logger File',
                count=len(gap_warnings),
                interval=(logger.pharma_logger_interval_min if logger and logger.pharma_logger_interval_min else 15),
                gaps='\n'.join(gap_warnings[:10]),
            )
            self.point_id.message_post(body=warning_msg)
            if self.point_id.responsible_id:
                self.point_id.activity_schedule(
                    activity_type_id=self.env.ref('mail.mail_activity_data_todo').id,
                    summary=self.env._("Logging Interval Gap Detected on %s", self.point_id.name),
                    note=warning_msg,
                    user_id=self.point_id.responsible_id.id,
                )

        # Update picking transit state if importing for a shipment
        if self.picking_id:
            open_exc = self.picking_id.pharma_excursion_ids.filtered(lambda e: e.state in ('open', 'under_investigation'))
            if open_exc:
                self.picking_id.pharma_transit_state = 'excursion_hold'
                self.picking_id.message_post(body=self.env._(
                    "Cold chain transit logger file uploaded (%(count)d readings). "
                    "Temperature excursion %(exc)s detected! Transfer placed ON HOLD.",
                    count=len(created), exc=', '.join(open_exc.mapped('name'))
                ))
            else:
                self.picking_id.pharma_transit_state = 'delivered_verified'
                self.picking_id.message_post(body=self.env._(
                    "Cold chain transit logger file uploaded (%(count)d readings). "
                    "All temperatures compliant with permitted storage limits.",
                    count=len(created)
                ))

        missing_hold_exc = created.mapped('excursion_id').filtered('needs_hold_location')[:1]
        if not missing_hold_exc and self.picking_id:
            missing_hold_exc = self.picking_id.pharma_excursion_ids.filtered('needs_hold_location')[:1]
        if missing_hold_exc:
            return missing_hold_exc.action_open_hold_location_wizard()

        if gap_warnings:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': self.env._('Import Completed with Interval Warnings'),
                    'message': self.env._(
                        'Imported %(count)d readings, but %(gaps)d interval gap(s) exceeded the logger interval. '
                        'See Monitoring Point chatter for details.',
                        count=len(created), gaps=len(gap_warnings),
                    ),
                    'type': 'warning',
                    'sticky': True,
                }
            }

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.env._('Import Completed'),
                'message': self.env._('Successfully imported %d temperature readings.', len(created)),
                'type': 'success',
                'sticky': False,
            }
        }

