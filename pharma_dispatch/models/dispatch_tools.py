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
"""Shared helpers of the dispatch models."""
from contextlib import contextmanager
from contextvars import ContextVar

# Set by this module's own flows only. A context key would not do: every RPC
# call carries a context the client chooses; this one can only be set by
# Python code running inside the server.
_INTERNAL_WRITE = ContextVar('pharma_dispatch_internal', default=False)


@contextmanager
def internal_write():
    """Let the dispatch flows write the fields users cannot."""
    token = _INTERNAL_WRITE.set(True)
    try:
        yield
    finally:
        _INTERNAL_WRITE.reset(token)


def is_internal_write():
    """True inside an internal_write() block."""
    return _INTERNAL_WRITE.get()


_SHIPMENT_VALIDATION = ContextVar('pharma_dispatch_shipment_validation', default=False)


@contextmanager
def shipment_validation():
    """The deliveries are being validated by their shipment's Dispatch."""
    token = _SHIPMENT_VALIDATION.set(True)
    try:
        yield
    finally:
        _SHIPMENT_VALIDATION.reset(token)


def is_shipment_validation():
    """True while a shipment's Dispatch validates its deliveries."""
    return _SHIPMENT_VALIDATION.get()
