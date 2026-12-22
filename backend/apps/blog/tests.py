from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework import status
from django.contrib.auth import get_user_model
from apps.blog.models import Category, Post, NewsletterSubscriber, EmailCampaign
from unittest.mock import patch

User = get_user_model()

class BlogAppTests(APITestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            email='admin@example.com',
            username='admin',
            password='adminpassword'
        )
        self.regular_user = User.objects.create_user(
            email='regular@example.com',
            username='regular',
            password='regularpassword'
        )

        self.category = Category.objects.create(name='Acústica')
        self.published_post = Post.objects.create(
            title='Resonancia en Teatros',
            content='Contenido sobre acústica en teatros modulares...',
            category=self.category,
            is_published=True
        )
        self.draft_post = Post.objects.create(
            title='Borrador Secreto',
            content='Contenido confidencial...',
            category=self.category,
            is_published=False
        )

    def test_category_list_public(self):
        """Verify anyone can fetch blog categories."""
        url = reverse('category-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_category_create_permission_denied_for_regular_user(self):
        """Verify non-admin users cannot create categories."""
        url = reverse('category-list')
        self.client.force_authenticate(user=self.regular_user)
        response = self.client.post(url, {'name': 'Visuales'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_category_create_success_for_admin(self):
        """Verify admins can create categories."""
        url = reverse('category-list')
        self.client.force_authenticate(user=self.admin_user)
        response = self.client.post(url, {'name': 'Visuales'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Category.objects.count(), 2)

    def test_post_list_filters_unpublished_for_anonymous(self):
        """Verify that anonymous users only see published posts."""
        url = reverse('post-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Should only see the published post
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['title'], 'Resonancia en Teatros')

    def test_post_list_shows_all_for_admin(self):
        """Verify that admin/staff see all posts including drafts."""
        url = reverse('post-list')
        self.client.force_authenticate(user=self.admin_user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)

    @patch('apps.blog.views.send_newsletter_email')
    def test_create_published_post_triggers_newsletter(self, mock_send_newsletter):
        """Verify that creating a published post triggers the newsletter dispatch."""
        url = reverse('post-list')
        self.client.force_authenticate(user=self.admin_user)
        data = {
            'title': 'Gira 2026 Confirmada',
            'content': 'Detalles de la gira oficial de MS AMBAR...',
            'category': self.category.id,
            'is_published': True
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        post = Post.objects.get(title='Gira 2026 Confirmada')
        self.assertTrue(post.is_notified)
        mock_send_newsletter.assert_called_once_with(post)

    @patch('apps.blog.views.send_welcome_email')
    def test_newsletter_subscription_flow(self, mock_welcome):
        """Verify public newsletter registration triggers a welcome email."""
        url = reverse('subscriber-list')
        data = {'email': 'fan@example.com'}
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        sub = NewsletterSubscriber.objects.get(email='fan@example.com')
        self.assertTrue(sub.is_active)
        mock_welcome.assert_called_once_with(sub)

    def test_newsletter_unsubscribe(self):
        """Verify users can unsubscribe from newsletters."""
        sub = NewsletterSubscriber.objects.create(email='unsub@example.com', is_active=True)
        url = reverse('subscriber-unsubscribe')
        response = self.client.post(url, {'email': 'unsub@example.com'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        sub.refresh_from_db()
        self.assertFalse(sub.is_active)

    @patch('apps.blog.utils.get_connection')
    def test_email_failover_flow(self, mock_get_connection):
        """Verify the email failover sequence: Brevo -> SES -> Default."""
        from django.test import override_settings
        from apps.blog.utils import send_failover_email

        # Mock SMTP connection backend instances
        mock_brevo_conn = mock_get_connection.return_value
        mock_ses_conn = mock_get_connection.return_value

        # Mock connection behavior: Brevo fails, SES succeeds
        class FakeConnection:
            def __init__(self, should_fail=False):
                self.should_fail = should_fail
            def send_messages(self, messages):
                if self.should_fail:
                    raise Exception("SMTP Connection Timeout")
                return len(messages)

        # Set up a side_effect where the first connection (Brevo) fails, and the second (SES) succeeds
        mock_get_connection.side_effect = [
            FakeConnection(should_fail=True),
            FakeConnection(should_fail=False)
        ]

        with override_settings(
            BREVO_EMAIL_HOST_USER='brevo_user',
            BREVO_EMAIL_HOST_PASSWORD='brevo_password',
            SES_EMAIL_HOST_USER='ses_user',
            SES_EMAIL_HOST_PASSWORD='ses_password'
        ):
            # Attempt to send email
            result = send_failover_email(
                subject="Test Failover",
                html_content="<p>Test</p>",
                text_content="Test",
                recipient_list=["recipient@example.com"]
            )
            # Result should be 'Amazon SES' because Brevo failed and SES succeeded
            self.assertEqual(result, "Amazon SES")
            # Verify get_connection was called twice
            self.assertEqual(mock_get_connection.call_count, 2)

    @patch('apps.blog.utils.EmailMultiAlternatives.send')
    @patch('apps.blog.utils.get_connection')
    def test_email_failover_all_failed(self, mock_get_connection, mock_send):
        """Verify that if all providers fail, an exception is raised."""
        from django.test import override_settings
        from apps.blog.utils import send_failover_email

        # Mock connections to succeed during instantiation
        mock_get_connection.return_value = "dummy_conn"
        
        # Mock send to always raise SMTP exception
        mock_send.side_effect = Exception("SMTP Auth Refused")

        with override_settings(
            BREVO_EMAIL_HOST_USER='brevo_user',
            BREVO_EMAIL_HOST_PASSWORD='brevo_password',
            SES_EMAIL_HOST_USER='ses_user',
            SES_EMAIL_HOST_PASSWORD='ses_password'
        ):
            with self.assertRaises(Exception) as context:
                send_failover_email(
                    subject="Test Failover Fail",
                    html_content="<p>Test</p>",
                    text_content="Test",
                    recipient_list=["recipient@example.com"]
                )
            self.assertIn("SMTP Auth Refused", str(context.exception))

    @patch('apps.blog.views.requests.get')
    def test_ses_webhook_subscription_confirmation(self, mock_get):
        """Verify that receiving a SubscriptionConfirmation requests the subscription URL."""
        url = reverse('ses-verification-webhook')
        payload = {
            "Type": "SubscriptionConfirmation",
            "SubscribeURL": "https://sns.us-east-1.amazonaws.com/?Action=ConfirmSubscription"
        }
        response = self.client.post(
            url,
            payload,
            format='json',
            HTTP_X_AMZ_SNS_MESSAGE_TYPE='SubscriptionConfirmation'
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, "Subscribed")
        mock_get.assert_called_once_with("https://sns.us-east-1.amazonaws.com/?Action=ConfirmSubscription", timeout=5.0)

    def test_ses_webhook_bounce_and_complaint(self):
        """Verify that receiving Bounce/Complaint notifications deactivates subscribers."""
        import json
        # Create subscribers to bounce/complain
        sub_bounce = NewsletterSubscriber.objects.create(email="bounced@example.com", is_active=True)
        sub_complaint = NewsletterSubscriber.objects.create(email="complained@example.com", is_active=True)
        
        url = reverse('ses-verification-webhook')
        
        # 1. Simulate Bounce notification
        bounce_payload = {
            "Type": "Notification",
            "Message": json.dumps({
                "notificationType": "Bounce",
                "bounce": {
                    "bounceType": "Permanent",
                    "bouncedRecipients": [{"emailAddress": "bounced@example.com"}]
                }
            })
        }
        response = self.client.post(
            url,
            bounce_payload,
            format='json',
            HTTP_X_AMZ_SNS_MESSAGE_TYPE='Notification'
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        sub_bounce.refresh_from_db()
        self.assertFalse(sub_bounce.is_active)

        # 2. Simulate Complaint notification
        complaint_payload = {
            "Type": "Notification",
            "Message": json.dumps({
                "notificationType": "Complaint",
                "complaint": {
                    "complainedRecipients": [{"emailAddress": "complained@example.com"}]
                }
            })
        }
        response = self.client.post(
            url,
            complaint_payload,
            format='json',
            HTTP_X_AMZ_SNS_MESSAGE_TYPE='Notification'
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        sub_complaint.refresh_from_db()
        self.assertFalse(sub_complaint.is_active)

    # --- New Tests for CSV Import, Campaigns and Templates ---

    def test_import_csv_success(self):
        """Verify successful CSV import with custom headers and formats."""
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.force_authenticate(user=self.admin_user)
        
        csv_content = (
            "subscriber_id,api_subscription_id,email,tags,status,premium?,created_at\n"
            "sub_123,api_999,new_fan@example.com,concierto;vip,active,true,2026-05-20 14:30:00\n"
            "sub_124,api_1000,another_fan@example.com,tour,inactive,false,2026-05-21 15:00:00\n"
        ).encode('utf-8')
        
        uploaded_file = SimpleUploadedFile('subscribers.csv', csv_content, content_type='text/csv')
        url = reverse('subscriber-import-csv')
        response = self.client.post(url, {'file': uploaded_file}, format='multipart')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("Se procesaron 2 suscriptores con éxito", response.data['message'])
        
        sub1 = NewsletterSubscriber.objects.get(email='new_fan@example.com')
        self.assertEqual(sub1.subscriber_id, 'sub_123')
        self.assertEqual(sub1.api_subscription_id, 'api_999')
        self.assertEqual(sub1.tags, 'concierto;vip')
        self.assertTrue(sub1.is_premium)
        self.assertTrue(sub1.is_active)
        from django.utils import timezone
        import datetime
        expected_dt = timezone.make_aware(datetime.datetime.strptime('2026-05-20 14:30:00', '%Y-%m-%d %H:%M:%S'))
        self.assertEqual(sub1.created_at, expected_dt)
        
        sub2 = NewsletterSubscriber.objects.get(email='another_fan@example.com')
        self.assertEqual(sub2.subscriber_id, 'sub_124')
        self.assertEqual(sub2.api_subscription_id, 'api_1000')
        self.assertEqual(sub2.tags, 'tour')
        self.assertFalse(sub2.is_premium)
        self.assertFalse(sub2.is_active)

    def test_import_csv_alternative_delimiters_and_bom(self):
        """Verify support for semicolon and tab delimiters, and UTF-8 BOM encoding."""
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.force_authenticate(user=self.admin_user)
        
        csv_content = (
            b"\xef\xbb\xbfsubscriber_id;api_subscription_id;email;tags;status;premium?;created_at\n"
            b"sub_777;api_888;semicolon@example.com;tag1;active;yes;2026-05-22\n"
        )
        
        uploaded_file = SimpleUploadedFile('subscribers.csv', csv_content, content_type='text/csv')
        url = reverse('subscriber-import-csv')
        response = self.client.post(url, {'file': uploaded_file}, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        sub = NewsletterSubscriber.objects.get(email='semicolon@example.com')
        self.assertEqual(sub.subscriber_id, 'sub_777')
        self.assertTrue(sub.is_premium)
        
        csv_tab_content = (
            "subscriber_id\tapi_subscription_id\temail\ttags\tstatus\tpremium?\tcreated_at\n"
            "sub_111\tapi_222\ttab@example.com\ttag2\tactive\t1\t2026-05-23T10:00:00Z\n"
        ).encode('utf-8')
        uploaded_tab_file = SimpleUploadedFile('subscribers.csv', csv_tab_content, content_type='text/csv')
        response = self.client.post(url, {'file': uploaded_tab_file}, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        sub_tab = NewsletterSubscriber.objects.get(email='tab@example.com')
        self.assertEqual(sub_tab.subscriber_id, 'sub_111')
        self.assertTrue(sub_tab.is_premium)

    def test_import_csv_upsert_existing_subscriber(self):
        """Verify that importing an existing email merges fields and doesn't duplicate."""
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.force_authenticate(user=self.admin_user)
        
        NewsletterSubscriber.objects.create(
            email='existing@example.com',
            name='Original Name',
            subscriber_id='old_sub',
            is_premium=False,
            is_active=False
        )
        
        csv_content = (
            "email,name,tags,premium?,status,subscriber_id\n"
            "existing@example.com,New Name,new_tag,true,active,new_sub_id\n"
        ).encode('utf-8')
        
        uploaded_file = SimpleUploadedFile('subscribers.csv', csv_content, content_type='text/csv')
        url = reverse('subscriber-import-csv')
        response = self.client.post(url, {'file': uploaded_file}, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        sub = NewsletterSubscriber.objects.get(email='existing@example.com')
        self.assertEqual(sub.name, 'New Name')
        self.assertEqual(sub.subscriber_id, 'new_sub_id')
        self.assertEqual(sub.tags, 'new_tag')
        self.assertTrue(sub.is_premium)
        self.assertTrue(sub.is_active)
        self.assertEqual(NewsletterSubscriber.objects.filter(email='existing@example.com').count(), 1)

    def test_import_csv_missing_email_or_file(self):
        """Verify errors are handled for missing file or rows without email."""
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('subscriber-import-csv')
        
        response = self.client.post(url, {}, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.data)
        
        csv_content = (
            "subscriber_id,email,tags\n"
            "sub_no_email,,tag1\n"
        ).encode('utf-8')
        uploaded_file = SimpleUploadedFile('subscribers.csv', csv_content, content_type='text/csv')
        response = self.client.post(url, {'file': uploaded_file}, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("Se procesaron 0 suscriptores con éxito", response.data['message'])

    def test_campaign_create_by_admin(self):
        """Verify that admins can create an EmailCampaign with background and CTA properties."""
        url = reverse('campaign-list')
        self.client.force_authenticate(user=self.admin_user)
        
        data = {
            'subject': 'Poema de Otoño',
            'poem_text': 'Hojas que caen\nsilenciosamente...',
            'template_type': 'moss',
            'bg_opacity': 0.8,
            'bg_saturation': 120,
            'bg_position': 'top',
            'cta_text': 'Escuchar Set',
            'cta_link': 'https://soundcloud.com/ms-ambar'
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        campaign = EmailCampaign.objects.get(subject='Poema de Otoño')
        self.assertEqual(campaign.template_type, 'moss')
        self.assertEqual(campaign.bg_opacity, 0.8)
        self.assertEqual(campaign.bg_saturation, 120)
        self.assertEqual(campaign.bg_position, 'top')
        self.assertEqual(campaign.cta_text, 'Escuchar Set')
        self.assertEqual(campaign.cta_link, 'https://soundcloud.com/ms-ambar')
        self.assertFalse(campaign.is_sent)

    def test_campaign_permissions_denied_for_regular_user(self):
        """Verify that regular/non-staff users cannot create or list campaigns."""
        url = reverse('campaign-list')
        
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        
        self.client.force_authenticate(user=self.regular_user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_campaign_template_rendering_styles(self):
        """Verify get_campaign_html_template applies correct styles based on choices."""
        from apps.blog.views import get_campaign_html_template
        
        campaign = EmailCampaign.objects.create(
            subject='Noche Cósmica',
            snippet='Exclusiva cósmica de medianoche',
            poem_text='Estrellas fugaces\nen el infinito...',
            template_type='cosmic'
        )
        
        html = get_campaign_html_template(campaign, 'fan@example.com')
        self.assertIn('display: none; font-size: 1px; color: #06070b;', html)
        self.assertIn("Exclusiva cósmica de medianoche", html)
        self.assertIn('#0c0a1a', html)
        self.assertIn('#c084fc', html)
        self.assertIn('Noche Cósmica', html)

    def test_campaign_template_rendering_with_bg_and_cta(self):
        """Verify background gradient blend styles and CTA button are generated when configured."""
        from apps.blog.views import get_campaign_html_template
        from django.core.files.uploadedfile import SimpleUploadedFile
        
        bg_image = SimpleUploadedFile('bg.jpg', b'dummy_img_data', content_type='image/jpeg')
        campaign = EmailCampaign.objects.create(
            subject='Glow Poem',
            poem_text='Bajo la luz del ámbar...',
            template_type='glow',
            bg_image=bg_image,
            bg_opacity=0.6,
            bg_saturation=150,
            bg_position='bottom',
            cta_text='Comprar Boletos',
            cta_link='https://msambar.com/tickets'
        )
        
        html = get_campaign_html_template(campaign, 'fan@example.com')
        self.assertIn('linear-gradient(rgba(26, 19, 12, 0.4), rgba(26, 19, 12, 0.4))', html)
        self.assertIn('filter: saturate(150%)', html)
        self.assertIn('background-position: bottom', html)
        self.assertIn('href="https://msambar.com/tickets"', html)
        self.assertIn('Comprar Boletos', html)

    def test_campaign_template_rendering_custom_typography(self):
        """Verify custom typography choice injects Google Font imports and updates font family."""
        from apps.blog.views import get_campaign_html_template
        
        campaign = EmailCampaign.objects.create(
            subject='Poema Caligráfico',
            poem_text='Tinta en la arena...',
            template_type='minimalist',
            font_family='pinyon'
        )
        
        html = get_campaign_html_template(campaign, 'fan@example.com')
        # Should import Pinyon Script font
        self.assertIn("@import url('https://fonts.googleapis.com/css2?family=Pinyon+Script&display=swap');", html)
        # Should apply the custom font stack to the body
        self.assertIn("font-family: 'Pinyon Script', cursive;", html)

    def test_campaign_responsive_rendering(self):
        """Verify get_campaign_html_template applies responsive styling (media queries and classes)."""
        from apps.blog.views import get_campaign_html_template
        
        custom_styles = {
            'card_max_width_desktop': '760px',
            'card_padding_desktop': '48px',
            'card_padding_tablet': '32px',
            'card_padding_mobile': '20px',
            'title_font_size_desktop': '30px',
            'title_font_size_tablet': '24px',
            'title_font_size_mobile': '20px',
            'body_font_size_desktop': '18px',
            'body_font_size_tablet': '16px',
            'body_font_size_mobile': '15px',
            'body_alignment_desktop': 'justify',
            'body_alignment_tablet': 'left',
            'body_alignment_mobile': 'center',
            'image_width_tablet': '80%',
            'image_width_mobile': '100%',
            'image_align_tablet': 'left',
            'image_align_mobile': 'center',
            'cta_alignment_tablet': 'left',
            'cta_alignment_mobile': 'center',
            
            # New responsive padding/radius styles
            'title_padding_tablet': '10px',
            'title_radius_tablet': '8px',
            'body_padding_tablet': '24px',
            'body_radius_tablet': '12px',
            'footer_padding_tablet': '20px',
            'footer_radius_tablet': '16px',
            
            'title_padding_mobile': '5px',
            'title_radius_mobile': '4px',
            'body_padding_mobile': '12px',
            'body_radius_mobile': '6px',
            'footer_padding_mobile': '10px',
            'footer_radius_mobile': '8px'
        }
        
        campaign = EmailCampaign.objects.create(
            subject='Responsive Test',
            poem_text='Línea de poema...',
            template_type='minimalist',
            custom_styles=custom_styles
        )
        
        html = get_campaign_html_template(campaign, 'fan@example.com')
        
        # Verify desktop inline styles
        self.assertIn('max-width: 760px', html)
        self.assertIn('min-width: 0', html)
        self.assertIn('box-sizing: border-box', html)
        self.assertIn('padding: 48px', html)
        self.assertIn('font-size: 30px', html)
        self.assertIn('font-size: 18px', html)
        self.assertIn('text-align: justify', html)
        
        # Verify Tablet Media Query block
        self.assertIn('@media only screen and (max-width: 768px)', html)
        self.assertIn('.email-card-inner {\n              padding: 32px !important;', html)
        self.assertIn('font-size: 24px !important;', html)
        self.assertIn('font-size: 16px !important;\n              text-align: left !important;', html)
        self.assertIn('.email-cover-wrapper {\n              text-align: left !important;', html)
        self.assertIn('.email-cover-image {\n              width: 80% !important;', html)
        self.assertIn('.email-cta-box {\n              text-align: left !important;', html)
        self.assertIn('.email-title {\n              padding: 10px !important;\n              border-radius: 8px !important;', html)
        self.assertIn('.email-poem-box {\n              padding: 24px !important;\n              border-radius: 12px !important;', html)
        self.assertIn('.email-footer {\n              padding: 20px !important;\n              border-radius: 16px !important;', html)
        
        # Verify Mobile Media Query block
        self.assertIn('@media only screen and (max-width: 480px)', html)
        self.assertIn('.email-card-inner {\n              padding: 20px !important;', html)
        self.assertIn('font-size: 20px !important;', html)
        self.assertIn('font-size: 15px !important;\n              text-align: center !important;', html)
        self.assertIn('.email-cover-wrapper {\n              text-align: center !important;', html)
        self.assertIn('.email-cover-image {\n              width: 100% !important;', html)
        self.assertIn('.email-cta-box {\n              text-align: center !important;', html)
        self.assertIn('.email-title {\n              padding: 5px !important;\n              border-radius: 4px !important;', html)
        self.assertIn('.email-poem-box {\n              padding: 12px !important;\n              border-radius: 6px !important;', html)
        self.assertIn('.email-footer {\n              padding: 10px !important;\n              border-radius: 8px !important;', html)

    def test_campaign_responsive_inline_img_rem_and_contrast_fallback(self):
        """Verify pasted rem font-sizes are stripped, inline images are responsive, and low-contrast titles fall back."""
        from apps.blog.views import get_campaign_html_template

        campaign = EmailCampaign.objects.create(
            subject='Contrast & Inline Img Test',
            email_title='<div style="text-align: justify"><span style="font-size: 0.75rem">Título Legible</span></div>',
            poem_text=(
                '<p style="text-align: justify"><span style="font-size: 0.75rem">Párrafo de prueba.</span></p>'
                '<div data-inline-block="true" style="text-align: center; width: 100%">'
                '<img src="https://example.com/photo.jpg" alt="Foto" style="width: 25%; border-radius: 12px; display: block" />'
                '</div>'
            ),
            template_type='minimalist',
            email_background_color='#F5ECE0',
            card_background_color='#FFFDF8',
            custom_styles={'title_color': '#FFFFFF'},
        )

        html = get_campaign_html_template(campaign, 'fan@example.com')

        self.assertNotIn('0.75rem', html)
        self.assertIn('email-inline-img', html)
        self.assertIn('max-width: 100%', html)
        self.assertIn('height: auto', html)
        self.assertIn('color: #111113', html)
        self.assertNotIn('color: #FFFFFF', html)

    @patch('apps.blog.views.send_failover_email')
    def test_send_campaign_success(self, mock_send_email):
        """Verify sending a campaign triggers dispatch to active subscribers."""
        NewsletterSubscriber.objects.create(email='active1@example.com', is_active=True)
        NewsletterSubscriber.objects.create(email='active2@example.com', is_active=True)
        NewsletterSubscriber.objects.create(email='inactive@example.com', is_active=False)
        
        campaign = EmailCampaign.objects.create(
            subject='Campaña Especial',
            poem_text='Letras sonoras...',
            template_type='minimalist'
        )
        
        url = reverse('campaign-send-campaign', kwargs={'pk': campaign.pk})
        self.client.force_authenticate(user=self.admin_user)
        
        class FakeThread:
            def __init__(self, target, args=(), kwargs=None, daemon=True):
                self.target = target
                self.args = args
                self.kwargs = kwargs or {}
            def start(self):
                self.target(*self.args, **self.kwargs)

        with patch('apps.blog.views.threading.Thread', FakeThread):
            response = self.client.post(url)
            
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        campaign.refresh_from_db()
        self.assertTrue(campaign.is_sent)
        self.assertIsNotNone(campaign.sent_at)
        
        self.assertEqual(mock_send_email.call_count, 2)
        called_emails = [call[0][3][0] for call in mock_send_email.call_args_list]
        self.assertIn('active1@example.com', called_emails)
        self.assertIn('active2@example.com', called_emails)
        self.assertNotIn('inactive@example.com', called_emails)

    def test_send_campaign_already_sent_fails(self):
        """Verify that a campaign cannot be sent twice."""
        campaign = EmailCampaign.objects.create(
            subject='Campaña Antigua',
            poem_text='Ya enviado...',
            is_sent=True
        )
        
        url = reverse('campaign-send-campaign', kwargs={'pk': campaign.pk})
        self.client.force_authenticate(user=self.admin_user)
        
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['error'], 'Esta campaña ya ha sido enviada anteriormente.')

    def test_campaign_template_rendering_custom_sections_and_ctas(self):
        """Verify that get_campaign_html_template correctly renders custom section styles, multiple CTAs, and parses stanzas."""
        from apps.blog.views import get_campaign_html_template

        custom_styles = {
            'sender_name': 'Ms Ambar Especial',
            'title_color': '#ff0000',
            'title_bg_color': '#00ff00',
            'title_padding': '15px',
            'title_radius': '10px',
            'body_color': '#0000ff',
            'body_bg_color': '#f0f0f0',
            'body_padding': '25px',
            'body_radius': '15px',
            'footer_color': '#555555',
            'footer_bg_color': '#cccccc',
            'footer_padding': '10px',
            'footer_radius': '5px'
        }

        ctas = [
            {
                'text': 'CTA 1',
                'link': 'https://link1.com',
                'bg_color': '#ff0055',
                'text_color': '#ffffff',
                'radius': '6px',
                'border_width': '2px',
                'border_color': '#000000',
                'shadow_style': 'glow',
                'padding_size': 'large',
                'is_full_width': True
            },
            {
                'text': 'CTA 2',
                'bg_color': '#00ff55',
                'text_color': '#000000',
                'radius': '10px'
            }
        ]

        campaign = EmailCampaign.objects.create(
            subject='Poema de Prueba Estilos',
            poem_text='Estrofa uno linea uno\nEstrofa uno linea dos\n\nEstrofa dos linea uno\nEstrofa dos linea dos',
            template_type='minimalist',
            custom_styles=custom_styles,
            ctas=ctas
        )

        html = get_campaign_html_template(campaign, 'test@example.com')

        # Check sender name
        self.assertIn('Ms Ambar Especial', html)

        # Check section styling integration
        self.assertIn('#ff0000', html) # title_color
        self.assertIn('#00ff00', html) # title_bg_color
        self.assertIn('#0000ff', html) # body_color
        self.assertIn('#f0f0f0', html) # body_bg_color
        self.assertIn('#555555', html) # footer_color
        self.assertIn('#cccccc', html) # footer_bg_color

        # Check CTA rendering
        self.assertIn('href="https://link1.com"', html)
        self.assertIn('CTA 1', html)
        self.assertIn('background-color: #ff0055', html)
        self.assertIn('color: #ffffff', html)
        self.assertIn('border-radius: 6px', html)
        self.assertIn('border: 2px solid #000000', html)
        self.assertIn('display: block', html) # is_full_width: True

        self.assertIn('href="#"', html)
        self.assertIn('CTA 2', html)
        self.assertIn('background-color: #00ff55', html)
        self.assertIn('color: #000000', html)
        self.assertIn('border-radius: 10px', html)

        # Check poetry stanza parser output
        self.assertIn("Estrofa uno linea uno<br/>Estrofa uno linea dos", html)
        self.assertIn("Estrofa dos linea uno<br/>Estrofa dos linea dos", html)

    def test_campaign_media_urls_absolute_resolution(self):
        """Verify get_campaign_html_template correctly handles relative and absolute media urls with dynamic base_url."""
        from apps.blog.views import get_campaign_html_template
        
        custom_styles = {
            'title_bg_image': '/media/templates/title-bg.jpg',
            'body_bg_image': 'http://localhost:8000/media/uploads/body-bg.png',
            'footer_bg_image': 'media/templates/footer-bg.gif'
        }
        
        campaign = EmailCampaign.objects.create(
            subject='Dynamic URLs test',
            poem_text='<p>Ver <a href="/media/docs/file.pdf">documento</a> y la imagen <img src="http://oldhost:8000/media/uploads/img.png" style="background-image: url(\'/media/styles/bg.png\');">.</p>',
            template_type='minimalist',
            custom_styles=custom_styles
        )
        
        # Call with custom base_url
        html = get_campaign_html_template(campaign, 'fan@example.com', base_url='http://dynamic-host:3080')
        
        # Verify relative title_bg_image is resolved with base_url
        self.assertIn("background-image: url('http://dynamic-host:3080/media/templates/title-bg.jpg')", html)
        
        # Verify absolute body_bg_image is resolved with base_url
        self.assertIn("background-image: url('http://dynamic-host:3080/media/uploads/body-bg.png')", html)
        
        # Verify relative footer_bg_image without leading slash is resolved with base_url
        self.assertIn("background-image: url('http://dynamic-host:3080/media/templates/footer-bg.gif')", html)
        
        # Verify rich text a href is resolved with base_url
        self.assertIn('href="http://dynamic-host:3080/media/docs/file.pdf"', html)
        
        # Verify rich text img src is resolved with base_url
        self.assertIn('src="http://dynamic-host:3080/media/uploads/img.png"', html)
        
        # Verify rich text background-image: url() is resolved with base_url
        self.assertIn("background-image: url('http://dynamic-host:3080/media/styles/bg.png')", html)

    def test_marketing_list_creation_on_event_save(self):
        """Verify that saving an Event automatically creates its associated MarketingList."""
        from apps.tickets.models import Event
        import datetime
        from django.utils import timezone
        
        event = Event.objects.create(
            title="Concierto Íntimo de Otoño",
            artist="Ms Ambar",
            date=timezone.now() + datetime.timedelta(days=10),
            venue_name="Foro Hilvana",
            venue_address="Av. México 123",
            is_active=True
        )
        
        # Check that MarketingList was created and linked
        self.assertTrue(hasattr(event, 'marketing_list'))
        self.assertIsNotNone(event.marketing_list)
        self.assertEqual(event.marketing_list.name, f"Compradores - {event.title}")
        self.assertEqual(event.marketing_list.slug, f"compradores-concierto-intimo-de-otono-{event.id}")

    def test_add_buyer_to_marketing_list(self):
        """Verify utility adds subscriber to event marketing list dynamically."""
        from apps.tickets.models import Event
        from apps.blog.utils import add_buyer_to_event_marketing_list
        from apps.blog.models import MarketingList, NewsletterSubscriber
        import datetime
        from django.utils import timezone
        
        event = Event.objects.create(
            title="Concierto de Metal",
            artist="Ms Ambar",
            date=timezone.now() + datetime.timedelta(days=10),
            venue_name="Foro Hilvana",
            venue_address="Av. México 123",
            is_active=True
        )
        
        email = "buyer_rock@example.com"
        add_buyer_to_event_marketing_list(email, event)
        
        # Verify subscriber exists
        subscriber = NewsletterSubscriber.objects.get(email=email)
        self.assertTrue(subscriber.is_active)
        
        # Verify subscriber is in list
        marketing_list = MarketingList.objects.get(event=event)
        self.assertIn(subscriber, marketing_list.subscribers.all())

    @patch('apps.blog.views.send_failover_email')
    def test_campaign_send_segmentation(self, mock_send_email):
        """Verify sending a campaign with a marketing list targets only its subscribers."""
        from apps.blog.models import MarketingList, NewsletterSubscriber, EmailCampaign
        from apps.blog.views import send_campaign_emails
        from apps.tickets.models import Event
        import datetime
        from django.utils import timezone
        
        # Create subscribers
        sub1 = NewsletterSubscriber.objects.create(email='target1@example.com', is_active=True)
        sub2 = NewsletterSubscriber.objects.create(email='target2@example.com', is_active=True)
        sub3 = NewsletterSubscriber.objects.create(email='not_target@example.com', is_active=True)
        
        event = Event.objects.create(
            title="Tour Acústico",
            artist="Ms Ambar",
            date=timezone.now() + datetime.timedelta(days=10),
            venue_name="Foro Hilvana",
            venue_address="Av. México 123",
            is_active=True
        )
        
        # MarketingList is automatically created. Add sub1 and sub2
        m_list = event.marketing_list
        m_list.subscribers.add(sub1, sub2)
        
        campaign = EmailCampaign.objects.create(
            subject='Segmented Campaign',
            poem_text='Letras privadas...',
            template_type='minimalist',
            marketing_list=m_list
        )
        
        send_campaign_emails(campaign)
        
        campaign.refresh_from_db()
        self.assertTrue(campaign.is_sent)
        
        # Should call send_failover_email only for sub1 and sub2
        self.assertEqual(mock_send_email.call_count, 2)
        called_emails = [call[0][3][0] for call in mock_send_email.call_args_list]
        self.assertIn('target1@example.com', called_emails)
        self.assertIn('target2@example.com', called_emails)
        self.assertNotIn('not_target@example.com', called_emails)

    def test_import_csv_to_specific_marketing_list(self):
        """Verify importing a CSV with a marketing_list_id associates imported subscribers to that list."""
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.blog.models import MarketingList, NewsletterSubscriber
        
        self.client.force_authenticate(user=self.admin_user)
        
        # Create marketing list
        marketing_list = MarketingList.objects.create(name="Lista Especial CSV", slug="lista-especial-csv")
        
        csv_content = (
            "email,name,status\n"
            "csv_import_1@example.com,Importado Uno,active\n"
            "csv_import_2@example.com,Importado Dos,active\n"
        ).encode('utf-8')
        
        uploaded_file = SimpleUploadedFile('subscribers.csv', csv_content, content_type='text/csv')
        url = reverse('subscriber-import-csv')
        
        response = self.client.post(
            url,
            {
                'file': uploaded_file,
                'marketing_list_id': marketing_list.id
            },
            format='multipart'
        )
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("Se procesaron 2 suscriptores con éxito", response.data['message'])
        
        # Verify subscribers are associated with the marketing list
        sub1 = NewsletterSubscriber.objects.get(email='csv_import_1@example.com')
        sub2 = NewsletterSubscriber.objects.get(email='csv_import_2@example.com')
        
        self.assertIn(sub1, marketing_list.subscribers.all())
        self.assertIn(sub2, marketing_list.subscribers.all())

    def test_subscriber_list_search_and_pagination_filtering(self):
        """Verify subscribers endpoint supports search, list, active, and page size parameters."""
        NewsletterSubscriber.objects.create(email="alpha@example.com", name="Alpha User", is_active=True)
        NewsletterSubscriber.objects.create(email="beta@example.com", name="Beta User", is_active=False)

        url = reverse('subscriber-list')
        self.client.force_authenticate(user=self.admin_user)

        # Test search
        res = self.client.get(f"{url}?search=alpha")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        results = res.data.get('results', res.data)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['email'], "alpha@example.com")

        # Test active status filter
        res_active = self.client.get(f"{url}?is_active=false")
        self.assertEqual(res_active.status_code, status.HTTP_200_OK)
        results_active = res_active.data.get('results', res_active.data)
        self.assertEqual(len(results_active), 1)
        self.assertEqual(results_active[0]['email'], "beta@example.com")


from django.core.management import call_command
from io import StringIO
import os
from apps.tickets.models import Ticket, Event, Theater, Seat

class SpamBotPurgeCommandTests(APITestCase):
    def setUp(self):
        # Create staff user
        self.staff_user = User.objects.create_user(
            email='staff_user@msambar.com',
            username='staff_user',
            password='password123',
            is_staff=True
        )

        # Create Theater, Event & Ticket for a buyer
        self.theater = Theater.objects.create(name="Teatro Principal")
        self.seat = Seat.objects.create(theater=self.theater, section="VIP", row="A", number=1, base_price=1000)
        self.event = Event.objects.create(title="Concierto Ámbar", theater=self.theater, date="2026-10-01 20:00:00+00:00")
        self.ticket = Ticket.objects.create(
            event=self.event,
            seat=self.seat,
            user_email="juan.perez@gmail.com",
            status="paid"
        )

        # Create Spam / Bot subscribers
        self.bot_dot = NewsletterSubscriber.objects.create(email="a.b.c.d.e@gmail.com")
        self.bot_sms = NewsletterSubscriber.objects.create(email="alert@txt.att.net")
        self.bot_regex = NewsletterSubscriber.objects.create(email="a.b.c.d.test@domain.com")
        self.bot_scraped = NewsletterSubscriber.objects.create(email="bot@xwf.google.com")
        self.bot_tld = NewsletterSubscriber.objects.create(email="spammer@domain.xyz")

        # Create Legitimate / Protected subscribers
        self.sub_legit = NewsletterSubscriber.objects.create(email="legit_fan@example.com")
        self.sub_buyer_tag = NewsletterSubscriber.objects.create(email="buyer_tag@example.com", tags="comprador")
        self.sub_gmail_alias = NewsletterSubscriber.objects.create(email="j.u.a.n.p.e.r.e.z+promo@gmail.com")
        self.sub_staff = NewsletterSubscriber.objects.create(email="staff_user@msambar.com")

    def test_purge_spam_bots_dry_run(self):
        """Verify dry-run mode identifies spam without deleting database records."""
        out = StringIO()
        call_command('purge_spam_bots', '--dry-run', stdout=out)
        output = out.getvalue()

        self.assertIn("DRY RUN", output)
        self.assertIn("Spam/Bots identificados: 5", output)
        self.assertIn("Registros eliminados: 0", output)

        # Verify all 9 subscribers still exist
        self.assertEqual(NewsletterSubscriber.objects.count(), 9)

    def test_purge_spam_bots_execution_and_exclusions(self):
        """Verify real execution deletes spam records while preserving buyers, staff, and Gmail aliases."""
        out = StringIO()
        call_command('purge_spam_bots', stdout=out)
        output = out.getvalue()

        self.assertIn("REAL EXECUTION", output)
        self.assertIn("Registros eliminados de la BD: 5", output)

        # Verify remaining count = 4
        self.assertEqual(NewsletterSubscriber.objects.count(), 4)

        # Verify spam bots were deleted
        self.assertFalse(NewsletterSubscriber.objects.filter(email="a.b.c.d.e@gmail.com").exists())
        self.assertFalse(NewsletterSubscriber.objects.filter(email="alert@txt.att.net").exists())
        self.assertFalse(NewsletterSubscriber.objects.filter(email="a.b.c.d.test@domain.com").exists())
        self.assertFalse(NewsletterSubscriber.objects.filter(email="bot@xwf.google.com").exists())
        self.assertFalse(NewsletterSubscriber.objects.filter(email="spammer@domain.xyz").exists())

        # Verify protected subscribers remain
        self.assertTrue(NewsletterSubscriber.objects.filter(email="legit_fan@example.com").exists())
        self.assertTrue(NewsletterSubscriber.objects.filter(email="buyer_tag@example.com").exists())
        self.assertTrue(NewsletterSubscriber.objects.filter(email="j.u.a.n.p.e.r.e.z+promo@gmail.com").exists())
        self.assertTrue(NewsletterSubscriber.objects.filter(email="staff_user@msambar.com").exists())

        # Verify audit log was written
        log_path = os.path.join(os.getcwd(), 'logs', 'purge_bots.log')
        self.assertTrue(os.path.exists(log_path))


class WaterFallCircuitBreakerTests(APITestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        from apps.blog.utils import _get_today_utc_date
        from apps.blog.models import DailyEmailQuotaCounter
        DailyEmailQuotaCounter.objects.filter(provider='brevo', date=_get_today_utc_date()).delete()

    @patch('apps.blog.utils.EmailMultiAlternatives.send')
    @patch('apps.blog.utils.get_connection')
    def test_waterfall_batch_350_emails(self, mock_get_connection, mock_send):
        """Simulate sending 350 emails: 300 via Brevo, 50 routed to SES."""
        from apps.blog.utils import send_mail_waterfall, get_brevo_sent_count
        from django.test import override_settings

        mock_get_connection.return_value = "dummy_conn"
        mock_send.return_value = 1

        recipients = [f"user{i}@example.com" for i in range(350)]

        with override_settings(
            BREVO_EMAIL_HOST_USER='brevo_user',
            BREVO_EMAIL_HOST_PASSWORD='brevo_password',
            SES_EMAIL_HOST_USER='ses_user',
            SES_EMAIL_HOST_PASSWORD='ses_password'
        ):
            send_mail_waterfall(
                subject="Batch 350 Test",
                html_content="<p>Test</p>",
                text_content="Test",
                recipient_list=recipients
            )

        self.assertEqual(get_brevo_sent_count(), 300)
        self.assertEqual(mock_send.call_count, 350)

    @patch('apps.blog.utils.EmailMultiAlternatives.send')
    @patch('apps.blog.utils.get_connection')
    def test_waterfall_second_send_100_emails(self, mock_get_connection, mock_send):
        """Simulate second send on the same day of 100 emails: 0 via Brevo, 100 routed directly to SES."""
        from apps.blog.utils import send_mail_waterfall, get_brevo_sent_count, reserve_brevo_quota
        from django.test import override_settings

        mock_get_connection.return_value = "dummy_conn"
        mock_send.return_value = 1

        reserve_brevo_quota(300)
        self.assertEqual(get_brevo_sent_count(), 300)

        recipients = [f"second_batch_{i}@example.com" for i in range(100)]

        with override_settings(
            BREVO_EMAIL_HOST_USER='brevo_user',
            BREVO_EMAIL_HOST_PASSWORD='brevo_password',
            SES_EMAIL_HOST_USER='ses_user',
            SES_EMAIL_HOST_PASSWORD='ses_password'
        ):
            send_mail_waterfall(
                subject="Second Batch 100 Test",
                html_content="<p>Test</p>",
                text_content="Test",
                recipient_list=recipients
            )

        self.assertEqual(get_brevo_sent_count(), 300)
        self.assertEqual(mock_send.call_count, 100)

    def test_brevo_webhook_quota_reconciliation(self):
        """Verify Brevo webhook with blocked event forces local quota to 300."""
        from apps.blog.utils import get_brevo_sent_count
        url = reverse('brevo-webhook-root')
        payload = {
            "event": "blocked",
            "email": "blocked_user@example.com",
            "reason": "daily quota exceeded"
        }
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(get_brevo_sent_count(), 300)


class EmailCampaignSecurityAndBackgroundTests(TestCase):
    def test_sanitize_email_html_strips_xss(self):
        from apps.blog.email_security import sanitize_email_html
        dirty = '<p onclick="alert(1)">Hola</p><script>alert(2)</script><a href="javascript:evil()">Click</a><img src="https://cdn.example.com/a.jpg" onerror="steal()" />'
        clean = sanitize_email_html(dirty)
        self.assertNotIn('<script', clean)
        self.assertNotIn('onclick', clean)
        self.assertNotIn('onerror', clean)
        self.assertNotIn('javascript:', clean)
        self.assertIn('<p>Hola</p>', clean)
        self.assertIn('https://cdn.example.com/a.jpg', clean)

    def test_serializer_rejects_invalid_hex_and_malformed_json(self):
        from apps.blog.serializers import EmailCampaignSerializer
        bad_hex = EmailCampaignSerializer(data={
            'subject': 'Test',
            'poem_text': '<p>Hola</p>',
            'email_background_color': 'red; background: url(evil)',
        })
        self.assertFalse(bad_hex.is_valid())
        self.assertIn('email_background_color', bad_hex.errors)

        bad_json = EmailCampaignSerializer(data={
            'subject': 'Test',
            'poem_text': '<p>Hola</p>',
            'custom_styles': '{broken-json',
        })
        self.assertFalse(bad_json.is_valid())
        self.assertIn('custom_styles', bad_json.errors)

    def test_compiled_html_includes_independent_bg_and_light_contrast_defaults(self):
        from apps.blog.models import EmailCampaign
        from apps.blog.views import get_campaign_html_template
        campaign = EmailCampaign.objects.create(
            subject='Edición Marfil',
            poem_text='<p>Verso de prueba</p>',
            template_type='minimalist',
            email_background_color='#FAF7F2',
            card_background_color='#FFFFFF',
        )
        html = get_campaign_html_template(campaign, 'lector@example.com', base_url='https://msambar.com')
        self.assertIn('bgcolor="#FAF7F2"', html)
        self.assertIn('background-color: #FAF7F2', html)
        self.assertIn('bgcolor="#FFFFFF"', html)
        self.assertIn('background-color: #FFFFFF', html)
        # Light card background automatically switches ink to dark for readability
        self.assertIn('color: #1A1A1E', html)








