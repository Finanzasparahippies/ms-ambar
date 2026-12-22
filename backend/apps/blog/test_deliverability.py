from io import StringIO
from unittest.mock import MagicMock, patch
from django.core.management import call_command
from django.core.mail import EmailMultiAlternatives
from django.test import TestCase, override_settings

from apps.blog.models import EmailCampaign
from apps.blog.views import get_campaign_html_template
from apps.blog.utils import send_mail_waterfall
from config.email_backends import FailoverEmailBackend
from config.email_deliverability import (
    STREAM_MARKETING,
    STREAM_TRANSACTIONAL,
    apply_stream_headers,
    get_stream_from_email,
    html_to_clean_text,
    sanitize_header_value,
)


class EmailDeliverabilityTests(TestCase):

    def test_transactional_stream_strips_bulk_headers_and_marketing_enforces_rfc8058(self):
        tx_msg = EmailMultiAlternatives(
            subject="Tu boleto está listo",
            body="Contenido",
            from_email=get_stream_from_email(STREAM_TRANSACTIONAL),
            to=["fan@example.com"],
            headers={
                "List-Unsubscribe": "<https://evil.example/unsub>",
                "Precedence": "bulk",
            },
        )
        apply_stream_headers(tx_msg, stream=STREAM_TRANSACTIONAL)
        self.assertNotIn("List-Unsubscribe", tx_msg.extra_headers)
        self.assertNotIn("List-Unsubscribe-Post", tx_msg.extra_headers)
        self.assertNotIn("Precedence", tx_msg.extra_headers)
        self.assertEqual(tx_msg.extra_headers["X-Email-Stream"], STREAM_TRANSACTIONAL)
        self.assertIn("@msambar.com>", tx_msg.extra_headers["Message-ID"])

        mkt_msg = EmailMultiAlternatives(
            subject="Nueva carta de Ámbar",
            body="Contenido",
            from_email=get_stream_from_email(STREAM_MARKETING),
            to=["fan@example.com"],
        )
        apply_stream_headers(
            mkt_msg,
            stream=STREAM_MARKETING,
            unsubscribe_url="https://msambar.com/api/blog/subscribers/unsubscribe/?token=abc",
        )
        self.assertEqual(
            mkt_msg.extra_headers["List-Unsubscribe"],
            "<https://msambar.com/api/blog/subscribers/unsubscribe/?token=abc>",
        )
        self.assertEqual(mkt_msg.extra_headers["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")
        self.assertEqual(mkt_msg.extra_headers["X-Email-Stream"], STREAM_MARKETING)

    def test_default_marketing_stream_uses_hola_sender_and_sanitizes_crlf(self):
        with override_settings(
            DEFAULT_FROM_EMAIL="Ms Ambar <hola@msambar.com>",
            MARKETING_FROM_EMAIL="Ms Ambar <hola@msambar.com>\r\nBcc: evil@attacker.com",
        ):
            resolved = get_stream_from_email(STREAM_MARKETING)
            self.assertEqual(resolved, "Ms Ambar <hola@msambar.com> Bcc: evil@attacker.com")
            self.assertNotIn("\r", resolved)
            self.assertNotIn("\n", resolved)

        with override_settings(
            DEFAULT_FROM_EMAIL="Ms Ambar <hola@msambar.com>",
            MARKETING_FROM_EMAIL="Ms Ambar <hola@msambar.com>",
        ):
            self.assertEqual(get_stream_from_email(STREAM_MARKETING), "Ms Ambar <hola@msambar.com>")

    def test_crlf_header_injection_is_stripped(self):
        dirty_subject = "Hola\r\nBcc: attacker@evil.com\nX-Evil: 1"
        self.assertNotIn("\r", sanitize_header_value(dirty_subject))
        self.assertNotIn("\n", sanitize_header_value(dirty_subject))

        msg = EmailMultiAlternatives(
            subject=dirty_subject,
            body="Hola",
            from_email="Ms Ambar <hola@msambar.com>\r\nCc: leak@evil.com",
            to=["fan@example.com"],
            headers={"X-Custom": "val\r\nInjected: true"},
        )
        apply_stream_headers(msg, stream=STREAM_TRANSACTIONAL, reply_to="hola@msambar.com\r\nBcc: x@y.com")
        self.assertNotIn("\r", msg.subject)
        self.assertNotIn("\n", msg.subject)
        self.assertNotIn("\n", msg.from_email)
        self.assertNotIn("\n", msg.reply_to[0])
        self.assertNotIn("\n", msg.extra_headers["X-Custom"])

    def test_html_to_clean_text_strips_css_and_preserves_links(self):
        raw_html = """
        <html>
          <head><style>@import url('https://fonts.example'); body { color: red; }</style></head>
          <body>
            <div style="display: none;">Preheader oculto &nbsp;&zwnj;</div>
            <p>Hola, te escribo para compartirte una nueva canción.</p>
            <p><a href="https://msambar.com/ambar-te-escribe">Leer carta completa</a></p>
          </body>
        </html>
        """
        plain = html_to_clean_text(raw_html)
        self.assertNotIn("color: red", plain)
        self.assertNotIn("@import", plain)
        self.assertNotIn("Preheader oculto", plain)
        self.assertIn("Hola, te escribo para compartirte una nueva canción.", plain)
        self.assertIn("Leer carta completa (https://msambar.com/ambar-te-escribe)", plain)

    def test_campaign_html_compilation_preserves_colors_and_removes_promo_signals(self):
        campaign = EmailCampaign(
            id=99,
            subject="Carta de otoño",
            poem_text="Querida comunidad,\n\nLes comparto estas líneas.",
            template_type="minimalist",
            email_background_color="#101820",
            card_background_color="#1A242F",
            cta_text="Escuchar ahora",
            cta_link="https://msambar.com/musica",
        )
        compiled = get_campaign_html_template(campaign, "fan@example.com", base_url="https://msambar.com")
        self.assertIn("#101820", compiled)
        self.assertIn("#1A242F", compiled)
        self.assertNotIn("fonts.googleapis.com", compiled)
        self.assertNotIn("Club Exclusivo", compiled)
        self.assertNotIn("nectarlabs.dev", compiled)
        self.assertLess(len(compiled.encode("utf-8")), 102 * 1024)

        # Personal letter mode
        campaign.custom_styles = {"personal_letter_mode": True}
        personal_html = get_campaign_html_template(campaign, "fan@example.com", base_url="https://msambar.com")
        self.assertIn("Querida comunidad", personal_html)
        self.assertLess(len(personal_html.encode("utf-8")), len(compiled.encode("utf-8")))

    @patch("config.email_backends.get_connection")
    def test_failover_backend_preserves_aligned_marketing_sender_and_sets_timeout(self, mock_get_connection):
        mock_conn = MagicMock()
        mock_conn.send_messages.return_value = 1
        mock_get_connection.return_value = mock_conn

        backend = FailoverEmailBackend(fail_silently=False)
        msg = EmailMultiAlternatives(
            subject="Boletín",
            body="Texto",
            from_email="Ms Ambar <noticias@msambar.com>",
            to=["fan@example.com"],
        )
        apply_stream_headers(msg, stream=STREAM_MARKETING, unsubscribe_url="https://msambar.com/unsub")

        with override_settings(
            BREVO_EMAIL_HOST_USER="brevo_u",
            BREVO_EMAIL_HOST_PASSWORD="brevo_p",
            BREVO_DEFAULT_FROM_EMAIL="Ms Ambar <hola@msambar.com>",
            EMAIL_TIMEOUT=7,
        ):
            sent = backend.send_messages([msg])
            self.assertEqual(sent, 1)
            self.assertEqual(msg.from_email, "Ms Ambar <noticias@msambar.com>")
            self.assertEqual(mock_get_connection.call_args[1]["timeout"], 7)

    @patch("apps.blog.utils.boto3")
    @patch("apps.blog.utils.get_brevo_sent_count", return_value=300)
    def test_send_mail_waterfall_sesv2_uses_raw_mime_with_unsubscribe(self, mock_quota, mock_boto3):
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client

        with override_settings(
            BREVO_EMAIL_HOST_USER="brevo_u",
            BREVO_EMAIL_HOST_PASSWORD="brevo_p",
            SES_EMAIL_HOST_USER="ses_u",
            SES_EMAIL_HOST_PASSWORD="ses_p",
            AWS_ACCESS_KEY_ID="key",
            AWS_SECRET_ACCESS_KEY="secret",
            MARKETING_FROM_EMAIL="Ms Ambar <noticias@msambar.com>",
        ):
            provider = send_mail_waterfall(
                subject="Novedades",
                html_content="<p>Hola</p>",
                text_content="Hola",
                recipient_list=["fan@example.com"],
                unsubscribe_url="https://msambar.com/unsub?t=1",
                stream=STREAM_MARKETING,
            )
            self.assertEqual(provider, "Amazon SES")
            call_kwargs = mock_client.send_email.call_args[1]
            self.assertEqual(call_kwargs["FromEmailAddress"], "Ms Ambar <noticias@msambar.com>")
            self.assertIn("Raw", call_kwargs["Content"])
            raw_bytes = call_kwargs["Content"]["Raw"]["Data"]
            self.assertIn(b"List-Unsubscribe:", raw_bytes)
            self.assertIn(b"List-Unsubscribe-Post: List-Unsubscribe=One-Click", raw_bytes)

    @patch("apps.blog.management.commands.check_email_deliverability.query_dns_records")
    def test_check_email_deliverability_command(self, mock_dns):
        def _fake_dns(name, rtype="TXT"):
            if rtype == "MX":
                return ["10 mx.zoho.com."]
            if name == "msambar.com" and rtype == "TXT":
                return ["v=spf1 include:amazonses.com include:spf.brevo.com ~all"]
            if name == "_dmarc.msambar.com":
                return ["v=DMARC1; p=quarantine; adkim=r; aspf=r;"]
            if "._domainkey." in name:
                return ["v=DKIM1; k=rsa; p=MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8A"]
            return []

        mock_dns.side_effect = _fake_dns
        out = StringIO()
        call_command("check_email_deliverability", stdout=out)
        output = out.getvalue()
        self.assertIn("EMAIL DELIVERABILITY AUDIT (msambar.com)", output)
        self.assertIn("SPF (msambar.com): v=spf1", output)
        self.assertIn("DMARC (_dmarc.msambar.com): v=DMARC1; p=quarantine", output)
        self.assertIn("AUDIT COMPLETE", output)
