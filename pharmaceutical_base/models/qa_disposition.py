# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
"""Server-only flag for QA disposition moves.

A QA disposition (rejected batch to Disposal, recalled stock to the Recall
location, expired stock written off...) has to move stock that the normal
delivery checks block. The flag that lets it through must not be settable by
a client: env.context comes from the RPC request, a ContextVar does not.
"""
from contextlib import contextmanager
from contextvars import ContextVar

_QA_DISPOSITION = ContextVar('pharma_qa_disposition', default=False)


@contextmanager
def qa_disposition():
    """Run the enclosed code as an internal QA disposition move."""
    token = _QA_DISPOSITION.set(True)
    try:
        yield
    finally:
        _QA_DISPOSITION.reset(token)


def is_qa_disposition():
    """True only inside a server-side ``qa_disposition()`` block."""
    return _QA_DISPOSITION.get()

