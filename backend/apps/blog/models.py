import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=255, unique=True, blank=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name_plural = "Categories"

class Post(models.Model):
    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True, blank=True)
    content = models.TextField()
    image = models.ImageField(upload_to='blog/', null=True, blank=True)
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, related_name='posts')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_published = models.BooleanField(default=True)
    is_notified = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title

from django.utils import timezone

class NewsletterSubscriber(models.Model):
    name = models.CharField(max_length=255, blank=True, default='')
    email = models.EmailField(unique=True)
    subscriber_id = models.CharField(max_length=255, blank=True, null=True)
    api_subscription_id = models.CharField(max_length=255, blank=True, null=True)
    tags = models.TextField(blank=True, default='')
    is_premium = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.email

class MarketingList(models.Model):
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default='')
    slug = models.SlugField(max_length=255, unique=True, blank=True)
    # Evitar importación circular usando la cadena de app y modelo
    event = models.OneToOneField('tickets.Event', on_delete=models.SET_NULL, null=True, blank=True, related_name='marketing_list')
    subscribers = models.ManyToManyField(NewsletterSubscriber, related_name='marketing_lists', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

class SESIdentityVerification(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending DNS Setup'),
        ('verified', 'Verified / Active'),
        ('failed', 'Verification Failed'),
    ]

    domain = models.CharField(max_length=255, default="msambar.com", unique=True)
    verification_status = models.CharField(max_length=50, choices=STATUS_CHOICES, default='pending')
    
    # Easy DKIM tokens generated from AWS SES
    dkim_token_1 = models.CharField(max_length=255, blank=True, help_text="CNAME Token 1 Name/Value")
    dkim_token_2 = models.CharField(max_length=255, blank=True, help_text="CNAME Token 2 Name/Value")
    dkim_token_3 = models.CharField(max_length=255, blank=True, help_text="CNAME Token 3 Name/Value")
    
    # SPF/MX custom MAIL FROM configuration
    mail_from_domain = models.CharField(max_length=255, default="mail.msambar.com")
    mail_from_mx_target = models.CharField(max_length=255, default="feedback-smtp.us-east-1.amazonses.com")
    spf_record_value = models.CharField(max_length=255, default="v=spf1 include:amazonses.com ~all")
    
    # DMARC Alignment configuration
    dmarc_record_value = models.CharField(max_length=255, default="v=DMARC1; p=none; rua=mailto:dmarc-reports@msambar.com")
    
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.domain} ({self.get_verification_status_display()})"


class EmailCampaign(models.Model):
    STATUS_DRAFT = 'DRAFT'
    STATUS_SCHEDULED = 'SCHEDULED'
    STATUS_PROCESSING = 'PROCESSING'
    STATUS_SENT = 'SENT'
    STATUS_FAILED = 'FAILED'
    STATUS_CANCELLED = 'CANCELLED'

    STATUS_CHOICES = [
        (STATUS_DRAFT, 'Borrador'),
        (STATUS_SCHEDULED, 'Programado'),
        (STATUS_PROCESSING, 'Procesando'),
        (STATUS_SENT, 'Enviado'),
        (STATUS_FAILED, 'Fallido'),
        (STATUS_CANCELLED, 'Cancelado'),
    ]

    TEMPLATE_CHOICES = [
        ('minimalist', 'Minimalist Carbon'),
        ('moss', 'Moss Green'),
        ('cosmic', 'Cosmic Night'),
        ('glow', 'Amber Glow'),
        ('mist', 'Mystic Mist'),
    ]

    marketing_list = models.ForeignKey(MarketingList, on_delete=models.SET_NULL, null=True, blank=True, related_name='campaigns')
    subject = models.CharField(max_length=255)
    poem_text = models.TextField()
    template_type = models.CharField(max_length=50, choices=TEMPLATE_CHOICES, default='minimalist')
    image = models.ImageField(upload_to='campaigns/', null=True, blank=True)
    
    # Advanced background settings
    bg_image = models.ImageField(upload_to='campaign_bg/', null=True, blank=True)
    bg_opacity = models.FloatField(default=1.0)
    bg_saturation = models.IntegerField(default=100)
    bg_position = models.CharField(max_length=50, default='center')
    
    # Customizable CTA Button settings
    cta_text = models.CharField(max_length=100, blank=True, default='')
    cta_link = models.URLField(blank=True, default='')
    
    # New JSONFields for customization
    image_style = models.JSONField(default=dict, blank=True)
    ctas = models.JSONField(default=list, blank=True)
    custom_styles = models.JSONField(default=dict, blank=True)
    
    # Premium Typography settings
    font_family = models.CharField(max_length=100, default='serif')
    title_font_family = models.CharField(max_length=100, default='serif')
    footer_font_family = models.CharField(max_length=100, default='serif')

    # Custom Email Title, Snippet and Footer
    email_title = models.TextField(blank=True, default='')
    snippet = models.TextField(blank=True, default='', help_text="Texto de previsualización (snippet/preheader) para clientes de correo.")
    footer_text = models.TextField(blank=True, default='')

    # Theme-Decoupled Independent Email Background Colors
    email_background_color = models.CharField(
        max_length=7,
        blank=True,
        default='',
        help_text="Color HEX independiente para el lienzo exterior del correo (ej. #0A0A0A)"
    )
    card_background_color = models.CharField(
        max_length=7,
        blank=True,
        default='',
        help_text="Color HEX independiente para el contenedor principal del correo (ej. #FFFFFF)"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    is_sent = models.BooleanField(default=False)

    # Scheduling & Idempotency state machine
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT, db_index=True)
    scheduled_at = models.DateTimeField(null=True, blank=True, db_index=True)
    scheduled_timezone = models.CharField(max_length=64, blank=True, default='America/Mexico_City')
    processing_started_at = models.DateTimeField(null=True, blank=True)
    locked_by = models.CharField(max_length=128, blank=True, default='')
    attempt_count = models.PositiveIntegerField(default=0)
    max_attempts = models.PositiveIntegerField(default=3)
    next_retry_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_error = models.TextField(blank=True, default='')
    idempotency_key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_email_campaigns',
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='updated_email_campaigns',
    )

    class Meta:
        indexes = [
            models.Index(fields=['status', 'scheduled_at'], name='blog_camp_status_sched_idx'),
            models.Index(fields=['status', 'next_retry_at'], name='blog_camp_status_retry_idx'),
        ]

    def __str__(self):
        return f"{self.subject} ({self.get_template_type_display()})"


class EmailCampaignRecipientLog(models.Model):
    """Per-recipient delivery ledger for idempotent retries and stale-lock recovery."""
    campaign = models.ForeignKey(EmailCampaign, on_delete=models.CASCADE, related_name='recipient_logs')
    email = models.EmailField()
    status = models.CharField(max_length=20, default='SENT')
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('campaign', 'email')
        indexes = [
            models.Index(fields=['campaign', 'status'], name='blog_rcpt_camp_status_idx'),
        ]


class CampaignTemplateImage(models.Model):
    image = models.ImageField(upload_to='campaign_templates/')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Template Image {self.id} ({self.created_at})"


class DailyEmailQuotaCounter(models.Model):
    provider = models.CharField(max_length=50, default='brevo')
    date = models.DateField(default=timezone.now)
    sent_count = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('provider', 'date')
        verbose_name = "Daily Email Quota Counter"
        verbose_name_plural = "Daily Email Quota Counters"

    def __str__(self):
        return f"{self.provider} ({self.date}): {self.sent_count}/300"



