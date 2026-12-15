# -*- coding: utf-8 -*-
"""Fernet-based at-rest encryption for account secrets (access token, app secret).

The key is stored as a system parameter, generated on first use. Never
displayed or exported: values pass through this module in memory only.

Note: the key lives in the same database as the ciphertext, so this guards
against secrets leaking through exports, logs and the UI — not against a
full database dump.
"""
import logging

from cryptography.fernet import Fernet, InvalidToken

_logger = logging.getLogger(__name__)

PARAM = "wacloud.fernet_key"


def _get_key(env):
    icp = env["ir.config_parameter"].sudo()
    key = icp.get_str(PARAM)
    if not key:
        if env["wacloud.account"].sudo().with_context(active_test=False).search_count(
                ["|", ("access_token_encrypted", "!=", False),
                 ("app_secret_encrypted", "!=", False)], limit=1):
            _logger.error(
                "wacloud: system parameter %s is missing while encrypted account "
                "secrets exist — a new key is generated, re-enter the access "
                "token and app secret on every WhatsApp account.", PARAM)
        key = Fernet.generate_key().decode()
        icp.set_str(PARAM, key)
    return key.encode()


def encrypt(env, plaintext):
    if not plaintext:
        return False
    return Fernet(_get_key(env)).encrypt(plaintext.encode()).decode()


def decrypt(env, token):
    if not token:
        return ""
    try:
        return Fernet(_get_key(env)).decrypt(token.encode()).decode()
    except InvalidToken:
        _logger.error(
            "wacloud: cannot decrypt a stored account secret (system parameter "
            "%s changed?) — re-enter the access token / app secret.", PARAM)
        return ""
