"""HMAC-signed one-click unsubscribe tokens."""
from __future__ import annotations

import base64
import hashlib
import hmac
from typing import Optional

from app.config import settings


def _secret() -> bytes:
    return (settings.unsubscribe_secret or settings.session_secret).encode("utf-8")


def sign_unsubscribe(user_id: int, ticker: str) -> str:
    payload = f"{user_id}:{ticker.upper()}".encode("utf-8")
    signature = hmac.new(_secret(), payload, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(payload + b"|" + signature).decode("ascii").rstrip("=")


def parse_unsubscribe(token: str) -> Optional[tuple[int, str]]:
    if not token:
        return None
    padded = token + "=" * (-len(token) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        payload, signature = raw.rsplit(b"|", 1)
        expected = hmac.new(_secret(), payload, hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected):
            return None
        user_id, ticker = payload.decode("utf-8").split(":", 1)
        return int(user_id), ticker.upper()
    except Exception:
        return None
