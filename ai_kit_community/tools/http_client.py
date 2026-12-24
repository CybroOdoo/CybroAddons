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
"""HTTP transport shared by every provider adapter."""
import json
import logging

import requests

from . import provider_errors
from .provider_errors import ProviderError
from .sse import iter_sse

_logger = logging.getLogger(__name__)

MAX_ERROR_LENGTH = 600
MAX_DOWNLOAD_BYTES = 30 * 1024 * 1024


def _retry_after(response):
    raw = response.headers.get("retry-after")
    try:
        return max(0.0, float(raw)) if raw else None
    except ValueError:
        return None


def _error_detail(response):
    """Extract a readable message from the error bodies providers return."""
    try:
        body = response.json()
    except ValueError:
        return (response.text or "")[:MAX_ERROR_LENGTH]
    if isinstance(body, list) and body:
        body = body[0]
    if not isinstance(body, dict):
        return str(body)[:MAX_ERROR_LENGTH]
    error = body.get("error", body)
    if isinstance(error, dict):
        detail = error.get("message") or error.get("detail") or json.dumps(error)
    else:
        detail = str(error)
    return detail[:MAX_ERROR_LENGTH]


def _send(method, url, headers, payload, timeout, stream, form=None, upload=None):
    extra = {}
    if upload:
        field, name, data, mime = upload
        extra = {"data": form or {}, "files": {field: (name, data, mime)}}
    try:
        # Redirects are not followed: some providers' key headers would travel to the new host.
        response = requests.request(
            method, url, headers=headers, json=payload, timeout=timeout, stream=stream,
            allow_redirects=False, **extra,
        )
    except requests.exceptions.Timeout as error:
        raise ProviderError(provider_errors.TIMEOUT, str(error)) from error
    except requests.exceptions.RequestException as error:
        raise ProviderError(provider_errors.CONNECTION, str(error)) from error
    if response.status_code >= 400:
        try:
            raise ProviderError(
                provider_errors.kind_from_status(response.status_code),
                _error_detail(response),
                status=response.status_code,
                retry_after=_retry_after(response),
            )
        finally:
            response.close()
    return response


def request_bytes(method, url, headers, payload=None, timeout=60, max_bytes=MAX_DOWNLOAD_BYTES):
    """Send a request and return ``(body, content_type)`` without decoding it."""
    response = _send(method, url, headers, payload, timeout, stream=True)
    try:
        chunks = []
        size = 0
        for chunk in response.iter_content(65536):
            size += len(chunk)
            if size > max_bytes:
                raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer is too large.")
            chunks.append(chunk)
    except requests.exceptions.Timeout as error:
        raise ProviderError(provider_errors.TIMEOUT, str(error)) from error
    except requests.exceptions.RequestException as error:
        raise ProviderError(provider_errors.CONNECTION, str(error)) from error
    finally:
        response.close()
    return b"".join(chunks), response.headers.get("content-type") or ""


def request_json(method, url, headers, payload=None, timeout=60, form=None, upload=None):
    """Send a request and return the decoded JSON body."""
    response = _send(method, url, headers, payload, timeout, stream=False, form=form, upload=upload)
    try:
        return response.json()
    except ValueError as error:
        raise ProviderError(
            provider_errors.INVALID_RESPONSE, (response.text or "")[:MAX_ERROR_LENGTH],
            status=response.status_code,
        ) from error


def stream_events(url, headers, payload, timeout=60):
    """POST a request and yield ``(event_name, decoded_json)`` for each SSE event.

    The connection is closed when the generator is exhausted or closed.
    """
    response = _send("POST", url, headers, payload, timeout, stream=True)
    response.encoding = "utf-8"
    try:
        for event_name, data in iter_sse(response.iter_lines(decode_unicode=True)):
            if data.strip() == "[DONE]":
                break
            try:
                yield event_name, json.loads(data)
            except ValueError:
                _logger.debug("Skipping non-JSON stream chunk from %s", url)
    except requests.exceptions.Timeout as error:
        raise ProviderError(provider_errors.TIMEOUT, str(error)) from error
    except requests.exceptions.RequestException as error:
        raise ProviderError(provider_errors.CONNECTION, str(error)) from error
    finally:
        response.close()


def exchange(method, url, headers, payload=None, timeout=60, max_bytes=MAX_DOWNLOAD_BYTES):
    """Send a request and return ``(status, headers, body)`` whatever the status.

    For protocols where an error status carries an answer the caller must read.
    Redirects are not followed, so credentials never travel to another host.
    """
    try:
        response = requests.request(
            method, url, headers=headers, json=payload, timeout=timeout, stream=True, allow_redirects=False,
        )
    except requests.exceptions.Timeout as error:
        raise ProviderError(provider_errors.TIMEOUT, str(error)) from error
    except requests.exceptions.RequestException as error:
        raise ProviderError(provider_errors.CONNECTION, str(error)) from error
    try:
        chunks = []
        size = 0
        for chunk in response.iter_content(65536):
            size += len(chunk)
            if size > max_bytes:
                raise ProviderError(provider_errors.INVALID_RESPONSE, "The answer is too large.")
            chunks.append(chunk)
    except requests.exceptions.Timeout as error:
        raise ProviderError(provider_errors.TIMEOUT, str(error)) from error
    except requests.exceptions.RequestException as error:
        raise ProviderError(provider_errors.CONNECTION, str(error)) from error
    finally:
        response.close()
    return response.status_code, response.headers, b"".join(chunks)
