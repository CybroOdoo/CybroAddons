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
"""Runs the calls that are not chat: embeddings, transcription, speech and images.

Like :mod:`chat_runner`, nothing here touches the database.
"""
import base64
import math
import re
import time
import zlib

from . import http_client
from .adapters import ChatResult, EmbedResult, MediaResult, get_adapter, pcm_to_wav
from .chat_runner import MOCK, _retry_delay, estimate_tokens
from .provider_errors import ProviderError

MOCK_DIMENSIONS = 64
MOCK_TRANSCRIPT = "This is a mock transcript from AI Kit."
WORD_RE = re.compile(r"\w+", re.UNICODE)
# Smallest valid PNG: one transparent pixel.
MOCK_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


def mock_vector(text):
    """Deterministic stand-in for an embedding: texts sharing words get close vectors."""
    vector = [0.0] * MOCK_DIMENSIONS
    for word in WORD_RE.findall((text or "").lower()):
        vector[zlib.crc32(word.encode()) % MOCK_DIMENSIONS] += 1.0
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else vector


def _with_retries(spec, call, sleep):
    attempt = 0
    while True:
        try:
            return call()
        except ProviderError as error:
            if not error.retryable or attempt >= spec.max_retries:
                raise
            sleep(_retry_delay(error, attempt))
            attempt += 1


def _json(spec, request):
    return http_client.request_json(
        request.method, request.url, request.headers, request.payload, spec.timeout,
        form=request.form, upload=request.upload,
    )


def embed(spec, texts, dimensions=0, sleep=time.sleep):
    """Return an :class:`EmbedResult` with one vector per text, in order."""
    texts = list(texts)
    if not texts:
        return EmbedResult()
    if spec.kind == MOCK:
        return EmbedResult(
            vectors=[mock_vector(text) for text in texts],
            input_tokens=sum(estimate_tokens(text) for text in texts),
        )
    adapter = get_adapter(spec.kind, spec.endpoint)
    request = adapter.embed_request(spec.model_code, texts, dimensions)
    result = _with_retries(spec, lambda: adapter.parse_embeddings(_json(spec, request)), sleep)
    if len(result.vectors) != len(texts) or not all(result.vectors):
        raise ProviderError("invalid_response", "The provider returned a different number of embeddings.")
    return result


def transcribe(spec, name, mime, data, language="", sleep=time.sleep):
    """Return a :class:`ChatResult` whose text is the transcript of an audio file."""
    if spec.kind == MOCK:
        text = spec.mock_reply or MOCK_TRANSCRIPT
        return ChatResult(text=text, output_tokens=estimate_tokens(text))
    adapter = get_adapter(spec.kind, spec.endpoint)
    request = adapter.transcribe_request(spec.model_code, name, mime, data, language)
    return _with_retries(spec, lambda: adapter.parse_transcription(_json(spec, request)), sleep)


def speak(spec, text, voice="", sleep=time.sleep):
    """Return a :class:`MediaResult` holding ``text`` read aloud."""
    if spec.kind == MOCK:
        return MediaResult(data=pcm_to_wav(b"\x00\x00" * 240), mime="audio/wav", input_tokens=estimate_tokens(text))
    adapter = get_adapter(spec.kind, spec.endpoint)
    request = adapter.speech_request(spec.model_code, text, voice)

    def call():
        content, content_type = http_client.request_bytes(
            request.method, request.url, request.headers, request.payload, spec.timeout,
        )
        return adapter.parse_speech(content, content_type)

    return _with_retries(spec, call, sleep)


def draw(spec, prompt, size="", sleep=time.sleep):
    """Return a :class:`MediaResult` holding an image generated from ``prompt``."""
    if spec.kind == MOCK:
        return MediaResult(data=MOCK_PNG, mime="image/png", input_tokens=estimate_tokens(prompt))
    adapter = get_adapter(spec.kind, spec.endpoint)
    request = adapter.image_request(spec.model_code, prompt, size)

    def call():
        result = adapter.parse_image(_json(spec, request))
        if isinstance(result, str):
            # Some servers answer with a short-lived link instead of the image itself.
            if not result.startswith("https://"):
                raise ProviderError("invalid_response", "The provider returned an image link that is not HTTPS.")
            content, content_type = http_client.request_bytes("GET", result, {}, None, spec.timeout)
            mime = content_type.split(";")[0].strip()
            result = MediaResult(data=content, mime=mime if mime.startswith("image/") else "image/png")
        return result

    return _with_retries(spec, call, sleep)
