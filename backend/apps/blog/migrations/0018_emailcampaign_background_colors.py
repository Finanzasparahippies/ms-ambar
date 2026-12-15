from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('blog', '0017_dailyemailquotacounter'),
    ]

    operations = [
        migrations.AddField(
            model_name='emailcampaign',
            name='email_background_color',
            field=models.CharField(
                blank=True,
                default='',
                help_text='Color HEX independiente para el lienzo exterior del correo (ej. #0A0A0A)',
                max_length=7,
            ),
        ),
        migrations.AddField(
            model_name='emailcampaign',
            name='card_background_color',
            field=models.CharField(
                blank=True,
                default='',
                help_text='Color HEX independiente para el contenedor principal del correo (ej. #FFFFFF)',
                max_length=7,
            ),
        ),
    ]
