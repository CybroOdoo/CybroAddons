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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
"""Server-only ContextVar flags for cold chain internal operations."""
from contextlib import contextmanager
from contextvars import ContextVar

from odoo.addons.pharmaceutical_base.models.qa_disposition import (
    qa_disposition as base_qa_disposition)

DESTRUCTION_METHODS = [
    ('incineration', 'Incineration'),
    ('chemical_inactivation', 'Chemical Inactivation'),
    ('autoclave_shred', 'Autoclaving & Shredding'),
    ('encapsulation', 'Encapsulation / Inertization'),
    ('licensed_contractor', 'Licensed Waste Contractor'),
]

# Set by server-side cold chain flows only. RPC clients control env.context,
# so ContextVar prevents callers from toggling off cold-chain checks over RPC.
_QA_DISPOSITION = ContextVar('pharma_cold_chain_qa_disposition', default=False)
_SKIP_TRANSIT_WARNING = ContextVar('pharma_cold_chain_skip_transit_warning', default=False)
_EXCLUDE_TEMP_HOLD = ContextVar('pharma_cold_chain_exclude_temp_hold', default=False)


@contextmanager
def qa_disposition():
    """Mark the current call stack as an internal QA hold/release/reject move."""
    token = _QA_DISPOSITION.set(True)
    try:
        with base_qa_disposition():
            yield
    finally:
        _QA_DISPOSITION.reset(token)


def is_qa_disposition():
    return _QA_DISPOSITION.get()


@contextmanager
def skip_transit_warning():
    """Allow validation/packing after the transit warning wizard is acknowledged."""
    token = _SKIP_TRANSIT_WARNING.set(True)
    try:
        yield
    finally:
        _SKIP_TRANSIT_WARNING.reset(token)


def is_skip_transit_warning():
    return _SKIP_TRANSIT_WARNING.get()


@contextmanager
def exclude_temp_hold(enabled=True):
    """Toggle Temperature Hold quant exclusion for the current stock reservation call."""
    token = _EXCLUDE_TEMP_HOLD.set(bool(enabled))
    try:
        yield
    finally:
        _EXCLUDE_TEMP_HOLD.reset(token)


def is_exclude_temp_hold():
    return _EXCLUDE_TEMP_HOLD.get()

