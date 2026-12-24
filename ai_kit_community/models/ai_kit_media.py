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
import base64
import hashlib
import time

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..tools import media_runner, similarity
from ..tools.adapters import ChatResult
from ..tools.chunking import clean_text
from ..tools.masking import Masker
from ..tools.provider_errors import ProviderError
from ..tools.text_extract import UnsupportedFile, extract_text

EMBED_BATCH = 32
MAX_EMBED_CHARS = 6000
MAX_AUDIO_BYTES = 25 * 1024 * 1024
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_SPEECH_CHARS = 4000
MAX_IMAGE_PROMPT = 2000
MAX_CACHED_TEXT = 400_000
IMAGE_SIZES = ("1024x1024", "1024x1536", "1536x1024")


class AiKitMedia(models.AbstractModel):
    _name = "ai.kit.media"
    _description = "AI Kit Media Calls"

    # ------------------------------------------------------------------
    # Generic call
    # ------------------------------------------------------------------

    @api.model
    def _run(self, feature, call, model=None, res_model=None, res_id=None, prompt_chars=0, conversation=None):
        """Run a non-chat call for the current user and log it.

        :param call: ``call(spec, model)`` returning an object with token counts
        :returns: ``(result, model)``
        """
        engine = self.env["ai.kit.engine"]
        engine._check_allowed(feature)
        model = engine._select_model(feature, model)
        started = time.monotonic()
        common = {"res_model": res_model, "res_id": res_id, "conversation": conversation}
        try:
            result = call(model._get_call_spec(self.env.user), model)
        except ProviderError as error:
            engine._log_usage_isolated([engine._usage_vals(
                model, feature, status="error", error=error,
                duration_ms=int((time.monotonic() - started) * 1000), **common,
            )])
            raise UserError(model.provider_id._error_message(error)) from error
        counted = ChatResult(
            text=getattr(result, "text", ""),
            input_tokens=getattr(result, "input_tokens", 0),
            output_tokens=getattr(result, "output_tokens", 0),
        )
        engine._log_usage([engine._usage_vals(
            model, feature, result=counted, text=counted.text, prompt_chars=prompt_chars,
            duration_ms=int((time.monotonic() - started) * 1000), **common,
        )])
        return result, model

    # ------------------------------------------------------------------
    # Embeddings
    # ------------------------------------------------------------------

    @api.model
    def _embed(self, texts, model):
        """Return one normalised vector per text, computed by ``model``."""
        engine = self.env["ai.kit.engine"]
        mask = engine._mask_settings(model)
        vectors = []
        for start in range(0, len(texts), EMBED_BATCH):
            batch = [text[:MAX_EMBED_CHARS] for text in texts[start:start + EMBED_BATCH]]
            if mask["enabled"]:
                # Placeholders keep personal data away from the embedding provider too.
                masker = Masker(extra_patterns=mask["patterns"])
                batch = [masker.mask(text) for text in batch]
            result, _model = self._run(
                "knowledge", lambda spec, used, batch=batch: media_runner.embed(spec, batch, used.dimensions),
                model=model, prompt_chars=sum(len(text) for text in batch),
            )
            vectors.extend(similarity.normalize(vector) for vector in result.vectors)
        return vectors

    # ------------------------------------------------------------------
    # Files
    # ------------------------------------------------------------------

    @api.model
    def _attachment_bytes(self, attachment):
        attachment.ensure_one()
        if attachment.type != "binary" or not attachment.file_size:
            raise UserError(self.env._("%s has no content to read.", attachment.name))
        if attachment.file_size > MAX_FILE_BYTES:
            raise UserError(self.env._("%s is larger than 20 MB.", attachment.name))
        return attachment.raw.content

    @api.model
    def _attachment_text(self, attachment):
        """Text of a file the current user can read; recordings are transcribed.

        The result is kept, so a long recording or PDF is processed once.
        """
        attachment.ensure_one()
        attachment.check_access("read")
        # sudo: the cache is internal bookkeeping keyed by a file the user was just allowed to read.
        Cache = self.env["ai.kit.file.text"].sudo()
        cached = Cache.search([("attachment_id", "=", attachment.id)], limit=1)
        if cached and cached.checksum == attachment.checksum:
            return cached.content or ""
        data = self._attachment_bytes(attachment)
        mime = attachment.mimetype or ""
        if mime.startswith(("audio/", "video/webm")):
            text = self._transcribe(attachment.name, mime, data, res_model=attachment.res_model, res_id=attachment.res_id)
        else:
            try:
                text = extract_text(data, mime, attachment.name)
            except UnsupportedFile as error:
                raise UserError(self.env._("%(name)s cannot be read: %(reason)s.", name=attachment.name, reason=error)) from None
        text = clean_text(text)[:MAX_CACHED_TEXT]
        cached.unlink()
        Cache.create({"attachment_id": attachment.id, "checksum": attachment.checksum, "content": text})
        return text

    @api.model
    def _file_input(self, attachment, model):
        """How to hand a file to ``model``: ``{"files": [...]}`` when it can look at it, else ``{"text": str}``."""
        mime = (attachment.mimetype or "").lower()
        as_file = (mime.startswith("image/") and model.supports_vision) or (mime == "application/pdf" and model.supports_pdf)
        if as_file:
            data = self._attachment_bytes(attachment)
            return {"files": [{"name": attachment.name, "mime": mime, "data": base64.b64encode(data).decode()}]}
        if mime.startswith("image/"):
            raise UserError(self.env._(
                "%s cannot look at pictures. Choose a document reading model that reads images in the AI Kit settings.",
                model.display_name,
            ))
        text = self._attachment_text(attachment)
        if not text.strip():
            raise UserError(self.env._(
                "No text was found in %s. If it is a scan, choose a document reading model that reads PDF files.",
                attachment.name,
            ))
        return {"text": text}

    # ------------------------------------------------------------------
    # Voice
    # ------------------------------------------------------------------

    @api.model
    def _transcribe(self, name, mime, data, res_model=None, res_id=None):
        if not data:
            raise UserError(self.env._("The recording is empty."))
        if len(data) > MAX_AUDIO_BYTES:
            raise UserError(self.env._("Recordings are limited to 25 MB."))
        language = (self.env.user.lang or "").split("_")[0]
        result, _model = self._run(
            "transcription",
            lambda spec, _model: media_runner.transcribe(spec, name, mime or "audio/webm", data, language),
            res_model=res_model, res_id=res_id,
        )
        return result.text

    @api.model
    def _speak(self, text):
        """Return ``(audio bytes, mime type)``, or ``None`` when no read-aloud model is set up."""
        engine = self.env["ai.kit.engine"]
        model = engine._select_model("speech", raise_if_none=False)
        text = (text or "").strip()[:MAX_SPEECH_CHARS]
        if not model or not text:
            return None
        result, _model = self._run(
            "speech", lambda spec, used: media_runner.speak(spec, text, used.voice or ""),
            model=model, prompt_chars=len(text),
        )
        return result.data, result.mime

    # ------------------------------------------------------------------
    # Images
    # ------------------------------------------------------------------

    @api.model
    def _generate_image(self, prompt, record, size="", conversation=None):
        """Create an image from ``prompt`` and attach it to ``record``, marked as AI-generated."""
        prompt = (prompt or "").strip()[:MAX_IMAGE_PROMPT]
        if not prompt:
            raise UserError(self.env._("Describe the image you want."))
        record.ensure_one()
        record.check_access("write")
        result, model = self._run(
            "image", lambda spec, _model: media_runner.draw(spec, prompt, size if size in IMAGE_SIZES else ""),
            res_model=record._name, res_id=record.id, prompt_chars=len(prompt), conversation=conversation,
        )
        extension = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}.get(result.mime, "png")
        digest = hashlib.sha1(result.data).hexdigest()[:8]  # noqa: S324 - a short file name suffix, not security
        return self.env["ir.attachment"].create({
            "name": self.env._("AI-generated image %(suffix)s.%(extension)s", suffix=digest, extension=extension),
            "raw": result.data,
            "mimetype": result.mime or "image/png",
            "res_model": record._name,
            "res_id": record.id,
            "ai_kit_generated": True,
            "description": self.env._(
                "AI-generated image (%(model)s, %(date)s). Prompt: %(prompt)s",
                model=model.display_name, date=fields.Date.context_today(self), prompt=prompt,
            ),
        })

    @api.model
    def generate_image(self, prompt, res_model=None, res_id=None, size=""):
        """Editor entry point: an image for a document, returned as a link usable in its text."""
        if not isinstance(res_model, str) or res_model not in self.env or not isinstance(res_id, int) or res_id <= 0:
            raise UserError(self.env._("Save the document before adding an AI image."))
        record = self.env[res_model].browse(res_id).exists()
        if not record:
            raise UserError(self.env._("Save the document before adding an AI image."))
        attachment = self._generate_image(prompt, record, size=size)
        # The picture sits in a text other people read: the token lets them see it too.
        attachment.generate_access_token()
        return {
            "id": attachment.id,
            "src": f"/web/image/{attachment.id}?access_token={attachment.access_token}",
            "alt": self.env._("AI-generated image: %s", (prompt or "").strip()[:200]),
        }
