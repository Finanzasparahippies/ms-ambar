from rest_framework import viewsets, permissions, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
import html as html_lib
from django.core.validators import validate_email
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import close_old_connections, transaction
from django.db.models import Q
from django.utils.html import strip_tags
from django.conf import settings
from django.utils import timezone
from .models import (
    Category,
    Post,
    NewsletterSubscriber,
    SESIdentityVerification,
    EmailCampaign,
    EmailCampaignRecipientLog,
    CampaignTemplateImage,
    MarketingList,
)
from .serializers import CategorySerializer, PostSerializer, NewsletterSubscriberSerializer, SESIdentityVerificationSerializer, EmailCampaignSerializer, CampaignTemplateImageSerializer, MarketingListSerializer
from .scheduling import parse_and_validate_schedule, scrub_error_message
from .utils import send_failover_email, set_brevo_quota_full
from .email_security import HEX_COLOR_RE, compute_contrast_ratio, is_light_hex, sanitize_email_html
from config.email_waterfall import is_brevo_webhook_event_duplicate
from config.email_deliverability import (
    STREAM_MARKETING,
    STREAM_TRANSACTIONAL,
    build_aligned_message_id,
    html_to_clean_text,
    sanitize_header_value,
)
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from rest_framework.views import APIView
import logging
import requests
import threading
import uuid

logger = logging.getLogger(__name__)

class StandardResultsSetPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = 'page_size'
    max_page_size = 1000

    def paginate_queryset(self, queryset, request, view=None):
        if request.query_params.get('all') == 'true':
            return None
        return super().paginate_queryset(queryset, request, view)

class IsAdminOrReadOnly(permissions.BasePermission):
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return request.user and request.user.is_authenticated and request.user.is_staff

def send_newsletter_email(post):
    subscribers = NewsletterSubscriber.objects.filter(is_active=True)
    if not subscribers.exists():
        return
        
    subject = f"✨ Nueva Crónica: {post.title} - Ms Ambar"
    
    # Generate full absolute URL for image if present
    image_url = ""
    if post.image:
        image_url = post.image.url
        # If it's a relative path, prefix with frontend or api URL
        if not image_url.startswith('http'):
            # Fallback to local host default or settings configuration
            api_url = getattr(settings, 'BACKEND_URL', 'http://localhost:8000')
            image_url = f"{api_url}{image_url}"
        if "res.cloudinary.com" in image_url or "/upload/" in image_url:
            if "/upload/" in image_url and "f_auto" not in image_url:
                parts = image_url.split("/upload/", 1)
                image_url = f"{parts[0]}/upload/f_auto,q_auto,w_800/{parts[1]}"

    # Clean HTML layout matching ms-ambar aesthetics (optimized for Primary Inbox)
    api_base = (getattr(settings, 'BACKEND_URL', '') or settings.FRONTEND_URL or 'https://msambar.com').rstrip('/')
    safe_post_title = html_lib.escape(post.title or '', quote=True)
    for sub in subscribers:
        sub_token = getattr(sub, 'token', None) or str(sub.id)
        unsub_api_url = f"{api_base}/api/blog/subscribers/unsubscribe/?token={sub_token}"
        unsub_web_url = f"{settings.FRONTEND_URL}/ambar-te-escribe?unsubscribe={sub.email}"
        html_content = f"""
        <html>
          <head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
          </head>
          <body style="background-color: #080C0A; color: #F4F6F0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; padding: 32px 16px; margin: 0;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; margin: 0 auto; background: #0B0F0D; border: 1px solid rgba(229, 169, 59, 0.16); border-radius: 20px;">
              <tr>
                <td style="padding: 36px 32px;">
                  
                  <!-- Header -->
                  <div style="text-align: center; margin-bottom: 32px;">
                    <img src="{settings.FRONTEND_URL}/logos/ms_ambar_monograma_b.png" alt="Ms Ambar" width="52" height="52" style="width: 52px; height: 52px; object-fit: contain; display: block; margin: 0 auto 12px auto;" />
                    <h1 style="color: #F4F6F0; font-size: 22px; font-weight: 800; letter-spacing: -0.03em; margin: 0; font-style: italic;">Ms Ambar</h1>
                  </div>
                  
                  <!-- Post cover image if exists -->
                  {f"<div style='border-radius: 16px; overflow: hidden; margin-bottom: 24px;'><img src='{image_url}' alt='{safe_post_title}' style='width: 100%; height: auto; display: block;' /></div>" if image_url else ""}
                  
                  <!-- Content -->
                  <h2 style="color: #F4F6F0; font-size: 24px; font-weight: 800; line-height: 1.25; margin-top: 0; margin-bottom: 18px;">{safe_post_title}</h2>
                  
                  <div style="color: #E2E6DF; font-size: 15px; line-height: 1.75; margin-bottom: 28px;">
                    {post.content}
                  </div>
                  
                  <!-- Button link -->
                  <div style="text-align: center; margin-bottom: 32px;">
                    <a href="{settings.FRONTEND_URL}/ambar-te-escribe" style="background-color: #E5A93B; color: #080C0A; padding: 14px 28px; border-radius: 12px; font-size: 13px; font-weight: 800; text-decoration: none; display: inline-block;">
                      Leer entrada completa
                    </a>
                  </div>

                  <!-- Footer -->
                  <div style="text-align: center; border-top: 1px solid rgba(244, 246, 240, 0.08); padding-top: 20px; margin-top: 32px; color: #9CA3AF; font-size: 12px; line-height: 1.6;">
                    <p style="margin: 0 0 8px 0;">Recibiste este correo porque estás suscrito a las cartas de Ms Ambar.</p>
                    <p style="margin: 0;">
                      <a href="{unsub_web_url}" style="color: #E5A93B; text-decoration: underline;">Desuscribirse</a>
                    </p>
                  </div>
                  
                </td>
              </tr>
            </table>
          </body>
        </html>
        """
        html_minified = _minify_email_html(html_content)
        text_content = html_to_clean_text(html_minified)
        _warn_if_html_oversized(html_minified, f"newsletter post:{post.id} → {sub.email}")
        try:
            unique_msg_id = build_aligned_message_id()
            send_failover_email(
                subject,
                html_minified,
                text_content,
                [sub.email],
                unsubscribe_url=unsub_api_url,
                headers={'Message-ID': unique_msg_id},
                stream=STREAM_MARKETING,
            )
        except Exception as e:
            logger.error(f"Error sending newsletter email to {sub.email} via all failover providers: {e}")

def send_welcome_email(subscriber):
    subject = "Bienvenido a las cartas de Ms Ambar"
    safe_name = html_lib.escape(subscriber.name or '', quote=True)
    
    # Clean 1:1 personal welcome email (Transactional stream: no bulk headers or promo watermarks)
    html_content = f"""
    <html>
      <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
      </head>
      <body style="background-color: #080C0A; color: #F4F6F0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; padding: 32px 16px; margin: 0;">
        <div style="max-width: 580px; margin: 0 auto; background: #0B0F0D; border: 1px solid rgba(229, 169, 59, 0.16); padding: 36px 32px; border-radius: 20px;">
          
          <!-- Header -->
          <div style="text-align: center; margin-bottom: 28px;">
            <img src="{settings.FRONTEND_URL}/logos/ms_ambar_monograma_b.png" alt="Ms Ambar" width="52" height="52" style="width: 52px; height: 52px; object-fit: contain; display: block; margin: 0 auto 12px auto;" />
            <h1 style="color: #F4F6F0; font-size: 22px; font-weight: 800; letter-spacing: -0.03em; margin: 0; font-style: italic;">Ms Ambar</h1>
          </div>
          
          <!-- Content -->
          <h2 style="color: #F4F6F0; font-size: 22px; font-weight: 800; line-height: 1.3; margin-top: 0; margin-bottom: 16px; text-align: center;">
            {f"Hola, {safe_name}." if safe_name else "Gracias por acompañarnos."}
          </h2>
          
          <div style="color: #E2E6DF; font-size: 15px; line-height: 1.75; margin-bottom: 28px; text-align: center;">
            {f"Gracias por unirte a nuestro viaje. " if safe_name else ""}A partir de ahora recibirás nuestras crónicas, próximas fechas de presentaciones y novedades de Ms Ambar.
          </div>
          
          <!-- Button link -->
          <div style="text-align: center; margin-bottom: 28px;">
            <a href="{settings.FRONTEND_URL}/tour" style="background-color: #E5A93B; color: #080C0A; padding: 14px 28px; border-radius: 12px; font-size: 13px; font-weight: 800; text-decoration: none; display: inline-block;">
              Ver próximas fechas del tour
            </a>
          </div>
          
          <!-- Footer -->
          <div style="text-align: center; border-top: 1px solid rgba(244, 246, 240, 0.08); padding-top: 20px; margin-top: 28px; color: #9CA3AF; font-size: 12px; line-height: 1.6;">
            <p style="margin: 0 0 8px 0;">Recibiste este correo porque te suscribiste en nuestro sitio web.</p>
            <p style="margin: 0;"><a href="{settings.FRONTEND_URL}/ambar-te-escribe?unsubscribe={subscriber.email}" style="color: #E5A93B; text-decoration: underline;">Desuscribirse</a></p>
          </div>
          
        </div>
      </body>
    </html>
    """
    
    html_minified = _minify_email_html(html_content)
    text_content = html_to_clean_text(html_minified)
    _warn_if_html_oversized(html_minified, f"welcome → {subscriber.email}")
    try:
        send_failover_email(
            subject,
            html_minified,
            text_content,
            [subscriber.email],
            headers={'Message-ID': build_aligned_message_id()},
            stream=STREAM_TRANSACTIONAL,
        )
    except Exception as e:
        logger.error(f"Error sending welcome newsletter email to {subscriber.email} via all failover providers: {e}")

class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [IsAdminOrReadOnly]

class PostViewSet(viewsets.ModelViewSet):
    queryset = Post.objects.all()
    serializer_class = PostSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        user = self.request.user
        if user and user.is_authenticated and user.is_staff:
            return Post.objects.all().order_by('-created_at')
        return Post.objects.filter(is_published=True).order_by('-created_at')

    def perform_create(self, serializer):
        post = serializer.save()
        if post.is_published and not post.is_notified:
            threading.Thread(target=send_newsletter_email, args=(post,), daemon=True).start()
            post.is_notified = True
            post.save()

    def perform_update(self, serializer):
        post = serializer.save()
        if post.is_published and not post.is_notified:
            threading.Thread(target=send_newsletter_email, args=(post,), daemon=True).start()
            post.is_notified = True
            post.save()

from django.db.models import Q

from config.anti_spam import validate_registration_anti_spam

class NewsletterSubscriberViewSet(viewsets.ModelViewSet):
    serializer_class = NewsletterSubscriberSerializer
    pagination_class = StandardResultsSetPagination

    def create(self, request, *args, **kwargs):
        is_valid, error_msg = validate_registration_anti_spam(request.data, request=request)
        if not is_valid:
            return Response({"email": [error_msg]}, status=status.HTTP_400_BAD_REQUEST)
        return super().create(request, *args, **kwargs)

    def get_queryset(self):
        qs = NewsletterSubscriber.objects.all().order_by('-created_at')
        search = self.request.query_params.get('search', '').strip()
        if search:
            qs = qs.filter(Q(email__icontains=search) | Q(name__icontains=search))
            
        list_id = self.request.query_params.get('marketing_list_id') or self.request.query_params.get('list_id')
        if list_id:
            try:
                qs = qs.filter(marketing_list_id=int(list_id))
            except (ValueError, TypeError):
                pass
                
        is_active = self.request.query_params.get('is_active')
        if is_active is not None and is_active != '':
            if is_active.lower() in ['true', '1']:
                qs = qs.filter(is_active=True)
            elif is_active.lower() in ['false', '0']:
                qs = qs.filter(is_active=False)

        is_premium = self.request.query_params.get('is_premium')
        if is_premium is not None and is_premium != '':
            if is_premium.lower() in ['true', '1']:
                qs = qs.filter(is_premium=True)
            elif is_premium.lower() in ['false', '0']:
                qs = qs.filter(is_premium=False)

        return qs
    
    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'destroy']:
            # Require staff/admin to view/delete subscribers
            return [permissions.IsAdminUser()]
        return [permissions.AllowAny()]

    def perform_create(self, serializer):
        subscriber = serializer.save()
        threading.Thread(target=send_welcome_email, args=(subscriber,), daemon=True).start()

    @action(detail=False, methods=['post'], permission_classes=[permissions.AllowAny])
    def unsubscribe(self, request):
        email = request.data.get('email')
        if not email:
            return Response({"error": "El correo electrónico es requerido."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            subscriber = NewsletterSubscriber.objects.get(email=email)
            subscriber.is_active = False
            subscriber.save()
            return Response({"message": "Te has desuscrito con éxito del newsletter de Ms Ambar."}, status=status.HTTP_200_OK)
        except NewsletterSubscriber.DoesNotExist:
            return Response({"error": "Este correo no se encuentra registrado."}, status=status.HTTP_404_NOT_FOUND)

    @action(detail=False, methods=['post'], url_path='import_csv', permission_classes=[permissions.IsAdminUser])
    def import_csv(self, request):
        import csv
        import io
        import datetime
        from django.utils.dateparse import parse_datetime
        from django.db import transaction
        
        file = request.FILES.get('file')
        marketing_list_id = request.data.get('marketing_list_id')
        marketing_list = None
        if marketing_list_id:
            try:
                from .models import MarketingList
                marketing_list = MarketingList.objects.get(id=marketing_list_id)
            except MarketingList.DoesNotExist:
                return Response({"error": "La lista de marketing especificada no existe."}, status=status.HTTP_400_BAD_REQUEST)
        
        if not file:
            logger.warning("[import_csv] No se proporcionó ningún archivo CSV.")
            return Response({"error": "No se proporcionó ningún archivo CSV."}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            # Let's decode safely with utf-8-sig to handle BOM if present
            csv_data = file.read().decode('utf-8-sig')
            csv_file = io.StringIO(csv_data)
            # Support comma, semicolon, or tab separation if needed, but csv.DictReader is standard
            # We can sniff delimiter or default to comma
            sample = csv_data[:1024]
            delimiter = ','
            if '\t' in sample:
                delimiter = '\t'
            elif ';' in sample and ',' not in sample:
                delimiter = ';'
            
            csv_file.seek(0)
            reader = csv.DictReader(csv_file, delimiter=delimiter)
        except Exception as e:
            logger.error(f"[import_csv] Error al leer el archivo CSV: {str(e)}")
            return Response({"error": f"Error al leer el archivo: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)

        # Parse all rows in memory first to optimize DB queries
        email_to_row = {}
        row_count = 0
        for row in reader:
            row_count += 1
            # Clean keys by stripping whitespace, ignoring None keys, and preventing strip errors on lists/None values
            row = { k.strip(): (v.strip() if isinstance(v, str) else '') for k, v in row.items() if k }
            
            email = row.get('email')
            if not email:
                email_key = next((k for k in row.keys() if k and 'email' in k.lower()), None)
                if email_key:
                    email = row[email_key]
            
            if not email:
                continue
                
            email = email.strip()
            # If the email is empty after stripping, skip
            if not email:
                continue
            email_to_row[email] = row

        total_unique_emails = len(email_to_row)
        logger.info(f"[import_csv] Procesando archivo con {row_count} filas. Encontrados {total_unique_emails} correos únicos.")

        if total_unique_emails == 0:
            logger.info("[import_csv] No se encontraron correos válidos para importar.")
            return Response({
                "message": "Se procesaron 0 suscriptores con éxito.",
                "errors": []
            }, status=status.HTTP_200_OK)

        # Fetch existing subscribers in one single query
        emails_list = list(email_to_row.keys())
        try:
            existing_subscribers = {
                s.email: s for s in NewsletterSubscriber.objects.filter(email__in=emails_list)
            }
            logger.info(f"[import_csv] Encontrados {len(existing_subscribers)} suscriptores existentes en base de datos.")
        except Exception as e:
            logger.error(f"[import_csv] Error al consultar suscriptores existentes: {str(e)}")
            return Response({"error": f"Error de base de datos al consultar suscriptores: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        subscribers_to_create = []
        subscribers_to_update = []
        errors = []
        imported_count = 0

        for email, row in email_to_row.items():
            status_val = row.get('status', '').lower().strip()
            is_active = True
            if status_val in ['inactive', 'unsubscribed', 'unactive', 'false', '0']:
                is_active = False
            
            name_val = row.get('name', '').strip()
            subscriber_id_val = row.get('subscriber_id') or None
            api_subscription_id_val = row.get('api_subscription_id') or None
            tags_val = row.get('tags', '').strip()
            
            # Map 'premium?' or 'premium'
            premium_raw = row.get('premium?') or row.get('premium', '')
            is_premium_val = premium_raw.lower().strip() in ['true', '1', 'yes', 'si', 'y']
            
            created_at_raw = row.get('created_at', '').strip()
            created_at_val = None
            if created_at_raw:
                created_at_val = parse_datetime(created_at_raw)
                if not created_at_val:
                    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"):
                        try:
                            naive_dt = datetime.datetime.strptime(created_at_raw, fmt)
                            created_at_val = timezone.make_aware(naive_dt)
                            break
                        except Exception:
                            continue

            try:
                if email in existing_subscribers:
                    # Update existing model instance in memory
                    subscriber = existing_subscribers[email]
                    subscriber.is_active = is_active
                    if name_val:
                        subscriber.name = name_val
                    if subscriber_id_val:
                        subscriber.subscriber_id = subscriber_id_val
                    if api_subscription_id_val:
                        subscriber.api_subscription_id = api_subscription_id_val
                    if tags_val:
                        subscriber.tags = tags_val
                    subscriber.is_premium = is_premium_val
                    if created_at_val:
                        subscriber.created_at = created_at_val
                    subscribers_to_update.append(subscriber)
                else:
                    # Create new model instance in memory
                    kwargs = {
                        'email': email,
                        'is_active': is_active,
                        'name': name_val,
                        'subscriber_id': subscriber_id_val,
                        'api_subscription_id': api_subscription_id_val,
                        'tags': tags_val,
                        'is_premium': is_premium_val,
                    }
                    if created_at_val:
                        kwargs['created_at'] = created_at_val
                    
                    subscriber = NewsletterSubscriber(**kwargs)
                    subscribers_to_create.append(subscriber)
                
                imported_count += 1
            except Exception as e:
                err_msg = f"Error al parsear datos de {email}: {str(e)}"
                errors.append(err_msg)
                logger.error(f"[import_csv] {err_msg}")

        # Perform atomic bulk database transactions
        try:
            with transaction.atomic():
                if subscribers_to_create:
                    logger.info(f"[import_csv] Guardando en lote (bulk_create) {len(subscribers_to_create)} nuevos suscriptores...")
                    NewsletterSubscriber.objects.bulk_create(subscribers_to_create)
                if subscribers_to_update:
                    logger.info(f"[import_csv] Actualizando en lote (bulk_update) {len(subscribers_to_update)} suscriptores existentes...")
                    fields_to_update = ['is_active', 'name', 'subscriber_id', 'api_subscription_id', 'tags', 'is_premium', 'created_at']
                    NewsletterSubscriber.objects.bulk_update(subscribers_to_update, fields_to_update)
                
                # Si se especificó una lista de marketing, asociamos los suscriptores a ella
                if marketing_list:
                    all_imported_subs = NewsletterSubscriber.objects.filter(email__in=emails_list)
                    marketing_list.subscribers.add(*all_imported_subs)
                    logger.info(f"[import_csv] Vinculados {all_imported_subs.count()} suscriptores a la lista: {marketing_list.name}")
            
            logger.info(f"[import_csv] Importación completada con éxito. Creados: {len(subscribers_to_create)}, Actualizados: {len(subscribers_to_update)}, Errores: {len(errors)}")
        except Exception as e:
            err_msg = f"Error al ejecutar operaciones bulk en base de datos: {str(e)}"
            logger.error(f"[import_csv] {err_msg}")
            return Response({"error": err_msg}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({
            "message": f"Se procesaron {imported_count} suscriptores con éxito.",
            "errors": errors
        }, status=status.HTTP_200_OK)

class SESIdentityVerificationViewSet(viewsets.ModelViewSet):
    queryset = SESIdentityVerification.objects.all()
    serializer_class = SESIdentityVerificationSerializer
    
    def get_permissions(self):
        if self.action == 'webhook':
            return [permissions.AllowAny()]
        return [permissions.IsAdminUser()]

    @action(detail=False, methods=['post'], url_path='webhook')
    def webhook(self, request):
        """
        Webhook Endpoint to process notifications of AWS SNS about Bounces and Complaints
        from Amazon SES.
        """
        import json
        
        # AWS SNS sends payload as raw body content
        try:
            data = json.loads(request.body)
        except ValueError:
            return Response("Invalid JSON", status=status.HTTP_400_BAD_REQUEST)

        # 1. Process AWS SNS subscription confirmation
        message_type = request.headers.get('x-amz-sns-message-type')
        if message_type == 'SubscriptionConfirmation':
            subscribe_url = data.get('SubscribeURL')
            if subscribe_url:
                try:
                    requests.get(subscribe_url, timeout=5.0)
                    logger.info("SNS Subscription confirmed successfully.")
                except requests.exceptions.RequestException as e:
                    logger.warning(f"Failed to confirm SNS subscription: {e}")
                    return Response("Failed to confirm subscription", status=status.HTTP_502_BAD_GATEWAY)
                return Response("Subscribed", status=status.HTTP_200_OK)

        # 2. Process delivery notification
        if message_type == 'Notification':
            try:
                message = json.loads(data.get('Message', '{}'))
                notification_type = message.get('notificationType')

                # Bounces
                if notification_type == 'Bounce':
                    bounce = message.get('bounce', {})
                    bounce_type = bounce.get('bounceType')
                    
                    if bounce_type == 'Permanent':
                        bounced_recipients = bounce.get('bouncedRecipients', [])
                        for recipient in bounced_recipients:
                            email = recipient.get('emailAddress')
                            try:
                                sub = NewsletterSubscriber.objects.get(email=email)
                                sub.is_active = False
                                sub.save()
                                logger.info(f"Subscriber {email} deactivated due to Hard Bounce.")
                            except NewsletterSubscriber.DoesNotExist:
                                logger.warning(f"SES bounce recibido para suscriptor inexistente: {email}")

                # Complaints
                elif notification_type == 'Complaint':
                    complaint = message.get('complaint', {})
                    complained_recipients = complaint.get('complainedRecipients', [])
                    for recipient in complained_recipients:
                        email = recipient.get('emailAddress')
                        try:
                            sub = NewsletterSubscriber.objects.get(email=email)
                            sub.is_active = False
                            sub.save()
                            logger.info(f"Subscriber {email} deactivated due to Complaint/Spam report.")
                        except NewsletterSubscriber.DoesNotExist:
                            logger.warning(f"SES complaint recibido para suscriptor inexistente: {email}")
            except Exception as e:
                logger.error(f"[SES Webhook] Error procesando notificación SNS: {e}", exc_info=True)
                return Response("Error procesado internamente", status=status.HTTP_200_OK)

        return Response("OK", status=status.HTTP_200_OK)


def _minify_email_html(html: str) -> str:
    """
    Minificación segura de HTML de email.
    - Elimina comentarios HTML (excepto condicionales MSO/IE <!--[if...).
    - Colapsa whitespace ENTRE etiquetas contiguas FUERA de bloques <style>.
    - Normaliza tabs y espacios múltiples en línea (sin tocar newlines de poemas).
    Preserva íntegramente el contenido de <style>...</style> para que los
    media queries y sus reglas CSS mantengan su estructura original.
    """
    import re as _re

    # Eliminar comentarios HTML preservando condicionales MSO
    html = _re.sub(r'<!--(?!\[if).*?-->', '', html, flags=_re.DOTALL)

    # Separar bloques <style>...</style> del resto para procesarlos por separado
    style_blocks: list[str] = []

    def _stash_style(m: '_re.Match[str]') -> str:
        style_blocks.append(m.group(0))
        return f'\x00STYLE{len(style_blocks) - 1}\x00'

    html = _re.sub(r'<style[^>]*>.*?</style>', _stash_style, html, flags=_re.DOTALL | _re.IGNORECASE)

    # Colapsar whitespace entre etiquetas sólo en el HTML fuera de <style>
    html = _re.sub(r'>\s+<', '><', html)
    # Normalizar tabs/espacios múltiples en la misma línea
    html = _re.sub(r'[ \t]+', ' ', html)

    # Restaurar bloques <style> intactos
    for idx, block in enumerate(style_blocks):
        html = html.replace(f'\x00STYLE{idx}\x00', block)

    return html.strip()


def _warn_if_html_oversized(html: str, context: str = '') -> None:
    """Emite logger.warning si el HTML supera 98KB (umbral previo al límite de 102KB de Gmail)."""
    size_bytes = len(html.encode('utf-8'))
    if size_bytes > 98_000:
        logger.warning(
            f"[EMAIL SIZE WARNING] HTML de campaña roza el límite de Gmail (102KB). "
            f"Tamaño actual: {size_bytes / 1024:.1f}KB. Contexto: {context}. "
            f"Considera reducir imágenes o contenido del poema."
        )


def get_campaign_html_template(campaign, sub_email, base_url=None):
    import re
    
    if base_url:
        api_url = base_url.rstrip('/')
    else:
        api_url = getattr(settings, 'BACKEND_URL', 'http://localhost:8000').rstrip('/')
    
    def clean_media_url(url, api_url_val):
        if not url:
            return ""
        if not url.startswith('http://') and not url.startswith('https://'):
            if not url.startswith('/'):
                url = '/' + url
            url = f"{api_url_val}{url}"
        elif "/media/" in url:
            parts = url.split("/media/", 1)
            url = f"{api_url_val}/media/{parts[1]}"
        if "res.cloudinary.com" in url or "/upload/" in url:
            if "/upload/" in url and "f_auto" not in url:
                parts = url.split("/upload/", 1)
                url = f"{parts[0]}/upload/f_auto,q_auto,w_800/{parts[1]}"
        return url

    def get_hover_color(hex_str):
        if not hex_str:
            return "#d97706"
        clean_hex = hex_str.lstrip('#')
        if len(clean_hex) == 3:
            clean_hex = ''.join(c * 2 for c in clean_hex)
        if len(clean_hex) != 6:
            return hex_str
        try:
            r = int(clean_hex[0:2], 16)
            g = int(clean_hex[2:4], 16)
            b = int(clean_hex[4:6], 16)
        except ValueError:
            return hex_str
        
        # Relative luminance
        luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
        factor = 0.15
        
        if luminance > 0.5:
            # Light color -> darken
            new_r = max(0, int(r * (1 - factor)))
            new_g = max(0, int(g * (1 - factor)))
            new_b = max(0, int(b * (1 - factor)))
        else:
            # Dark color -> lighten
            new_r = min(255, int(r + (255 - r) * factor))
            new_g = min(255, int(g + (255 - g) * factor))
            new_b = min(255, int(b + (255 - b) * factor))
            
        return f"#{new_r:02x}{new_g:02x}{new_b:02x}"

    hover_css_rules = []
    style = campaign.template_type
    
    # Defaults (minimalist Carbon style)
    bg_color = "#06070b"
    card_bg = "#0c0d13"
    border_style = "1px solid rgba(255, 255, 255, 0.05)"
    text_color = "#F4F6F0"
    accent_color = "#f59e0b"
    font_family = "Georgia, Garamond, serif"
    badge_bg = "rgba(255, 191, 0, 0.15)"
    
    if style == 'moss':
        bg_color = "#0b130e"
        card_bg = "#122017"
        border_style = "1px solid #2e4d38"
        text_color = "#f5fbf7"
        accent_color = "#82c99b"
        font_family = "'Garamond', serif"
        badge_bg = "rgba(130, 201, 155, 0.15)"
    elif style == 'cosmic':
        bg_color = "#05050f"
        card_bg = "#0c0a1a"
        border_style = "1px solid #4a154b"
        text_color = "#F4F6F0"
        accent_color = "#c084fc"
        font_family = "'Georgia', serif"
        badge_bg = "rgba(192, 132, 252, 0.15)"
    elif style == 'glow':
        bg_color = "#0f0b07"
        card_bg = "#1a130c"
        border_style = "1px solid #d97706"
        text_color = "#fffdfa"
        accent_color = "#f59e0b"
        font_family = "'Georgia', serif"
        badge_bg = "rgba(245, 158, 11, 0.15)"
    elif style == 'mist':
        bg_color = "#0f1115"
        card_bg = "#181b22"
        border_style = "1px solid #374151"
        text_color = "#f3f4f6"
        accent_color = "#06b6d4"
        font_family = "'Georgia', serif"
        badge_bg = "rgba(6, 182, 212, 0.15)"
        
    # Map typography without external @import font trackers (reduces Gmail CSS stripping & Promotions weight)
    font_configs = {
        'serif': {
            'import': "",
            'family': "Georgia, Garamond, serif"
        },
        'playfair': {
            'import': "",
            'family': "'Playfair Display', Georgia, serif"
        },
        'cinzel': {
            'import': "",
            'family': "'Cinzel', Georgia, serif"
        },
        'garamond': {
            'import': "",
            'family': "'Cormorant Garamond', 'Times New Roman', Georgia, serif"
        },
        'montserrat': {
            'import': "",
            'family': "'Montserrat', -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
        },
        'pinyon': {
            'import': "",
            'family': "'Pinyon Script', Georgia, cursive"
        }
    }

    title_font_key = getattr(campaign, 'title_font_family', 'serif')
    body_font_key = getattr(campaign, 'font_family', 'serif')
    footer_font_key = getattr(campaign, 'footer_font_family', 'serif')

    title_font_config = font_configs.get(title_font_key, font_configs['serif'])
    body_font_config = font_configs.get(body_font_key, font_configs['serif'])
    footer_font_config = font_configs.get(footer_font_key, font_configs['serif'])

    unique_imports = {title_font_config['import'], body_font_config['import'], footer_font_config['import']}
    font_import = "\n".join([imp for imp in unique_imports if imp])

    title_font_family = title_font_config['family']
    body_font_family = body_font_config['family']
    footer_font_family = footer_font_config['family']

    custom_styles = getattr(campaign, 'custom_styles', {}) or {}
    sender_name = custom_styles.get('sender_name', 'Ms Ambar')

    # Theme-decoupled independent background overrides (strict #RRGGBB)
    explicit_email_bg = (getattr(campaign, 'email_background_color', '') or custom_styles.get('email_background_color') or '').strip()
    explicit_card_bg = (getattr(campaign, 'card_background_color', '') or custom_styles.get('card_background_color') or '').strip()
    if HEX_COLOR_RE.match(explicit_email_bg):
        bg_color = explicit_email_bg.upper()
    if HEX_COLOR_RE.match(explicit_card_bg):
        card_bg = explicit_card_bg.upper()

    bg_url = ""
    overlay_style = ""
    if campaign.bg_image:
        bg_url = clean_media_url(campaign.bg_image.url, api_url)
        overlay_alpha = round(1.0 - campaign.bg_opacity, 2)
        if overlay_alpha < 0: overlay_alpha = 0
        if overlay_alpha > 1: overlay_alpha = 1

        theme_rgb = "12, 13, 19"
        if HEX_COLOR_RE.match(card_bg):
            clean_c = card_bg.lstrip('#')
            theme_rgb = f"{int(clean_c[0:2], 16)}, {int(clean_c[2:4], 16)}, {int(clean_c[4:6], 16)}"

        # Gmail strips linear-gradient() inside background-image, so use pure url(...) on the <td>
        # and apply any opacity tint via an inner wrapper div when overlay_alpha > 0.
        bg_style = (
            f"background-image: url('{bg_url}'); "
            f"background-position: {campaign.bg_position}; "
            f"background-repeat: no-repeat; "
            f"background-size: cover;"
        )
        if overlay_alpha > 0:
            overlay_style = f"background-color: rgba({theme_rgb}, {overlay_alpha}); "
    else:
        bg_style = ""

    card_is_light = is_light_hex(card_bg)
    if card_is_light:
        text_color = '#1A1A1E'
        if not explicit_card_bg:
            border_style = border_style
        else:
            border_style = '1px solid rgba(0, 0, 0, 0.08)'
    elif explicit_card_bg:
        text_color = '#F4F6F0'
        border_style = '1px solid rgba(255, 255, 255, 0.08)'

    sender_name_color = '#111113' if card_is_light else '#F4F6F0'
    divider_color = 'rgba(0, 0, 0, 0.08)' if card_is_light else 'rgba(244, 246, 240, 0.06)'
    watermark_color = 'rgba(24, 24, 27, 0.45)' if card_is_light else 'rgba(244, 246, 240, 0.15)'
    default_title_color = '#111113' if card_is_light else '#F4F6F0'
    default_footer_color = '#52525B' if card_is_light else 'rgba(244, 246, 240, 0.35)'
    
    # Desktop defaults & overrides (readable centered container on desktop, 100% fluid on smaller viewports)
    card_max_width_desktop = custom_styles.get('card_max_width_desktop', '640px') or '640px'
    mso_width_match = re.match(r'^(\d+)px$', str(card_max_width_desktop).strip(), re.IGNORECASE)
    mso_table_width = mso_width_match.group(1) if mso_width_match else '640'
    card_padding_desktop = custom_styles.get('card_padding_desktop', '32px 24px')
    title_font_size_desktop = custom_styles.get('title_font_size_desktop', '26px')
    body_font_size_desktop = custom_styles.get('body_font_size_desktop', '16px')
    body_alignment_desktop = custom_styles.get('body_alignment', 'center')
    body_alignment_desktop = custom_styles.get('body_alignment_desktop', body_alignment_desktop)
    
    # Tablet overrides (fall back to desktop values if not configured)
    card_padding_tablet = custom_styles.get('card_padding_tablet', card_padding_desktop)
    title_font_size_tablet = custom_styles.get('title_font_size_tablet', '22px')
    body_font_size_tablet = custom_styles.get('body_font_size_tablet', '15px')
    body_alignment_tablet = custom_styles.get('body_alignment_tablet', body_alignment_desktop)
    
    # Mobile overrides (fall back to tablet/desktop values if not configured)
    card_padding_mobile = custom_styles.get('card_padding_mobile', '16px')
    title_font_size_mobile = custom_styles.get('title_font_size_mobile', '18px')
    body_font_size_mobile = custom_styles.get('body_font_size_mobile', '14px')
    body_alignment_mobile = custom_styles.get('body_alignment_mobile', body_alignment_tablet)

    # Image responsive overrides
    img_style = campaign.image_style or {}
    image_width_desktop = img_style.get('width', '100%')
    image_align_desktop = img_style.get('align', 'center')
    image_radius = img_style.get('radius', '20px')

    image_width_tablet = custom_styles.get('image_width_tablet', image_width_desktop)
    image_align_tablet = custom_styles.get('image_align_tablet', image_align_desktop)
    
    image_width_mobile = custom_styles.get('image_width_mobile', image_width_tablet)
    image_align_mobile = custom_styles.get('image_align_mobile', image_align_tablet)

    # CTA responsive overrides
    cta_alignment_desktop = custom_styles.get('cta_alignment', 'center')
    cta_alignment_desktop = custom_styles.get('cta_alignment_desktop', cta_alignment_desktop)
    cta_alignment_tablet = custom_styles.get('cta_alignment_tablet', cta_alignment_desktop)
    cta_alignment_mobile = custom_styles.get('cta_alignment_mobile', cta_alignment_tablet)

    cover_image_url = ""
    if getattr(campaign, 'image', None) and campaign.image:
        try:
            cover_image_url = campaign.image.url
        except Exception:
            pass
    if not cover_image_url and hasattr(campaign, 'cover_image_url') and campaign.cover_image_url:
        cover_image_url = campaign.cover_image_url
    if not cover_image_url and hasattr(campaign, 'post') and campaign.post and getattr(campaign.post, 'image', None):
        try:
            cover_image_url = campaign.post.image.url
        except Exception:
            pass

    if cover_image_url:
        cover_image_url = clean_media_url(cover_image_url, api_url)
        if not cover_image_url.startswith('http'):
            site_url = getattr(settings, 'SITE_URL', None) or getattr(settings, 'BACKEND_URL', 'http://localhost:8000')
            cover_image_url = f"{site_url.rstrip('/')}{cover_image_url if cover_image_url.startswith('/') else '/' + cover_image_url}"

    logger.info(f"Email cover image resolved: {cover_image_url}")

    image_html = ""
    if cover_image_url:
        wrapper_style = "margin-bottom: 30px;"
        if image_align_desktop == 'center':
            wrapper_style += " text-align: center;"
        elif image_align_desktop == 'left':
            wrapper_style += " text-align: left;"
        elif image_align_desktop == 'right':
            wrapper_style += " text-align: right;"
            
        safe_cover_alt = html_lib.escape(
            re.sub(r'<[^>]*>', '', getattr(campaign, 'email_title', '') or campaign.subject or 'Ms Ambar').strip()[:120],
            quote=True,
        ) or 'Ms Ambar'
        image_html = f"""
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom: 24px;">
          <tr>
            <td align="{image_align_desktop}" style="padding: 0;">
              <div class="email-cover-wrapper" style="{wrapper_style}">
                  <img class="email-cover-image" src="{cover_image_url}" alt="{safe_cover_alt}" width="100%" style="width: {image_width_desktop}; max-width: 100%; height: auto; border-radius: {image_radius}; border: {border_style}; display: inline-block;" />
              </div>
            </td>
          </tr>
        </table>
        """

    custom_styles = getattr(campaign, 'custom_styles', {}) or {}
    
    # Title Styles (with automatic WCAG contrast fallback when background is transparent)
    title_color = custom_styles.get('title_color') or default_title_color
    title_bg_color = custom_styles.get('title_bg_color', 'transparent')
    title_bg_image = custom_styles.get('title_bg_image', '')
    if (not title_bg_color or title_bg_color == 'transparent') and not title_bg_image:
        normalized_title_hex = title_color.strip() if isinstance(title_color, str) else ''
        if normalized_title_hex.lower() == '#fff':
            normalized_title_hex = '#FFFFFF'
        if HEX_COLOR_RE.match(normalized_title_hex) and HEX_COLOR_RE.match(card_bg):
            if compute_contrast_ratio(normalized_title_hex, card_bg) < 2.5:
                logger.warning(
                    f"[EMAIL CONTRAST FALLBACK] title_color={title_color} has low contrast against card_bg={card_bg}; using {default_title_color}."
                )
                title_color = default_title_color
    title_padding = custom_styles.get('title_padding', '0px')
    title_radius = custom_styles.get('title_radius', '0px')
    
    # Body Styles (with automatic WCAG contrast fallback when background is transparent)
    body_color = custom_styles.get('body_color', '') or text_color
    body_bg_color = custom_styles.get('body_bg_color', 'transparent')
    body_bg_image = custom_styles.get('body_bg_image', '')
    if (not body_bg_color or body_bg_color == 'transparent') and not body_bg_image:
        normalized_body_hex = body_color.strip() if isinstance(body_color, str) else ''
        if HEX_COLOR_RE.match(normalized_body_hex) and HEX_COLOR_RE.match(card_bg):
            if compute_contrast_ratio(normalized_body_hex, card_bg) < 2.5:
                logger.warning(
                    f"[EMAIL CONTRAST FALLBACK] body_color={body_color} has low contrast against card_bg={card_bg}; using {text_color}."
                )
                body_color = text_color
    body_padding = custom_styles.get('body_padding', '0px')
    body_radius = custom_styles.get('body_radius', '0px')
    
    # Footer Styles
    footer_color = custom_styles.get('footer_color') or default_footer_color
    footer_bg_color = custom_styles.get('footer_bg_color', 'transparent')
    footer_bg_image = custom_styles.get('footer_bg_image', '')
    footer_padding = custom_styles.get('footer_padding', '0px')
    footer_radius = custom_styles.get('footer_radius', '0px')

    # Responsive section style overrides (Tablet)
    title_padding_tablet = custom_styles.get('title_padding_tablet', title_padding)
    title_radius_tablet = custom_styles.get('title_radius_tablet', title_radius)
    body_padding_tablet = custom_styles.get('body_padding_tablet', body_padding)
    body_radius_tablet = custom_styles.get('body_radius_tablet', body_radius)
    footer_padding_tablet = custom_styles.get('footer_padding_tablet', footer_padding)
    footer_radius_tablet = custom_styles.get('footer_radius_tablet', footer_radius)

    # Responsive section style overrides (Mobile)
    title_padding_mobile = custom_styles.get('title_padding_mobile', title_padding_tablet)
    title_radius_mobile = custom_styles.get('title_radius_mobile', title_radius_tablet)
    body_padding_mobile = custom_styles.get('body_padding_mobile', body_padding_tablet)
    body_radius_mobile = custom_styles.get('body_radius_mobile', body_radius_tablet)
    footer_padding_mobile = custom_styles.get('footer_padding_mobile', footer_padding_tablet)
    footer_radius_mobile = custom_styles.get('footer_radius_mobile', footer_radius_tablet)

    def get_section_bg_style(bg_img, bg_col):
        styles = []
        if bg_col and bg_col != 'transparent':
            styles.append(f"background-color: {bg_col}")
        if bg_img:
            img_url = clean_media_url(bg_img, api_url)
            styles.append(f"background-image: url('{img_url}')")
            styles.append("background-position: center")
            styles.append("background-repeat: no-repeat")
            styles.append("background-size: cover")
        return "; ".join(styles) if styles else ""

    title_bg_style = get_section_bg_style(title_bg_image, title_bg_color)
    body_bg_style = get_section_bg_style(body_bg_image, body_bg_color)
    footer_bg_style = get_section_bg_style(footer_bg_image, footer_bg_color)

    cta_html = ""
    if campaign.ctas:
        cta_buttons = []
        for cidx, cta in enumerate(campaign.ctas):
            btn_text = cta.get('text', '')
            btn_link = cta.get('link', '') or '#'
            btn_bg = cta.get('bg_color') or accent_color
            btn_color = cta.get('text_color', '#080C0A')
            btn_radius = cta.get('radius', '12px')
            
            # Additional CTA customizations
            btn_border_width = cta.get('border_width', '0px')
            btn_border_style = cta.get('border_style', 'solid')
            btn_border_color = cta.get('border_color', '') or btn_bg
            btn_border = f"{btn_border_width} {btn_border_style} {btn_border_color}" if btn_border_width != '0px' else 'none'
            
            # Shadow/Glow customization
            btn_shadow_style = cta.get('shadow_style', 'default')
            if btn_shadow_style == 'none':
                btn_shadow = 'none'
            elif btn_shadow_style == 'sutil':
                btn_shadow = '0 2px 5px rgba(0,0,0,0.1)'
            elif btn_shadow_style == 'glow':
                btn_shadow = f"0 0 15px {btn_bg}66"
            elif btn_shadow_style == 'hard':
                btn_shadow = '4px 4px 0px rgba(0,0,0,0.3)'
            else: # default
                btn_shadow = '0 5px 15px rgba(0,0,0,0.2)'
                
            # Padding customization
            btn_padding_size = cta.get('padding_size', 'medium')
            if btn_padding_size == 'small':
                btn_padding = '10px 20px'
            elif btn_padding_size == 'large':
                btn_padding = '18px 36px'
            else: # medium
                btn_padding = '14px 28px'
                
            # Full width display
            btn_display = 'block' if cta.get('is_full_width', False) else 'inline-block'
            btn_margin = '10px auto' if cta.get('is_full_width', False) else '5px 10px'
            
            if btn_text:
                hover_bg = get_hover_color(btn_bg)
                btn_class = f"email-cta-btn-{cidx}"
                hover_css_rules.append(f".{btn_class}:hover {{ background-color: {hover_bg} !important; }}")
                cta_buttons.append(f"""
                <a href="{btn_link}" class="{btn_class}" style="background-color: {btn_bg}; color: {btn_color}; padding: {btn_padding}; border-radius: {btn_radius}; font-size: 13px; font-weight: bold; text-decoration: none; display: {btn_display}; margin: {btn_margin}; letter-spacing: 1px; text-transform: uppercase; box-shadow: {btn_shadow}; border: {btn_border}; text-align: center; transition: background-color 0.2s ease-in-out;">
                    {btn_text}
                </a>
                """)
        if cta_buttons:
            cta_margin_top = custom_styles.get('cta_margin_top', '35px')
            cta_margin_bottom = custom_styles.get('cta_margin_bottom', '25px')
            cta_html = f"""
            <div class="email-cta-box" style="text-align: {cta_alignment_desktop}; margin-top: {cta_margin_top}; margin-bottom: {cta_margin_bottom};">
                {"".join(cta_buttons)}
            </div>
            """
    elif campaign.cta_text:
        cta_link = campaign.cta_link or '#'
        cta_margin_top = custom_styles.get('cta_margin_top', '35px')
        cta_margin_bottom = custom_styles.get('cta_margin_bottom', '25px')
        hover_bg = get_hover_color(accent_color)
        hover_css_rules.append(f".email-cta-btn-single:hover {{ background-color: {hover_bg} !important; }}")
        cta_html = f"""
        <div class="email-cta-box" style="text-align: {cta_alignment_desktop}; margin-top: {cta_margin_top}; margin-bottom: {cta_margin_bottom};">
            <a href="{cta_link}" class="email-cta-btn-single" style="background-color: {accent_color}; color: #080C0A; padding: 14px 28px; border-radius: 12px; font-size: 13px; font-weight: bold; text-decoration: none; display: inline-block; letter-spacing: 1px; text-transform: uppercase; box-shadow: 0 5px 15px rgba(0,0,0,0.2); transition: background-color 0.2s ease-in-out;">
                {campaign.cta_text}
            </a>
        </div>
        """

    unsubscribe_url = f"{settings.FRONTEND_URL}/ambar-te-escribe?unsubscribe={sub_email}"
    
    text_mode = custom_styles.get('text_mode', 'poem')
    def _normalize_inline_images_and_rem(html_fragment):
        if not html_fragment:
            return ""
        # Strip relative rem/em font-size declarations pasted from web UI (e.g. 0.75rem) so responsive CSS controls sizing
        html_fragment = re.sub(
            r'font-size\s*:\s*[\d.]+\s*r?em\s*;?',
            '',
            html_fragment,
            flags=re.IGNORECASE,
        )
        # Clean empty style="" left behind
        html_fragment = re.sub(r'\sstyle\s*=\s*["\']\s*["\']', '', html_fragment, flags=re.IGNORECASE)

        # Ensure every inline <img> is responsive (max-width: 100%, height: auto, class="email-inline-img")
        def _enhance_img(img_match):
            attrs = img_match.group(1).rstrip()
            is_self_closing = attrs.endswith('/')
            if is_self_closing:
                attrs = attrs[:-1].rstrip()
            if 'email-inline-img' not in attrs:
                if re.search(r'\bclass\s*=', attrs, re.IGNORECASE):
                    attrs = re.sub(r'\bclass\s*=\s*(["\'])([^"\']*)\1', r'class=\1\2 email-inline-img\1', attrs, count=1, flags=re.IGNORECASE)
                else:
                    attrs += ' class="email-inline-img"'
            style_m = re.search(r'\bstyle\s*=\s*(["\'])([^"\']*)\1', attrs, re.IGNORECASE)
            if style_m:
                quote_char = style_m.group(1)
                existing = style_m.group(2).strip().rstrip(';')
                additions = []
                if 'max-width' not in existing.lower():
                    additions.append('max-width: 100%')
                if 'height' not in existing.lower():
                    additions.append('height: auto')
                if additions:
                    new_style = (existing + '; ' if existing else '') + '; '.join(additions) + ';'
                    attrs = attrs[:style_m.start()] + f'style={quote_char}{new_style}{quote_char}' + attrs[style_m.end():]
            else:
                attrs += ' style="max-width: 100%; height: auto; display: block; margin: 0 auto;"'
            return f'<img{attrs} />'

        return re.sub(r'<img\b([^>]*)>', _enhance_img, html_fragment, flags=re.IGNORECASE)

    def format_campaign_text_python(text, mode, alignment='center'):
        if not text:
            return ""
        
        text = _normalize_inline_images_and_rem(text)

        # Si no hay etiquetas HTML de bloque, convertimos texto plano a párrafos
        if '<p' not in text.lower() and '<div' not in text.lower() and '<h' not in text.lower():
            paragraphs = re.split(r'\n\n+', text.replace('\r\n', '\n').replace('\r', '\n'))
            margin_bottom = '24px' if mode == 'poem' else '16px'
            formatted_paragraphs = []
            for p in paragraphs:
                lines = [line.strip() for line in p.split('\n') if line.strip()]
                if lines:
                    content = "<br/>".join(lines) if mode == 'poem' else " ".join(lines)
                    formatted_paragraphs.append(
                        f'<p style="margin: 0 0 {margin_bottom} 0; line-height: 1.8; font-family: inherit; text-align: {alignment};">{content}</p>'
                    )
            return "".join(formatted_paragraphs)
        
        # Si ya es HTML structured, procesamos sus etiquetas block (iterando de adentro hacia afuera para soportar bloques anidados)
        block_pattern = r'<(p|div|h2|h3|blockquote|ul|ol|li)\b([^>]*)>((?:(?!<\1\b).)*?)<\/\1>'
        
        def replace_block(match):
            tag = match.group(1).lower()
            attrs = match.group(2)
            content = match.group(3)

            # Preserve custom inline image/button blocks inserted inside the body
            if tag == 'div' and ('data-inline-block' in attrs.lower() or ('background-color' in content.lower() and '<a ' in content.lower())):
                return f'<div data-inline-processed="1"{attrs}>{content}</div>'
            
            # Determinar alineación
            text_align = alignment
            style_match = re.search(r'text-align\s*:\s*(left|center|right|justify)', attrs, re.IGNORECASE)
            align_match = re.search(r'\balign\s*=\s*["\']?(left|center|right|justify)', attrs, re.IGNORECASE)
            
            if style_match:
                text_align = style_match.group(1).lower()
            elif align_match:
                text_align = align_match.group(1).lower()
                
            # Limpiar otros estilos
            extra_style = ""
            existing_style_match = re.search(r'style\s*=\s*["\']([^"\']*)["\']', attrs, re.IGNORECASE)
            if not existing_style_match:
                existing_style_match = re.search(r"style\s*=\s*[']([^']*)[']", attrs, re.IGNORECASE)
                
            if existing_style_match:
                styles = existing_style_match.group(1).split(';')
                cleaned_styles = []
                for s in styles:
                    s_clean = s.strip()
                    if s_clean and not any(s_clean.lower().startswith(prefix) for prefix in ('text-align', 'margin', 'line-height', 'font-family')):
                        cleaned_styles.append(s_clean)
                extra_style = "; ".join(cleaned_styles)
                if extra_style and not extra_style.endswith(';'):
                    extra_style += ';'
            
            # Construir estilos compatibles
            inline_style = f"text-align: {text_align}; font-family: inherit; line-height: 1.8; "
            if tag in ('p', 'div'):
                margin_bottom = '24px' if mode == 'poem' else '16px'
                inline_style += f"margin: 0 0 {margin_bottom} 0; "
            elif tag == 'h2':
                inline_style += "font-size: 22px; font-weight: 900; margin: 30px 0 15px 0; color: inherit; font-style: italic; "
            elif tag == 'h3':
                inline_style += "font-size: 18px; font-weight: 800; margin: 25px 0 12px 0; color: inherit; font-style: italic; "
            elif tag == 'blockquote':
                inline_style += "margin: 20px 0; padding: 10px 20px; border-left: 3px solid #E5A93B; background: rgba(255,255,255,0.02); font-style: italic; "
            elif tag == 'ul':
                inline_style += "list-style-type: disc; padding-left: 20px; margin: 0 0 16px 0; "
            elif tag == 'ol':
                inline_style += "list-style-type: decimal; padding-left: 20px; margin: 0 0 16px 0; "
            elif tag == 'li':
                inline_style += "margin-bottom: 8px; "
                
            if extra_style:
                inline_style += " " + extra_style
                
            if mode == 'poem' and tag in ('p', 'div'):
                # Conservamos saltos de línea como <br/>
                content = content.replace('\n', '<br/>')
                
            return f'<{tag} data-block-processed="1" style="{inline_style.strip()}">{content}</{tag}>'

        # Evitar reprocesar etiquetas ya normalizadas en iteraciones sucesivas
        unprocessed_pattern = r'<(p|div|h2|h3|blockquote|ul|ol|li)\b(?![^>]*data-(?:block|inline)-processed)([^>]*)>((?:(?!<\1\b).)*?)<\/\1>'
        result = text
        for _ in range(6):
            updated = re.sub(unprocessed_pattern, replace_block, result, flags=re.IGNORECASE | re.DOTALL)
            if updated == result:
                break
            result = updated
        result = result.replace(' data-block-processed="1"', '').replace(' data-inline-processed="1"', '')
        return result

    sanitized_poem_source = sanitize_email_html(campaign.poem_text or '')
    poem_paragraphs = format_campaign_text_python(sanitized_poem_source, text_mode, body_alignment_desktop)

    # Determine absolute URL for media conversions
    def make_urls_absolute(text):
        if not text:
            return ""
        # src replacement
        text = text.replace('src="/media/', f'src="{api_url}/media/')
        text = text.replace("src='/media/", f"src='{api_url}/media/")
        text = text.replace('src="media/', f'src="{api_url}/media/')
        text = text.replace("src='media/", f"src='{api_url}/media/")
        pattern = r'(src=["\'])(https?://[^/]+)/media/'
        text = re.sub(pattern, rf'\1{api_url}/media/', text)
        
        # href replacement
        text = text.replace('href="/media/', f'href="{api_url}/media/')
        text = text.replace("href='/media/", f"href='{api_url}/media/")
        text = text.replace('href="media/', f'href="{api_url}/media/')
        text = text.replace("href='media/", f"href='{api_url}/media/")
        pattern_href = r'(href=["\'])(https?://[^/]+)/media/'
        text = re.sub(pattern_href, rf'\1{api_url}/media/', text)
        
        # background url() replacement (including HTML-escaped &#x27; / &quot; from sanitize_email_html)
        text = text.replace("url('/media/", f"url('{api_url}/media/")
        text = text.replace("url(&#x27;/media/", f"url(&#x27;{api_url}/media/")
        text = text.replace('url("/media/', f'url("{api_url}/media/')
        text = text.replace('url(&quot;/media/', f'url(&quot;{api_url}/media/')
        text = text.replace("url(/media/", f"url({api_url}/media/")
        text = text.replace("url('media/", f"url('{api_url}/media/")
        text = text.replace("url(&#x27;media/", f"url(&#x27;{api_url}/media/")
        text = text.replace('url("media/', f'url("{api_url}/media/')
        text = text.replace('url(&quot;media/', f'url(&quot;{api_url}/media/')
        text = text.replace("url(media/", f"url({api_url}/media/")
        pattern_url = r'(url\((?:&#x27;|&quot;|[\'"])?)(https?://[^/)]+)/media/'
        text = re.sub(pattern_url, rf'\1{api_url}/media/', text)
        return text

    poem_paragraphs = make_urls_absolute(poem_paragraphs)

    email_title_to_render = sanitize_email_html(getattr(campaign, 'email_title', '') or '')
    if not email_title_to_render:
        email_title_to_render = campaign.subject
    email_title_to_render = _normalize_inline_images_and_rem(make_urls_absolute(email_title_to_render))

    email_snippet = getattr(campaign, 'snippet', '') or ''
    if not email_snippet:
        if campaign.email_title:
            email_snippet = re.sub(r'<[^>]*>', '', campaign.email_title)
        elif campaign.subject:
            email_snippet = campaign.subject
        elif campaign.poem_text:
            clean_poem = re.sub(r'<[^>]*>', '', campaign.poem_text)
            email_snippet = clean_poem.replace('\n', ' ').strip()[:120]
        else:
            email_snippet = f"Nuevo mensaje de {sender_name}"
    email_snippet = make_urls_absolute(email_snippet)

    footer_text_to_render = sanitize_email_html(getattr(campaign, 'footer_text', '') or '')
    if footer_text_to_render:
        footer_html = f"<div style='margin: 0 0 10px 0;'>{footer_text_to_render}</div>"
    else:
        footer_html = "<p style='margin: 0 0 10px 0; font-weight: 500;'>Recibiste este correo porque estás suscrito a las cartas de Ms Ambar.</p>"
    footer_html = make_urls_absolute(footer_html)
    hover_rules_css = "\n".join(hover_css_rules)
    personal_letter_mode = bool(custom_styles.get('personal_letter_mode', False))

    if personal_letter_mode:
        html_content = f"""
        <html>
          <head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
          </head>
          <body bgcolor="{bg_color}" style="background-color: {bg_color}; color: {body_color}; font-family: {body_font_family}; padding: 24px 16px; margin: 0;">
            <div style="display: none; font-size: 1px; color: {bg_color}; line-height: 1px; max-height: 0px; max-width: 0px; opacity: 0; overflow: hidden;">{email_snippet}</div>
            <div style="max-width: {card_max_width_desktop}; margin: 0 auto; background-color: {card_bg}; border: {border_style}; border-radius: 12px; padding: 32px 28px; text-align: left;">
              <p style="margin: 0 0 20px 0; font-size: 13px; font-weight: 700; color: {sender_name_color}; letter-spacing: 0.04em;">{sender_name}</p>
              {image_html}
              <h2 style="color: {title_color}; font-family: {title_font_family}; font-size: {title_font_size_desktop}; font-weight: 800; line-height: 1.3; margin: 0 0 20px 0;">{email_title_to_render}</h2>
              <div style="color: {body_color}; font-family: {body_font_family}; font-size: {body_font_size_desktop}; line-height: 1.75; text-align: {body_alignment_desktop}; margin-bottom: 24px;">
                {poem_paragraphs}
              </div>
              {f'<div style="margin: 20px 0;">{cta_html}</div>' if cta_html else ''}
              <div style="color: {footer_color}; font-family: {footer_font_family}; border-top: 1px solid {divider_color}; padding-top: 18px; margin-top: 28px; font-size: 12px; line-height: 1.6;">
                {footer_html}
                <p style="margin: 0;"><a href="{unsubscribe_url}" style="color: {accent_color}; text-decoration: underline;">Desuscribirse</a></p>
              </div>
            </div>
          </body>
        </html>
        """
        html_content = _minify_email_html(html_content)
        _warn_if_html_oversized(html_content, f"campaign-personal:{campaign.id} → {sub_email}")
        return html_content

    html_content = f"""
    <html>
      <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <style>
          {font_import}
          
          /* Hover effects */
          {hover_rules_css}
          
          /* Responsive email layout styling */
          @media only screen and (max-width: 768px) {{
            .email-card {{
              width: 100% !important;
              min-width: 0 !important;
              box-sizing: border-box !important;
              padding: 0 !important;
            }}
            .email-card-inner {{
              padding: {card_padding_tablet} !important;
              box-sizing: border-box !important;
            }}
            .email-title-h2,
            .email-title-h2 div,
            .email-title-h2 p {{
              font-size: {title_font_size_tablet} !important;
              text-align: center !important;
            }}
            .email-poem-text,
            .email-poem-text p,
            .email-poem-text div,
            .email-poem-text li {{
              font-size: {body_font_size_tablet} !important;
              text-align: {body_alignment_tablet} !important;
            }}
            .email-poem-text img,
            .email-inline-img {{
              max-width: 100% !important;
              height: auto !important;
            }}
            .email-cover-wrapper {{
              text-align: {image_align_tablet} !important;
            }}
            .email-cover-image {{
              width: {image_width_tablet} !important;
              max-width: 100% !important;
              height: auto !important;
            }}
            .email-cta-box {{
              text-align: {cta_alignment_tablet} !important;
            }}
            .email-body {{
              padding: 8px 6px !important;
            }}
            .email-header {{
              margin-bottom: 24px !important;
            }}
            .email-title {{
              padding: {title_padding_tablet} !important;
              border-radius: {title_radius_tablet} !important;
              margin-bottom: 20px !important;
            }}
            .email-poem-box {{
              padding: {body_padding_tablet} !important;
              border-radius: {body_radius_tablet} !important;
              margin-bottom: 24px !important;
            }}
            .email-footer {{
              padding: {footer_padding_tablet} !important;
              border-radius: {footer_radius_tablet} !important;
              margin-top: 30px !important;
              padding-top: 16px !important;
            }}
          }}
          
          @media only screen and (max-width: 480px) {{
            .email-card {{
              width: 100% !important;
              min-width: 0 !important;
              box-sizing: border-box !important;
              padding: 0 !important;
              border-radius: 16px !important;
            }}
            .email-card-inner {{
              padding: {card_padding_mobile} !important;
              border-radius: 16px !important;
              box-sizing: border-box !important;
            }}
            .email-title-h2,
            .email-title-h2 div,
            .email-title-h2 p {{
              font-size: {title_font_size_mobile} !important;
              text-align: center !important;
            }}
            .email-poem-text,
            .email-poem-text p,
            .email-poem-text div,
            .email-poem-text li {{
              font-size: {body_font_size_mobile} !important;
              text-align: {body_alignment_mobile} !important;
            }}
            .email-poem-text img,
            .email-inline-img {{
              width: 100% !important;
              max-width: 100% !important;
              height: auto !important;
            }}
            .email-cover-wrapper {{
              text-align: {image_align_mobile} !important;
            }}
            .email-cover-image {{
              width: {image_width_mobile} !important;
              max-width: 100% !important;
              height: auto !important;
            }}
            .email-cta-box {{
              text-align: {cta_alignment_mobile} !important;
            }}
            .email-title {{
              padding: {title_padding_mobile} !important;
              border-radius: {title_radius_mobile} !important;
            }}
            .email-poem-box {{
              padding: {body_padding_mobile} !important;
              border-radius: {body_radius_mobile} !important;
            }}
            .email-footer {{
              padding: {footer_padding_mobile} !important;
              border-radius: {footer_radius_mobile} !important;
            }}
            .email-body {{
              padding: 6px 4px !important;
            }}
          }}
          
          @media only screen and (max-width: 320px) {{
            .email-body {{
              padding: 4px 2px !important;
            }}
          }}
        </style>
      </head>
      <body class="email-body" bgcolor="{bg_color}" style="background-color: {bg_color}; color: {text_color}; font-family: {body_font_family}; padding: 0; margin: 0; text-align: center; -webkit-font-smoothing: antialiased;">
        <div style="display: none; font-size: 1px; color: {bg_color}; line-height: 1px; max-height: 0px; max-width: 0px; opacity: 0; overflow: hidden; mso-hide: all;">
          {email_snippet}
        </div>
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{bg_color}" style="background-color: {bg_color}; width: 100%; margin: 0; padding: 0; border-collapse: collapse;">
          <tr>
            <td align="center" bgcolor="{bg_color}" class="email-body" style="background-color: {bg_color}; padding: 16px 12px; text-align: center;">
              <!--[if mso]><table role="presentation" width="{mso_table_width}" align="center" cellpadding="0" cellspacing="0" border="0"><tr><td><![endif]-->
              <table role="presentation" class="email-card" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{card_bg}" style="max-width: {card_max_width_desktop}; width: 100%; min-width: 0; box-sizing: border-box; margin: 0 auto; background-color: {card_bg}; border: {border_style}; border-radius: 20px; text-align: left; border-collapse: separate;">
                <tr>
                  <td {f'background="{bg_url}"' if bg_url else f'bgcolor="{card_bg}"'} style="background-color: {card_bg}; {bg_style} padding: 0; border-radius: 20px; text-align: left;">
                    <div class="email-card-inner" style="{overlay_style} padding: {card_padding_desktop}; border-radius: 20px; box-sizing: border-box;">
          
          <!-- Header/Logo -->
          <div class="email-header" style="text-align: center; margin-bottom: 32px;">
            <div style="display: inline-block; width: 56px; height: 56px; background-color: #080C0A; border: 1px solid rgba(229, 169, 59, 0.35); border-radius: 50%; overflow: hidden; text-align: center; padding: 6px; box-sizing: border-box; vertical-align: middle;">
              <img src="{settings.FRONTEND_URL}/logos/ms_ambar_monograma_b.png" alt="{html_lib.escape(sender_name, quote=True)}" style="width: 100%; height: 100%; object-fit: contain; display: block; margin: 0 auto;" />
            </div>
            <h1 style="color: {sender_name_color}; font-size: 24px; font-weight: 900; letter-spacing: -0.04em; margin-top: 14px; margin-bottom: 4px; font-style: italic;">{sender_name}</h1>
            <div style="height: 1px; width: 40px; background-color: rgba(229, 169, 59, 0.3); margin: 8px auto;"></div>
            <p style="color: {accent_color}; font-size: 10px; font-weight: 700; letter-spacing: 2px; margin: 0;">Ámbar te escribe</p>
          </div>
          
          <!-- Cover image if exists -->
          {image_html}
          
          <!-- Subject / Title Block -->
          <div class="email-title" style="color: {title_color}; font-family: {title_font_family}; padding: {title_padding}; border-radius: {title_radius}; {title_bg_style}; margin-bottom: 30px; box-sizing: border-box;">
            <h2 class="email-title-h2" style="color: inherit; font-size: {title_font_size_desktop}; font-weight: 900; line-height: 1.3; margin: 0; letter-spacing: -0.02em; text-align: center; font-style: italic; font-family: inherit;">
              {email_title_to_render}
            </h2>
          </div>
          
          <!-- Poem content / Body Block -->
          <div class="email-poem-box" style="color: {body_color}; font-family: {body_font_family}; padding: {body_padding}; border-radius: {body_radius}; {body_bg_style}; margin-bottom: 30px; box-sizing: border-box; text-align: center;">
            <div class="email-poem-text" style="color: inherit; font-size: {body_font_size_desktop}; line-height: 1.8; text-align: {body_alignment_desktop}; font-style: italic; opacity: 0.9; font-family: inherit; padding: 6px 0; display: block; width: 100%; max-width: 100%; box-sizing: border-box; word-break: break-word; margin-bottom: 25px;">
              {poem_paragraphs}
            </div>
            <!-- Dynamic CTA Button merged inside body container -->
            <div class="email-cta-box" style="box-sizing: border-box; text-align: center; margin-top: 15px;">
              {cta_html}
            </div>
          </div>
          
          <!-- Footer Block -->
          <div class="email-footer" style="color: {footer_color}; font-family: {footer_font_family}; padding: {footer_padding}; border-radius: {footer_radius}; {footer_bg_style}; text-align: center; border-top: 1px solid {divider_color}; padding-top: 22px; margin-top: 36px; line-height: 1.6; box-sizing: border-box;">
            {footer_html}
            <p style="margin: 0;"><a href="{unsubscribe_url}" style="color: {accent_color}; text-decoration: underline; font-weight: 600; font-size: 11px;">Desuscribirse del boletín</a></p>
          </div>
          
                    </div>
                  </td>
                </tr>
              </table>
              <!--[if mso]></td></tr></table><![endif]-->
            </td>
          </tr>
        </table>
      </body>
    </html>
    """
    html_content = _minify_email_html(html_content)
    _warn_if_html_oversized(html_content, f"campaign:{campaign.id} → {sub_email}")
    return html_content


def send_campaign_emails(campaign, base_url=None, only_pending=True):
    """
    Despacha una campaña en segundo plano de forma idempotente usando EmailCampaignRecipientLog.
    Si `only_pending=True`, omite los destinatarios ya registrados como `SENT` para continuar
    la última ejecución sin duplicar correos.
    """
    close_old_connections()
    try:
        campaign = EmailCampaign.objects.filter(pk=campaign.id).first()
        if not campaign:
            return

        if campaign.marketing_list:
            subscribers_qs = campaign.marketing_list.subscribers.filter(is_active=True).order_by('id')
        else:
            subscribers_qs = NewsletterSubscriber.objects.filter(is_active=True).order_by('id')

        if not subscribers_qs.exists():
            logger.warning(f"[CAMPAIGN DISPATCH] Campaign {campaign.id} has 0 active subscribers; skipping send.")
            campaign.status = EmailCampaign.STATUS_FAILED
            campaign.locked_by = ''
            campaign.last_error = "No hay suscriptores activos en la audiencia seleccionada."
            campaign.save(update_fields=['status', 'locked_by', 'last_error'])
            return

        already_sent_emails = set()
        if only_pending:
            already_sent_emails = {
                e.strip().lower()
                for e in EmailCampaignRecipientLog.objects.filter(
                    campaign=campaign,
                    status='SENT',
                ).values_list('email', flat=True)
            }

        pending_subscribers = [
            sub for sub in subscribers_qs.iterator()
            if sub.email.strip().lower() not in already_sent_emails
        ]

        if not pending_subscribers:
            campaign.sent_at = campaign.sent_at or timezone.now()
            campaign.is_sent = True
            campaign.status = EmailCampaign.STATUS_SENT
            campaign.last_error = ''
            campaign.locked_by = ''
            campaign.save(update_fields=['sent_at', 'is_sent', 'status', 'last_error', 'locked_by'])
            logger.info(f"[CAMPAIGN DISPATCH] Campaign {campaign.id} had 0 pending recipients; marked SENT.")
            return

        sent_count = 0
        failed_count = 0
        last_err_msg = ''

        clean_base = (
            base_url
            or getattr(settings, 'BACKEND_URL', '')
            or getattr(settings, 'FRONTEND_URL', 'https://msambar.com')
        ).rstrip('/')

        for sub in pending_subscribers:
            normalized_email = sub.email.strip().lower()
            html_content = get_campaign_html_template(campaign, normalized_email, base_url=clean_base)
            sub_token = getattr(sub, 'token', None) or str(sub.id)
            unsub_url = f"{clean_base}/api/blog/subscribers/unsubscribe/?token={sub_token}"
            text_content = html_to_clean_text(html_content)
            try:
                unique_msg_id = build_aligned_message_id()
                send_failover_email(
                    campaign.subject,
                    html_content,
                    text_content,
                    [normalized_email],
                    unsubscribe_url=unsub_url,
                    headers={'Message-ID': unique_msg_id},
                    stream=STREAM_MARKETING,
                )
                EmailCampaignRecipientLog.objects.update_or_create(
                    campaign=campaign,
                    email=normalized_email,
                    defaults={'status': 'SENT'},
                )
                sent_count += 1
            except Exception as e:
                failed_count += 1
                last_err_msg = scrub_error_message(e)
                EmailCampaignRecipientLog.objects.update_or_create(
                    campaign=campaign,
                    email=normalized_email,
                    defaults={'status': 'FAILED'},
                )
                logger.error(
                    f"[CAMPAIGN DISPATCH] campaign={campaign.id} recipient_failed error={last_err_msg}"
                )
                err_lower = last_err_msg.lower()
                if any(m in err_lower for m in ('5.4.6', 'unusual sending activity', 'daily user sending quota exceeded', 'rate limit')):
                    logger.warning(
                        f"[CAMPAIGN DISPATCH] campaign={campaign.id} aborted early due to global provider rate-limit/block."
                    )
                    break

        if failed_count == 0 and sent_count > 0:
            campaign.sent_at = timezone.now()
            campaign.is_sent = True
            campaign.status = EmailCampaign.STATUS_SENT
            campaign.last_error = ''
            campaign.locked_by = ''
            campaign.save(update_fields=['sent_at', 'is_sent', 'status', 'last_error', 'locked_by'])
        elif failed_count > 0:
            campaign.status = EmailCampaign.STATUS_FAILED
            campaign.locked_by = ''
            if sent_count > 0:
                campaign.sent_at = campaign.sent_at or timezone.now()
                campaign.is_sent = True
                campaign.last_error = f"Envío parcial: {sent_count} enviados, {failed_count} fallidos ({last_err_msg})."
                campaign.save(update_fields=['status', 'locked_by', 'sent_at', 'is_sent', 'last_error'])
            else:
                campaign.last_error = f"Fallaron {failed_count} envíos ({last_err_msg})."
                campaign.save(update_fields=['status', 'locked_by', 'last_error'])

        logger.info(
            f"[CAMPAIGN DISPATCH] Campaign {campaign.id} finished (only_pending={only_pending}): "
            f"sent={sent_count}, failed={failed_count}, skipped_already_sent={len(already_sent_emails)}"
        )
    except Exception as fatal_exc:
        logger.error(f"[CAMPAIGN DISPATCH FATAL] campaign={getattr(campaign, 'id', '?')}: {fatal_exc}", exc_info=True)
        try:
            EmailCampaign.objects.filter(pk=campaign.id).update(
                status=EmailCampaign.STATUS_FAILED,
                locked_by='',
                last_error=scrub_error_message(fatal_exc),
            )
        except Exception:
            pass
    finally:
        close_old_connections()


class MarketingListViewSet(viewsets.ModelViewSet):
    queryset = MarketingList.objects.all().order_by('-created_at')
    serializer_class = MarketingListSerializer
    permission_classes = [permissions.IsAdminUser]

    @action(detail=True, methods=['post'], url_path='add_subscriber')
    def add_subscriber(self, request, pk=None):
        """
        Añade uno o varios contactos a esta lista.
        - `email` (str): crea el suscriptor si no existe y lo añade.
        - `emails` (list[str]): bulk — crea los que no existen y añade todos.
        - `subscriber_id` (int): añade suscriptor existente por PK.
        Todos los emails se normalizan a minúsculas (iexact-safe).
        """
        ml = self.get_object()
        emails_raw = request.data.get('emails')
        email_raw = request.data.get('email', '').strip().lower()
        subscriber_id = request.data.get('subscriber_id')

        # ── Bulk ──────────────────────────────────────────────────────────────
        if emails_raw and isinstance(emails_raw, list):
            normalized = [e.strip().lower() for e in emails_raw if isinstance(e, str) and e.strip()]
            if not normalized:
                return Response({'error': 'La lista de emails está vacía.'}, status=status.HTTP_400_BAD_REQUEST)
            added, created_count = [], 0
            for em in normalized:
                sub, created = NewsletterSubscriber.objects.get_or_create(
                    email=em, defaults={'is_active': True}
                )
                if created:
                    created_count += 1
                ml.subscribers.add(sub)
                added.append(em)
            return Response({
                'added': added,
                'created_count': created_count,
                'message': f'{len(added)} contacto(s) añadido(s) a "{ml.name}" ({created_count} nuevos).'
            })

        # ── Por subscriber_id ─────────────────────────────────────────────────
        if subscriber_id:
            try:
                sub = NewsletterSubscriber.objects.get(pk=subscriber_id)
            except NewsletterSubscriber.DoesNotExist:
                return Response({'error': 'Suscriptor no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
            ml.subscribers.add(sub)
            return Response({'message': f'{sub.email} añadido a "{ml.name}".'}, status=status.HTTP_200_OK)

        # ── Por email (crea si no existe) ─────────────────────────────────────
        if email_raw:
            sub, created = NewsletterSubscriber.objects.get_or_create(
                email=email_raw, defaults={'is_active': True}
            )
            ml.subscribers.add(sub)
            action_word = 'creado y añadido' if created else 'añadido'
            return Response({
                'message': f'{sub.email} {action_word} a "{ml.name}".',
                'created': created,
                'subscriber_id': sub.id
            }, status=status.HTTP_200_OK)

        return Response({'error': 'Se requiere email, emails[] o subscriber_id.'}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='remove_subscriber')
    def remove_subscriber(self, request, pk=None):
        """
        Quita un NewsletterSubscriber de esta lista (sin eliminarlo del sistema).
        Acepta `email` (str) O `subscriber_id` (int).
        El email se normaliza a minúsculas.
        """
        ml = self.get_object()
        email_raw = request.data.get('email', '').strip().lower()
        subscriber_id = request.data.get('subscriber_id')

        if subscriber_id:
            try:
                sub = NewsletterSubscriber.objects.get(pk=subscriber_id)
            except NewsletterSubscriber.DoesNotExist:
                return Response({'error': 'Suscriptor no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
            ml.subscribers.remove(sub)
            return Response({'message': f'{sub.email} removido de "{ml.name}".'}, status=status.HTTP_200_OK)

        if email_raw:
            try:
                sub = NewsletterSubscriber.objects.get(email__iexact=email_raw)
            except NewsletterSubscriber.DoesNotExist:
                return Response({'error': f'El suscriptor "{email_raw}" no existe en el sistema.'}, status=status.HTTP_404_NOT_FOUND)
            ml.subscribers.remove(sub)
            return Response({'message': f'{sub.email} removido de "{ml.name}".'}, status=status.HTTP_200_OK)

        return Response({'error': 'Se requiere email o subscriber_id.'}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['get'], url_path='list_subscribers')
    def list_subscribers(self, request, pk=None):
        """
        Retorna los suscriptores de esta lista con búsqueda por texto y paginación.
        Query params: search, page, page_size (default 50, max 500).
        """
        ml = self.get_object()
        search = request.query_params.get('search', '').strip()
        qs = ml.subscribers.all().order_by('email')
        if search:
            qs = qs.filter(
                Q(email__icontains=search) | Q(name__icontains=search)
            )
        # Paginación ad-hoc
        try:
            page_size = max(1, min(500, int(request.query_params.get('page_size', 50))))
        except (ValueError, TypeError):
            page_size = 50
        paginator = PageNumberPagination()
        paginator.page_size = page_size
        page_qs = paginator.paginate_queryset(qs, request)
        serializer = NewsletterSubscriberSerializer(page_qs, many=True)
        return paginator.get_paginated_response(serializer.data)


class CampaignDispatchThrottle(UserRateThrottle):
    rate = '15/hour'


class EmailCampaignViewSet(viewsets.ModelViewSet):
    queryset = EmailCampaign.objects.all().order_by('-created_at')
    serializer_class = EmailCampaignSerializer
    permission_classes = [permissions.IsAdminUser]

    def _resolve_base_url(self, request):
        base_url = request.build_absolute_uri('/')
        if not base_url or not base_url.startswith('http'):
            base_url = getattr(settings, 'SITE_URL', None) or getattr(settings, 'BACKEND_URL', 'http://localhost:8000')
        return base_url

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.status == EmailCampaign.STATUS_PROCESSING:
            return Response(
                {"error": "No se puede editar una campaña mientras se está enviando."},
                status=status.HTTP_409_CONFLICT,
            )
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def _get_audience_queryset(self, campaign):
        if campaign.marketing_list:
            return campaign.marketing_list.subscribers.filter(is_active=True).order_by('id')
        return NewsletterSubscriber.objects.filter(is_active=True).order_by('id')

    @action(detail=True, methods=['post'], throttle_classes=[CampaignDispatchThrottle])
    def send_campaign(self, request, pk=None):
        allow_resend = bool(request.data.get('resend', False))
        if 'only_pending' in request.data:
            only_pending = bool(request.data.get('only_pending'))
        else:
            only_pending = not allow_resend

        with transaction.atomic():
            campaign = EmailCampaign.objects.select_for_update().get(pk=pk)
            if campaign.status == EmailCampaign.STATUS_PROCESSING:
                return Response(
                    {"error": "Esta campaña está siendo enviada en este momento."},
                    status=status.HTTP_409_CONFLICT,
                )
            if campaign.is_sent and not allow_resend and not only_pending:
                return Response(
                    {"error": "Esta campaña ya ha sido enviada anteriormente. Usa 'Reenviar' o duplícala para reutilizarla."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            audience_qs = self._get_audience_queryset(campaign)
            total_count = audience_qs.count()
            if total_count == 0:
                return Response(
                    {"error": "No hay suscriptores activos en la audiencia seleccionada."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if only_pending:
                sent_emails = {
                    e.strip().lower()
                    for e in EmailCampaignRecipientLog.objects.filter(
                        campaign=campaign,
                        status='SENT',
                    ).values_list('email', flat=True)
                }
                pending_count = sum(
                    1 for em in audience_qs.values_list('email', flat=True)
                    if em.strip().lower() not in sent_emails
                )
                if pending_count == 0:
                    campaign.status = EmailCampaign.STATUS_SENT
                    campaign.is_sent = True
                    campaign.sent_at = campaign.sent_at or timezone.now()
                    campaign.last_error = ''
                    campaign.locked_by = ''
                    campaign.save(update_fields=['status', 'is_sent', 'sent_at', 'last_error', 'locked_by'])
                    return Response(
                        {"error": "Todos los suscriptores activos ya tienen registro de envío completado."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                target_count = pending_count
            else:
                target_count = total_count

            campaign.status = EmailCampaign.STATUS_PROCESSING
            campaign.processing_started_at = timezone.now()
            campaign.locked_by = f"manual-{uuid.uuid4().hex[:8]}"
            campaign.scheduled_at = None
            campaign.next_retry_at = None
            campaign.last_error = ''
            campaign.attempt_count = (campaign.attempt_count or 0) + 1
            campaign.save(update_fields=[
                'status', 'processing_started_at', 'locked_by',
                'scheduled_at', 'next_retry_at', 'last_error', 'attempt_count',
            ])

        base_url = self._resolve_base_url(request)
        logger.info(
            f"Dispatching campaign {campaign.id} (resend={allow_resend}, only_pending={only_pending}) "
            f"to {target_count} subscribers with base_url: {base_url}"
        )
        threading.Thread(
            target=send_campaign_emails,
            args=(campaign, base_url, only_pending),
            daemon=True,
        ).start()
        return Response({
            "message": f"La campaña comenzó a enviarse en segundo plano a {target_count} destinatario(s).",
            "target_count": target_count,
            "only_pending": only_pending,
        }, status=status.HTTP_200_OK)

    @action(detail=True, methods=['get'], url_path='dispatch_queue')
    def dispatch_queue(self, request, pk=None):
        """
        Retorna el estado de la cola de envío por destinatario (SENT, PENDING, FAILED)
        con resumen global, filtros y paginación para el modal de cola de espera.
        """
        campaign = self.get_object()
        audience_qs = self._get_audience_queryset(campaign)
        logs_map = {
            log.email.strip().lower(): log
            for log in EmailCampaignRecipientLog.objects.filter(campaign=campaign)
        }

        status_filter = (request.query_params.get('status') or 'all').strip().lower()
        search = (request.query_params.get('search') or '').strip().lower()

        total = 0
        sent_count = 0
        failed_count = 0
        pending_count = 0
        filtered_items = []

        for sub in audience_qs.only('id', 'email', 'name').iterator():
            total += 1
            norm_email = sub.email.strip().lower()
            log_entry = logs_map.get(norm_email)
            if log_entry and log_entry.status == 'SENT':
                q_status = 'SENT'
                sent_count += 1
                sent_at = log_entry.sent_at
            elif log_entry and log_entry.status == 'FAILED':
                q_status = 'FAILED'
                failed_count += 1
                sent_at = None
            else:
                q_status = 'PENDING'
                pending_count += 1
                sent_at = None

            if status_filter != 'all' and q_status.lower() != status_filter:
                continue
            if search and search not in norm_email and search not in (sub.name or '').lower():
                continue

            filtered_items.append({
                'id': sub.id,
                'email': sub.email,
                'name': sub.name or '',
                'queue_status': q_status,
                'sent_at': sent_at.isoformat() if sent_at else None,
            })

        try:
            page = max(1, int(request.query_params.get('page', 1)))
        except (ValueError, TypeError):
            page = 1
        try:
            page_size = max(1, min(200, int(request.query_params.get('page_size', 50))))
        except (ValueError, TypeError):
            page_size = 50

        total_filtered = len(filtered_items)
        start_idx = (page - 1) * page_size
        page_items = filtered_items[start_idx:start_idx + page_size]
        progress_percent = round((sent_count / total) * 100, 1) if total > 0 else 0.0

        return Response({
            'summary': {
                'total': total,
                'sent': sent_count,
                'pending': pending_count,
                'failed': failed_count,
                'progress_percent': progress_percent,
                'campaign_status': campaign.status,
                'is_sent': campaign.is_sent,
                'last_error': campaign.last_error or '',
                'attempt_count': campaign.attempt_count,
            },
            'pagination': {
                'page': page,
                'page_size': page_size,
                'total_filtered': total_filtered,
                'total_pages': max(1, (total_filtered + page_size - 1) // page_size),
            },
            'results': page_items,
        }, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='mark_sent')
    def mark_sent(self, request, pk=None):
        """
        Permite marcar manualmente correos como 'SENT' en EmailCampaignRecipientLog
        (útil para reconciliar ejecuciones previas antes de reanudar la cola).
        """
        campaign = self.get_object()
        if campaign.status == EmailCampaign.STATUS_PROCESSING:
            return Response(
                {"error": "No se puede modificar el registro mientras la campaña está en proceso."},
                status=status.HTTP_409_CONFLICT,
            )

        raw_emails = request.data.get('emails', [])
        if isinstance(raw_emails, str):
            raw_emails = [
                part.strip()
                for part in raw_emails.replace(',', '\n').replace(';', '\n').splitlines()
                if part.strip()
            ]
        if not isinstance(raw_emails, list) or not raw_emails:
            return Response(
                {"error": "Proporciona una lista válida de correos en 'emails'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        valid_emails = []
        invalid_emails = []
        for item in raw_emails:
            cleaned = str(item or '').strip().lower()
            if not cleaned:
                continue
            try:
                validate_email(cleaned)
                valid_emails.append(cleaned)
            except DjangoValidationError:
                invalid_emails.append(cleaned)

        if not valid_emails:
            return Response(
                {"error": "Ninguno de los correos proporcionados tiene un formato válido."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        unique_emails = list(dict.fromkeys(valid_emails))
        with transaction.atomic():
            for em in unique_emails:
                EmailCampaignRecipientLog.objects.update_or_create(
                    campaign=campaign,
                    email=em,
                    defaults={'status': 'SENT'},
                )

        return Response({
            "marked_count": len(unique_emails),
            "invalid_emails": invalid_emails,
            "message": f"Se marcaron {len(unique_emails)} correo(s) como enviados en la cola.",
        }, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='release_lock')
    def release_lock(self, request, pk=None):
        """
        Libera manualmente un bloqueo 'PROCESSING' huérfano (por ejemplo, tras un reinicio de contenedor)
        para permitir conciliar o reanudar la cola de inmediato sin esperar 15 minutos.
        """
        with transaction.atomic():
            campaign = EmailCampaign.objects.select_for_update().get(pk=pk)
            if campaign.status != EmailCampaign.STATUS_PROCESSING:
                return Response(
                    {"message": "La campaña no estaba bloqueada en estado PROCESSING."},
                    status=status.HTTP_200_OK,
                )
            campaign.status = EmailCampaign.STATUS_FAILED
            campaign.locked_by = ''
            campaign.next_retry_at = None
            campaign.last_error = 'Cola pausada/desbloqueada manualmente por el administrador.'
            campaign.updated_by = request.user
            campaign.save(update_fields=[
                'status', 'locked_by', 'next_retry_at', 'last_error', 'updated_by',
            ])

        return Response({
            "message": "Cola desbloqueada. Ya puedes conciliar o continuar el envío de pendientes.",
            "status": campaign.status,
        }, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='schedule')
    def schedule(self, request, pk=None):
        """Programa una campaña para enviarse en una fecha y hora futura exacta (UTC)."""
        scheduled_at_raw = request.data.get('scheduled_at')
        tz_name = request.data.get('scheduled_timezone') or 'America/Mexico_City'
        try:
            scheduled_utc, tz_clean = parse_and_validate_schedule(scheduled_at_raw, tz_name)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            campaign = EmailCampaign.objects.select_for_update().get(pk=pk)
            if campaign.status in (EmailCampaign.STATUS_PROCESSING, EmailCampaign.STATUS_SENT) or campaign.is_sent:
                return Response(
                    {"error": "No se puede programar una campaña que ya está en proceso o fue enviada."},
                    status=status.HTTP_409_CONFLICT,
                )

            safe_subject = sanitize_header_value(campaign.subject or '')
            safe_poem = sanitize_email_html(campaign.poem_text or '')
            if not safe_subject or not safe_poem.strip():
                return Response(
                    {"error": "La campaña debe tener asunto y contenido válidos antes de programarse."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            sub_count = (
                campaign.marketing_list.subscribers.filter(is_active=True).count()
                if campaign.marketing_list
                else NewsletterSubscriber.objects.filter(is_active=True).count()
            )
            if sub_count == 0:
                return Response(
                    {"error": "No hay suscriptores activos en la audiencia seleccionada."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            campaign.subject = safe_subject
            campaign.poem_text = safe_poem
            campaign.email_title = sanitize_email_html(campaign.email_title or '')
            campaign.status = EmailCampaign.STATUS_SCHEDULED
            campaign.scheduled_at = scheduled_utc
            campaign.scheduled_timezone = tz_clean
            campaign.next_retry_at = None
            campaign.last_error = ''
            campaign.attempt_count = 0
            campaign.locked_by = ''
            campaign.processing_started_at = None
            campaign.updated_by = request.user
            campaign.save(update_fields=[
                'subject', 'poem_text', 'email_title', 'status',
                'scheduled_at', 'scheduled_timezone', 'next_retry_at',
                'last_error', 'attempt_count', 'locked_by',
                'processing_started_at', 'updated_by',
            ])

        serializer = self.get_serializer(campaign)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['patch'], url_path='reschedule')
    def reschedule(self, request, pk=None):
        """Reprograma la fecha/hora de una campaña que aún está en estado SCHEDULED."""
        scheduled_at_raw = request.data.get('scheduled_at')
        tz_name = request.data.get('scheduled_timezone')
        with transaction.atomic():
            campaign = EmailCampaign.objects.select_for_update().get(pk=pk)
            if campaign.status != EmailCampaign.STATUS_SCHEDULED:
                return Response(
                    {"error": "Solo se pueden reprogramar campañas en estado PROGRAMADO."},
                    status=status.HTTP_409_CONFLICT,
                )
            try:
                scheduled_utc, tz_clean = parse_and_validate_schedule(
                    scheduled_at_raw,
                    tz_name or campaign.scheduled_timezone or 'America/Mexico_City',
                )
            except ValueError as exc:
                return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

            campaign.scheduled_at = scheduled_utc
            campaign.scheduled_timezone = tz_clean
            campaign.next_retry_at = None
            campaign.updated_by = request.user
            campaign.save(update_fields=['scheduled_at', 'scheduled_timezone', 'next_retry_at', 'updated_by'])

        serializer = self.get_serializer(campaign)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='cancel-schedule')
    def cancel_schedule(self, request, pk=None):
        """Cancela de forma atómica una programación activa (SCHEDULED -> DRAFT o CANCELLED)."""
        mark_cancelled = bool(request.data.get('mark_cancelled', False))
        with transaction.atomic():
            campaign = EmailCampaign.objects.select_for_update().get(pk=pk)
            if campaign.status in (EmailCampaign.STATUS_PROCESSING, EmailCampaign.STATUS_SENT) or campaign.is_sent:
                return Response(
                    {"error": "No se puede cancelar una campaña que ya está en proceso o fue enviada."},
                    status=status.HTTP_409_CONFLICT,
                )
            if campaign.status != EmailCampaign.STATUS_SCHEDULED:
                return Response(
                    {"error": "La campaña no tiene una programación activa."},
                    status=status.HTTP_409_CONFLICT,
                )

            campaign.status = EmailCampaign.STATUS_CANCELLED if mark_cancelled else EmailCampaign.STATUS_DRAFT
            campaign.scheduled_at = None
            campaign.next_retry_at = None
            campaign.locked_by = ''
            campaign.updated_by = request.user
            campaign.save(update_fields=['status', 'scheduled_at', 'next_retry_at', 'locked_by', 'updated_by'])

        serializer = self.get_serializer(campaign)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='duplicate')
    def duplicate(self, request, pk=None):
        """Clona una campaña existente (enviada o borrador) como un nuevo borrador editable."""
        original = self.get_object()
        cloned = EmailCampaign.objects.create(
            marketing_list=original.marketing_list,
            subject=f"{original.subject} (Copia)"[:255],
            poem_text=original.poem_text,
            template_type=original.template_type,
            image=original.image,
            bg_image=original.bg_image,
            bg_opacity=original.bg_opacity,
            bg_saturation=original.bg_saturation,
            bg_position=original.bg_position,
            cta_text=original.cta_text,
            cta_link=original.cta_link,
            image_style=dict(original.image_style or {}),
            ctas=list(original.ctas or []),
            custom_styles=dict(original.custom_styles or {}),
            font_family=original.font_family,
            title_font_family=original.title_font_family,
            footer_font_family=original.footer_font_family,
            email_title=original.email_title,
            snippet=original.snippet,
            footer_text=original.footer_text,
            email_background_color=original.email_background_color,
            card_background_color=original.card_background_color,
            status=EmailCampaign.STATUS_DRAFT,
            is_sent=False,
            sent_at=None,
            created_by=request.user,
            updated_by=request.user,
        )
        serializer = self.get_serializer(cloned)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='test_send', throttle_classes=[CampaignDispatchThrottle])
    def test_send(self, request, pk=None):
        campaign = self.get_object()
        test_email = (request.data.get('test_email') or getattr(request.user, 'email', '') or '').strip().lower()
        if not test_email:
            return Response({"error": "Se requiere un correo de prueba válido."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_email(test_email)
        except DjangoValidationError:
            return Response({"error": "El formato del correo de prueba no es válido."}, status=status.HTTP_400_BAD_REQUEST)

        base_url = self._resolve_base_url(request)
        html_content = get_campaign_html_template(campaign, test_email, base_url=base_url)
        text_content = html_to_clean_text(html_content)
        unsub_url = f"{base_url.rstrip('/')}/ambar-te-escribe?unsubscribe={test_email}"
        try:
            provider = send_failover_email(
                f"[PRUEBA] {campaign.subject}",
                html_content,
                text_content,
                [test_email],
                unsubscribe_url=unsub_url,
                headers={'Message-ID': build_aligned_message_id()},
                stream=STREAM_MARKETING,
            )
            return Response({
                "message": f"Correo de prueba enviado a {test_email} vía {provider or 'SMTP'}.",
                "provider": provider or "SMTP"
            }, status=status.HTTP_200_OK)
        except Exception as exc:
            logger.error(f"[CAMPAIGN TEST SEND FAILED] campaign={campaign.id} to={test_email}: {exc}")
            return Response(
                {"error": f"No se pudo enviar el correo de prueba: {exc}"},
                status=status.HTTP_502_BAD_GATEWAY
            )

    @action(detail=True, methods=['get'], url_path='preview_html')
    def preview_html(self, request, pk=None):
        campaign = self.get_object()
        base_url = self._resolve_base_url(request)
        html_content = get_campaign_html_template(campaign, 'preview@msambar.com', base_url=base_url)
        return Response({"html": html_content}, status=status.HTTP_200_OK)


class CampaignTemplateImageViewSet(viewsets.ModelViewSet):
    queryset = CampaignTemplateImage.objects.all().order_by('-created_at')
    serializer_class = CampaignTemplateImageSerializer
    permission_classes = [permissions.IsAdminUser]


@method_decorator(csrf_exempt, name='dispatch')
class BrevoWebhookView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        secret_header = request.headers.get('x-webhook-secret') or request.query_params.get('secret')
        expected_secret = getattr(settings, 'BREVO_WEBHOOK_SECRET', '')
        if expected_secret and secret_header != expected_secret:
            logger.warning("[Brevo Webhook] Invalid or missing secret token.")
            return Response({"error": "Invalid webhook secret"}, status=status.HTTP_403_FORBIDDEN)

        try:
            data = request.data
            if not isinstance(data, dict):
                import json
                data = json.loads(request.body.decode('utf-8'))
        except Exception as e:
            logger.error(f"[Brevo Webhook] Error parsing JSON payload: {e}")
            return Response({"error": "Invalid JSON"}, status=status.HTTP_400_BAD_REQUEST)

        event = data.get('event') or data.get('type')
        email = data.get('email') or data.get('recipient')
        reason = (data.get('reason') or data.get('error') or '').lower()
        event_id = data.get('id') or data.get('message-id') or data.get('event_id') or data.get('msgid')

        # Control de idempotencia en Redis con TTL de 24 horas
        if event_id and is_brevo_webhook_event_duplicate(str(event_id)):
            logger.info(f"[Brevo Webhook DEDUPLICATED] Evento {event_id} ({event}) ya procesado previamente. Retornando 200 OK.")
            return Response({"status": "duplicate_skipped"}, status=status.HTTP_200_OK)

        logger.info(f"[Brevo Webhook] Received event '{event}' for email '{email}' with reason '{reason}' (event_id: {event_id})")

        if event in ['blocked', 'hard_bounce', 'spam', 'unsubscribed'] or 'limit' in reason or 'quota' in reason or 'exceeded' in reason:
            if event == 'blocked' or 'limit' in reason or 'quota' in reason or 'exceeded' in reason:
                logger.warning(f"[Brevo Webhook] Brevo quota limit exceeded/blocked detected. Forcing Brevo quota full (300).")
                set_brevo_quota_full()

            if email and event in ['hard_bounce', 'spam', 'blocked', 'unsubscribed']:
                try:
                    sub = NewsletterSubscriber.objects.get(email__iexact=email)
                    sub.is_active = False
                    sub.save()
                    logger.info(f"[Brevo Webhook] Subscriber {email} deactivated due to event '{event}'.")
                except NewsletterSubscriber.DoesNotExist:
                    logger.warning(f"[Brevo Webhook] Subscriber not found for email: {email}")

        return Response({"status": "received"}, status=status.HTTP_200_OK)





