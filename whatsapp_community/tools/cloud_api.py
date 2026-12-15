# -*- coding: utf-8 -*-
"""Thin, stateless client for Meta's WhatsApp Cloud (Graph) API.

The caller always passes an already-decrypted token: this module never
touches storage or encryption. Retries with backoff on 5xx / rate-limit
(429); anything else raises :class:`WaCloudError` immediately.
"""
import time
from urllib.parse import urlparse

import requests

GRAPH = "https://graph.facebook.com"


class WaCloudError(Exception):
    """``retryable`` is True only when Meta answered with a transient error
    (5xx / rate limit), i.e. the message was certainly NOT accepted and a
    later retry is safe. Network failures are ambiguous (the request may
    have been processed) and are never flagged retryable."""

    def __init__(self, message, code=None, payload=None, retryable=False):
        super().__init__(message)
        self.code = code
        self.payload = payload
        self.retryable = retryable


class CloudAPI:
    def __init__(self, token, phone_number_id, version="v22.0", timeout=20):
        self.token = token
        self.phone_number_id = phone_number_id
        self.version = version
        self.timeout = timeout

    # ---- low level ---------------------------------------------------
    def _headers(self, json=True):
        h = {"Authorization": f"Bearer {self.token}"}
        if json:
            h["Content-Type"] = "application/json"
        return h

    def _url(self, path):
        return f"{GRAPH}/{self.version}/{path}"

    def _request(self, method, path, retries=2, **kw):
        json_headers = kw.pop("json_headers", True)
        for attempt in range(retries + 1):
            try:
                resp = requests.request(
                    method, self._url(path),
                    headers=self._headers(json_headers),
                    timeout=self.timeout, **kw)
            except requests.RequestException as exc:
                # A timeout/connection error here is ambiguous: the request
                # may already have reached Meta and been processed (e.g. the
                # message actually sent) before the response was lost. Retrying
                # a non-idempotent send on an ambiguous failure risks
                # delivering it twice, so raise immediately instead of
                # retrying — only unambiguous server responses (5xx/429
                # below) are safe to retry.
                raise WaCloudError(str(exc), code="network") from exc

            if resp.status_code < 300:
                return resp.json() if resp.content else {}
            if resp.status_code >= 500 or resp.status_code == 429:
                if attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
            err = {}
            if resp.content:
                try:
                    err = resp.json().get("error") or {}
                except ValueError:
                    err = {}
            # Meta's top-level "message" is often a generic phrase (e.g.
            # "Invalid parameter"); error_user_title/error_user_msg carry the
            # actually-actionable detail when present.
            detail = " ".join(filter(None, [
                err.get("error_user_title"), err.get("error_user_msg"),
            ]))
            message = detail or err.get("message", resp.text)
            transient = resp.status_code >= 500 or resp.status_code == 429
            raise WaCloudError(message, code=err.get("code"), payload=err,
                               retryable=transient)
        raise WaCloudError("Request failed after retries")

    # ---- messaging ---------------------------------------------------
    def send_text(self, to, body):
        return self._request("POST", f"{self.phone_number_id}/messages", json={
            "messaging_product": "whatsapp", "to": to,
            "type": "text", "text": {"body": body},
        })

    def send_media(self, to, media_type, media_id=None, link=None, caption=None, filename=None):
        obj = {}
        if media_id:
            obj["id"] = media_id
        if link:
            obj["link"] = link
        if caption:
            obj["caption"] = caption
        if filename:
            obj["filename"] = filename
        return self._request("POST", f"{self.phone_number_id}/messages", json={
            "messaging_product": "whatsapp", "to": to,
            "type": media_type, media_type: obj,
        })

    def send_template(self, to, name, lang, components):
        return self._request("POST", f"{self.phone_number_id}/messages", json={
            "messaging_product": "whatsapp", "to": to, "type": "template",
            "template": {"name": name, "language": {"code": lang},
                         "components": components},
        })

    def send_interactive(self, to, interactive):
        return self._request("POST", f"{self.phone_number_id}/messages", json={
            "messaging_product": "whatsapp", "to": to,
            "type": "interactive", "interactive": interactive,
        })

    def mark_read(self, wamid):
        return self._request("POST", f"{self.phone_number_id}/messages", json={
            "messaging_product": "whatsapp", "status": "read", "message_id": wamid,
        })

    # ---- media ---------------------------------------------------------
    def upload_media(self, file_bytes, mime, filename="file"):
        files = {"file": (filename, file_bytes, mime)}
        data = {"messaging_product": "whatsapp", "type": mime}
        return self._request("POST", f"{self.phone_number_id}/media",
                              json_headers=False, files=files, data=data)

    def get_media_url(self, media_id):
        return self._request("GET", media_id)

    def download_media(self, url):
        headers = self._headers(json=False)
        headers["User-Agent"] = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        session = requests.Session()
        curr_url = url
        origin_host = urlparse(url).hostname
        for _ in range(5):
            resp = session.get(curr_url, headers=headers, timeout=self.timeout, allow_redirects=False)
            if resp.status_code in (301, 302, 303, 307, 308):
                curr_url = resp.headers.get("Location")
                if not curr_url:
                    break
                if urlparse(curr_url).hostname != origin_host:
                    # never forward the access token to another host
                    headers.pop("Authorization", None)
                continue
            if resp.status_code >= 300:
                raise WaCloudError(f"Media download failed: {resp.status_code}")
            return resp.content
        raise WaCloudError("Media download failed: too many redirects")

    # ---- templates & profile --------------------------------------------
    def create_template(self, waba_id, payload):
        return self._request("POST", f"{waba_id}/message_templates", json=payload)

    def get_templates(self, waba_id, name=None):
        params = {"name": name} if name else None
        return self._request("GET", f"{waba_id}/message_templates", params=params)

    def upload_sample_media(self, app_id, file_bytes, mime, filename="file"):
        """Meta Resumable Upload API: returns the handle ("h") that template
        creation requires as the example for an image/document/video header."""
        session = self._request("POST", f"{app_id}/uploads", params={
            "file_name": filename, "file_length": len(file_bytes), "file_type": mime,
        })
        upload_id = session.get("id")
        if not upload_id:
            raise WaCloudError("Meta did not return an upload session id")
        try:
            resp = requests.post(
                self._url(upload_id),
                headers={"Authorization": f"OAuth {self.token}", "file_offset": "0"},
                data=file_bytes, timeout=max(self.timeout, 60))
        except requests.RequestException as exc:
            raise WaCloudError(str(exc), code="network") from exc
        if resp.status_code >= 300:
            raise WaCloudError(f"Sample media upload failed: {resp.text}")
        handle = (resp.json() or {}).get("h")
        if not handle:
            raise WaCloudError("Meta did not return a media handle")
        return handle

    def get_phone_profile(self):
        # verified_name only exists once the number has passed Meta's Display
        # Name review — requesting it on a number that hasn't (e.g. the free
        # sandbox test number) makes Graph API reject the whole call with
        # "(#100) Tried accessing nonexisting field". Fetch it separately so
        # its absence doesn't break display_phone_number/quality_rating.
        profile = self._request(
            "GET", f"{self.phone_number_id}?fields=display_phone_number,quality_rating")
        try:
            named = self._request("GET", f"{self.phone_number_id}?fields=verified_name")
            profile["verified_name"] = named.get("verified_name")
        except WaCloudError:
            pass
        return profile
