# Generated manually for PaaS Button Engine Tokens
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('tickets', '0043_alter_sitesettings_custom_css'),
    ]

    operations = [
        migrations.AddField(
            model_name='sitesettings',
            name='button_animation',
            field=models.CharField(
                choices=[
                    ('NONE', 'Estático / Transición Suave'),
                    ('MAGNETIC_LIFT', 'Elevación + Escala 1.03'),
                    ('SHIMMER', 'Destello Diagonal Periódico'),
                    ('PULSE_GLOW', 'Pulso Respiratorio Luminoso'),
                    ('BORDER_BEAM', 'Haz de Luz en Contorno'),
                ],
                default='MAGNETIC_LIFT',
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='button_bg',
            field=models.CharField(default='#E5A93B', max_length=7),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='button_bg_end',
            field=models.CharField(default='#22A6B7', max_length=7),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='button_shape',
            field=models.CharField(
                choices=[
                    ('PILL', 'Cápsula (9999px)'),
                    ('ROUNDED', 'Moderno (12px)'),
                    ('SOFT', 'Suave (6px)'),
                    ('SHARP', 'Ejecutivo Recto (2px)'),
                    ('CHAMFERED', 'Biselado Geométrico'),
                ],
                default='ROUNDED',
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='button_style',
            field=models.CharField(
                choices=[
                    ('SOLID', 'Sólido Ejecutivo'),
                    ('GRADIENT', 'Degradado Dinámico'),
                    ('OUTLINE', 'Contorno Minimalista'),
                    ('GLASS', 'Cristal Translúcido'),
                    ('NEON_GLOW', 'Aura Luminosa'),
                ],
                default='SOLID',
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='button_text',
            field=models.CharField(default='#080C0A', max_length=7),
        ),
    ]
