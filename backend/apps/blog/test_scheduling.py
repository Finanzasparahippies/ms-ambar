import datetime
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.blog.models import EmailCampaign, EmailCampaignRecipientLog, NewsletterSubscriber
from apps.blog.scheduling import (
    claim_due_campaigns,
    dispatch_due_scheduled_emails,
    recover_stale_processing_campaigns,
)

User = get_user_model()


class EmailCampaignSchedulingTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            email='admin_sched@example.com',
            username='admin_sched',
            password='adminpassword',
        )
        self.regular_user = User.objects.create_user(
            email='user_sched@example.com',
            username='user_sched',
            password='userpassword',
        )
        self.client = APIClient()
        self.sub1 = NewsletterSubscriber.objects.create(email='sub1@example.com', is_active=True)
        self.sub2 = NewsletterSubscriber.objects.create(email='sub2@example.com', is_active=True)
        self.campaign = EmailCampaign.objects.create(
            subject='Carta Programada',
            poem_text='<p>Versos bajo la luna</p>',
            template_type='minimalist',
        )

    def test_rbac_requires_admin_for_schedule_actions(self):
        future_iso = (timezone.now() + datetime.timedelta(hours=2)).isoformat()
        # Unauthenticated
        res = self.client.post(f'/api/blog/campaigns/{self.campaign.id}/schedule/', {
            'scheduled_at': future_iso,
            'scheduled_timezone': 'America/Mexico_City',
        }, format='json')
        self.assertIn(res.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

        # Non-staff user
        self.client.force_authenticate(user=self.regular_user)
        res = self.client.post(f'/api/blog/campaigns/{self.campaign.id}/schedule/', {
            'scheduled_at': future_iso,
            'scheduled_timezone': 'America/Mexico_City',
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_schedule_rejects_past_date_and_invalid_timezone(self):
        self.client.force_authenticate(user=self.admin_user)

        past_iso = (timezone.now() - datetime.timedelta(minutes=5)).isoformat()
        res_past = self.client.post(f'/api/blog/campaigns/{self.campaign.id}/schedule/', {
            'scheduled_at': past_iso,
            'scheduled_timezone': 'America/Mexico_City',
        }, format='json')
        self.assertEqual(res_past.status_code, status.HTTP_400_BAD_REQUEST)

        future_iso = (timezone.now() + datetime.timedelta(hours=1)).isoformat()
        res_tz = self.client.post(f'/api/blog/campaigns/{self.campaign.id}/schedule/', {
            'scheduled_at': future_iso,
            'scheduled_timezone': 'Mars/Olympus_Mons',
        }, format='json')
        self.assertEqual(res_tz.status_code, status.HTTP_400_BAD_REQUEST)

    def test_schedule_reschedule_cancel_and_409_conflicts(self):
        self.client.force_authenticate(user=self.admin_user)
        future_1 = (timezone.now() + datetime.timedelta(hours=2)).isoformat()
        future_2 = (timezone.now() + datetime.timedelta(hours=5)).isoformat()

        # Schedule
        res = self.client.post(f'/api/blog/campaigns/{self.campaign.id}/schedule/', {
            'scheduled_at': future_1,
            'scheduled_timezone': 'America/Hermosillo',
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.status, EmailCampaign.STATUS_SCHEDULED)
        self.assertEqual(self.campaign.scheduled_timezone, 'America/Hermosillo')

        # Reschedule while SCHEDULED
        res_r = self.client.patch(f'/api/blog/campaigns/{self.campaign.id}/reschedule/', {
            'scheduled_at': future_2,
            'scheduled_timezone': 'America/Mexico_City',
        }, format='json')
        self.assertEqual(res_r.status_code, status.HTTP_200_OK)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.scheduled_timezone, 'America/Mexico_City')

        # Cancel while SCHEDULED -> reverts to DRAFT
        res_c = self.client.post(f'/api/blog/campaigns/{self.campaign.id}/cancel-schedule/', {}, format='json')
        self.assertEqual(res_c.status_code, status.HTTP_200_OK)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.status, EmailCampaign.STATUS_DRAFT)
        self.assertIsNone(self.campaign.scheduled_at)

        # 409 Conflict when PROCESSING or SENT
        self.campaign.status = EmailCampaign.STATUS_PROCESSING
        self.campaign.save(update_fields=['status'])
        res_conflict = self.client.post(f'/api/blog/campaigns/{self.campaign.id}/cancel-schedule/', {}, format='json')
        self.assertEqual(res_conflict.status_code, status.HTTP_409_CONFLICT)

        res_resched_conflict = self.client.patch(f'/api/blog/campaigns/{self.campaign.id}/reschedule/', {
            'scheduled_at': future_2,
        }, format='json')
        self.assertEqual(res_resched_conflict.status_code, status.HTTP_409_CONFLICT)

    @patch('apps.blog.scheduling.send_failover_email')
    def test_dispatcher_ignores_future_processes_due_once_and_no_double_send(self, mock_send):
        # Future campaign should not be touched
        future_camp = EmailCampaign.objects.create(
            subject='Futura',
            poem_text='<p>Mañana</p>',
            status=EmailCampaign.STATUS_SCHEDULED,
            scheduled_at=timezone.now() + datetime.timedelta(hours=3),
        )
        # Due campaign
        self.campaign.status = EmailCampaign.STATUS_SCHEDULED
        self.campaign.scheduled_at = timezone.now() - datetime.timedelta(seconds=30)
        self.campaign.save(update_fields=['status', 'scheduled_at'])

        # First run claims and sends once to 2 subscribers
        summary_1 = dispatch_due_scheduled_emails(base_url='https://msambar.com')
        self.assertEqual(summary_1['claimed'], 1)
        self.assertEqual(summary_1['sent'], 1)
        self.assertEqual(mock_send.call_count, 2)

        self.campaign.refresh_from_db()
        future_camp.refresh_from_db()
        self.assertEqual(self.campaign.status, EmailCampaign.STATUS_SENT)
        self.assertTrue(self.campaign.is_sent)
        self.assertEqual(future_camp.status, EmailCampaign.STATUS_SCHEDULED)
        self.assertEqual(EmailCampaignRecipientLog.objects.filter(campaign=self.campaign, status='SENT').count(), 2)

        # Second run finds 0 due jobs and does NOT double-send
        summary_2 = dispatch_due_scheduled_emails(base_url='https://msambar.com')
        self.assertEqual(summary_2['claimed'], 0)
        self.assertEqual(mock_send.call_count, 2)

    @patch('apps.blog.scheduling.send_failover_email')
    def test_concurrent_claim_prevents_double_claim(self, mock_send):
        self.campaign.status = EmailCampaign.STATUS_SCHEDULED
        self.campaign.scheduled_at = timezone.now() - datetime.timedelta(seconds=10)
        self.campaign.save(update_fields=['status', 'scheduled_at'])

        claimed_worker_a = claim_due_campaigns(worker_id='worker-a')
        claimed_worker_b = claim_due_campaigns(worker_id='worker-b')
        self.assertEqual(claimed_worker_a, [self.campaign.id])
        self.assertEqual(claimed_worker_b, [])

    @patch('apps.blog.scheduling.send_failover_email', side_effect=TimeoutError('SMTP timeout password=supersecret'))
    def test_transient_retry_and_max_attempts_failed_with_scrubbed_error(self, mock_send):
        self.campaign.status = EmailCampaign.STATUS_SCHEDULED
        self.campaign.scheduled_at = timezone.now() - datetime.timedelta(seconds=10)
        self.campaign.max_attempts = 2
        self.campaign.save(update_fields=['status', 'scheduled_at', 'max_attempts'])

        # Attempt 1 -> transient retry
        summary_1 = dispatch_due_scheduled_emails(base_url='https://msambar.com')
        self.assertEqual(summary_1['retried'], 1)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.status, EmailCampaign.STATUS_SCHEDULED)
        self.assertEqual(self.campaign.attempt_count, 1)
        self.assertIsNotNone(self.campaign.next_retry_at)
        self.assertNotIn('supersecret', self.campaign.last_error)
        self.assertIn('[REDACTED]', self.campaign.last_error)

        # Force retry due now -> Attempt 2 reaches max_attempts -> FAILED
        self.campaign.next_retry_at = timezone.now() - datetime.timedelta(seconds=5)
        self.campaign.save(update_fields=['next_retry_at'])
        summary_2 = dispatch_due_scheduled_emails(base_url='https://msambar.com')
        self.assertEqual(summary_2['failed'], 1)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.status, EmailCampaign.STATUS_FAILED)
        self.assertEqual(self.campaign.attempt_count, 2)

    def test_stale_lock_recovery_requeues_orphaned_processing_campaign(self):
        self.campaign.status = EmailCampaign.STATUS_PROCESSING
        self.campaign.processing_started_at = timezone.now() - datetime.timedelta(minutes=20)
        self.campaign.attempt_count = 1
        self.campaign.max_attempts = 3
        self.campaign.locked_by = 'dead-worker'
        self.campaign.save()

        recovered = recover_stale_processing_campaigns(stale_lock_minutes=15)
        self.assertEqual(recovered, 1)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.status, EmailCampaign.STATUS_SCHEDULED)
        self.assertEqual(self.campaign.locked_by, '')
