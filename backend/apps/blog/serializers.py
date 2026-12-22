from rest_framework import serializers
from .models import Category, Post, NewsletterSubscriber

class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = '__all__'

class PostSerializer(serializers.ModelSerializer):
    category_name = serializers.ReadOnlyField(source='category.name')
    class Meta:
        model = Post
        fields = ['id', 'title', 'slug', 'content', 'image', 'category', 'category_name', 'created_at', 'is_published', 'is_notified']

class NewsletterSubscriberSerializer(serializers.ModelSerializer):
    class Meta:
        model = NewsletterSubscriber
        fields = '__all__'

from .models import SESIdentityVerification, EmailCampaign, CampaignTemplateImage, MarketingList
from .email_security import (
    validate_hex_color,
    validate_safe_url,
    sanitize_email_html,
)

class SESIdentityVerificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = SESIdentityVerification
        fields = '__all__'

class CampaignTemplateImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = CampaignTemplateImage
        fields = '__all__'

class MarketingListSerializer(serializers.ModelSerializer):
    subscriber_count = serializers.IntegerField(source='subscribers.count', read_only=True)
    event_title = serializers.ReadOnlyField(source='event.title')

    class Meta:
        model = MarketingList
        fields = '__all__'

class EmailCampaignSerializer(serializers.ModelSerializer):
    marketing_list_name = serializers.ReadOnlyField(source='marketing_list.name')

    class Meta:
        model = EmailCampaign
        fields = '__all__'
        read_only_fields = (
            'status',
            'sent_at',
            'is_sent',
            'processing_started_at',
            'locked_by',
            'attempt_count',
            'next_retry_at',
            'last_error',
            'idempotency_key',
            'created_by',
            'updated_by',
        )

    def to_internal_value(self, data):
        """Parse JSON fields that may arrive as stringified JSON (e.g., from FormData).
        Provide defaults if parsing fails.
        """
        import json
        from django.http import QueryDict

        if isinstance(data, QueryDict):
            mutable_data = data.dict()
        else:
            mutable_data = data.copy() if hasattr(data, "copy") else dict(data)

        json_fields = ["ctas", "image_style", "custom_styles"]
        for field in json_fields:
            if field in mutable_data:
                val = mutable_data[field]
                if isinstance(val, str):
                    try:
                        mutable_data[field] = json.loads(val)
                    except json.JSONDecodeError as exc:
                        raise serializers.ValidationError({
                            field: f"El campo '{field}' contiene JSON inválido: {exc.msg}"
                        })
                elif val is None or val == "":
                    mutable_data[field] = [] if field == "ctas" else {}

        # Handle clearing images and optional marketing_list FK
        if "bg_image" in mutable_data and mutable_data["bg_image"] in ("null", ""):
            mutable_data["bg_image"] = None
        if "image" in mutable_data and mutable_data["image"] in ("null", ""):
            mutable_data["image"] = None
        if "marketing_list" in mutable_data and mutable_data["marketing_list"] in ("null", "", None):
            mutable_data["marketing_list"] = None

        return super().to_internal_value(mutable_data)

    def validate_email_background_color(self, value):
        return validate_hex_color(value, 'email_background_color', allow_empty=True)

    def validate_card_background_color(self, value):
        return validate_hex_color(value, 'card_background_color', allow_empty=True)

    def validate_cta_link(self, value):
        return validate_safe_url(value, allow_empty=True)

    def validate_poem_text(self, value):
        return sanitize_email_html(value)

    def validate_email_title(self, value):
        return sanitize_email_html(value)

    def validate_footer_text(self, value):
        return sanitize_email_html(value)

    def validate_ctas(self, value):
        if not value:
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("El campo 'ctas' debe ser una lista.")
        sanitized_ctas = []
        for idx, item in enumerate(value):
            if not isinstance(item, dict):
                raise serializers.ValidationError(f"CTA #{idx + 1} debe ser un objeto.")
            cleaned = dict(item)
            if cleaned.get('link'):
                cleaned['link'] = validate_safe_url(cleaned['link'], allow_empty=True)
            for color_key in ('bg_color', 'text_color', 'border_color'):
                if cleaned.get(color_key):
                    cleaned[color_key] = validate_hex_color(cleaned[color_key], f"ctas[{idx}].{color_key}", allow_empty=True)
            sanitized_ctas.append(cleaned)
        return sanitized_ctas

    def validate_custom_styles(self, value):
        if not value:
            return {}
        if not isinstance(value, dict):
            raise serializers.ValidationError("El campo 'custom_styles' debe ser un objeto.")
        cleaned = dict(value)
        for color_key in (
            'email_background_color',
            'card_background_color',
            'title_color',
            'body_color',
            'footer_color',
            'title_bg_color',
            'body_bg_color',
            'footer_bg_color',
        ):
            val = cleaned.get(color_key)
            if val and str(val).strip().lower() != 'transparent':
                val_str = str(val).strip()
                if not val_str.startswith('rgba(') and not val_str.startswith('rgb('):
                    cleaned[color_key] = validate_hex_color(val_str, color_key, allow_empty=True)
        for img_key in ('title_bg_image', 'body_bg_image', 'footer_bg_image'):
            if cleaned.get(img_key):
                cleaned[img_key] = validate_safe_url(
                    cleaned[img_key], allow_empty=True, require_https_for_external=True
                )
        return cleaned


