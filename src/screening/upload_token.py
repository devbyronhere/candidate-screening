"""The secret in an upload link (docs/decisions/document-upload-storage.md).

    nonce (random, stored) + key (an environment variable) ─► HMAC-SHA256 ─► token in the link
                                                                               └─► sha256 (stored)

A link is found by the token's hash, so a guess has to match 256 bits and nothing about the
candidate is in the address. Keeping the nonce means the same link can go out again in a reminder.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from base64 import urlsafe_b64encode

UPLOAD_PATH = "/u/"
TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{43}")  # 32 bytes in base64, without the padding
_LINK_RE = re.compile(rf"https?://[^\s/]+{UPLOAD_PATH}{TOKEN_RE.pattern}")
_PURPOSE = b"upload-link:"  # so the same key never signs the same thing for two uses
HIDDEN_LINK = "[secure link]"


def make_token(nonce: str, key: bytes) -> str:
    digest = hmac.new(key, _PURPOSE + nonce.encode(), hashlib.sha256).digest()
    return urlsafe_b64encode(digest).decode().rstrip("=")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def upload_url(base_url: str, token: str) -> str:
    return f"{base_url}{UPLOAD_PATH}{token}"


def hide_upload_links(text: str) -> str:
    """For anything we keep or pass on, like the transcript and the chat history the model reads:
    whoever holds the link can use it."""
    return _LINK_RE.sub(HIDDEN_LINK, text)
