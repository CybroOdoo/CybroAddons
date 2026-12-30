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
"""Portal and public HTTP controllers for pharmaceutical customer registration."""
import base64
from odoo import fields, http
from odoo.http import request
try:
    from odoo.http.stream import content_disposition
except ImportError:
    from odoo.http import content_disposition
from odoo.tools import consteq
from odoo.addons.portal.controllers.portal import CustomerPortal
from ..models.customer import GST_NUMBER_REGEX, PAN_NUMBER_REGEX
try:
    from odoo.tools.binary import BinaryBytes
except ImportError:
    BinaryBytes = None


def _wrap_upload(file_storage):
    """Safely convert uploaded file to BinaryBytes or base64 string for fields.Binary."""
    if not file_storage:
        return False
    content = file_storage.read()
    if BinaryBytes is not None:
        return BinaryBytes(content, filename=file_storage.filename or '')
    return base64.b64encode(content).decode('ascii')


class CustomerRegistrationPortal(http.Controller):
    """Controller for customer license submission and document upload."""

    ALLOWED_DOCUMENT_FIELDS = frozenset({
        'license_document',
        'pharmacy_license_file',
        'pharmacist_cert_file',
        'hospital_license_file',
        'hospital_drug_permit_file',
        'wholesale_license_file',
        'gdp_certificate_file',
        'mfg_license_file',
        'gmp_certificate_file',
        'research_license_file',
        'lab_accreditation_file',
        'other_license_file',
        'gst_document',
        'pan_document',
        'additional_doc_file',
    })

    @staticmethod
    def _extract_binary_bytes(content_val):
        """Decode Odoo Binary/Image field values into raw bytes."""
        if hasattr(content_val, 'content'):
            return content_val.content
        if isinstance(content_val, (bytes, str)):
            try:
                return base64.b64decode(content_val)
            except ValueError:
                return bytes(content_val, 'utf-8') if isinstance(content_val, str) else content_val
        return bytes(content_val)

    def _is_authorized_for_customer_record(self, customer_sudo, access_token):
        """Check whether the request has a valid token or belongs to an authorized internal/portal user."""
        is_token_valid = access_token and customer_sudo.access_token and consteq(customer_sudo.access_token, access_token)
        user_partner = request.env.user.partner_id
        allowed_partners = user_partner | user_partner.commercial_partner_id
        is_partner_owner = not request.env.user._is_public() and (
            (customer_sudo.partner_id and customer_sudo.partner_id in allowed_partners)
            or request.env.user.has_group('pharmaceutical_base.group_pharma_user')
        )
        return bool(is_token_valid or is_partner_owner)

    def _extract_and_validate_question_answers(self, customer_sudo, post):
        """Validate submitted portal answers according to each question's type and return formatted answers."""
        answers_by_qid = {}
        form_data = request.httprequest.form

        for q_line in customer_sudo.question_ids:
            q_label = q_line.question or q_line.title
            q_type = q_line.question_type or 'text_box'

            if q_type == 'simple_choice':
                raw_id = (post.get(f'question_answer_{q_line.id}') or '').strip()
                if not raw_id:
                    if q_line.is_required:
                        return None, request.env._("Please select an option for required question: '%s'", q_label)
                    continue
                try:
                    choice_id = int(raw_id)
                except ValueError:
                    return None, request.env._("Invalid option selected for question: '%s'", q_label)
                choice = q_line.suggested_answer_ids.filtered(lambda c: c.id == choice_id)[:1]
                if not choice:
                    return None, request.env._("Invalid option selected for question: '%s'", q_label)
                answers_by_qid[q_line.id] = choice.value_label

            elif q_type == 'multiple_choice':
                raw_ids = [v.strip() for v in form_data.getlist(f'question_answer_{q_line.id}') if v and v.strip()]
                if not raw_ids:
                    if q_line.is_required:
                        return None, request.env._("Please select at least one option for required question: '%s'", q_label)
                    continue
                try:
                    selected_ids = [int(v) for v in raw_ids]
                except ValueError:
                    return None, request.env._("Invalid option selected for question: '%s'", q_label)
                valid_by_id = {c.id: c.value_label for c in q_line.suggested_answer_ids}
                if any(cid not in valid_by_id for cid in selected_ids):
                    return None, request.env._("Invalid option selected for question: '%s'", q_label)
                answers_by_qid[q_line.id] = ", ".join(valid_by_id[cid] for cid in selected_ids)

            elif q_type == 'matrix':
                valid_by_id = {c.id: c.value_label for c in q_line.suggested_answer_ids}
                row_summaries = []
                for mrow in q_line.matrix_row_ids:
                    row_vals = [v.strip() for v in form_data.getlist(f'question_answer_{q_line.id}_row_{mrow.id}') if v and v.strip()]
                    if q_line.is_required and not row_vals:
                        return None, request.env._("Please complete all rows for required matrix question: '%s'", q_label)
                    if not row_vals:
                        continue
                    try:
                        col_ids = [int(v) for v in row_vals]
                    except ValueError:
                        return None, request.env._("Invalid selection for matrix question: '%s'", q_label)
                    if q_line.matrix_subtype != 'multiple' and len(col_ids) > 1:
                        return None, request.env._("Only one choice per row is allowed for '%s'.", q_label)
                    if any(cid not in valid_by_id for cid in col_ids):
                        return None, request.env._("Invalid selection for matrix question: '%s'", q_label)
                    row_summaries.append(f"{mrow.value}: {', '.join(valid_by_id[cid] for cid in col_ids)}")
                if row_summaries:
                    answers_by_qid[q_line.id] = "\n".join(row_summaries)

            elif q_type == 'scale':
                raw_val = (post.get(f'question_answer_{q_line.id}') or '').strip()
                if not raw_val:
                    if q_line.is_required:
                        return None, request.env._("Please select a scale value for required question: '%s'", q_label)
                    continue
                try:
                    scale_val = int(raw_val)
                except ValueError:
                    return None, request.env._("Invalid scale value for question: '%s'", q_label)
                if not (q_line.scale_min <= scale_val <= q_line.scale_max):
                    return None, request.env._(
                        "Scale value for '%(q)s' must be between %(min)d and %(max)d.",
                        q=q_label, min=q_line.scale_min, max=q_line.scale_max,
                    )
                answers_by_qid[q_line.id] = str(scale_val)

            elif q_type == 'numerical_box':
                raw_val = (post.get(f'question_answer_{q_line.id}') or '').strip()
                if not raw_val:
                    if q_line.is_required:
                        return None, request.env._("Please provide a numeric answer for required question: '%s'", q_label)
                    continue
                try:
                    float(raw_val)
                except ValueError:
                    return None, request.env._("Answer for '%s' must be a valid number.", q_label)
                answers_by_qid[q_line.id] = raw_val

            elif q_type == 'date':
                raw_val = (post.get(f'question_answer_{q_line.id}') or '').strip()
                if not raw_val:
                    if q_line.is_required:
                        return None, request.env._("Please provide a date for required question: '%s'", q_label)
                    continue
                try:
                    fields.Date.to_date(raw_val)
                except (ValueError, TypeError):
                    return None, request.env._("Answer for '%s' must be a valid date.", q_label)
                answers_by_qid[q_line.id] = raw_val

            elif q_type == 'datetime':
                raw_val = (post.get(f'question_answer_{q_line.id}') or '').strip()
                if not raw_val:
                    if q_line.is_required:
                        return None, request.env._("Please provide a date and time for required question: '%s'", q_label)
                    continue
                normalized = raw_val.replace('T', ' ')
                if len(normalized) == 16:
                    normalized = f"{normalized}:00"
                try:
                    fields.Datetime.to_datetime(normalized)
                except (ValueError, TypeError):
                    return None, request.env._("Answer for '%s' must be a valid date and time.", q_label)
                answers_by_qid[q_line.id] = normalized

            else:
                raw_val = (post.get(f'question_answer_{q_line.id}') or '').strip()
                if not raw_val:
                    if q_line.is_required:
                        return None, request.env._("Please provide an answer for required question: '%s'", q_label)
                    continue
                answers_by_qid[q_line.id] = raw_val

        return answers_by_qid, False

    def _check_access(self, customer_id, access_token):
        """Secure validation of customer record and access token."""
        if not customer_id or not access_token:
            return None
        customer_sudo = request.env['customer'].sudo().browse(customer_id)
        if not customer_sudo.exists() or not customer_sudo.access_token:
            return None
        if not consteq(customer_sudo.access_token, access_token):
            return None
        return customer_sudo

    @http.route(['/pharma/customer/registration/<int:customer_id>'], type='http', auth="public", website=True)
    def customer_registration_form(self, customer_id, access_token=None, **kwargs):
        """Renders customer registration and license submission form."""
        customer_sudo = self._check_access(customer_id, access_token)
        if not customer_sudo:
            return request.render('http_routing.403')

        if customer_sudo.state == 'approved':
            return request.render('pharma_distribution.portal_customer_registration_approved', {
                'customer': customer_sudo,
            })
        if customer_sudo.state == 'documents_received':
            return request.render('pharma_distribution.portal_customer_registration_received', {
                'customer': customer_sudo,
            })

        return request.render('pharma_distribution.portal_customer_registration', {
            'customer': customer_sudo,
            'access_token': access_token,
            'error': kwargs.get('error'),
        })

    def _validate_future_expiry_dates(self, post):
        """Ensure every submitted license/document expiry date is strictly a future date."""
        today = fields.Date.today()
        expiry_fields = [
            ('pharmacy_license_expiry', request.env._('Retail Drug License')),
            ('pharmacist_cert_expiry', request.env._('Pharmacist Council Certificate')),
            ('hospital_license_expiry', request.env._('Clinical Establishment Certificate')),
            ('hospital_drug_permit_expiry', request.env._('Hospital Drug Permit')),
            ('wholesale_license_expiry', request.env._('Wholesale Drug License')),
            ('gdp_cert_expiry', request.env._('GDP / Cold-Chain Storage Certificate')),
            ('mfg_license_expiry', request.env._('Manufacturing License')),
            ('gmp_cert_expiry', request.env._('GMP Compliance Certificate')),
            ('research_license_expiry', request.env._('Research / Trial License')),
            ('lab_accreditation_expiry', request.env._('Lab Accreditation Certificate')),
            ('other_license_expiry', request.env._('Regulatory License')),
            ('additional_doc_expiry', request.env._('Supporting Document')),
        ]
        for field_name, label in expiry_fields:
            raw_val = (post.get(field_name) or '').strip()
            if not raw_val:
                continue
            try:
                parsed_date = fields.Date.to_date(raw_val)
            except (ValueError, TypeError):
                return request.env._(
                    "%(label)s expiry date '%(value)s' is not a valid date.",
                    label=label,
                    value=raw_val,
                )
            if parsed_date <= today:
                return request.env._(
                    "%(label)s expiry date (%(date)s) must be a future date. Expired or same-day licenses cannot be submitted.",
                    label=label,
                    date=parsed_date,
                )
        return False

    @http.route(['/pharma/customer/registration/<int:customer_id>/submit'], type='http', auth="public",
                methods=['POST'], website=True, csrf=False)
    def customer_registration_submit(self, customer_id, access_token=None, **post):
        """Processes submitted license criteria, mandatory documents, and supporting documents."""
        customer_sudo = self._check_access(customer_id, access_token)
        if not customer_sudo:
            return request.render('http_routing.403')

        if customer_sudo.state not in ('draft', 'request_sent'):
            return request.render('pharma_distribution.portal_customer_registration_received', {
                'customer': customer_sudo,
            })

        expiry_error = self._validate_future_expiry_dates(post)
        if expiry_error:
            return request.render('pharma_distribution.portal_customer_registration', {
                'customer': customer_sudo,
                'access_token': access_token,
                'error': expiry_error,
            })

        vals = {}
        files = request.httprequest.files
        ctype = customer_sudo.customer_type

        # Validate qualification questions (supporting all Survey question types)
        question_answers, question_error = self._extract_and_validate_question_answers(customer_sudo, post)
        if question_error:
            return request.render('pharma_distribution.portal_customer_registration', {
                'customer': customer_sudo,
                'access_token': access_token,
                'error': question_error,
            })

        # Validate additional required checklist criteria documents & expiry dates
        today = fields.Date.today()
        required_criteria = customer_sudo._get_portal_required_criteria()
        for crit in required_criteria:
            crit_file = files.get(f'criterion_file_{crit.id}')
            if not crit_file or not crit_file.filename:
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please upload the required document: '%s'", crit.name),
                })
            raw_exp = (post.get(f'criterion_expiry_{crit.id}') or '').strip()
            if not raw_exp:
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please provide the expiry date for '%s'.", crit.name),
                })
            try:
                parsed_exp = fields.Date.to_date(raw_exp)
            except (ValueError, TypeError):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("%(label)s expiry date '%(value)s' is not a valid date.", label=crit.name, value=raw_exp),
                })
            if parsed_exp <= today:
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("%(label)s expiry date (%(date)s) must be a future date. Expired or same-day licenses cannot be submitted.", label=crit.name, date=parsed_exp),
                })

        # Ensure expiry date is provided for every uploaded document
        file_expiry_pairs = [
            ('pharmacy_license_file', 'pharmacy_license_expiry', request.env._('Retail Drug License')),
            ('pharmacist_cert_file', 'pharmacist_cert_expiry', request.env._('Pharmacist Council Certificate')),
            ('hospital_license_file', 'hospital_license_expiry', request.env._('Clinical Establishment Certificate')),
            ('hospital_drug_permit_file', 'hospital_drug_permit_expiry', request.env._('Hospital Drug Permit')),
            ('wholesale_license_file', 'wholesale_license_expiry', request.env._('Wholesale Drug License')),
            ('gdp_certificate_file', 'gdp_cert_expiry', request.env._('GDP / Storage Compliance Certificate')),
            ('mfg_license_file', 'mfg_license_expiry', request.env._('Manufacturing License')),
            ('gmp_certificate_file', 'gmp_cert_expiry', request.env._('GMP Certificate')),
            ('research_license_file', 'research_license_expiry', request.env._('Research / Clinical Trial License')),
            ('lab_accreditation_file', 'lab_accreditation_expiry', request.env._('Lab Accreditation Certificate')),
            ('other_license_file', 'other_license_expiry', request.env._('Regulatory License')),
            ('additional_doc_file', 'additional_doc_expiry', request.env._('Additional Supporting Document')),
        ]
        for file_key, exp_key, label in file_expiry_pairs:
            f_obj = files.get(file_key)
            if f_obj and f_obj.filename and not (post.get(exp_key) or '').strip():
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please provide the expiry date for '%s'.", label),
                })

        # Optional contact updates
        for fld in ['phone', 'mobile', 'street', 'city', 'zip']:
            if post.get(fld):
                vals[fld] = post.get(fld).strip()

        # Customer type specific mandatory uploads & numbers
        if ctype == 'pharmacy':
            license_file = files.get('pharmacy_license_file')
            cert_file = files.get('pharmacist_cert_file')
            license_no = post.get('pharmacy_license_no')
            reg_no = post.get('pharmacist_reg_no')

            if customer_sudo.req_drug_license and (not license_no or not license_file or not license_file.filename):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please provide Retail Drug License No. and upload the license document."),
                })
            if customer_sudo.req_pharmacist_cert and (not reg_no or not cert_file or not cert_file.filename):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please enter Pharmacist Registration No. and upload the Council Certificate."),
                })

            if license_file and license_file.filename:
                vals.update({
                    'pharmacy_license_no': (license_no or '').strip(),
                    'pharmacy_license_file': _wrap_upload(license_file),
                    'pharmacy_license_filename': license_file.filename,
                    'primary_license_no': (license_no or '').strip(),
                })
            if cert_file and cert_file.filename:
                vals.update({
                    'pharmacist_name': post.get('pharmacist_name', '').strip(),
                    'pharmacist_reg_no': (reg_no or '').strip(),
                    'pharmacist_cert_file': _wrap_upload(cert_file),
                    'pharmacist_cert_filename': cert_file.filename,
                })
            if post.get('pharmacy_license_expiry'):
                vals['pharmacy_license_expiry'] = post.get('pharmacy_license_expiry')
            if post.get('pharmacist_cert_expiry'):
                vals['pharmacist_cert_expiry'] = post.get('pharmacist_cert_expiry')

        elif ctype == 'hospital':
            hosp_file = files.get('hospital_license_file')
            permit_file = files.get('hospital_drug_permit_file')
            hosp_reg_no = post.get('hospital_reg_no')
            permit_no = post.get('hospital_drug_permit_no')

            if customer_sudo.req_drug_license and (not hosp_reg_no or not hosp_file or not hosp_file.filename):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please provide Clinical Establishment Reg. No. and upload the certificate."),
                })
            if customer_sudo.req_hospital_permit and (not permit_no or not permit_file or not permit_file.filename):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please provide Hospital Drug Permit No. and upload the permit document."),
                })

            if hosp_file and hosp_file.filename:
                vals.update({
                    'hospital_reg_no': (hosp_reg_no or '').strip(),
                    'hospital_license_file': _wrap_upload(hosp_file),
                    'hospital_license_filename': hosp_file.filename,
                    'primary_license_no': (hosp_reg_no or '').strip(),
                })
            if permit_file and permit_file.filename:
                vals.update({
                    'hospital_drug_permit_no': (permit_no or '').strip(),
                    'hospital_drug_permit_file': _wrap_upload(permit_file),
                    'hospital_drug_permit_filename': permit_file.filename,
                })
            vals['medical_superintendent'] = post.get('medical_superintendent', '').strip()
            if post.get('hospital_license_expiry'):
                vals['hospital_license_expiry'] = post.get('hospital_license_expiry')
            if post.get('hospital_drug_permit_expiry'):
                vals['hospital_drug_permit_expiry'] = post.get('hospital_drug_permit_expiry')

        elif ctype == 'wholesaler':
            wh_file = files.get('wholesale_license_file')
            gdp_file = files.get('gdp_certificate_file')
            wh_no = post.get('wholesale_license_no')
            gdp_no = post.get('gdp_cert_no')

            if customer_sudo.req_drug_license and (not wh_no or not wh_file or not wh_file.filename):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please provide Wholesale Drug License No. and upload license copy."),
                })
            if customer_sudo.req_gdp_cert and (not gdp_no or not gdp_file or not gdp_file.filename):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please provide GDP Storage Cert No. and upload compliance certificate."),
                })

            if wh_file and wh_file.filename:
                vals.update({
                    'wholesale_license_no': (wh_no or '').strip(),
                    'wholesale_license_file': _wrap_upload(wh_file),
                    'wholesale_license_filename': wh_file.filename,
                    'primary_license_no': (wh_no or '').strip(),
                })
            if gdp_file and gdp_file.filename:
                vals.update({
                    'gdp_cert_no': (gdp_no or '').strip(),
                    'gdp_certificate_file': _wrap_upload(gdp_file),
                    'gdp_certificate_filename': gdp_file.filename,
                })
            if post.get('wholesale_license_expiry'):
                vals['wholesale_license_expiry'] = post.get('wholesale_license_expiry')
            if post.get('gdp_cert_expiry'):
                vals['gdp_cert_expiry'] = post.get('gdp_cert_expiry')

        elif ctype == 'manufacturer':
            mfg_file = files.get('mfg_license_file')
            gmp_file = files.get('gmp_certificate_file')
            mfg_no = post.get('mfg_license_no')
            gmp_no = post.get('gmp_cert_no')

            if customer_sudo.req_drug_license and (not mfg_no or not mfg_file or not mfg_file.filename):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please enter Manufacturing License No. and upload license copy."),
                })
            if customer_sudo.req_gmp_cert and (not gmp_no or not gmp_file or not gmp_file.filename):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please enter GMP Certificate No. and upload GMP certificate."),
                })

            if mfg_file and mfg_file.filename:
                vals.update({
                    'mfg_license_no': (mfg_no or '').strip(),
                    'mfg_license_file': _wrap_upload(mfg_file),
                    'mfg_license_filename': mfg_file.filename,
                    'primary_license_no': (mfg_no or '').strip(),
                })
            if gmp_file and gmp_file.filename:
                vals.update({
                    'gmp_cert_no': (gmp_no or '').strip(),
                    'gmp_certificate_file': _wrap_upload(gmp_file),
                    'gmp_certificate_filename': gmp_file.filename,
                })
            if post.get('mfg_license_expiry'):
                vals['mfg_license_expiry'] = post.get('mfg_license_expiry')
            if post.get('gmp_cert_expiry'):
                vals['gmp_cert_expiry'] = post.get('gmp_cert_expiry')

        elif ctype == 'research':
            res_file = files.get('research_license_file')
            lab_file = files.get('lab_accreditation_file')
            res_no = post.get('research_license_no')
            lab_no = post.get('lab_accreditation_no')

            if customer_sudo.req_drug_license and (not res_no or not res_file or not res_file.filename):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please provide Research License No. and upload the regulatory approval letter."),
                })

            if res_file and res_file.filename:
                vals.update({
                    'research_license_no': (res_no or '').strip(),
                    'research_license_file': _wrap_upload(res_file),
                    'research_license_filename': res_file.filename,
                    'primary_license_no': (res_no or '').strip(),
                })
            if lab_file and lab_file.filename:
                vals.update({
                    'lab_accreditation_no': (lab_no or '').strip(),
                    'lab_accreditation_file': _wrap_upload(lab_file),
                    'lab_accreditation_filename': lab_file.filename,
                })
            if post.get('research_license_expiry'):
                vals['research_license_expiry'] = post.get('research_license_expiry')
            if post.get('lab_accreditation_expiry'):
                vals['lab_accreditation_expiry'] = post.get('lab_accreditation_expiry')

        else:
            other_file = files.get('other_license_file')
            other_no = post.get('other_license_no')
            if customer_sudo.req_drug_license and (not other_no or not other_file or not other_file.filename):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Please provide License No. and upload the license document."),
                })
            if other_file and other_file.filename:
                vals.update({
                    'other_license_no': (other_no or '').strip(),
                    'other_license_file': _wrap_upload(other_file),
                    'other_license_filename': other_file.filename,
                    'primary_license_no': (other_no or '').strip(),
                })
            if post.get('other_license_expiry'):
                vals['other_license_expiry'] = post.get('other_license_expiry')

        # Supporting Documents Section (Optional / Requested)
        if post.get('gst_number'):
            gst_val = post.get('gst_number').strip().upper()
            if not GST_NUMBER_REGEX.match(gst_val):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Invalid GST Number '%s'. Please enter a valid 15-character GSTIN (e.g. 29ABCDE1234F1Z5).", post.get('gst_number').strip()),
                })
            vals['gst_number'] = gst_val
        gst_doc = files.get('gst_document')
        if gst_doc and gst_doc.filename:
            vals['gst_document'] = _wrap_upload(gst_doc)
            vals['gst_document_filename'] = gst_doc.filename

        if post.get('pan_number'):
            pan_val = post.get('pan_number').strip().upper()
            if not PAN_NUMBER_REGEX.match(pan_val):
                return request.render('pharma_distribution.portal_customer_registration', {
                    'customer': customer_sudo,
                    'access_token': access_token,
                    'error': request.env._("Invalid PAN Number '%s'. Please enter a valid 10-character PAN (e.g. ABCDE1234F).", post.get('pan_number').strip()),
                })
            vals['pan_number'] = pan_val
        pan_doc = files.get('pan_document')
        if pan_doc and pan_doc.filename:
            vals['pan_document'] = _wrap_upload(pan_doc)
            vals['pan_document_filename'] = pan_doc.filename

        # Additional supporting document upload
        add_doc_type = post.get('additional_doc_type')
        add_doc_no = post.get('additional_doc_number')
        add_doc_file = files.get('additional_doc_file')
        add_doc_expiry = post.get('additional_doc_expiry')
        if add_doc_type and add_doc_file and add_doc_file.filename:
            vals.update({
                'additional_doc_type': add_doc_type,
                'additional_doc_number': (add_doc_no or '').strip(),
                'additional_doc_file': _wrap_upload(add_doc_file),
                'additional_doc_filename': add_doc_file.filename,
                'additional_doc_expiry': add_doc_expiry or False,
            })

        # Update state and timestamp
        vals.update({
            'state': 'documents_received',
            'submission_date': fields.Datetime.now(),
        })

        customer_sudo.write(vals)

        # Save uploaded files & details for additional required checklist criteria
        criterion_to_primary_map = {
            'Good Distribution Practice (GDP) Certificate (if applicable)': ('gdp_certificate_file', 'gdp_certificate_filename', 'gdp_cert_no', 'gdp_cert_expiry'),
            'Hospital Pharmacy / Drug Sale Licence (if applicable)': ('hospital_drug_permit_file', 'hospital_drug_permit_filename', 'hospital_drug_permit_no', 'hospital_drug_permit_expiry'),
            'NABL / ISO 15189 Accreditation Certificate (if applicable)': ('lab_accreditation_file', 'lab_accreditation_filename', 'lab_accreditation_no', 'lab_accreditation_expiry'),
        }
        sync_vals = {}
        for crit in required_criteria:
            crit_file = files.get(f'criterion_file_{crit.id}')
            if crit_file and crit_file.filename:
                wrapped = _wrap_upload(crit_file)
                doc_no = (post.get(f'criterion_number_{crit.id}') or '').strip()
                raw_exp = (post.get(f'criterion_expiry_{crit.id}') or '').strip()
                crit_vals = {
                    'document_number': doc_no,
                    'document_file': wrapped,
                    'document_filename': crit_file.filename,
                }
                if raw_exp:
                    crit_vals['expiry_date'] = raw_exp
                crit.sudo().write(crit_vals)
                if crit.name in criterion_to_primary_map:
                    f_field, fn_field, no_field, exp_field = criterion_to_primary_map[crit.name]
                    sync_vals[f_field] = wrapped
                    sync_vals[fn_field] = crit_file.filename
                    if doc_no:
                        sync_vals[no_field] = doc_no
                    if raw_exp:
                        sync_vals[exp_field] = raw_exp
        if sync_vals:
            customer_sudo.write(sync_vals)

        # Sync primary license uploads to matching checklist criterion records so all uploaded docs appear in Documents tab
        primary_criterion_map = [
            ('Retail Pharmacy / Drug Sale Licence', 'pharmacy_license_file', 'pharmacy_license_filename', 'pharmacy_license_no', 'pharmacy_license_expiry'),
            ('Pharmacist Registration Certificate', 'pharmacist_cert_file', 'pharmacist_cert_filename', 'pharmacist_reg_no', 'pharmacist_cert_expiry'),
            ('Hospital Registration Certificate', 'hospital_license_file', 'hospital_license_filename', 'hospital_reg_no', 'hospital_license_expiry'),
            ('Wholesale Pharmaceutical Distribution Licence', 'wholesale_license_file', 'wholesale_license_filename', 'wholesale_license_no', 'wholesale_license_expiry'),
            ('Good Distribution Practice (GDP) Certificate (if applicable)', 'gdp_certificate_file', 'gdp_certificate_filename', 'gdp_cert_no', 'gdp_cert_expiry'),
            ('Pharmaceutical Manufacturing Licence', 'mfg_license_file', 'mfg_license_filename', 'mfg_license_no', 'mfg_license_expiry'),
            ('Good Manufacturing Practice (GMP) Certificate', 'gmp_certificate_file', 'gmp_certificate_filename', 'gmp_cert_no', 'gmp_cert_expiry'),
            ('Laboratory Operating Licence', 'research_license_file', 'research_license_filename', 'research_license_no', 'research_license_expiry'),
            ('NABL / ISO 15189 Accreditation Certificate (if applicable)', 'lab_accreditation_file', 'lab_accreditation_filename', 'lab_accreditation_no', 'lab_accreditation_expiry'),
            ('Healthcare Facility Operating Licence', 'other_license_file', 'other_license_filename', 'other_license_no', 'other_license_expiry'),
        ]
        for crit_name, f_field, fn_field, no_field, exp_field in primary_criterion_map:
            if vals.get(f_field):
                matching_crit = customer_sudo.document_criterion_ids.filtered(lambda c, n=crit_name: c.name == n)
                if matching_crit:
                    matching_crit.sudo().write({
                        'document_number': vals.get(no_field) or '',
                        'document_file': vals[f_field],
                        'document_filename': vals.get(fn_field) or '',
                        'expiry_date': vals.get(exp_field) or False,
                    })

        # Save answers to qualification questions
        for q_line in customer_sudo.question_ids:
            ans = question_answers.get(q_line.id)
            if ans:
                q_line.sudo().write({'answer': ans})

        # Also add to supporting_document_ids lines if additional doc was uploaded
        if add_doc_type and add_doc_file and add_doc_file.filename:
            request.env['customer.supporting.document'].sudo().create({
                'customer_id': customer_sudo.id,
                'document_type': add_doc_type,
                'document_number': (add_doc_no or '').strip(),
                'document_file': vals['additional_doc_file'],
                'document_filename': vals['additional_doc_filename'],
                'expiry_date': add_doc_expiry or False,
                'notes': request.env._('Uploaded by customer via portal.'),
            })

        customer_sudo.message_post(body=request.env._(
            "Customer has submitted requested license criteria and uploaded verification documents via the portal."
        ))

        return request.render('pharma_distribution.portal_customer_registration_success', {
            'customer': customer_sudo,
        })

    @http.route(['/pharma/customer/question/choice_image/<int:customer_id>/<int:choice_id>'], type='http', auth="public", website=True)
    def download_question_choice_image(self, customer_id, choice_id, access_token=None, **_kwargs):
        """Serve choice images for qualification questions on the token-protected registration portal."""
        customer_sudo = request.env['customer'].sudo().browse(customer_id)
        if not customer_sudo.exists():
            return request.render('http_routing.404')
        if not self._is_authorized_for_customer_record(customer_sudo, access_token):
            return request.render('http_routing.403')

        choice = customer_sudo.question_ids.mapped('suggested_answer_ids').filtered(lambda c: c.id == choice_id)[:1]
        if not choice or not choice.value_image:
            return request.render('http_routing.404')

        file_content = self._extract_binary_bytes(choice.value_image)
        filename = choice.value_image_filename or 'choice.png'
        return request.make_response(
            file_content,
            headers=[
                ('Content-Type', 'application/octet-stream'),
                ('Content-Disposition', content_disposition(filename)),
            ]
        )

    @http.route(['/pharma/customer/document/<int:customer_id>/<string:field_name>'], type='http', auth="public", website=True)
    def download_customer_document(self, customer_id, field_name, access_token=None, **_kwargs):
        """Allows authorized customer or user to download their uploaded license document."""
        customer_sudo = request.env['customer'].sudo().browse(customer_id)
        if not customer_sudo.exists():
            return request.render('http_routing.404')

        if not self._is_authorized_for_customer_record(customer_sudo, access_token):
            return request.render('http_routing.403')

        if field_name not in self.ALLOWED_DOCUMENT_FIELDS:
            return request.render('http_routing.404')

        field_obj = customer_sudo._fields.get(field_name)
        if not field_obj or field_obj.type != 'binary':
            return request.render('http_routing.404')

        content_val = getattr(customer_sudo, field_name, False)
        if not content_val:
            return request.render('http_routing.404')

        # 'gst_document' -> 'gst_document_filename', 'mfg_license_file' -> 'mfg_license_filename'
        filename = customer_sudo[f"{field_name.removesuffix('_file')}_filename"]
        file_content = self._extract_binary_bytes(content_val)

        return request.make_response(
            file_content,
            headers=[
                ('Content-Type', 'application/octet-stream'),
                ('Content-Disposition', content_disposition(filename or 'document.pdf')),
            ]
        )


class PharmaCustomerPortal(CustomerPortal):
    """Customer Portal integration for logged-in portal users to view their registrations and uploaded documents."""

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'pharma_registration_count' in counters:
            partner = request.env.user.partner_id
            allowed_partners = partner | partner.commercial_partner_id
            count = request.env['customer'].sudo().search_count([
                ('partner_id', 'in', allowed_partners.ids)
            ])
            values['pharma_registration_count'] = count
        return values

    @http.route(['/my/customer/registrations'], type='http', auth="user", website=True)
    def portal_my_customer_registrations(self, **_kwargs):
        """Display list of customer registrations for the logged in customer."""
        partner = request.env.user.partner_id
        allowed_partners = partner | partner.commercial_partner_id
        customers = request.env['customer'].sudo().search([
            ('partner_id', 'in', allowed_partners.ids)
        ])
        return request.render('pharma_distribution.portal_my_customer_registrations', {
            'customers': customers,
            'page_name': 'pharma_customer_registrations',
        })

    @http.route(['/my/customer/registration/<int:customer_id>'], type='http', auth="user", website=True)
    def portal_my_customer_registration_detail(self, customer_id, **_kwargs):
        """Detail page where customer can inspect their registration and view/download all uploaded documents."""
        customer = request.env['customer'].sudo().browse(customer_id)
        partner = request.env.user.partner_id
        allowed_partners = partner | partner.commercial_partner_id
        if not customer.exists() or not customer.partner_id or customer.partner_id not in allowed_partners:
            return request.render('http_routing.403')

        return request.render('pharma_distribution.portal_my_customer_registration_detail', {
            'customer': customer,
            'page_name': 'pharma_customer_registration_detail',
        })
