from rest_framework import serializers
from .models import Event, Theater, Seat, Ticket, GADeclaration, SiteSettings, Coupon
from .fees import calculate_total_with_fee, get_fee_config


class HybridImageField(serializers.ImageField):
    """
    Soporta tanto archivos binarios (multipart upload) como URLs directas
    en string (Cloudinary o CDN tras optimización), garantizando siempre
    la entrega de URLs seguras absolutas en la API.
    """
    def to_internal_value(self, data):
        if data == '' or data is None:
            if self.allow_null:
                return None
            return ''
        if isinstance(data, str):
            return data.strip()
        return super().to_internal_value(data)

    def to_representation(self, value):
        if not value:
            return None

        val_str = getattr(value, 'name', None) or str(value) or ''

        import re

        # 1. Si ya contiene res.cloudinary.com, asegurar esquema https limpio y sin dobles barras
        if 'res.cloudinary.com' in val_str:
            idx = val_str.find('res.cloudinary.com')
            path_part = val_str[idx + len('res.cloudinary.com'):]
            clean_url = f"https://res.cloudinary.com{path_part}"
            clean_url = re.sub(r'(https://res\.cloudinary\.com)/+', r'\1/', clean_url)
            return clean_url.replace('/ms_ambar/prod/ms-ambar/', '/ms-ambar/').replace('/ms_ambar/staging/ms-ambar/', '/ms-ambar/')

        if val_str.startswith('http://') or val_str.startswith('https://'):
            return val_str

        # 2. Si es un FieldFile con storage
        try:
            url = getattr(value, 'url', None)
            if url and isinstance(url, str):
                if 'res.cloudinary.com' in url:
                    idx = url.find('res.cloudinary.com')
                    path_part = url[idx + len('res.cloudinary.com'):]
                    clean_url = f"https://res.cloudinary.com{path_part}"
                    clean_url = re.sub(r'(https://res\.cloudinary\.com)/+', r'\1/', clean_url)
                    return clean_url.replace('/ms_ambar/prod/ms-ambar/', '/ms-ambar/').replace('/ms_ambar/staging/ms-ambar/', '/ms-ambar/')
                return url
        except (ValueError, AttributeError):
            pass
        except Exception as exc:
            import logging
            logging.getLogger('apps.tickets').debug(f"Error accediendo a value.url en HybridImageField: {exc}")

        # 3. Construir URL limpia sin prefijos duplicados
        from django.conf import settings
        cloud_name = getattr(settings, 'CLOUDINARY_STORAGE', {}).get('CLOUD_NAME', '')
        if cloud_name and val_str:
            clean_path = val_str.lstrip('/')
            prefix = getattr(settings, 'CLOUDINARY_STORAGE', {}).get('PREFIX', '')
            if prefix and not clean_path.startswith(prefix) and not clean_path.startswith('ms_ambar/') and not clean_path.startswith('ms-ambar/'):
                clean_path = f"{prefix}{clean_path}"
            clean_path = re.sub(r'/+', '/', clean_path)
            return f"https://res.cloudinary.com/{cloud_name}/image/upload/{clean_path}"
        return str(value)


SafeImageField = HybridImageField


class SeatSerializer(serializers.ModelSerializer):
    row_label = serializers.SerializerMethodField()
    row_letter = serializers.SerializerMethodField()
    table_label = serializers.SerializerMethodField()
    is_complimentary_eligible = serializers.SerializerMethodField()

    class Meta:
        model = Seat
        fields = [
            'id', 'section', 'row', 'number', 'category', 'status',
            'base_price', 'x', 'y', 'angle', 'color', 'row_label',
            'row_letter', 'table_label', 'is_complimentary_eligible'
        ]

    def get_table_label(self, obj):
        from apps.tickets.utils import extract_table_label
        return extract_table_label(obj)

    def get_row_letter(self, obj):
        import re
        r = str(obj.row or '').strip()
        cleaned = re.sub(r'^fila\s*', '', r, flags=re.IGNORECASE).strip()
        if cleaned and not cleaned.lower().startswith('mesa'):
            return cleaned.upper()
        return ''

    def get_row_label(self, obj):
        r = str(obj.row or '').strip()
        if not r:
            return ''
        low = r.lower()
        if low.startswith('mesa') or low.startswith('table'):
            return r if low.startswith('mesa') else f"Mesa {r[5:].strip()}"
        if low.startswith('fila'):
            return r
        return f"Fila {r.upper()}"

    def get_is_complimentary_eligible(self, obj):
        allowed_rows = self.context.get('allowed_complimentary_rows')
        if not allowed_rows or not isinstance(allowed_rows, list):
            return False
        from apps.tickets.services.coupon_validator import normalize_row_name
        seat_norm = normalize_row_name(obj.row)
        for allowed in allowed_rows:
            if normalize_row_name(allowed) == seat_norm:
                return True
        return False


class GADeclarationSerializer(serializers.ModelSerializer):
    class Meta:
        model = GADeclaration
        fields = '__all__'


class TheaterSerializer(serializers.ModelSerializer):
    seats = SeatSerializer(many=True, read_only=True)
    ga_zones = GADeclarationSerializer(many=True, read_only=True)

    class Meta:
        model = Theater
        fields = '__all__'


class CouponSerializer(serializers.ModelSerializer):
    event_title = serializers.ReadOnlyField(source='event.title', default=None)

    class Meta:
        model = Coupon
        fields = [
            'id', 'code', 'discount_type', 'discount_value', 'max_uses', 'times_used',
            'is_active', 'event', 'event_title', 'assigned_email', 'allowed_emails',
            'requires_seat', 'is_complimentary', 'complimentary_allocation_mode',
            'complimentary_rows_priority', 'max_tickets', 'max_uses_per_email', 'allow_mixed_checkout',
            'expiration_date', 'created_at'
        ]


class EventSerializer(serializers.ModelSerializer):
    theater_name = serializers.SerializerMethodField()
    theater_location = serializers.SerializerMethodField()
    image = HybridImageField(required=False, allow_null=True)
    flyer = HybridImageField(required=False, allow_null=True)
    image_url = serializers.SerializerMethodField()
    flyer_url = serializers.SerializerMethodField()
    local_date = serializers.SerializerMethodField()
    local_doors_open = serializers.SerializerMethodField()
    base_price = serializers.SerializerMethodField()
    numbered_seat_base_price = serializers.SerializerMethodField()
    price_with_fee = serializers.SerializerMethodField()
    theme_config = serializers.ReadOnlyField(source='get_theme_config')
    is_cutoff_reached = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            'id', 'title', 'artist', 'date', 'doors_open',
            'timezone', 'local_date', 'local_doors_open',
            'venue_name', 'venue_address', 'duration_minutes',
            'theater', 'theater_name', 'theater_location',
            'image', 'image_url', 'flyer', 'flyer_url',
            'is_active', 'is_online_sales_active', 'cutoff_datetime', 'is_cutoff_reached',
            'mg_price', 'mg_limit', 'mg_available',
            'allow_seatless_tickets', 'allow_numbered_tickets', 'seatless_ticket_price', 'numbered_ticket_price',
            'enable_dynamic_pricing', 'monthly_price_increment', 'effective_seatless_ticket_price',
            'price_multiplier', 'event_type',
            'stripe_product_id', 'stripe_price_id',
            'base_price', 'numbered_seat_base_price', 'price_with_fee',
            'theme_config',
            'complimentary_rows_priority',
            'primary_color', 'secondary_color', 'background_start', 'background_end',
            'accent_color', 'card_background', 'text_color', 'particle_shape', 'particle_density', 'particle_speed', 'particle_color', 'particle_shadow',
            'card_style', 'background_pattern', 'font_preset', 'custom_css', 'section_themes'
        ]
        extra_kwargs = {
            'venue_name': {'required': False, 'allow_blank': True},
            'venue_address': {'required': False, 'allow_blank': True},
        }

    def _resolve_media_url(self, value, fallback=None):
        if not value:
            return fallback

        val_str = getattr(value, 'name', None) or str(value) or ''
        if not val_str:
            return fallback

        import re

        # 1. Si ya es una URL de Cloudinary, normalizar a https y limpiar dobles barras
        if 'res.cloudinary.com' in val_str:
            idx = val_str.find('res.cloudinary.com')
            path_part = val_str[idx + len('res.cloudinary.com'):]
            clean_url = f"https://res.cloudinary.com{path_part}"
            clean_url = re.sub(r'(https://res\.cloudinary\.com)/+', r'\1/', clean_url)
            return clean_url.replace('/ms_ambar/prod/ms-ambar/', '/ms-ambar/').replace('/ms_ambar/staging/ms-ambar/', '/ms-ambar/')

        if val_str.startswith('http://') or val_str.startswith('https://'):
            return val_str

        # 2. Intentar resolver vía storage del FieldFile
        try:
            url = getattr(value, 'url', None)
            if url and isinstance(url, str):
                if 'res.cloudinary.com' in url:
                    idx = url.find('res.cloudinary.com')
                    path_part = url[idx + len('res.cloudinary.com'):]
                    clean_url = f"https://res.cloudinary.com{path_part}"
                    clean_url = re.sub(r'(https://res\.cloudinary\.com)/+', r'\1/', clean_url)
                    return clean_url.replace('/ms_ambar/prod/ms-ambar/', '/ms-ambar/').replace('/ms_ambar/staging/ms-ambar/', '/ms-ambar/')
                request = self.context.get('request')
                if request and not url.startswith('http'):
                    return request.build_absolute_uri(url)
                return url
        except (ValueError, AttributeError):
            pass
        except Exception as exc:
            import logging
            logging.getLogger('apps.tickets').debug(f"Error accediendo a value.url en _resolve_media_url: {exc}")

        # 3. Fallback inteligente a Cloudinary URL con prefijo
        from django.conf import settings
        cloud_name = getattr(settings, 'CLOUDINARY_STORAGE', {}).get('CLOUD_NAME', '')
        if cloud_name and val_str:
            clean_path = val_str.lstrip('/')
            prefix = getattr(settings, 'CLOUDINARY_STORAGE', {}).get('PREFIX', '')
            if prefix and not clean_path.startswith(prefix) and not clean_path.startswith('ms_ambar/') and not clean_path.startswith('ms-ambar/'):
                clean_path = f"{prefix}{clean_path}"
            clean_path = re.sub(r'/+', '/', clean_path)
            return f"https://res.cloudinary.com/{cloud_name}/image/upload/{clean_path}"

        return fallback

    def get_theater_name(self, obj):
        return obj.theater.name if obj.theater else None

    def get_theater_location(self, obj):
        return obj.theater.location if obj.theater else None

    def get_image_url(self, obj):
        return self._resolve_media_url(obj.image, fallback=None)

    def get_flyer_url(self, obj):
        if not obj.flyer:
            return None
        return self._resolve_media_url(obj.flyer, fallback='/static/images/placeholder-event.webp')

    def get_local_date(self, obj):
        try:
            ld = obj.get_local_date()
            return ld.isoformat() if ld else None
        except Exception as exc:
            import logging
            logging.getLogger('apps.tickets').warning(f"Error al serializar local_date para Event #{obj.id}: {exc}")
            return obj.date.isoformat() if obj.date else None

    def get_local_doors_open(self, obj):
        try:
            ldo = obj.get_local_doors_open()
            return ldo.isoformat() if ldo else None
        except Exception as exc:
            import logging
            logging.getLogger('apps.tickets').warning(f"Error al serializar local_doors_open para Event #{obj.id}: {exc}")
            return obj.doors_open.isoformat() if obj.doors_open else None

    def get_is_cutoff_reached(self, obj):
        try:
            return bool(obj.is_cutoff_reached())
        except Exception as exc:
            import logging
            logging.getLogger('apps.tickets').warning(
                f"[SERIALIZER] Fallo evaluando is_cutoff_reached para Event #{getattr(obj, 'id', 'N/A')}: {exc}"
            )
            return not getattr(obj, 'is_online_sales_active', True)

    def get_base_price(self, obj):
        return obj.base_price

    def get_numbered_seat_base_price(self, obj):
        return obj.numbered_seat_base_price

    def get_price_with_fee(self, obj):
        """Returns fee breakdown for the lowest-priced ticket in this event."""
        return calculate_total_with_fee(obj.base_price)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        try:
            cutoff_reached = bool(instance.is_cutoff_reached())
            data['is_cutoff_reached'] = cutoff_reached
            if cutoff_reached:
                data['is_online_sales_active'] = False
        except Exception as exc:
            import logging
            logging.getLogger('apps.tickets').warning(
                f"[SERIALIZER] Error evaluando is_cutoff_reached en to_representation para Event #{getattr(instance, 'id', 'N/A')}: {exc}"
            )
        return data


class TicketSerializer(serializers.ModelSerializer):
    event_title = serializers.CharField(source='event.title', read_only=True)
    event_date = serializers.DateTimeField(source='event.date', read_only=True)
    event_artist = serializers.CharField(source='event.artist', read_only=True)
    theater_name = serializers.SerializerMethodField()
    theater_location = serializers.SerializerMethodField()
    seat_display = serializers.SerializerMethodField()
    section_name = serializers.SerializerMethodField()
    seat_detail = SeatSerializer(source='seat', read_only=True)
    qr_payload = serializers.SerializerMethodField()
    apple_pass_url = serializers.SerializerMethodField()
    google_wallet_link_url = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = '__all__'

    def get_section_name(self, obj):
        if obj.seat and obj.seat.section:
            return obj.seat.section
        if obj.ga_zone:
            return obj.ga_zone.name
        if obj.event and obj.event.event_type == 'meet_greet':
            return "Meet & Greet"
        return "Entrada General"

    def get_qr_payload(self, obj):
        from apps.tickets.access.qr_crypto import generate_qr_payload
        return generate_qr_payload(obj, format_type='url')

    def get_apple_pass_url(self, obj):
        return f"/api/tickets/{obj.token}/apple-pass/"

    def get_google_wallet_link_url(self, obj):
        return f"/api/tickets/{obj.token}/google-wallet-link/"

    def get_theater_name(self, obj):
        return obj.event.theater.name if obj.event and obj.event.theater else "Convivencia"

    def get_theater_location(self, obj):
        return obj.event.theater.location if obj.event and obj.event.theater else "Plataforma Digital"

    def get_seat_display(self, obj):
        if obj.seat:
            from apps.tickets.utils import format_seat_assignment
            return format_seat_assignment(obj.seat)
        if obj.ga_zone:
            return f"Zona: {obj.ga_zone.name}"
        if obj.event and obj.event.event_type == 'meet_greet':
            return "Pase Meet & Greet"
        return "Entrada General"


import re

HEX_COLOR_RE = re.compile(r'^#[0-9A-Fa-f]{6}$')

ALLOWED_PRESET_NAMES = {'ambar-imperial', 'obsidian-nocturno', 'marfil-editorial', 'bronce-grafito', 'custom'}
ALLOWED_FONT_HEADINGS = {'cormorant', 'outfit', 'cinzel', 'syne'}
ALLOWED_FONT_BODIES = {'outfit', 'inter', 'dm-sans', 'plus-jakarta'}
ALLOWED_RADIUS_SCALES = {'sharp', 'modern', 'soft', 'pill'}
ALLOWED_SURFACE_STYLES = {'solid', 'glass_subtle', 'glass_deep'}
ALLOWED_BUTTON_VARIANTS = {'solid', 'gradient', 'outline'}
ALLOWED_BUTTON_SHAPES = {'PILL', 'ROUNDED', 'SOFT', 'SHARP', 'CHAMFERED'}
ALLOWED_BUTTON_STYLES = {'SOLID', 'GRADIENT', 'OUTLINE', 'GLASS', 'NEON_GLOW'}
ALLOWED_BUTTON_ANIMATIONS = {'NONE', 'MAGNETIC_LIFT', 'SHIMMER', 'PULSE_GLOW', 'BORDER_BEAM'}
ALLOWED_CARD_STYLES = {'rounded-full', 'rounded-2xl', 'rounded-lg', 'rounded-none'}
ALLOWED_BORDER_STYLES = {'solid', 'glass', 'dashed', 'dotted'}
ALLOWED_THEME_MODES = {'global', 'section'}


def validate_strict_hex_color(value: str, field_name: str, allow_blank: bool = False) -> str:
    if value is None or value == '':
        if allow_blank:
            return ''
        raise serializers.ValidationError(f"El campo {field_name} requiere un color HEX válido (#RRGGBB).")
    if not isinstance(value, str) or not HEX_COLOR_RE.match(value.strip()):
        raise serializers.ValidationError(f"Formato HEX inválido en {field_name}. Se requiere #RRGGBB.")
    return value.strip().upper()


def validate_safe_asset_url(value: str, field_name: str) -> str:
    if not value:
        return ''
    val = value.strip()
    val_lower = val.lower()
    if any(bad in val_lower for bad in ('javascript:', 'data:', 'vbscript:', '<script', '</script')):
        raise serializers.ValidationError(f"URL no permitida en {field_name}.")
    if val.startswith('/') and not val.startswith('//'):
        return val
    if val.startswith('https://'):
        return val
    raise serializers.ValidationError(f"{field_name} debe ser una ruta relativa segura (/...) o una URL HTTPS.")


class SiteThemeConfigSerializer(serializers.ModelSerializer):
    """
    Serializer autoritativo y endurecido (AppSec) para /api/theme/current/.
    Valida estrictamente HEX (#RRGGBB), listas blancas de enums y URLs HTTPS/relativas.
    """
    updated_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = SiteSettings
        fields = [
            'preset_name',
            'bg_primary', 'bg_surface', 'text_primary', 'text_muted',
            'accent_primary', 'accent_secondary',
            'font_heading', 'font_body',
            'border_radius_scale', 'surface_style', 'button_variant',
            'button_bg', 'button_bg_end', 'button_text', 'button_shape', 'button_style', 'button_animation',
            'logo_url', 'favicon_url',
            'theme_mode', 'background_end', 'accent_color',
            'button_hover_bg', 'button_hover_text', 'button_focus_ring',
            'card_hover_bg', 'card_hover_border', 'card_focus_ring',
            'element_hover_color', 'element_focus_ring',
            'particle_shape', 'particle_density', 'particle_speed',
            'particle_color', 'particle_shadow',
            'background_pattern', 'border_width', 'border_opacity', 'border_style_preset',
            'section_themes', 'updated_at',
        ]

    def validate_bg_primary(self, v): return validate_strict_hex_color(v, 'bg_primary')
    def validate_bg_surface(self, v): return validate_strict_hex_color(v, 'bg_surface')
    def validate_text_primary(self, v): return validate_strict_hex_color(v, 'text_primary')
    def validate_text_muted(self, v): return validate_strict_hex_color(v, 'text_muted')
    def validate_accent_primary(self, v): return validate_strict_hex_color(v, 'accent_primary')
    def validate_accent_secondary(self, v): return validate_strict_hex_color(v, 'accent_secondary')
    def validate_background_end(self, v): return validate_strict_hex_color(v, 'background_end')
    def validate_accent_color(self, v): return validate_strict_hex_color(v, 'accent_color')
    def validate_button_hover_bg(self, v): return validate_strict_hex_color(v, 'button_hover_bg')
    def validate_button_hover_text(self, v): return validate_strict_hex_color(v, 'button_hover_text')
    def validate_button_bg(self, v): return validate_strict_hex_color(v, 'button_bg')
    def validate_button_bg_end(self, v): return validate_strict_hex_color(v, 'button_bg_end')
    def validate_button_text(self, v): return validate_strict_hex_color(v, 'button_text')
    def validate_button_focus_ring(self, v): return validate_strict_hex_color(v, 'button_focus_ring')
    def validate_card_hover_bg(self, v): return validate_strict_hex_color(v, 'card_hover_bg')
    def validate_card_hover_border(self, v): return validate_strict_hex_color(v, 'card_hover_border')
    def validate_card_focus_ring(self, v): return validate_strict_hex_color(v, 'card_focus_ring')
    def validate_element_hover_color(self, v): return validate_strict_hex_color(v, 'element_hover_color')
    def validate_element_focus_ring(self, v): return validate_strict_hex_color(v, 'element_focus_ring')
    def validate_particle_color(self, v): return validate_strict_hex_color(v, 'particle_color', allow_blank=True)

    def validate_preset_name(self, v):
        if v not in ALLOWED_PRESET_NAMES:
            raise serializers.ValidationError("Preset de tema no permitido.")
        return v

    def validate_font_heading(self, v):
        if v not in ALLOWED_FONT_HEADINGS:
            raise serializers.ValidationError("Fuente de encabezados no permitida.")
        return v

    def validate_font_body(self, v):
        if v not in ALLOWED_FONT_BODIES:
            raise serializers.ValidationError("Fuente de cuerpo no permitida.")
        return v

    def validate_border_radius_scale(self, v):
        if v not in ALLOWED_RADIUS_SCALES:
            raise serializers.ValidationError("Escala de radio de borde no permitida.")
        return v

    def validate_surface_style(self, v):
        if v not in ALLOWED_SURFACE_STYLES:
            raise serializers.ValidationError("Estilo de superficie no permitido.")
        return v

    def validate_button_variant(self, v):
        if v not in ALLOWED_BUTTON_VARIANTS:
            raise serializers.ValidationError("Variante de botón no permitida.")
        return v

    def validate_button_shape(self, v):
        if v not in ALLOWED_BUTTON_SHAPES:
            raise serializers.ValidationError("Forma de botón no permitida.")
        return v

    def validate_button_style(self, v):
        if v not in ALLOWED_BUTTON_STYLES:
            raise serializers.ValidationError("Estilo visual de botón no permitido.")
        return v

    def validate_button_animation(self, v):
        if v not in ALLOWED_BUTTON_ANIMATIONS:
            raise serializers.ValidationError("Animación de botón no permitida.")
        return v

    def validate_section_themes(self, value):
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise serializers.ValidationError("section_themes debe ser un diccionario.")
        hex_keys = {'bg_color', 'heading_color', 'text_color', 'button_bg', 'button_bg_end', 'button_text', 'button_color', 'accent_color'}
        for sec_key, sec_val in value.items():
            if not isinstance(sec_val, dict):
                continue
            for hk in hex_keys:
                if hk in sec_val and sec_val[hk]:
                    sec_val[hk] = validate_strict_hex_color(sec_val[hk], f'section_themes.{sec_key}.{hk}')
        return value

    def validate_border_style_preset(self, v):
        if v and v not in ALLOWED_BORDER_STYLES:
            raise serializers.ValidationError("Estilo de borde no permitido.")
        return v

    def validate_theme_mode(self, v):
        if v not in ALLOWED_THEME_MODES:
            raise serializers.ValidationError("Modo de tema no permitido.")
        return v

    def validate_logo_url(self, v): return validate_safe_asset_url(v, 'logo_url')
    def validate_favicon_url(self, v): return validate_safe_asset_url(v, 'favicon_url')

    def update(self, instance, validated_data):
        # Sincronizar tokens PaaS con campos legacy para compatibilidad total
        if 'bg_primary' in validated_data:
            validated_data['background_start'] = validated_data['bg_primary']
        if 'bg_surface' in validated_data:
            validated_data['card_background'] = validated_data['bg_surface']
        if 'text_primary' in validated_data:
            validated_data['text_color'] = validated_data['text_primary']
        if 'accent_primary' in validated_data:
            validated_data['primary_color'] = validated_data['accent_primary']
        if 'accent_secondary' in validated_data:
            validated_data['secondary_color'] = validated_data['accent_secondary']
        if 'font_heading' in validated_data:
            validated_data['font_preset'] = validated_data['font_heading']
        if 'border_radius_scale' in validated_data:
            radius_map = {
                'sharp': 'rounded-none',
                'modern': 'rounded-lg',
                'soft': 'rounded-2xl',
                'pill': 'rounded-full',
            }
            validated_data['card_style'] = radius_map.get(validated_data['border_radius_scale'], 'rounded-2xl')
        return super().update(instance, validated_data)


class SiteSettingsSerializer(serializers.ModelSerializer):
    fee_config = serializers.SerializerMethodField()
    theme_config = serializers.ReadOnlyField(source='get_theme_config')
    bio_image_url = serializers.SerializerMethodField()
    bio_image = SafeImageField(required=False, allow_null=True)

    class Meta:
        model = SiteSettings
        fields = [
            'tickets_page_subtitle', 'homepage_cta_text', 'fee_config', 'theme_config',
            'bio_badge', 'bio_title', 'bio_image', 'bio_image_url', 'bio_location', 'bio_content', 'bio_cta_text', 'bio_cta_url',
            'preset_name', 'bg_primary', 'bg_surface', 'text_primary', 'text_muted',
            'accent_primary', 'accent_secondary', 'font_heading', 'font_body',
            'border_radius_scale', 'surface_style', 'button_variant', 'logo_url', 'favicon_url', 'updated_at',
            'theme_mode', 'primary_color', 'secondary_color', 'background_start', 'background_end',
            'background_gradient', 'accent_color', 'card_background', 'card_box_shadow',
            'border_width', 'border_opacity', 'border_style_preset', 'text_color',
            'button_hover_bg', 'button_hover_text', 'button_focus_ring',
            'card_hover_bg', 'card_hover_border', 'card_focus_ring',
            'element_hover_color', 'element_focus_ring',
            'particle_shape', 'particle_density', 'particle_speed', 'particle_color', 'particle_shadow', 'card_style', 'background_pattern', 'font_preset', 'allow_canvas_zoom', 'custom_css', 'section_themes'
        ]

    def validate_primary_color(self, v): return validate_strict_hex_color(v, 'primary_color')
    def validate_secondary_color(self, v): return validate_strict_hex_color(v, 'secondary_color')
    def validate_background_start(self, v): return validate_strict_hex_color(v, 'background_start')
    def validate_background_end(self, v): return validate_strict_hex_color(v, 'background_end')
    def validate_accent_color(self, v): return validate_strict_hex_color(v, 'accent_color')
    def validate_card_background(self, v): return validate_strict_hex_color(v, 'card_background')
    def validate_text_color(self, v): return validate_strict_hex_color(v, 'text_color')
    def validate_bg_primary(self, v): return validate_strict_hex_color(v, 'bg_primary')
    def validate_bg_surface(self, v): return validate_strict_hex_color(v, 'bg_surface')
    def validate_text_primary(self, v): return validate_strict_hex_color(v, 'text_primary')
    def validate_text_muted(self, v): return validate_strict_hex_color(v, 'text_muted')
    def validate_accent_primary(self, v): return validate_strict_hex_color(v, 'accent_primary')
    def validate_accent_secondary(self, v): return validate_strict_hex_color(v, 'accent_secondary')
    def validate_logo_url(self, v): return validate_safe_asset_url(v, 'logo_url')
    def validate_favicon_url(self, v): return validate_safe_asset_url(v, 'favicon_url')

    def _sanitize_css_str(self, value: str, field_name: str) -> str:
        if not value:
            return ""
        val_lower = value.lower()
        forbidden_tokens = ['javascript:', 'expression(', 'behavior:', 'url(data:', '<script', '</script', '@import', 'binding:']
        for token in forbidden_tokens:
            if token in val_lower:
                raise serializers.ValidationError(f"Contenido no permitido o potencialmente peligroso en {field_name}.")
        return value

    def validate_custom_css(self, value):
        return self._sanitize_css_str(value, 'custom_css')

    def validate_background_gradient(self, value):
        return self._sanitize_css_str(value, 'background_gradient')

    def validate_card_box_shadow(self, value):
        return self._sanitize_css_str(value, 'card_box_shadow')

    def get_bio_image_url(self, obj):
        request = self.context.get('request')
        if obj.bio_image and getattr(obj.bio_image, 'name', None):
            try:
                if request:
                    return request.build_absolute_uri(obj.bio_image.url)
                return obj.bio_image.url
            except (ValueError, AttributeError):
                return None
        return None

    def get_fee_config(self, obj):
        return get_fee_config()


class AdminTicketSerializer(serializers.ModelSerializer):
    folio = serializers.SerializerMethodField()
    token = serializers.UUIDField(read_only=True)
    buyer = serializers.SerializerMethodField()
    buyer_name = serializers.SerializerMethodField()
    buyer_email = serializers.CharField(source='user_email', read_only=True)
    buyer_phone = serializers.CharField(source='user_phone', read_only=True)
    event = serializers.SerializerMethodField()
    event_id = serializers.IntegerField(source='event.id', read_only=True)
    event_title = serializers.CharField(source='event.title', read_only=True)
    zone = serializers.SerializerMethodField()
    desglose = serializers.SerializerMethodField()
    row_letter = serializers.SerializerMethodField()
    table_number = serializers.SerializerMethodField()
    seat_number = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    raw_status = serializers.CharField(source='status', read_only=True)
    payment_reference = serializers.SerializerMethodField()
    coupon = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = [
            'id',
            'folio',
            'token',
            'buyer',
            'buyer_name',
            'buyer_email',
            'buyer_phone',
            'event',
            'event_id',
            'event_title',
            'zone',
            'desglose',
            'row_letter',
            'table_number',
            'seat_number',
            'status',
            'raw_status',
            'is_scanned',
            'scanned_at',
            'amount_paid',
            'has_mg',
            'payment_reference',
            'coupon',
            'created_at',
            'updated_at',
        ]

    def get_folio(self, obj):
        return f"TKT-{obj.id:06d}"

    def get_buyer_name(self, obj):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        user = User.objects.filter(email__iexact=obj.user_email).first()
        if user:
            full = f"{user.first_name} {user.last_name}".strip()
            if full:
                return full
            if user.username:
                return user.username
        email_prefix = (obj.user_email or '').split('@')[0]
        return email_prefix.replace('.', ' ').replace('_', ' ').replace('-', ' ').title() or 'Asistente'

    def get_buyer(self, obj):
        return {
            'name': self.get_buyer_name(obj),
            'email': obj.user_email,
            'phone': obj.user_phone or ''
        }

    def get_event(self, obj):
        ev = obj.event
        if not ev:
            return None
        return {
            'id': ev.id,
            'title': ev.title,
            'artist': ev.artist,
            'date': ev.date.isoformat() if ev.date else None,
            'venue_name': ev.venue_name or (ev.theater.name if ev.theater else 'London Pub'),
            'venue_address': ev.venue_address or (ev.theater.location if ev.theater else '')
        }

    def get_zone(self, obj):
        if obj.seat:
            return obj.seat.section or "Zona General"
        if obj.ga_zone:
            return obj.ga_zone.name
        if obj.has_mg or (obj.event and obj.event.event_type == 'meet_greet'):
            return "Meet & Greet"
        return "General (Sin Asiento)"

    def _extract_seat_info(self, obj):
        import re
        import math
        if not obj.seat:
            return {'row_letter': None, 'table_number': None, 'seat_number': None, 'table_label': None}

        seat = obj.seat
        row_raw = str(getattr(seat, 'row', '') or '').strip()
        row_clean = re.sub(r'^fila\s*:?\s*', '', row_raw, flags=re.IGNORECASE).strip()
        row_letter = row_clean.upper() if row_clean and not row_clean.lower().startswith('mesa') else ''

        table_number = None
        table_label = None

        theater = getattr(seat, 'theater', None)
        if theater and isinstance(theater.layout, dict):
            layout_seats = theater.layout.get('seats', [])
            layout_elements = theater.layout.get('map_elements', [])
            table_id = None
            for ls in layout_seats:
                if ls.get('id') == seat.id or (ls.get('number') == seat.number and (ls.get('row') == seat.row or ls.get('row') == row_clean)):
                    table_id = ls.get('tableId') or ls.get('table_id')
                    break
            for el in layout_elements:
                if table_id and str(el.get('id')) == str(table_id):
                    table_label = el.get('label')
                    break
                if not table_id and (el.get('type') == 'table' or el.get('tableShape')):
                    if math.hypot(el.get('x', 0) - getattr(seat, 'x', 0), el.get('y', 0) - getattr(seat, 'y', 0)) <= 80:
                        table_label = el.get('label')
                        break

        if table_label:
            num_match = re.search(r'\d+', str(table_label))
            if num_match:
                table_number = int(num_match.group(0))
        elif row_raw.lower().startswith('mesa'):
            num_match = re.search(r'\d+', row_raw)
            if num_match:
                table_number = int(num_match.group(0))
                table_label = f"Mesa {table_number}"

        return {
            'row_letter': row_letter or None,
            'table_number': table_number,
            'seat_number': seat.number,
            'table_label': table_label
        }

    def get_row_letter(self, obj):
        info = self._extract_seat_info(obj)
        return info['row_letter']

    def get_table_number(self, obj):
        info = self._extract_seat_info(obj)
        return info['table_number']

    def get_seat_number(self, obj):
        return obj.seat.number if obj.seat else None

    def get_desglose(self, obj):
        from apps.tickets.utils import format_seat_assignment
        info = self._extract_seat_info(obj)
        formatted = format_seat_assignment(obj.seat) if obj.seat else self.get_zone(obj)
        return {
            'row_letter': info['row_letter'],
            'table_number': info['table_number'],
            'seat_number': info['seat_number'],
            'formatted': formatted,
            'chips': {
                'row': f"Fila: {info['row_letter']}" if info['row_letter'] else None,
                'table': f"Mesa: {info['table_number']}" if info['table_number'] else None,
                'seat': f"Asiento: {info['seat_number']}" if info['seat_number'] else None,
            }
        }

    def get_status(self, obj):
        if obj.status == 'cancelled':
            return 'CANCELLED'
        if obj.is_scanned or obj.status == 'used':
            return 'CHECKED_IN'
        if obj.used_coupon and (obj.used_coupon.is_complimentary or obj.used_coupon.discount_type == 'free_vip'):
            return 'COMPLIMENTARY'
        return 'ACTIVE'

    def get_payment_reference(self, obj):
        if obj.used_coupon and (obj.used_coupon.is_complimentary or obj.used_coupon.discount_type == 'free_vip'):
            return f"CORTESIA:{obj.used_coupon.code}"
        if obj.stripe_session_id:
            return obj.stripe_session_id
        if obj.used_coupon:
            return f"CUPON:{obj.used_coupon.code}"
        return "PAGO-DIRECTO"

    def get_coupon(self, obj):
        if not obj.used_coupon:
            return None
        c = obj.used_coupon
        return {
            'id': c.id,
            'code': c.code,
            'discount_type': c.discount_type,
            'discount_value': float(c.discount_value),
            'is_complimentary': c.is_complimentary
        }


class CheckoutRequestSerializer(serializers.Serializer):
    """
    Especificación de contrato estricto para iniciación de compras / reservas.
    Soporta el flag `allow_orphan_seat` para transformar el bloqueo en aviso permisivo.
    """
    email = serializers.EmailField(required=True)
    event_id = serializers.IntegerField(required=True)
    seat_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        default=list
    )
    quantity = serializers.IntegerField(default=1, min_value=1)
    phone = serializers.CharField(required=False, allow_blank=True, default='')
    has_mg = serializers.BooleanField(default=False)
    coupon_code = serializers.CharField(required=False, allow_blank=True, default='')
    is_seatless = serializers.BooleanField(default=False)
    allow_orphan_seat = serializers.BooleanField(default=False, required=False)


