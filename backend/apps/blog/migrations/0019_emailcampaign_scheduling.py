import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def populate_scheduling_defaults(apps, schema_editor):
    EmailCampaign = apps.get_model('blog', 'EmailCampaign')
    for camp in EmailCampaign.objects.all().iterator():
        camp.idempotency_key = uuid.uuid4()
        camp.status = 'SENT' if camp.is_sent else 'DRAFT'
        camp.save(update_fields=['idempotency_key', 'status'])


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('blog', '0018_emailcampaign_background_colors'),
    ]

    operations = [
        migrations.AddField(
            model_name='emailcampaign',
            name='attempt_count',
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='emailcampaign',
            name='created_by',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='created_email_campaigns',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name='emailcampaign',
            name='idempotency_key',
            field=models.UUIDField(default=uuid.uuid4, null=True),
        ),
        migrations.AddField(
            model_name='emailcampaign',
            name='last_error',
            field=models.TextField(blank=True, default=''),
        ),
        migrations.AddField(
            model_name='emailcampaign',
            name='locked_by',
            field=models.CharField(blank=True, default='', max_length=128),
        ),
        migrations.AddField(
            model_name='emailcampaign',
            name='max_attempts',
            field=models.PositiveIntegerField(default=3),
        ),
        migrations.AddField(
            model_name='emailcampaign',
            name='next_retry_at',
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
        migrations.AddField(
            model_name='emailcampaign',
            name='processing_started_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='emailcampaign',
            name='scheduled_at',
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
        migrations.AddField(
            model_name='emailcampaign',
            name='scheduled_timezone',
            field=models.CharField(blank=True, default='America/Mexico_City', max_length=64),
        ),
        migrations.AddField(
            model_name='emailcampaign',
            name='status',
            field=models.CharField(
                choices=[
                    ('DRAFT', 'Borrador'),
                    ('SCHEDULED', 'Programado'),
                    ('PROCESSING', 'Procesando'),
                    ('SENT', 'Enviado'),
                    ('FAILED', 'Fallido'),
                    ('CANCELLED', 'Cancelado'),
                ],
                db_index=True,
                default='DRAFT',
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='emailcampaign',
            name='updated_by',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='updated_email_campaigns',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RunPython(populate_scheduling_defaults, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='emailcampaign',
            name='idempotency_key',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
        migrations.AddIndex(
            model_name='emailcampaign',
            index=models.Index(fields=['status', 'scheduled_at'], name='blog_camp_status_sched_idx'),
        ),
        migrations.AddIndex(
            model_name='emailcampaign',
            index=models.Index(fields=['status', 'next_retry_at'], name='blog_camp_status_retry_idx'),
        ),
        migrations.CreateModel(
            name='EmailCampaignRecipientLog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('email', models.EmailField(max_length=254)),
                ('status', models.CharField(default='SENT', max_length=20)),
                ('sent_at', models.DateTimeField(auto_now_add=True)),
                (
                    'campaign',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='recipient_logs',
                        to='blog.emailcampaign',
                    ),
                ),
            ],
            options={
                'unique_together': {('campaign', 'email')},
            },
        ),
        migrations.AddIndex(
            model_name='emailcampaignrecipientlog',
            index=models.Index(fields=['campaign', 'status'], name='blog_rcpt_camp_status_idx'),
        ),
    ]
