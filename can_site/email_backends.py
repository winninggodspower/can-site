import base64
import logging
import mimetypes
from email.mime.base import MIMEBase
from email.utils import parseaddr
from typing import Iterable, Optional, Sequence, Union

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)

ZEPTOMAIL_API_URL = 'https://cpaas.zoho.com/v1.1/email'
RESERVED_MIME_HEADERS = frozenset({
    'from',
    'to',
    'cc',
    'bcc',
    'reply-to',
    'subject',
    'date',
    'content-type',
})


class ZeptoMailError(Exception):
    """Exception raised when ZeptoMail / Zoho CPaaS HTTP API returns an error or cannot be called."""

    def __init__(self, message: str, status_code: Optional[int] = None, response_body: str = ''):
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


def parse_email_address(raw_address: str) -> dict:
    """Parse 'Display Name <user@example.com>' into Zoho CPaaS address object."""
    name, addr = parseaddr(str(raw_address).strip())
    address = addr or str(raw_address).strip()
    result = {'address': address}
    if name:
        result['name'] = name
    return result


def normalize_auth_header(api_key: str) -> str:
    """Ensure the Authorization header uses the 'Zoho-enczapikey <token>' prefix without doubling it."""
    token = str(api_key).strip()
    prefix = 'zoho-enczapikey '
    if token.lower().startswith(prefix):
        token = token[len(prefix):].strip()
    return f'Zoho-enczapikey {token}'


def _coerce_address_list(addresses: Optional[Union[str, Sequence[str], Iterable[str]]]) -> list[str]:
    if not addresses:
        return []
    if isinstance(addresses, str):
        return [addresses]
    return [addr for addr in addresses if addr]


def _format_recipients(addresses: Optional[Union[str, Iterable[str]]]) -> list[dict]:
    return [{'email_address': parse_email_address(addr)} for addr in _coerce_address_list(addresses)]


class ZeptoMailClient:
    """
    Reusable HTTP client for Zoho CPaaS / ZeptoMail v1.1 transactional email API.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        timeout: Optional[int] = None,
        bounce_address: Optional[str] = None,
    ):
        self.api_key = (
            api_key
            if api_key is not None
            else (
                getattr(settings, 'ZEPTOMAIL_API_KEY', '')
                or getattr(settings, 'EMAIL_HOST_PASSWORD', '')
            )
        ).strip()
        self.api_url = (
            api_url
            if api_url is not None
            else ZEPTOMAIL_API_URL
        ).strip() or ZEPTOMAIL_API_URL
        self.timeout = (
            timeout
            if timeout is not None
            else getattr(settings, 'EMAIL_TIMEOUT', 15)
        )
        self.bounce_address = (
            bounce_address
            if bounce_address is not None
            else getattr(settings, 'ZEPTOMAIL_BOUNCE_ADDRESS', '')
        ).strip()

    def send_email(
        self,
        *,
        to: Union[str, Iterable[str]],
        subject: str,
        from_email: Optional[str] = None,
        html_body: Optional[str] = None,
        text_body: Optional[str] = None,
        cc: Optional[Union[str, Iterable[str]]] = None,
        bcc: Optional[Union[str, Iterable[str]]] = None,
        reply_to: Optional[Union[str, Iterable[str]]] = None,
        attachments: Optional[list[dict]] = None,
        mime_headers: Optional[dict] = None,
        bounce_address: Optional[str] = None,
        client_reference: Optional[str] = None,
    ) -> dict:
        if not self.api_key:
            raise ZeptoMailError('ZeptoMail API key is not configured (set ZEPTOMAIL_API_KEY or EMAIL_HOST_PASSWORD).')

        resolved_from = from_email or getattr(settings, 'DEFAULT_FROM_EMAIL', '')
        to_recipients = _format_recipients(to)
        if not to_recipients:
            raise ZeptoMailError('At least one recipient email address is required.')

        payload: dict = {
            'from': parse_email_address(resolved_from),
            'to': to_recipients,
            'subject': subject,
        }

        if html_body:
            payload['htmlbody'] = html_body
        if text_body:
            payload['textbody'] = text_body

        cc_recipients = _format_recipients(cc)
        if cc_recipients:
            payload['cc'] = cc_recipients

        bcc_recipients = _format_recipients(bcc)
        if bcc_recipients:
            payload['bcc'] = bcc_recipients

        reply_to_list = [parse_email_address(addr) for addr in _coerce_address_list(reply_to)]
        if reply_to_list:
            payload['reply_to'] = reply_to_list

        if attachments:
            payload['attachments'] = attachments

        if mime_headers:
            payload['mime_headers'] = mime_headers

        resolved_bounce = (bounce_address if bounce_address is not None else self.bounce_address).strip()
        if resolved_bounce:
            payload['bounce_address'] = resolved_bounce

        if client_reference:
            payload['client_reference'] = client_reference

        headers = {
            'Accept': 'application/json',
            'Content-Type': 'application/json',
            'Authorization': normalize_auth_header(self.api_key),
        }

        try:
            response = requests.post(
                self.api_url,
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise ZeptoMailError(f'ZeptoMail HTTP request failed: {exc}') from exc

        if response.status_code >= 400:
            raise ZeptoMailError(
                f'ZeptoMail API error ({response.status_code}): {response.text}',
                status_code=response.status_code,
                response_body=response.text,
            )

        try:
            return response.json()
        except ValueError:
            return {'status_code': response.status_code}


class ZeptoMailEmailBackend(BaseEmailBackend):
    """
    Drop-in Django email backend backed by ZeptoMailClient (Zoho CPaaS HTTPS API).
    Switch between this and django.core.mail.backends.smtp.EmailBackend via EMAIL_BACKEND.
    """

    def __init__(
        self,
        fail_silently: bool = False,
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        timeout: Optional[int] = None,
        bounce_address: Optional[str] = None,
        **kwargs,
    ):
        super().__init__(fail_silently=fail_silently, **kwargs)
        self.client = ZeptoMailClient(
            api_key=api_key,
            api_url=api_url,
            timeout=timeout,
            bounce_address=bounce_address,
        )

    @staticmethod
    def _serialize_attachments(message) -> list[dict]:
        serialized = []
        for attachment in getattr(message, 'attachments', []) or []:
            if isinstance(attachment, MIMEBase):
                filename = attachment.get_filename() or 'attachment'
                mime_type = attachment.get_content_type() or 'application/octet-stream'
                payload = attachment.get_payload(decode=True)
                if payload is None:
                    raw = attachment.get_payload()
                    raw_bytes = raw.encode('utf-8') if isinstance(raw, str) else bytes(raw or b'')
                else:
                    raw_bytes = payload
            elif isinstance(attachment, tuple) and len(attachment) >= 2:
                filename = attachment[0] or 'attachment'
                content = attachment[1]
                mimetype = attachment[2] if len(attachment) > 2 else None
                mime_type = mimetype or mimetypes.guess_type(filename)[0] or 'application/octet-stream'
                if isinstance(content, str):
                    raw_bytes = content.encode('utf-8')
                else:
                    raw_bytes = bytes(content)
            else:
                continue

            serialized.append({
                'name': filename,
                'content': base64.b64encode(raw_bytes).decode('ascii'),
                'mime_type': mime_type,
            })
        return serialized

    @staticmethod
    def _extract_bodies(message) -> tuple[Optional[str], Optional[str]]:
        html_body: Optional[str] = None
        text_body: Optional[str] = None

        if getattr(message, 'content_subtype', 'plain') == 'html':
            html_body = message.body or ''
        else:
            text_body = message.body or ''

        for alt_content, alt_mimetype in getattr(message, 'alternatives', []) or []:
            if alt_mimetype == 'text/html' and html_body is None:
                html_body = alt_content

        return text_body or None, html_body or None

    @staticmethod
    def _filter_mime_headers(extra_headers: Optional[dict]) -> Optional[dict]:
        if not extra_headers:
            return None
        filtered = {
            str(k): str(v)
            for k, v in extra_headers.items()
            if str(k).lower() not in RESERVED_MIME_HEADERS
        }
        return filtered or None

    def send_messages(self, email_messages) -> int:
        if not email_messages:
            return 0

        sent_count = 0
        for message in email_messages:
            try:
                text_body, html_body = self._extract_bodies(message)
                attachments = self._serialize_attachments(message)
                mime_headers = self._filter_mime_headers(getattr(message, 'extra_headers', None))

                self.client.send_email(
                    to=message.to,
                    subject=message.subject,
                    from_email=message.from_email,
                    html_body=html_body,
                    text_body=text_body,
                    cc=getattr(message, 'cc', None),
                    bcc=getattr(message, 'bcc', None),
                    reply_to=getattr(message, 'reply_to', None),
                    attachments=attachments,
                    mime_headers=mime_headers,
                )
                sent_count += 1
            except Exception as exc:
                logger.error('ZeptoMailEmailBackend failed to send email: %s', exc, exc_info=True)
                if not self.fail_silently:
                    raise

        return sent_count
