"""
Atomic, idempotent scheduled email campaign dispatcher for Ms Ambar.
Uses PostgreSQL-safe select_for_update(skip_locked=True) row locking,
strict UTC persistence, IANA timezone validation via zoneinfo,
stale-lock recovery, bounded chunk dispatch, and exponential backoff retries.
"""
import datetime
import logging
import re
import socket
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.blog.models import EmailCampaign, EmailCampaignRecipientLog, NewsletterSubscriber
from apps.blog.utils import send_failover_email
from config.email_deliverability import (
    STREAM_MARKETING,
    build_aligned_message_id,
    html_to_clean_text,
    sanitize_header_value,
)

logger = logging.getLogger(__name__)

DEFAULT_STALE_LOCK_MINUTES = 15
DEFAULT_CHUNK_SIZE = 50
MAX_SCHEDULE_HORIZON_DAYS = 365

_SECRET_SCRUB_RE = re.compile(
    r'(password|passwd|secret|token|api[_-]?key|authorization|bearer)\s*[:=]\s*\S+',
    re.IGNORECASE,
)


def scrub_error_message(exc: Exception) -> str:
    """Return a diagnostic error string stripped of potential credentials/secrets."""
    raw = str(exc or exc.__class__.__name__)
    scrubbed = _SECRET_SCRUB_RE.sub(r'\1=[REDACTED]', raw)
    return scrubbed[:500]


def is_transient_email_error(exc: Exception) -> bool:
    """Classify transient network/4xx/timeout errors vs permanent 5xx/auth/validation failures."""
    if isinstance(exc, (TimeoutError, socket.timeout, ConnectionError, OSError)):
        return True
    msg = str(exc).lower()
    transient_markers = (
        'timeout', 'timed out', 'temporarily', 'try again', 'rate limit',
        'too many requests', '421 ', '450 ', '451 ', '452 ', 'connection reset',
        'connection refused', 'broken pipe', 'service unavailable', '502', '503', '504',
    )
    return any(marker in msg for marker in transient_markers)


def parse_and_validate_schedule(scheduled_at_raw: str, timezone_name: str = 'America/Mexico_City'):
    """
    Validate an IANA timezone and parse scheduled_at into a timezone-aware UTC datetime.
    Raises ValueError with a user-facing Spanish message on invalid input.
    """
    tz_clean = (timezone_name or '').strip() or 'America/Mexico_City'
    try:
        tz_info = ZoneInfo(tz_clean)
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        raise ValueError(f"Zona horaria IANA inválida: '{tz_clean}'.")

    if not scheduled_at_raw or not isinstance(scheduled_at_raw, str):
        raise ValueError("Se requiere una fecha y hora válida en formato ISO-8601.")

    parsed = parse_datetime(scheduled_at_raw.strip())
    if parsed is None:
        raise ValueError("Formato de fecha/hora inválido. Usa formato ISO-8601.")

    if timezone.is_naive(parsed):
        parsed = parsed.replace(tzinfo=tz_info)

    scheduled_utc = parsed.astimezone(datetime.timezone.utc)
    now_utc = timezone.now().astimezone(datetime.timezone.utc)

    if scheduled_utc <= now_utc + datetime.timedelta(seconds=10):
        raise ValueError("La fecha y hora programada debe ser estrictamente en el futuro.")

    if scheduled_utc > now_utc + datetime.timedelta(days=MAX_SCHEDULE_HORIZON_DAYS):
        raise ValueError(f"No se puede programar con más de {MAX_SCHEDULE_HORIZON_DAYS} días de anticipación.")

    return scheduled_utc, tz_clean


def recover_stale_processing_campaigns(stale_lock_minutes: int = DEFAULT_STALE_LOCK_MINUTES) -> int:
    """
    Recover orphaned PROCESSING campaigns whose worker crashed or timed out.
    Re-queues for retry if attempts remain, otherwise marks FAILED.
    """
    now = timezone.now()
    cutoff = now - datetime.timedelta(minutes=stale_lock_minutes)
    recovered = 0

    with transaction.atomic():
        stale_qs = (
            EmailCampaign.objects.select_for_update(skip_locked=True)
            .filter(status=EmailCampaign.STATUS_PROCESSING, processing_started_at__lte=cutoff)
        )
        for camp in stale_qs:
            if camp.attempt_count < camp.max_attempts:
                backoff_minutes = 2 ** max(1, camp.attempt_count)
                camp.status = EmailCampaign.STATUS_SCHEDULED
                camp.next_retry_at = now + datetime.timedelta(minutes=backoff_minutes)
                camp.locked_by = ''
                camp.last_error = f"Recuperación automática tras bloqueo huérfano ({stale_lock_minutes}m)."
                camp.save(update_fields=['status', 'next_retry_at', 'locked_by', 'last_error'])
            else:
                camp.status = EmailCampaign.STATUS_FAILED
                camp.locked_by = ''
                camp.last_error = f"Bloqueo huérfano tras alcanzar el máximo de {camp.max_attempts} intentos."
                camp.save(update_fields=['status', 'locked_by', 'last_error'])
            recovered += 1

    if recovered:
        logger.warning(f"[SCHEDULER] Recovered {recovered} stale PROCESSING campaign(s).")
    return recovered


def claim_due_campaigns(
    worker_id: str,
    limit: int = 10,
    stale_lock_minutes: int = DEFAULT_STALE_LOCK_MINUTES,
) -> list[int]:
    """
    Atomically claim due SCHEDULED campaigns using select_for_update(skip_locked=True).
    Transitions claimed rows to PROCESSING before any external SMTP/ESP call.
    """
    recover_stale_processing_campaigns(stale_lock_minutes=stale_lock_minutes)
    now = timezone.now()
    claimed_ids: list[int] = []

    with transaction.atomic():
        due_qs = (
            EmailCampaign.objects.select_for_update(skip_locked=True)
            .filter(status=EmailCampaign.STATUS_SCHEDULED)
            .filter(
                Q(next_retry_at__isnull=True, scheduled_at__lte=now)
                | Q(next_retry_at__isnull=False, next_retry_at__lte=now)
            )
            .order_by('scheduled_at', 'id')[:limit]
        )
        for camp in due_qs:
            camp.status = EmailCampaign.STATUS_PROCESSING
            camp.processing_started_at = now
            camp.locked_by = worker_id[:128]
            camp.attempt_count = (camp.attempt_count or 0) + 1
            camp.save(update_fields=['status', 'processing_started_at', 'locked_by', 'attempt_count'])
            claimed_ids.append(camp.id)

    return claimed_ids


def dispatch_claimed_campaign(
    campaign_id: int,
    base_url: str = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> str:
    """
    Execute idempotent chunked delivery for a PROCESSING campaign.
    Returns final status string: 'SENT', 'RETRY', or 'FAILED'.
    """
    from apps.blog.views import get_campaign_html_template

    campaign = EmailCampaign.objects.filter(pk=campaign_id).first()
    if not campaign:
        return EmailCampaign.STATUS_FAILED

    clean_base = (
        base_url
        or getattr(settings, 'BACKEND_URL', '')
        or getattr(settings, 'FRONTEND_URL', 'https://msambar.com')
    ).rstrip('/')

    safe_subject = sanitize_header_value(campaign.subject or '')
    if not safe_subject or not (campaign.poem_text or '').strip():
        campaign.status = EmailCampaign.STATUS_FAILED
        campaign.locked_by = ''
        campaign.last_error = "La campaña no tiene asunto o contenido válido para enviar."
        campaign.save(update_fields=['status', 'locked_by', 'last_error'])
        return EmailCampaign.STATUS_FAILED

    if campaign.marketing_list:
        subscribers_qs = campaign.marketing_list.subscribers.filter(is_active=True).order_by('id')
    else:
        subscribers_qs = NewsletterSubscriber.objects.filter(is_active=True).order_by('id')

    if not subscribers_qs.exists():
        campaign.status = EmailCampaign.STATUS_FAILED
        campaign.locked_by = ''
        campaign.last_error = "No hay suscriptores activos en la audiencia seleccionada."
        campaign.save(update_fields=['status', 'locked_by', 'last_error'])
        return EmailCampaign.STATUS_FAILED

    already_sent_emails = set(
        EmailCampaignRecipientLog.objects.filter(
            campaign=campaign,
            status='SENT',
        ).values_list('email', flat=True)
    )

    pending_subscribers = [
        sub for sub in subscribers_qs.iterator()
        if sub.email.strip().lower() not in already_sent_emails
    ]

    if not pending_subscribers:
        campaign.status = EmailCampaign.STATUS_SENT
        campaign.is_sent = True
        campaign.sent_at = campaign.sent_at or timezone.now()
        campaign.locked_by = ''
        campaign.last_error = ''
        campaign.save(update_fields=['status', 'is_sent', 'sent_at', 'locked_by', 'last_error'])
        return EmailCampaign.STATUS_SENT

    sent_count = 0
    failed_count = 0
    last_exc: Exception | None = None
    has_transient_error = False

    for start in range(0, len(pending_subscribers), chunk_size):
        chunk = pending_subscribers[start:start + chunk_size]
        for sub in chunk:
            normalized_email = sub.email.strip().lower()
            html_content = get_campaign_html_template(campaign, normalized_email, base_url=clean_base)
            sub_token = getattr(sub, 'token', None) or str(sub.id)
            unsub_url = f"{clean_base}/api/blog/subscribers/unsubscribe/?token={sub_token}"
            text_content = html_to_clean_text(html_content)
            try:
                unique_msg_id = build_aligned_message_id()
                send_failover_email(
                    safe_subject,
                    html_content,
                    text_content,
                    [normalized_email],
                    unsubscribe_url=unsub_url,
                    headers={'Message-ID': unique_msg_id},
                    stream=STREAM_MARKETING,
                )
                EmailCampaignRecipientLog.objects.update_or_create(
                    campaign=campaign,
                    email=normalized_email,
                    defaults={'status': 'SENT'},
                )
                sent_count += 1
            except Exception as exc:
                failed_count += 1
                last_exc = exc
                if is_transient_email_error(exc):
                    has_transient_error = True
                EmailCampaignRecipientLog.objects.update_or_create(
                    campaign=campaign,
                    email=normalized_email,
                    defaults={'status': 'FAILED'},
                )
                logger.error(
                    f"[SCHEDULER DISPATCH] campaign={campaign.id} recipient_failed error={scrub_error_message(exc)}"
                )

    if failed_count == 0 and sent_count > 0:
        campaign.status = EmailCampaign.STATUS_SENT
        campaign.is_sent = True
        campaign.sent_at = timezone.now()
        campaign.locked_by = ''
        campaign.last_error = ''
        campaign.next_retry_at = None
        campaign.save(update_fields=['status', 'is_sent', 'sent_at', 'locked_by', 'last_error', 'next_retry_at'])
        logger.info(f"[SCHEDULER DISPATCH] campaign={campaign.id} completed: sent={sent_count}")
        return EmailCampaign.STATUS_SENT

    if sent_count > 0 and failed_count > 0 and not has_transient_error:
        # Partial delivery where remaining addresses permanently bounced/failed
        campaign.status = EmailCampaign.STATUS_SENT
        campaign.is_sent = True
        campaign.sent_at = timezone.now()
        campaign.locked_by = ''
        campaign.last_error = f"Enviado parcialmente ({sent_count} ok, {failed_count} fallidos): {scrub_error_message(last_exc)}"
        campaign.save(update_fields=['status', 'is_sent', 'sent_at', 'locked_by', 'last_error'])
        return EmailCampaign.STATUS_SENT

    err_text = scrub_error_message(last_exc) if last_exc else "Error desconocido en el envío."
    if has_transient_error and campaign.attempt_count < campaign.max_attempts:
        backoff_minutes = 2 ** max(1, campaign.attempt_count)
        campaign.status = EmailCampaign.STATUS_SCHEDULED
        campaign.next_retry_at = timezone.now() + datetime.timedelta(minutes=backoff_minutes)
        campaign.locked_by = ''
        campaign.last_error = err_text
        campaign.save(update_fields=['status', 'next_retry_at', 'locked_by', 'last_error'])
        logger.warning(
            f"[SCHEDULER RETRY] campaign={campaign.id} attempt={campaign.attempt_count}/{campaign.max_attempts} next_retry_in={backoff_minutes}m"
        )
        return 'RETRY'

    campaign.status = EmailCampaign.STATUS_FAILED
    campaign.locked_by = ''
    campaign.last_error = err_text
    campaign.save(update_fields=['status', 'locked_by', 'last_error'])
    logger.error(f"[SCHEDULER FAILED] campaign={campaign.id} error={err_text}")
    return EmailCampaign.STATUS_FAILED


def dispatch_due_scheduled_emails(
    base_url: str = None,
    limit: int = 10,
    worker_id: str = None,
    stale_lock_minutes: int = DEFAULT_STALE_LOCK_MINUTES,
) -> dict:
    """Claim and dispatch all due scheduled campaigns once."""
    resolved_worker_id = worker_id or f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
    claimed_ids = claim_due_campaigns(
        worker_id=resolved_worker_id,
        limit=limit,
        stale_lock_minutes=stale_lock_minutes,
    )
    summary = {'claimed': len(claimed_ids), 'sent': 0, 'retried': 0, 'failed': 0}

    for cid in claimed_ids:
        outcome = dispatch_claimed_campaign(cid, base_url=base_url)
        if outcome == EmailCampaign.STATUS_SENT:
            summary['sent'] += 1
        elif outcome == 'RETRY':
            summary['retried'] += 1
        else:
            summary['failed'] += 1

    return summary
