"""
Email Deliverability, Stream Separation & AppSec Helpers for ms-ambar.

Provides:
- CRLF header injection sanitization for subjects, display names, and custom headers.
- Stream separation (transactional vs. marketing) with RFC 8058 One-Click Unsubscribe
  strictly on marketing emails and zero bulk headers on 1:1 transactional emails.
- Clean HTML -> plain-text compilation (strips <style>/<script>/preheader bloat,
  preserves readable links and paragraph breaks).
- Domain-aligned Message-ID generation and structured, PII-safe delivery logging.
"""

import html
import logging
import re
import uuid
from email.utils import formatdate, parseaddr
from django.conf import settings

logger = logging.getLogger(__name__)

STREAM_TRANSACTIONAL = "transactional"
STREAM_MARKETING = "marketing"

_CRLF_RE = re.compile(r"[\r\n\x00]+")
_STYLE_SCRIPT_RE = re.compile(
    r"<(style|script|head|title)[^>]*>.*?</\1>",
    re.DOTALL | re.IGNORECASE,
)
_HIDDEN_PREHEADER_RE = re.compile(
    r"<div[^>]*style\s*=\s*[\"'][^\"']*display\s*:\s*none[^\"']*[\"'][^>]*>.*?</div>",
    re.DOTALL | re.IGNORECASE,
)
_LINK_RE = re.compile(
    r"<a\b[^>]*href\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>",
    re.DOTALL | re.IGNORECASE,
)
_BLOCK_BREAK_RE = re.compile(
    r"</?(?:p|div|h[1-6]|tr|li|blockquote|hr)\b[^>]*>|<br\s*/?>",
    re.IGNORECASE,
)
_ALL_TAGS_RE = re.compile(r"<[^>]+>")


def sanitize_header_value(value: str) -> str:
    """Strip CR, LF, and NUL bytes to prevent CRLF email header injection."""
    if value is None:
        return ""
    return _CRLF_RE.sub(" ", str(value)).strip()


def extract_domain(email_addr: str) -> str:
    """Extract lowercase domain from an email address or 'Name <addr@domain>' string."""
    if not email_addr:
        return ""
    _, addr = parseaddr(str(email_addr))
    if "@" not in addr:
        return ""
    return addr.rsplit("@", 1)[-1].strip().lower()


def get_configured_email_domain() -> str:
    """Return the primary authenticated sending domain for ms-ambar."""
    explicit = getattr(settings, "EMAIL_DOMAIN", "")
    if explicit:
        return sanitize_header_value(explicit).lower()
    default_from = getattr(settings, "DEFAULT_FROM_EMAIL", "hola@msambar.com")
    return extract_domain(default_from) or "msambar.com"


def build_aligned_message_id(domain: str = None) -> str:
    """Generate a domain-aligned RFC 5322 Message-ID."""
    target_domain = sanitize_header_value(domain or get_configured_email_domain()) or "msambar.com"
    return f"<{uuid.uuid4()}@{target_domain}>"


def is_aligned_sender(from_email: str) -> bool:
    """Return True if from_email belongs to the configured authenticated domain."""
    if not from_email:
        return False
    sender_domain = extract_domain(from_email)
    configured_domain = get_configured_email_domain()
    if not sender_domain or not configured_domain:
        return False
    return sender_domain == configured_domain or sender_domain.endswith(f".{configured_domain}")


def get_stream_from_email(stream: str = STREAM_TRANSACTIONAL) -> str:
    """Return the dedicated, header-sanitized From address for the given stream."""
    default_from = getattr(settings, "DEFAULT_FROM_EMAIL", "Ms. Ambar <hola@msambar.com>")
    if stream == STREAM_MARKETING:
        raw_from = getattr(settings, "MARKETING_FROM_EMAIL", default_from) or default_from
    else:
        raw_from = getattr(settings, "TRANSACTIONAL_FROM_EMAIL", default_from) or default_from
    return sanitize_header_value(raw_from) or "Ms. Ambar <hola@msambar.com>"


def html_to_clean_text(html_content: str) -> str:
    """
    Convert HTML email content into a crisp, readable text/plain fallback.
    - Strips <style>, <script>, <head>, and hidden preheader blocks (no CSS leakage).
    - Preserves clickable URLs inline as 'label (url)' when distinct.
    - Preserves natural paragraph breaks and list structure.
    """
    if not html_content:
        return ""

    text = str(html_content)
    text = _STYLE_SCRIPT_RE.sub("", text)
    text = _HIDDEN_PREHEADER_RE.sub("", text)

    def _replace_link(match):
        href = match.group(1).strip()
        label = _ALL_TAGS_RE.sub("", match.group(2)).strip()
        if not href or href == "#":
            return label
        if not label or label == href:
            return href
        return f"{label} ({href})"

    text = _LINK_RE.sub(_replace_link, text)
    text = _BLOCK_BREAK_RE.sub("\n", text)
    text = _ALL_TAGS_RE.sub("", text)
    text = html.unescape(text)
    # Remove zero-width non-joiner / non-breaking space spam from preheaders
    text = text.replace("\u200c", "").replace("\xa0", " ")

    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    cleaned_lines = []
    blank_streak = 0
    for line in lines:
        if not line:
            blank_streak += 1
            if blank_streak <= 1:
                cleaned_lines.append("")
        else:
            blank_streak = 0
            cleaned_lines.append(line)

    return "\n".join(cleaned_lines).strip()


def apply_stream_headers(
    msg,
    stream: str = STREAM_TRANSACTIONAL,
    reply_to=None,
    unsubscribe_url: str = None,
    domain: str = None,
):
    """
    Enforce RFC 5322 / RFC 8058 headers, stream separation, and CRLF sanitization
    on a Django EmailMessage / EmailMultiAlternatives instance.
    """
    msg.subject = sanitize_header_value(getattr(msg, "subject", ""))

    if getattr(msg, "from_email", None):
        msg.from_email = sanitize_header_value(msg.from_email)

    if reply_to:
        if isinstance(reply_to, (list, tuple)):
            msg.reply_to = [sanitize_header_value(r) for r in reply_to if sanitize_header_value(r)]
        else:
            cleaned_rt = sanitize_header_value(reply_to)
            msg.reply_to = [cleaned_rt] if cleaned_rt else []
    elif not getattr(msg, "reply_to", None):
        default_rt = sanitize_header_value(getattr(settings, "DEFAULT_REPLY_TO_EMAIL", ""))
        if default_rt:
            msg.reply_to = [default_rt]

    # Sanitize existing extra_headers against CRLF injection
    sanitized_headers = {}
    for key, val in (getattr(msg, "extra_headers", None) or {}).items():
        clean_k = sanitize_header_value(key)
        clean_v = sanitize_header_value(val)
        if clean_k and clean_v:
            sanitized_headers[clean_k] = clean_v

    # Ensure domain-aligned Message-ID and Date
    if "Message-ID" not in sanitized_headers and "Message-Id" not in sanitized_headers:
        sanitized_headers["Message-ID"] = build_aligned_message_id(domain=domain)
    if "Date" not in sanitized_headers:
        sanitized_headers["Date"] = formatdate(localtime=True)

    if stream == STREAM_TRANSACTIONAL:
        # Transactional 1:1 emails must NEVER carry bulk/marketing headers
        for forbidden in ("List-Unsubscribe", "List-Unsubscribe-Post", "Precedence"):
            sanitized_headers.pop(forbidden, None)
        sanitized_headers["X-Email-Stream"] = STREAM_TRANSACTIONAL
    else:
        sanitized_headers["X-Email-Stream"] = STREAM_MARKETING
        if unsubscribe_url:
            clean_unsub = sanitize_header_value(unsubscribe_url)
            if clean_unsub.startswith(("https://", "http://", "mailto:")):
                sanitized_headers["List-Unsubscribe"] = f"<{clean_unsub}>"
                sanitized_headers["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"

    msg.extra_headers = sanitized_headers
    return msg


def log_email_event(
    *,
    status: str,
    stream_type: str,
    provider: str,
    recipient_list=None,
    message_id: str = "",
    error: Exception = None,
    level: int = logging.INFO,
):
    """
    Emit structured, PII-safe email delivery logs (never logs passwords, API keys,
    full recipient addresses in bulk info logs, or email body content).
    """
    domains = []
    for r in (recipient_list or []):
        dom = extract_domain(r)
        if dom and dom not in domains:
            domains.append(dom)
    recipient_domain = ",".join(domains) if domains else "unknown"
    error_type = type(error).__name__ if error else "none"
    error_detail = f" detail={sanitize_header_value(str(error))[:200]}" if error else ""

    logger.log(
        level,
        "[EMAIL_DELIVERY] status=%s stream=%s provider=%s recipient_domain=%s message_id=%s error_type=%s%s",
        status,
        stream_type,
        provider,
        recipient_domain,
        message_id or "-",
        error_type,
        error_detail,
    )
