from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from apps.users.models import User
from apps.tickets.models import SiteSettings
from apps.tickets.serializers import SiteSettingsSerializer

class ThemeCustomizationSchemaAndScaleTest(TestCase):
    def setUp(self):
        # Limpiar singleton si existe
        SiteSettings.objects.all().delete()
        self.settings = SiteSettings.get()

    def test_theme_color_schema_persistence(self):
        """Verify color hex codes schema validates and persists properly in SiteSettings."""
        self.settings.primary_color = '#E5A93B'
        self.settings.secondary_color = '#22A6B7'
        self.settings.background_start = '#080c0a'
        self.settings.background_end = '#040605'
        self.settings.accent_color = '#9F2B00'
        self.settings.card_background = '#0c0f0d'
        self.settings.text_color = '#F4F6F0'
        self.settings.save()

        # Recargar de base de datos
        db_settings = SiteSettings.objects.get(pk=1)
        self.assertEqual(db_settings.primary_color, '#E5A93B')
        self.assertEqual(db_settings.accent_color, '#9F2B00')
        self.assertEqual(db_settings.text_color, '#F4F6F0')

    def test_typography_and_border_scales_persistence(self):
        """Verify typographic presets, border-radius controls, patterns and zoom controls persist correctly."""
        self.settings.font_preset = 'outfit'
        self.settings.card_style = 'rounded-2xl'
        self.settings.background_pattern = 'grid'
        self.settings.allow_canvas_zoom = False
        self.settings.custom_css = 'body { overflow-x: hidden; }'
        self.settings.save()

        db_settings = SiteSettings.objects.get(pk=1)
        self.assertEqual(db_settings.font_preset, 'outfit')
        self.assertEqual(db_settings.card_style, 'rounded-2xl')
        self.assertEqual(db_settings.background_pattern, 'grid')
        self.assertFalse(db_settings.allow_canvas_zoom)
        self.assertEqual(db_settings.custom_css, 'body { overflow-x: hidden; }')

    def test_theme_mode_default_fallback_values(self):
        """Verify that get_theme_config returns safe default fallback values to avoid blank screen crashes."""
        # Limpiar campos a cadenas vacías para probar fallbacks
        self.settings.primary_color = ''
        self.settings.secondary_color = ''
        self.settings.background_start = ''
        self.settings.background_end = ''
        self.settings.save()

        config = self.settings.get_theme_config()
        # Debe aplicar los fallbacks configurados en el modelo
        self.assertEqual(config['primary_color'], '#E5A93B')
        self.assertEqual(config['secondary_color'], '#22A6B7')
        self.assertEqual(config['background_start'], '#080c0a')
        self.assertEqual(config['background_end'], '#040605')

    def test_advanced_theme_properties_persistence(self):
        """Verify gradients, box-shadows, and border properties persist correctly."""
        self.settings.background_gradient = 'linear-gradient(135deg, #080c0a 0%, #040605 100%)'
        self.settings.card_box_shadow = '0 20px 25px -5px rgba(0, 0, 0, 0.5)'
        self.settings.border_width = '2px'
        self.settings.border_opacity = 0.5
        self.settings.border_style_preset = 'glass'
        self.settings.save()

        db_settings = SiteSettings.objects.get(pk=1)
        self.assertEqual(db_settings.background_gradient, 'linear-gradient(135deg, #080c0a 0%, #040605 100%)')
        self.assertEqual(db_settings.card_box_shadow, '0 20px 25px -5px rgba(0, 0, 0, 0.5)')
        self.assertEqual(db_settings.border_width, '2px')
        self.assertEqual(db_settings.border_opacity, 0.5)
        self.assertEqual(db_settings.border_style_preset, 'glass')

    def test_anti_xss_validation_rejection(self):
        """Verify serializer rejects dangerous javascript payloads in CSS strings."""
        serializer = SiteSettingsSerializer(data={
            'custom_css': 'body { background: url(javascript:alert(1)); }',
            'background_gradient': 'linear-gradient(135deg, #080c0a 0%, #040605 100%); expression(alert(1))',
        }, partial=True)
        self.assertFalse(serializer.is_valid())
        self.assertIn('custom_css', serializer.errors) or self.assertIn('background_gradient', serializer.errors)



class ThemeCustomizationPageOverrideIntegrationTest(APITestCase):
    def setUp(self):
        SiteSettings.objects.all().delete()
        self.settings = SiteSettings.get()
        self.admin_user = User.objects.create_user(
            email='theme_admin@msambar.com', 
            username='theme_admin', 
            password='Password123!', 
            is_staff=True
        )
        self.settings_url = reverse('site-settings')
        self.active_theme_url = reverse('active-theme')

    def test_theme_settings_override_by_page(self):
        """Verify dynamic visual parameters override properly in section_themes without modifying global parameters."""
        self.client.force_authenticate(user=self.admin_user)
        
        # Estructura de prueba con override para la página de 'galeria'
        data = {
            'theme_mode': 'section',
            'primary_color': '#E5A93B', # Global
            'section_themes': {
                'galeria': {
                    'primary_color': '#FF007F', # Sobrescribe color primario solo en la galería
                    'background_start': '#1A0033',
                    'background_end': '#000000',
                    'card_style': 'rounded-[3rem]',
                    'font_preset': 'space-grotesk'
                },
                'contact': {
                    'primary_color': '#00FFCC'
                }
            }
        }
        res = self.client.post(self.settings_url, data, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        # Consultar la configuración del tema activo
        res_active = self.client.get(self.active_theme_url)
        self.assertEqual(res_active.status_code, status.HTTP_200_OK)
        
        # Validar la persistencia de las llaves en section_themes
        section_themes = res_active.data.get('section_themes', {})
        self.assertIn('galeria', section_themes)
        self.assertEqual(section_themes['galeria']['primary_color'], '#FF007F')
        self.assertEqual(section_themes['galeria']['font_preset'], 'space-grotesk')

        # Comprobar que el primario global en SiteSettings no se vio modificado por los valores del override
        self.assertEqual(res_active.data['primary_color'], '#E5A93B')
        self.assertEqual(section_themes['contact']['primary_color'], '#00FFCC')

    def test_theme_cache_invalidation_on_settings_update(self):
        """Verify ActiveThemeView uses Django cache and purges cache automatically when SiteSettings updates."""
        from django.core.cache import cache
        cache.clear()

        # Primer GET debe guardar en caché
        res1 = self.client.get(self.active_theme_url)
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertEqual(res1.data['primary_color'], '#E5A93B')

        # Modificar configuración vía API
        self.client.force_authenticate(user=self.admin_user)
        res_post = self.client.post(self.settings_url, {'primary_color': '#9900FF'}, format='json')
        self.assertEqual(res_post.status_code, status.HTTP_200_OK)

        # GET subsecuente debe retornar el nuevo valor (caché purgado)
        res2 = self.client.get(self.active_theme_url)
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(res2.data['primary_color'], '#9900FF')


class PaasThemeCurrentEndpointSecurityAndPersistenceTest(APITestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        SiteSettings.objects.all().delete()
        self.settings = SiteSettings.get()
        self.admin_user = User.objects.create_user(
            email='paas_admin@msambar.com',
            username='paas_admin',
            password='Password123!',
            is_staff=True
        )
        self.regular_user = User.objects.create_user(
            email='fan@msambar.com',
            username='fan_user',
            password='Password123!',
            is_staff=False
        )
        self.current_url = reverse('theme-current')
        self.reset_url = reverse('theme-reset')

    def test_theme_current_get_is_public_and_patch_requires_admin_rbac(self):
        # Público puede leer
        res_get = self.client.get(self.current_url)
        self.assertEqual(res_get.status_code, status.HTTP_200_OK)
        self.assertEqual(res_get.data['accent_primary'], '#E5A93B')

        # Anónimo no puede mutar
        res_anon = self.client.patch(self.current_url, {'accent_primary': '#112233'}, format='json')
        self.assertIn(res_anon.status_code, [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN])

        # Usuario no-admin recibe 403 Forbidden
        self.client.force_authenticate(user=self.regular_user)
        res_user = self.client.patch(self.current_url, {'accent_primary': '#112233'}, format='json')
        self.assertEqual(res_user.status_code, status.HTTP_403_FORBIDDEN)

    def test_strict_hex_enum_and_url_allowlist_validation(self):
        self.client.force_authenticate(user=self.admin_user)

        # HEX inválido / intento de inyección CSS
        res_bad_hex = self.client.patch(
            self.current_url,
            {'bg_primary': '#000; background: url(javascript:alert(1))'},
            format='json',
        )
        self.assertEqual(res_bad_hex.status_code, status.HTTP_400_BAD_REQUEST)

        # Enum fuera de lista blanca
        res_bad_enum = self.client.patch(
            self.current_url,
            {'border_radius_scale': '99px; evil'},
            format='json',
        )
        self.assertEqual(res_bad_enum.status_code, status.HTTP_400_BAD_REQUEST)

        # URL insegura javascript:
        res_bad_url = self.client.patch(
            self.current_url,
            {'logo_url': 'javascript:alert(1)'},
            format='json',
        )
        self.assertEqual(res_bad_url.status_code, status.HTTP_400_BAD_REQUEST)

    def test_patch_persists_invalidates_cache_and_reset_restores_default(self):
        self.client.force_authenticate(user=self.admin_user)

        # Poblar caché
        self.client.get(self.current_url)

        # Guardar preset Marfil Editorial
        res_patch = self.client.patch(
            self.current_url,
            {
                'preset_name': 'marfil-editorial',
                'bg_primary': '#F7F4EE',
                'bg_surface': '#FFFFFF',
                'accent_primary': '#9A5B13',
                'border_radius_scale': 'sharp',
                'surface_style': 'solid',
                'button_variant': 'outline',
            },
            format='json',
        )
        self.assertEqual(res_patch.status_code, status.HTTP_200_OK)

        # GET posterior debe reflejar los cambios en BD (caché invalidado)
        res_after = self.client.get(self.current_url)
        self.assertEqual(res_after.status_code, status.HTTP_200_OK)
        self.assertEqual(res_after.data['preset_name'], 'marfil-editorial')
        self.assertEqual(res_after.data['bg_primary'], '#F7F4EE')
        self.assertEqual(res_after.data['border_radius_scale'], 'sharp')

        # Reset debe restaurar Ámbar Imperial
        res_reset = self.client.post(self.reset_url, {}, format='json')
        self.assertEqual(res_reset.status_code, status.HTTP_200_OK)
        self.assertEqual(res_reset.data['preset_name'], 'ambar-imperial')
        self.assertEqual(res_reset.data['accent_primary'], '#E5A93B')
