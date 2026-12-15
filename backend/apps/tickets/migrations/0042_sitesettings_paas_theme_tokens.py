# Generated manually for PaaS Theme Token System
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('tickets', '0041_theater_timezone'),
    ]

    operations = [
        migrations.AddField(
            model_name='sitesettings',
            name='accent_primary',
            field=models.CharField(default='#E5A93B', max_length=7),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='accent_secondary',
            field=models.CharField(default='#22A6B7', max_length=7),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='bg_primary',
            field=models.CharField(default='#080C0A', max_length=7),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='bg_surface',
            field=models.CharField(default='#0C0F0D', max_length=7),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='border_radius_scale',
            field=models.CharField(
                choices=[('sharp', 'Agudo (4px)'), ('modern', 'Moderno (12px)'), ('soft', 'Suave (20px)'), ('pill', 'Pill (9999px)')],
                default='soft',
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='button_variant',
            field=models.CharField(
                choices=[('solid', 'Sólido'), ('gradient', 'Degradado'), ('outline', 'Contorno')],
                default='solid',
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='favicon_url',
            field=models.CharField(blank=True, default='/favicon.ico', max_length=500),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='font_body',
            field=models.CharField(
                choices=[('outfit', 'Outfit (Moderno & Limpio)'), ('inter', 'Inter (UI Precisa)'), ('dm-sans', 'DM Sans (Editorial Geométrico)'), ('plus-jakarta', 'Plus Jakarta Sans (Contemporáneo)')],
                default='outfit',
                max_length=50,
            ),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='font_heading',
            field=models.CharField(
                choices=[('cormorant', 'Cormorant Garamond (Elegante & Místico)'), ('outfit', 'Outfit / Inter (Moderno & Tecnológico)'), ('cinzel', 'Cinzel Decorative (Editorial & Lujo)'), ('syne', 'Syne (Vanguardista & Artístico)')],
                default='cormorant',
                max_length=50,
            ),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='logo_url',
            field=models.CharField(blank=True, default='/logos/ms_ambar_logo_b.png', max_length=500),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='preset_name',
            field=models.CharField(
                choices=[('ambar-imperial', 'Ámbar Imperial'), ('obsidian-nocturno', 'Obsidian Nocturno'), ('marfil-editorial', 'Marfil Editorial'), ('bronce-grafito', 'Bronce & Grafito'), ('custom', 'Personalizado')],
                default='ambar-imperial',
                max_length=50,
            ),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='surface_style',
            field=models.CharField(
                choices=[('solid', 'Sólido'), ('glass_subtle', 'Glass Sutil'), ('glass_deep', 'Glass Profundo')],
                default='glass_subtle',
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='text_muted',
            field=models.CharField(default='#9CA3AF', max_length=7),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='text_primary',
            field=models.CharField(default='#F4F6F0', max_length=7),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='updated_at',
            field=models.DateTimeField(auto_now=True),
        ),
    ]
