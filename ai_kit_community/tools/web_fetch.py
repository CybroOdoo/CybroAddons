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
"""Downloads a public web page for a knowledge source.

The address is typed by an AI Kit manager, but the server must still not be
turned into a way to reach machines on its own network: every hop is resolved
and refused when it points at a private, loopback or link-local address, and
the address actually connected to is checked again before the request is
sent, so a host name that changes its answer between the two cannot slip through.
"""
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool

MAX_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 4
TIMEOUT = 20
USER_AGENT = "AI-Kit-Knowledge-Fetcher"
PRIVATE_MESSAGE = "This address points inside a private network and cannot be fetched."


class FetchError(Exception):
    """The page could not be downloaded; the message is safe to show."""


def check_public_url(url):
    """Raise unless ``url`` is an http(s) address resolving only to public hosts."""
    parts = urlsplit(url or "")
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FetchError("The address must start with http:// or https://.")
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))
    except (socket.gaierror, UnicodeError) as error:
        raise FetchError(f"The host {parts.hostname} could not be found.") from error
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global:
            raise FetchError(PRIVATE_MESSAGE)


def _require_public_peer(sock):
    """Close ``sock`` and raise unless it is connected to a public address."""
    try:
        address = ipaddress.ip_address(sock.getpeername()[0])
    except (OSError, ValueError, IndexError, TypeError):
        # An address that cannot be told is refused: nothing has been sent yet.
        address = None
    if address is not None and address.version == 6 and address.ipv4_mapped:
        address = address.ipv4_mapped
    if address is None or not address.is_global:
        sock.close()
        raise FetchError(PRIVATE_MESSAGE)


class _PublicPeerMixin:
    """Connection that refuses a private peer right after connecting, before any request is written."""

    def _new_conn(self):
        sock = super()._new_conn()
        _require_public_peer(sock)
        return sock


class _PublicConnection(_PublicPeerMixin, HTTPConnection):
    pass


class _PublicTLSConnection(_PublicPeerMixin, HTTPSConnection):
    pass


class _PublicPool(HTTPConnectionPool):
    ConnectionCls = _PublicConnection


class _PublicTLSPool(HTTPSConnectionPool):
    ConnectionCls = _PublicTLSConnection


class _PublicOnlyAdapter(HTTPAdapter):
    """Transport whose direct connections only reach public addresses.

    Connections through a proxy are left alone: the peer is then the proxy, and
    the proxy is the one resolving the name.
    """

    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {"http": _PublicPool, "https": _PublicTLSPool}


def _session(allow_private):
    session = requests.Session()
    if not allow_private:
        adapter = _PublicOnlyAdapter()
        session.mount("http://", adapter)
        session.mount("https://", adapter)
    return session


def fetch(url, allow_private=False):
    """Return ``(content bytes, mime type, final url)`` of a page."""
    with _session(allow_private) as session:
        for _hop in range(MAX_REDIRECTS + 1):
            if not allow_private:
                check_public_url(url)
            try:
                response = session.get(
                    url, timeout=TIMEOUT, stream=True, allow_redirects=False, headers={"User-Agent": USER_AGENT},
                )
            except requests.exceptions.RequestException as error:
                raise FetchError(f"The page could not be reached ({type(error).__name__}).") from error
            try:
                if response.is_redirect and response.headers.get("location"):
                    url = urljoin(url, response.headers["location"])
                    continue
                if response.status_code >= 400:
                    raise FetchError(f"The site answered with error {response.status_code}.")
                chunks = []
                size = 0
                for chunk in response.iter_content(65536):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise FetchError("The page is larger than 5 MB.")
                    chunks.append(chunk)
                mime = (response.headers.get("content-type") or "text/html").split(";")[0].strip().lower()
                return b"".join(chunks), mime, url
            except requests.exceptions.RequestException as error:
                raise FetchError(f"The page could not be downloaded ({type(error).__name__}).") from error
            finally:
                response.close()
    raise FetchError("The address redirects too many times.")
