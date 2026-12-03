"""Outbound email: dry-run .eml files, SMTP or Resend."""
from __future__ import annotations

import base64
import mimetypes
import re
import smtplib
import ssl
import uuid
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import List, Optional, Tuple

import httpx

from app.config import settings

Attachment = Tuple[str, bytes, str]  # filename, content, mime type


def _dryrun_dir() -> Path:
    path = Path(settings.mail_dryrun_dir) if settings.mail_dryrun_dir else Path(__file__).resolve().parents[2] / "outbox"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _build_message(
    to: str, subject: str, html: str, text: Optional[str], attachments: List[Attachment]
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="comlb.local")
    msg.set_content(text or re.sub(r"<[^>]+>", " ", html))
    msg.add_alternative(html, subtype="html")
    for filename, content, mime in attachments:
        maintype, _, subtype = mime.partition("/")
        if not subtype:
            guessed, _ = mimetypes.guess_type(filename)
            maintype, _, subtype = (guessed or "application/octet-stream").partition("/")
        msg.add_attachment(content, maintype=maintype or "application", subtype=subtype or "octet-stream", filename=filename)
    return msg


def send_email(
    to: str,
    subject: str,
    html: str,
    text: Optional[str] = None,
    attachments: Optional[List[Attachment]] = None,
) -> dict:
    """Send an email. Never raises; returns {ok, mode, id/path, error}."""
    attachments = attachments or []
    mode = (settings.mailer or "dryrun").strip().lower()
    msg = _build_message(to, subject, html, text, attachments)

    if mode == "dryrun":
        directory = _dryrun_dir()
        filename = f"{uuid.uuid4().hex[:12]}-{re.sub(r'[^A-Za-z0-9_.-]', '_', to)}.eml"
        path = directory / filename
        path.write_bytes(bytes(msg))
        return {"ok": True, "mode": "dryrun", "path": str(path), "error": None}

    if mode == "smtp":
        if not settings.smtp_host:
            return {"ok": False, "mode": "smtp", "error": "SMTP_HOST is not configured."}
        try:
            context = ssl.create_default_context()
            if settings.smtp_port == 465:
                with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=context, timeout=30) as server:
                    if settings.smtp_username:
                        server.login(settings.smtp_username, settings.smtp_password)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as server:
                    if settings.smtp_use_tls:
                        server.starttls(context=context)
                    if settings.smtp_username:
                        server.login(settings.smtp_username, settings.smtp_password)
                    server.send_message(msg)
            return {"ok": True, "mode": "smtp", "id": msg["Message-ID"], "error": None}
        except Exception as exc:  # noqa: BLE001 - delivery errors are reported, not raised
            return {"ok": False, "mode": "smtp", "error": f"{type(exc).__name__}: {exc}"}

    if mode == "resend":
        if not settings.resend_api_key:
            return {"ok": False, "mode": "resend", "error": "RESEND_API_KEY is not configured."}
        payload = {
            "from": settings.mail_from,
            "to": [to],
            "subject": subject,
            "html": html,
            "text": text or re.sub(r"<[^>]+>", " ", html),
        }
        if attachments:
            payload["attachments"] = [
                {"filename": filename, "content": base64.b64encode(content).decode("ascii")}
                for filename, content, _mime in attachments
            ]
        try:
            response = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                json=payload,
                timeout=30,
            )
            response.raise_for_status()
            return {"ok": True, "mode": "resend", "id": response.json().get("id"), "error": None}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "mode": "resend", "error": f"{type(exc).__name__}: {exc}"}

    return {"ok": False, "mode": mode, "error": f"Unknown MAILER mode '{mode}'."}
