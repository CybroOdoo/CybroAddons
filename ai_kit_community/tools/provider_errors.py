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
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
"""Normalised provider failures, independent of any wire format."""

AUTH = "auth"
RATE_LIMIT = "rate_limit"
SERVER = "server"
TIMEOUT = "timeout"
CONNECTION = "connection"
BAD_REQUEST = "bad_request"
NOT_FOUND = "not_found"
INVALID_RESPONSE = "invalid_response"
UNSUPPORTED = "unsupported"

RETRYABLE_KINDS = frozenset({RATE_LIMIT, SERVER, TIMEOUT, CONNECTION})


class ProviderError(Exception):
    """A provider call failed.

    :param kind: one of the module constants above
    :param detail: text returned by the provider, safe to show to an admin
    :param status: HTTP status when there was a response
    :param retry_after: seconds the provider asked to wait, when it said so
    """

    def __init__(self, kind, detail="", status=None, retry_after=None):
        super().__init__(detail or kind)
        self.kind = kind
        self.detail = detail or ""
        self.status = status
        self.retry_after = retry_after

    @property
    def retryable(self):
        return self.kind in RETRYABLE_KINDS


def kind_from_status(status):
    if status in (401, 403):
        return AUTH
    if status == 404:
        return NOT_FOUND
    if status == 429:
        return RATE_LIMIT
    if status in (408, 504):
        return TIMEOUT
    if status >= 500:
        return SERVER
    return BAD_REQUEST
