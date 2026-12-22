import logging
import time
from datetime import datetime, date
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives, get_connection
from django.conf import settings
from django.db import transaction, OperationalError
from django.utils import timezone

logger = logging.getLogger(__name__)

try:
    import boto3
    from botocore.exceptions import ClientError
except ImportError:
    boto3 = None

    class ClientError(Exception):
        """Placeholder when boto3 is not installed so generic Exceptions are not misclassified."""
        pass


from config.email_waterfall import (
    get_today_utc_date as _get_today_utc_date,
    get_brevo_sent_count,
    reserve_brevo_quota,
    release_brevo_quota,
    set_brevo_quota_full,
    is_ses_circuit_open,
    trip_ses_circuit,
    is_ses_config_error,
)
from config.email_deliverability import (
    STREAM_MARKETING,
    apply_stream_headers,
    get_stream_from_email,
    html_to_clean_text,
    log_email_event,
    sanitize_header_value,
)


def send_mail_waterfall(
    subject,
    html_content,
    text_content,
    recipient_list,
    reply_to=None,
    unsubscribe_url=None,
    headers=None,
    stream=STREAM_MARKETING,
    from_email=None,
):
    """
    Sends HTML and text emails using a Waterfall strategy with persistent Circuit Breaker:
    Phase 1: Brevo SMTP (Strictly capped at 300/day UTC with atomic pre-reservation).
    Phase 2: Amazon SES (boto3 SES v2 Raw MIME or SMTP fallback with strict timeout).
    Phase 3: Zoho / Default SMTP (Tertiary fallback).
    """
    if not recipient_list:
        return None

    clean_subject = sanitize_header_value(subject)
    clean_text = text_content if (text_content and str(text_content).strip()) else html_to_clean_text(html_content)
    resolved_from = sanitize_header_value(from_email) if from_email else get_stream_from_email(stream)
    email_timeout = getattr(settings, 'EMAIL_TIMEOUT', 8)

    success_providers = []
    last_error = None

    for recipient in recipient_list:
        sent_successfully = False
        msg_headers = dict(headers or {})

        def _build_msg(sender_addr, conn=None):
            m = EmailMultiAlternatives(
                clean_subject,
                clean_text,
                sender_addr,
                [recipient],
                connection=conn,
                reply_to=reply_to,
                headers=msg_headers,
            )
            apply_stream_headers(
                m,
                stream=stream,
                reply_to=reply_to,
                unsubscribe_url=unsubscribe_url,
            )
            if html_content:
                m.attach_alternative(html_content, "text/html")
            return m
        
        # ── PHASE 1: BREVO SMTP (Circuit Breaker Check & Pre-Reservation) ──
        brevo_enabled = bool(getattr(settings, 'BREVO_EMAIL_HOST_USER', None) and getattr(settings, 'BREVO_EMAIL_HOST_PASSWORD', None))
        if brevo_enabled:
            current_sent = get_brevo_sent_count()
            if current_sent >= 300:
                logger.info(f"[WATERFALL] [BREVO FULL] ({current_sent}/300) routing {recipient} directly to AWS SES.")
            else:
                reserved = reserve_brevo_quota(1)
                if reserved > 0:
                    current_status_count = get_brevo_sent_count()
                    try:
                        logger.info(f"[WATERFALL] [BREVO {current_status_count}/300] attempting send to {recipient}")
                        
                        backend_class = 'django.core.mail.backends.locmem.EmailBackend' if getattr(settings, 'TESTING', False) else 'django.core.mail.backends.smtp.EmailBackend'
                        brevo_conn = get_connection(
                            backend=backend_class,
                            host=settings.BREVO_EMAIL_HOST,
                            port=settings.BREVO_EMAIL_PORT,
                            username=settings.BREVO_EMAIL_HOST_USER,
                            password=settings.BREVO_EMAIL_HOST_PASSWORD,
                            use_tls=settings.BREVO_EMAIL_USE_TLS,
                            timeout=email_timeout,
                        )
                        brevo_from = resolved_from or getattr(settings, 'BREVO_DEFAULT_FROM_EMAIL', settings.DEFAULT_FROM_EMAIL)
                        msg = _build_msg(brevo_from, conn=brevo_conn)
                        msg.send(fail_silently=False)

                        log_email_event(
                            status='sent',
                            stream_type=stream,
                            provider='brevo_smtp',
                            recipient_list=[recipient],
                            message_id=msg.extra_headers.get('Message-ID', ''),
                        )
                        success_providers.append("Brevo SMTP")
                        sent_successfully = True
                    except Exception as e:
                        # Release reserved quota on socket/network failure before handover
                        release_brevo_quota(1)
                        log_email_event(
                            status='failed_failover',
                            stream_type=stream,
                            provider='brevo_smtp',
                            recipient_list=[recipient],
                            error=e,
                            level=logging.WARNING,
                        )
                        last_error = e

        if sent_successfully:
            continue

        # ── PHASE 2: AMAZON SES (boto3 SES v2 send_email or SMTP fallback) ──
        ses_sent = False
        aws_region = getattr(settings, 'AWS_REGION_NAME', 'us-east-1')
        aws_key = getattr(settings, 'AWS_ACCESS_KEY_ID', None)
        aws_secret = getattr(settings, 'AWS_SECRET_ACCESS_KEY', None)
        ses_user = getattr(settings, 'SES_EMAIL_HOST_USER', None)
        ses_pass = getattr(settings, 'SES_EMAIL_HOST_PASSWORD', None)
        ses_from = resolved_from or getattr(settings, 'SES_DEFAULT_FROM_EMAIL', settings.DEFAULT_FROM_EMAIL)

        # 2A: boto3 SES v2 API (preferred in production)
        if boto3 and aws_key and aws_secret and not is_ses_circuit_open('v2'):
            try:
                ses_client = boto3.client(
                    'sesv2',
                    region_name=aws_region,
                    aws_access_key_id=aws_key,
                    aws_secret_access_key=aws_secret,
                )

                # Rate limiting control (e.g. sleep 0.05s to respect rate limits)
                time.sleep(0.05)

                msg = _build_msg(ses_from)
                raw_bytes = msg.message().as_bytes()
                send_kwargs = {
                    'FromEmailAddress': ses_from,
                    'Destination': {'ToAddresses': [recipient]},
                    'Content': {'Raw': {'Data': raw_bytes}},
                }
                config_set = getattr(settings, 'SES_CONFIGURATION_SET', '')
                if config_set:
                    send_kwargs['ConfigurationSetName'] = config_set

                ses_client.send_email(**send_kwargs)
                log_email_event(
                    status='sent',
                    stream_type=stream,
                    provider='aws_ses_v2',
                    recipient_list=[recipient],
                    message_id=msg.extra_headers.get('Message-ID', ''),
                )
                success_providers.append("Amazon SES")
                ses_sent = True
            except ClientError as ce:
                if is_ses_config_error(ce):
                    trip_ses_circuit('v2', str(ce))
                log_email_event(
                    status='failed_failover',
                    stream_type=stream,
                    provider='aws_ses_v2',
                    recipient_list=[recipient],
                    error=ce,
                    level=logging.WARNING,
                )
                last_error = ce
            except Exception as ses_e:
                log_email_event(
                    status='failed_failover',
                    stream_type=stream,
                    provider='aws_ses_v2',
                    recipient_list=[recipient],
                    error=ses_e,
                    level=logging.WARNING,
                )
                last_error = ses_e

        # 2B: Fallback to SES SMTP if SES v2 is unconfigured, in TESTING, or failed
        if not ses_sent and ses_user and ses_pass and not is_ses_circuit_open('smtp'):
            try:
                backend_class = 'django.core.mail.backends.locmem.EmailBackend' if getattr(settings, 'TESTING', False) else 'django.core.mail.backends.smtp.EmailBackend'
                ses_conn = get_connection(
                    backend=backend_class,
                    host=settings.SES_EMAIL_HOST,
                    port=settings.SES_EMAIL_PORT,
                    username=ses_user,
                    password=ses_pass,
                    use_tls=settings.SES_EMAIL_USE_TLS,
                    timeout=email_timeout,
                )
                msg = _build_msg(ses_from, conn=ses_conn)
                msg.send(fail_silently=False)

                log_email_event(
                    status='sent',
                    stream_type=stream,
                    provider='aws_ses_smtp',
                    recipient_list=[recipient],
                    message_id=msg.extra_headers.get('Message-ID', ''),
                )
                success_providers.append("Amazon SES")
                ses_sent = True
            except Exception as ses_smtp_e:
                if is_ses_config_error(ses_smtp_e):
                    trip_ses_circuit('smtp', str(ses_smtp_e))
                log_email_event(
                    status='failed_failover',
                    stream_type=stream,
                    provider='aws_ses_smtp',
                    recipient_list=[recipient],
                    error=ses_smtp_e,
                    level=logging.WARNING,
                )
                last_error = ses_smtp_e

        if ses_sent:
            continue

        # ── PHASE 3: ZOHO / DEFAULT SMTP (Tertiary Fallback) ──
        try:
            backend_class = 'django.core.mail.backends.locmem.EmailBackend' if getattr(settings, 'TESTING', False) else 'django.core.mail.backends.smtp.EmailBackend'
            zoho_conn = get_connection(backend=backend_class, timeout=email_timeout)
            zoho_from = resolved_from or settings.DEFAULT_FROM_EMAIL
            msg = _build_msg(zoho_from, conn=zoho_conn)
            msg.send(fail_silently=False)

            log_email_event(
                status='sent',
                stream_type=stream,
                provider='zoho_smtp',
                recipient_list=[recipient],
                message_id=msg.extra_headers.get('Message-ID', ''),
            )
            success_providers.append("Zoho/Default SMTP")
        except Exception as zoho_e:
            log_email_event(
                status='failed_all',
                stream_type=stream,
                provider='zoho_smtp',
                recipient_list=[recipient],
                error=zoho_e,
                level=logging.ERROR,
            )
            last_error = zoho_e

    if not success_providers and last_error:
        raise last_error

    return success_providers[0] if success_providers else None


def send_failover_email(
    subject,
    html_content,
    text_content,
    recipient_list,
    reply_to=None,
    unsubscribe_url=None,
    headers=None,
    stream=STREAM_MARKETING,
    from_email=None,
):
    """
    Wrapper delegating to send_mail_waterfall to maintain backward compatibility.
    """
    return send_mail_waterfall(
        subject=subject,
        html_content=html_content,
        text_content=text_content,
        recipient_list=recipient_list,
        reply_to=reply_to,
        unsubscribe_url=unsubscribe_url,
        headers=headers,
        stream=stream,
        from_email=from_email,
    )


def add_buyer_to_event_marketing_list(email, event):
    from apps.blog.models import NewsletterSubscriber, MarketingList
    from django.utils.text import slugify

    # 1. Obtener o crear suscriptor de newsletter
    subscriber, created = NewsletterSubscriber.objects.get_or_create(
        email=email,
        defaults={
            'is_active': True,
            'tags': 'comprador',
        }
    )

    # 2. Obtener o crear la lista de marketing asociada al evento
    event_slug = slugify(event.title)[:100]
    list_name = f"Compradores - {event.title}"[:250]
    m_slug = slugify(f"compradores-{event_slug}-{event.id}")[:200]
    marketing_list, created_list = MarketingList.objects.get_or_create(
        event=event,
        defaults={
            'name': list_name,
            'description': f"Contactos que adquirieron boletos para el evento: {event.title}",
            'slug': m_slug
        }
    )

    # 3. Vincular el suscriptor a la lista de marketing
    marketing_list.subscribers.add(subscriber)
    logger.info(f"Subscriber {email} added to Marketing List: {list_name}")
