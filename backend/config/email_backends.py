import logging
import smtplib
from django.core.mail.backends.base import BaseEmailBackend
from django.core.mail import get_connection
from django.conf import settings
from config.email_waterfall import (
    get_brevo_sent_count,
    reserve_brevo_quota,
    release_brevo_quota,
    is_ses_circuit_open,
    trip_ses_circuit,
    is_ses_config_error,
)
from config.email_deliverability import (
    STREAM_TRANSACTIONAL,
    apply_stream_headers,
    is_aligned_sender,
    log_email_event,
)

logger = logging.getLogger(__name__)

try:
    import boto3
    from botocore.exceptions import ClientError
except ImportError:
    boto3 = None

    class ClientError(Exception):
        """Placeholder when boto3 is not installed so generic Exceptions are not misclassified."""
        pass


class FailoverEmailBackend(BaseEmailBackend):
    """
    Motor de envío en cascada resiliente para ms-ambar:
    1. Brevo SMTP: Limitado atómicamente a 300 correos/día UTC con circuit-breaker.
    2. Amazon SES: Vía boto3 SESv2 con serialización Raw MIME RFC 822 (QR inline y PDFs intactos)
       o fallback a SES SMTP con timeout estricto.
    3. Zoho / Default SMTP: Fallback terciario de última instancia.
    """

    def __init__(self, fail_silently=False, **kwargs):
        super().__init__(fail_silently=fail_silently, **kwargs)

    @staticmethod
    def _is_transient_error(exc: Exception) -> bool:
        if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
            return True
        if isinstance(exc, smtplib.SMTPResponseException):
            return 400 <= getattr(exc, 'smtp_code', 0) < 500
        return False

    def _send_via_smtp_with_retry(self, conn_kwargs: dict, msg) -> None:
        """Open SMTP connection with strict timeout and 1 bounded retry on transient 4xx/network errors."""
        last_exc = None
        for attempt in range(2):
            conn = None
            try:
                conn = get_connection(**conn_kwargs)
                conn.open()
                conn.send_messages([msg])
                return
            except Exception as exc:
                last_exc = exc
                if attempt == 0 and self._is_transient_error(exc):
                    continue
                raise
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
        if last_exc:
            raise last_exc

    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        sent_count = 0
        last_error = None
        email_timeout = getattr(settings, 'EMAIL_TIMEOUT', 8)

        backend_class = (
            'django.core.mail.backends.locmem.EmailBackend'
            if getattr(settings, 'TESTING', False)
            else 'django.core.mail.backends.smtp.EmailBackend'
        )

        for msg in email_messages:
            sent_this_msg = False
            original_from = msg.from_email
            extra_headers = getattr(msg, 'extra_headers', None) or {}
            stream_type = extra_headers.get('X-Email-Stream', STREAM_TRANSACTIONAL)
            apply_stream_headers(msg, stream=stream_type)
            message_id = msg.extra_headers.get('Message-ID', '')
            preserve_sender = is_aligned_sender(original_from)
            recipient_label = getattr(msg, 'to', ['destinatario'])

            # ─────────────────────────────────────────────────────────────
            # ESCALÓN 1: BREVO SMTP (Circuit Breaker a 300 envíos/día UTC)
            # ─────────────────────────────────────────────────────────────
            brevo_user = getattr(settings, 'BREVO_EMAIL_HOST_USER', None)
            brevo_pass = getattr(settings, 'BREVO_EMAIL_HOST_PASSWORD', None)

            if brevo_user and brevo_pass:
                current_quota = get_brevo_sent_count()
                if current_quota >= 300:
                    logger.info(f"[WATERFALL] [BREVO FULL] ({current_quota}/300) Enrutando {recipient_label} directamente a AWS SES.")
                else:
                    reserved = reserve_brevo_quota(1)
                    if reserved > 0:
                        try:
                            status_count = get_brevo_sent_count()
                            logger.info(f"[WATERFALL] [BREVO {status_count}/300] Intentando despacho a {recipient_label}")

                            msg.from_email = original_from if preserve_sender else getattr(settings, 'BREVO_DEFAULT_FROM_EMAIL', original_from)
                            self._send_via_smtp_with_retry({
                                'backend': backend_class,
                                'host': getattr(settings, 'BREVO_EMAIL_HOST', 'smtp-relay.brevo.com'),
                                'port': getattr(settings, 'BREVO_EMAIL_PORT', 587),
                                'username': brevo_user,
                                'password': brevo_pass,
                                'use_tls': getattr(settings, 'BREVO_EMAIL_USE_TLS', True),
                                'use_ssl': False,
                                'timeout': email_timeout,
                            }, msg)

                            log_email_event(
                                status='sent',
                                stream_type=stream_type,
                                provider='brevo_smtp',
                                recipient_list=recipient_label,
                                message_id=message_id,
                            )
                            sent_count += 1
                            sent_this_msg = True
                        except Exception as brevo_err:
                            release_brevo_quota(1)
                            log_email_event(
                                status='failed_failover',
                                stream_type=stream_type,
                                provider='brevo_smtp',
                                recipient_list=recipient_label,
                                message_id=message_id,
                                error=brevo_err,
                                level=logging.WARNING,
                            )
                            last_error = brevo_err
                            msg.from_email = original_from

            if sent_this_msg:
                continue

            # ─────────────────────────────────────────────────────────────
            # ESCALÓN 2: AMAZON SES (boto3 sesv2 Raw MIME o SES SMTP)
            # ─────────────────────────────────────────────────────────────
            ses_user = getattr(settings, 'SES_EMAIL_HOST_USER', None)
            ses_pass = getattr(settings, 'SES_EMAIL_HOST_PASSWORD', None)
            aws_key = getattr(settings, 'AWS_ACCESS_KEY_ID', None)
            aws_secret = getattr(settings, 'AWS_SECRET_ACCESS_KEY', None)
            ses_from = original_from if preserve_sender else getattr(settings, 'SES_DEFAULT_FROM_EMAIL', getattr(settings, 'DEFAULT_FROM_EMAIL', original_from))

            # Prioridad 2A: SDK boto3 SES v2 con Raw MIME RFC 822 (Adjuntos QR/PDF)
            if boto3 and aws_key and aws_secret and not getattr(settings, 'TESTING', False) and not is_ses_circuit_open('v2'):
                try:
                    logger.info(f"[WATERFALL] [AWS SES v2] Despachando vía boto3 Raw MIME")
                    aws_region = getattr(settings, 'AWS_REGION_NAME', 'us-east-1')
                    ses_client = boto3.client(
                        'sesv2',
                        region_name=aws_region,
                        aws_access_key_id=aws_key,
                        aws_secret_access_key=aws_secret,
                    )
                    msg.from_email = ses_from
                    raw_bytes = msg.message().as_bytes()

                    destination = {'ToAddresses': list(msg.to)}
                    if msg.cc:
                        destination['CcAddresses'] = list(msg.cc)
                    if msg.bcc:
                        destination['BccAddresses'] = list(msg.bcc)

                    send_kwargs = {
                        'FromEmailAddress': ses_from,
                        'Destination': destination,
                        'Content': {'Raw': {'Data': raw_bytes}},
                    }
                    config_set = getattr(settings, 'SES_CONFIGURATION_SET', '')
                    if config_set:
                        send_kwargs['ConfigurationSetName'] = config_set

                    ses_client.send_email(**send_kwargs)
                    log_email_event(
                        status='sent',
                        stream_type=stream_type,
                        provider='aws_ses_v2',
                        recipient_list=recipient_label,
                        message_id=message_id,
                    )
                    sent_count += 1
                    sent_this_msg = True
                except ClientError as ce:
                    if is_ses_config_error(ce):
                        trip_ses_circuit('v2', str(ce))
                    log_email_event(
                        status='failed_failover',
                        stream_type=stream_type,
                        provider='aws_ses_v2',
                        recipient_list=recipient_label,
                        message_id=message_id,
                        error=ce,
                        level=logging.WARNING,
                    )
                    last_error = ce
                    msg.from_email = original_from
                except Exception as ses_err:
                    log_email_event(
                        status='failed_failover',
                        stream_type=stream_type,
                        provider='aws_ses_v2',
                        recipient_list=recipient_label,
                        message_id=message_id,
                        error=ses_err,
                        level=logging.WARNING,
                    )
                    last_error = ses_err
                    msg.from_email = original_from

            # Prioridad 2B: Fallback a SES SMTP estándar (o en tests unitarios con mocks)
            if not sent_this_msg and ses_user and ses_pass and not is_ses_circuit_open('smtp'):
                try:
                    msg.from_email = ses_from
                    self._send_via_smtp_with_retry({
                        'backend': backend_class,
                        'host': getattr(settings, 'SES_EMAIL_HOST', 'email-smtp.us-east-1.amazonaws.com'),
                        'port': getattr(settings, 'SES_EMAIL_PORT', 587),
                        'username': ses_user,
                        'password': ses_pass,
                        'use_tls': getattr(settings, 'SES_EMAIL_USE_TLS', True),
                        'use_ssl': False,
                        'timeout': email_timeout,
                    }, msg)

                    log_email_event(
                        status='sent',
                        stream_type=stream_type,
                        provider='aws_ses_smtp',
                        recipient_list=recipient_label,
                        message_id=message_id,
                    )
                    sent_count += 1
                    sent_this_msg = True
                except Exception as ses_smtp_err:
                    if is_ses_config_error(ses_smtp_err):
                        trip_ses_circuit('smtp', str(ses_smtp_err))
                    log_email_event(
                        status='failed_failover',
                        stream_type=stream_type,
                        provider='aws_ses_smtp',
                        recipient_list=recipient_label,
                        message_id=message_id,
                        error=ses_smtp_err,
                        level=logging.WARNING,
                    )
                    last_error = ses_smtp_err
                    msg.from_email = original_from

            if sent_this_msg:
                continue

            # ─────────────────────────────────────────────────────────────
            # ESCALÓN 3: ZOHO / DEFAULT SMTP (Fallback Terciario)
            # ─────────────────────────────────────────────────────────────
            zoho_user = getattr(settings, 'EMAIL_HOST_USER', None)
            zoho_pass = getattr(settings, 'EMAIL_HOST_PASSWORD', None)

            if zoho_user and zoho_pass:
                try:
                    msg.from_email = original_from if preserve_sender else getattr(settings, 'DEFAULT_FROM_EMAIL', original_from)
                    self._send_via_smtp_with_retry({
                        'backend': backend_class,
                        'host': getattr(settings, 'EMAIL_HOST', 'smtp.zoho.com'),
                        'port': getattr(settings, 'EMAIL_PORT', 587),
                        'username': zoho_user,
                        'password': zoho_pass,
                        'use_tls': getattr(settings, 'EMAIL_USE_TLS', True),
                        'use_ssl': getattr(settings, 'EMAIL_USE_SSL', False),
                        'timeout': email_timeout,
                    }, msg)

                    log_email_event(
                        status='sent',
                        stream_type=stream_type,
                        provider='zoho_smtp',
                        recipient_list=recipient_label,
                        message_id=message_id,
                    )
                    sent_count += 1
                    sent_this_msg = True
                except Exception as zoho_err:
                    log_email_event(
                        status='failed_all',
                        stream_type=stream_type,
                        provider='zoho_smtp',
                        recipient_list=recipient_label,
                        message_id=message_id,
                        error=zoho_err,
                        level=logging.ERROR,
                    )
                    last_error = zoho_err
                    msg.from_email = original_from
            else:
                logger.warning(f"[WATERFALL] Zoho/Default SMTP omitido por falta de credenciales.")

            if not sent_this_msg and last_error and not self.fail_silently:
                raise last_error

        return sent_count
