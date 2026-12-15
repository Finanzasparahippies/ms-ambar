from django.utils import timezone
from django.db import transaction, IntegrityError
from django.conf import settings
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import Event, Theater, Ticket, Seat, SiteSettings, Coupon
from .serializers import (
    EventSerializer, TheaterSerializer, TicketSerializer, SeatSerializer,
    SiteSettingsSerializer, SiteThemeConfigSerializer, CouponSerializer, AdminTicketSerializer
)
import logging

# Instanciación estándar del logger utilizando el nombre del módulo actual.
# Al usar __name__, resuelve automáticamente a 'apps.tickets.views', lo que hereda las
# reglas y handlers configurados en settings para 'apps.tickets'.
logger = logging.getLogger(__name__)
delivery_logger = logging.getLogger("apps.tickets.delivery")


class CouponViewSet(viewsets.ModelViewSet):
    queryset = Coupon.objects.all()
    serializer_class = CouponSerializer
    permission_classes = [permissions.IsAdminUser]

    @action(detail=False, methods=['post'], url_path='validate', permission_classes=[permissions.AllowAny])
    def validate_code(self, request):
        code = request.data.get('code', '').strip()
        event_id = request.data.get('event_id')
        user_email = request.data.get('email') or request.data.get('user_email')

        from apps.tickets.services.coupon_validator import validate_coupon_comprehensive
        result = validate_coupon_comprehensive(code=code, event_id=event_id, email=user_email)

        if not result.get('valid'):
            error_status = status.HTTP_404_NOT_FOUND if 'no existe' in result.get('error', '').lower() else status.HTTP_400_BAD_REQUEST
            return Response({
                'error': result.get('error'),
                'requires_email': bool(result.get('requires_email', False))
            }, status=error_status)

        return Response(result, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='send_email', permission_classes=[permissions.IsAdminUser])
    def send_email(self, request, pk=None):
        import re
        coupon = self.get_object()
        raw_emails = request.data.get('emails') or request.data.get('email')
        custom_note = request.data.get('note', '').strip()
        image_url = request.data.get('image_url', '').strip() or None
        recipient_name = request.data.get('recipient_name', '').strip() or None

        # Normalizar lista de correos
        email_list = []
        if isinstance(raw_emails, list):
            for em in raw_emails:
                if isinstance(em, str):
                    for sub_em in re.split(r'[\s,;]+', em):
                        clean = sub_em.strip()
                        if clean and '@' in clean:
                            email_list.append(clean)
        elif isinstance(raw_emails, str):
            for sub_em in re.split(r'[\s,;]+', raw_emails):
                clean = sub_em.strip()
                if clean and '@' in clean:
                    email_list.append(clean)

        # Deduplicar preservando orden (case-insensitive)
        seen = set()
        clean_emails = []
        for em in email_list:
            low = em.lower()
            if low not in seen:
                seen.add(low)
                clean_emails.append(em)

        if not clean_emails:
            return Response({'error': 'Debes ingresar al menos una dirección de correo válida.'}, status=status.HTTP_400_BAD_REQUEST)

        # Si hay un único destinatario, se respeta el recipient_name manual ingresado en el modal.
        # Si hay múltiples destinatarios, recipient_name se fuerza a None para que el sistema busque el nombre
        # registrado del usuario por email o lo deje en blanco.
        if len(clean_emails) > 1:
            recipient_name = None

        # Asegurar que todos los destinatarios sean elegibles en allowed_emails si el cupón tiene restricciones
        if coupon.assigned_email or (coupon.allowed_emails and len(coupon.allowed_emails) > 0):
            current_allowed = set(em.strip().lower() for em in coupon.allowed_emails if em)
            if coupon.assigned_email:
                current_allowed.add(coupon.assigned_email.strip().lower())

            modified = False
            for em in clean_emails:
                if em.lower() not in current_allowed:
                    coupon.allowed_emails.append(em.strip())
                    current_allowed.add(em.lower())
                    modified = True
            if modified:
                coupon.save(update_fields=['allowed_emails'])

        from apps.tickets.utils import send_coupon_email
        sent_count = 0
        errors = []

        for em in clean_emails:
            success, msg = send_coupon_email(
                coupon=coupon,
                recipient_email=em,
                custom_note=custom_note,
                image_url=image_url,
                recipient_name=recipient_name,
                async_send=True
            )
            if success:
                sent_count += 1
            else:
                errors.append(f"{em}: {msg}")

        if sent_count > 0:
            if sent_count == 1:
                detail_msg = f'Cupón enviado exitosamente a {clean_emails[0]}.'
            else:
                detail_msg = f'Cupón enviado exitosamente a {sent_count} destinatarios.'
            if errors:
                detail_msg += f' (No se pudo enviar a: {", ".join(errors)})'
            return Response({
                'message': detail_msg,
                'sent_count': sent_count,
                'recipients': clean_emails,
                'errors': errors
            }, status=status.HTTP_200_OK)

        return Response({'error': f'Error al enviar correos: {", ".join(errors)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class EventViewSet(viewsets.ModelViewSet):
    queryset = Event.objects.all()
    serializer_class = EventSerializer

    def get_serializer_context(self):
        """Pass request to serializer so image/flyer URLs are absolute."""
        context = super().get_serializer_context()
        context['request'] = self.request
        return context

    def get_queryset(self):
        user = self.request.user
        if user and user.is_authenticated and user.is_staff:
            return Event.objects.all()
        return Event.objects.filter(is_active=True)

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'seats']:
            return [permissions.AllowAny()]
        return [permissions.IsAdminUser()]

    def _invalidate_event_caches(self, event_id=None):
        from django.core.cache import cache
        cache.delete('active_events')
        cache.delete('ms_ambar_active_events_public')
        cache.delete('ms_ambar_active_theme_global')
        if event_id:
            cache.delete(f'event_{event_id}')
            cache.delete(f'event_seats_{event_id}')
            cache.delete(f'seats_event_{event_id}')

    def perform_create(self, serializer):
        instance = serializer.save()
        self._invalidate_event_caches(instance.id)

    def perform_update(self, serializer):
        instance = serializer.save()
        if instance.is_online_sales_active and instance.cutoff_datetime and instance.is_cutoff_reached():
            instance.cutoff_datetime = None
            instance.save(update_fields=['cutoff_datetime'])
        self._invalidate_event_caches(instance.id)

    def perform_destroy(self, instance):
        event_id = instance.id
        super().perform_destroy(instance)
        self._invalidate_event_caches(event_id)

    @action(detail=True, methods=['post'], url_path='toggle-online-sales', permission_classes=[permissions.IsAdminUser])
    def toggle_online_sales(self, request, pk=None):
        """
        Endpoint atómico para alternar bidireccionalmente ventas web y/o programar hora de corte.
        Invalida de forma transaccional los cachés públicos de Redis tras el commit.
        """
        from django.db import transaction
        from django.utils.dateparse import parse_datetime
        import zoneinfo

        def parse_bool(val):
            if isinstance(val, bool):
                return val
            if isinstance(val, str):
                return val.strip().lower() in ('true', '1', 't', 'yes', 'y')
            if isinstance(val, (int, float)):
                return bool(val)
            return bool(val)

        event = self.get_object()
        is_active_input = request.data.get('is_online_sales_active')
        cutoff_dt_input = request.data.get('cutoff_datetime')

        with transaction.atomic():
            update_fields = []
            if is_active_input is not None:
                is_active = parse_bool(is_active_input)
                event.is_online_sales_active = is_active
                update_fields.append('is_online_sales_active')
                if is_active:
                    # Si se reactivan ventas explícitamente y no se pasa un corte futuro,
                    # limpiar corte previo para evitar bloqueo residual inmediato
                    if 'cutoff_datetime' not in request.data:
                        if event.cutoff_datetime:
                            event.cutoff_datetime = None
                            if 'cutoff_datetime' not in update_fields:
                                update_fields.append('cutoff_datetime')
                    elif not cutoff_dt_input:
                        event.cutoff_datetime = None
                        if 'cutoff_datetime' not in update_fields:
                            update_fields.append('cutoff_datetime')

            if 'cutoff_datetime' in request.data:
                if cutoff_dt_input:
                    parsed_dt = parse_datetime(str(cutoff_dt_input).strip())
                    if not parsed_dt:
                        return Response({
                            'error': 'Formato de fecha/hora inválido. Usa formato ISO (ej. 2026-10-03T19:00:00).'
                        }, status=status.HTTP_400_BAD_REQUEST)
                    if timezone.is_naive(parsed_dt):
                        tz_name = getattr(event, 'timezone', None) or 'America/Hermosillo'
                        try:
                            tz = zoneinfo.ZoneInfo(tz_name)
                        except Exception:
                            tz = zoneinfo.ZoneInfo('America/Hermosillo')
                        parsed_dt = parsed_dt.replace(tzinfo=tz)
                    event.cutoff_datetime = parsed_dt
                else:
                    event.cutoff_datetime = None
                if 'cutoff_datetime' not in update_fields:
                    update_fields.append('cutoff_datetime')

            if update_fields:
                event.save(update_fields=update_fields)

            transaction.on_commit(lambda: self._invalidate_event_caches(event.id))
            logger.info(
                f"[EVENT TOGGLE SALES] Evento #{event.id} ({event.title}) actualizado por {request.user}. "
                f"is_online_sales_active={event.is_online_sales_active}, cutoff_datetime={event.cutoff_datetime}, "
                f"is_cutoff_reached={event.is_cutoff_reached()}"
            )

        cutoff_reached = event.is_cutoff_reached()
        return Response({
            'status': 'success',
            'message': 'Estado de taquilla digital actualizado exitosamente.',
            'event_id': event.id,
            'is_online_sales_active': False if cutoff_reached else event.is_online_sales_active,
            'cutoff_datetime': event.cutoff_datetime.isoformat() if event.cutoff_datetime else None,
            'is_cutoff_reached': cutoff_reached,
            'timezone': event.timezone
        }, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post', 'patch'], url_path='configure-cutoff', permission_classes=[permissions.IsAdminUser])
    def configure_cutoff(self, request, pk=None):
        """
        Alias retrocompatible de control administrativo para taquilla digital.
        Delega a la lógica atómica de toggle_online_sales.
        """
        return self.toggle_online_sales(request, pk=pk)

    @action(detail=False, methods=['get', 'post'], url_path='cloudinary-signature', permission_classes=[permissions.IsAdminUser])
    def cloudinary_signature(self, request):
        """
        Genera firma HMAC-SHA para inicializar el Cloudinary Media Library
        o subidas directas desde el dashboard administrativo del frontend.
        Aísla automáticamente la carpeta según entorno (staging vs production).
        """
        env_folder = getattr(settings, 'CLOUDINARY_ENV_FOLDER', 'ms_ambar/staging')
        subfolder = request.query_params.get('subfolder', 'event_flyers').strip('/')
        target_folder = f"{env_folder}/{subfolder}" if subfolder else env_folder

        import logging
        logger = logging.getLogger('apps.tickets')
        try:
            from config.cloudinary_storage import generate_cloudinary_signature
            sig_data = generate_cloudinary_signature()
            if not sig_data.get('signature'):
                return Response(
                    {"error": "Configuración de Cloudinary incompleta en el servidor.", "detail": "API_SECRET o CLOUD_NAME no configurados."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE
                )
            sig_data['default_folder'] = target_folder
            sig_data['folder'] = target_folder
            return Response(sig_data)
        except Exception as exc:
            logger.error(f"Error generando firma de Cloudinary en EventViewSet: {exc}", exc_info=True)
            return Response(
                {"error": "Falla interna al generar firma de Cloudinary.", "detail": str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=False, methods=['get'], url_path='cloudinary-assets', permission_classes=[permissions.IsAdminUser])
    def cloudinary_assets(self, request):
        """
        Retorna la lista de recursos visuales disponibles en Cloudinary y en la Galería,
        permitiendo seleccionar directamente assets existentes desde el dashboard del frontend
        sin bloqueos de popups ni dependencias de cookies de terceros.
        """
        import logging
        logger = logging.getLogger('apps.tickets')
        try:
            from config.cloudinary_storage import fetch_cloudinary_assets
            prefix = request.query_params.get('prefix')
            assets = fetch_cloudinary_assets(max_results=80, prefix=prefix)
            return Response({'assets': assets})
        except Exception as exc:
            logger.error(f"Error en EventViewSet.cloudinary_assets: {exc}", exc_info=True)
            return Response({'assets': [], 'error': str(exc)}, status=status.HTTP_200_OK)

    @action(detail=True, methods=['get'])
    def seats(self, request, pk=None):
        event = self.get_object()
        theater = event.theater
        if not theater:
            return Response({
                "seats": [],
                "elements": [],
                "message": "Este evento es un Meet & Greet y no requiere mapa de asientos."
            })
        if isinstance(theater.layout, dict) and 'seats' in theater.layout:
            layout_seats_count = len(theater.layout.get('seats', []))
            db_seats_count = Seat.objects.filter(theater=theater).count()
            if layout_seats_count > 0 and db_seats_count != layout_seats_count:
                theater.generate_seats()

        seats = Seat.objects.filter(theater=theater)
        
        # Get occupied seats for this event
        occupied_seat_ids = Ticket.objects.filter(
            event=event, 
            status__in=['paid', 'reserved']
        ).values_list('seat_id', flat=True)
        
        # Check if coupon is passed in query params
        coupon_code = request.query_params.get('coupon') or request.query_params.get('coupon_code')
        user_email = request.query_params.get('email') or request.query_params.get('user_email')
        allowed_complimentary_rows = []
        is_complimentary_active = False
        active_row_name = None

        if coupon_code:
            from apps.tickets.services.coupon_validator import validate_coupon_comprehensive
            coupon_res = validate_coupon_comprehensive(code=coupon_code, event_id=event.id, email=user_email)
            if coupon_res.get('valid') and coupon_res.get('allowed_mode') == 'DESIGNATED_ROW':
                allowed_complimentary_rows = coupon_res.get('active_allowed_rows', [])
                active_row_name = coupon_res.get('active_row_name')
                is_complimentary_active = bool(allowed_complimentary_rows)

        serializer = SeatSerializer(
            seats,
            many=True,
            context={'allowed_complimentary_rows': allowed_complimentary_rows, 'request': request}
        )
        data = serializer.data
        
        # Add status and dynamic pricing to each seat with logger traces
        import logging
        logger = logging.getLogger('apps.tickets')
        multiplier = float(event.price_multiplier or 1.0)
        event_numbered_price = float(getattr(event, 'numbered_ticket_price', 0) or 0)
        logger.debug(f"[SeatsView Debug] Event ID={event.id} ({event.title}): event_numbered_price={event_numbered_price}, multiplier={multiplier}, enable_dynamic={event.enable_dynamic_pricing}")

        for seat_data in data:
            if seat_data['id'] in occupied_seat_ids:
                seat_data['status'] = 'occupied'
            else:
                seat_data['status'] = 'available'
            
            seat_base = float(seat_data.get('base_price') or 0)

            if event_numbered_price > 0:
                if seat_base > 0 and seat_base not in [500.0, 1000.0]:
                    ratio = seat_base / 1000.0
                    raw_seat_price = event_numbered_price * ratio
                else:
                    raw_seat_price = event_numbered_price
            elif seat_base > 0:
                raw_seat_price = seat_base
            else:
                raw_seat_price = 1000.0

            raw_price = raw_seat_price * multiplier
            final_dyn_price = event.get_dynamic_price(raw_price)
            seat_data['base_price'] = final_dyn_price

        if data:
            logger.debug(f"[SeatsView Debug] Sample Seat #1 resolved price: raw_base={raw_seat_price}, raw_price_with_mult={raw_price}, final_dyn_price={data[0]['base_price']}")
        
        return Response({
            "seats": data,
            "elements": theater.layout.get('map_elements', []) if isinstance(theater.layout, dict) else [],
            "bounds": theater.get_layout_bounds(),
            "active_allowed_rows": allowed_complimentary_rows,
            "active_row_name": active_row_name,
            "is_complimentary_active": is_complimentary_active
        })

class TheaterViewSet(viewsets.ModelViewSet):
    queryset = Theater.objects.all()
    serializer_class = TheaterSerializer
    permission_classes = [permissions.AllowAny]  # Open for Nectar Designer integration

    def perform_create(self, serializer):
        instance = serializer.save()
        if instance.layout:
            instance.generate_seats()

    def perform_update(self, serializer):
        instance = serializer.save()
        if instance.layout:
            instance.generate_seats()

    @action(detail=True, methods=['post'], url_path='generate_seats')
    def generate_seats(self, request, pk=None):
        """
        Triggers seat generation from the stored layout JSON.
        Called automatically by the Nectar Studio Designer after saving a layout.
        Nectar Pro: Eliminates the need for Django Admin to sync seats.
        """
        if request.user and request.user.is_authenticated:
            if not request.user.is_staff and not request.user.is_superuser:
                return Response({'error': 'No tienes permisos de administrador para realizar esta acción.'}, status=status.HTTP_403_FORBIDDEN)
        
        theater = self.get_object()
        if not theater.layout:
            return Response(
                {'error': 'Este teatro no tiene un layout guardado. Diseña el venue primero en Nectar Studio.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        try:
            count = theater.generate_seats()
            return Response({
                'status': 'success',
                'message': f'Se sincronizaron {count} asientos para {theater.name}.',
                'seats_generated': count,
                'theater_id': theater.id,
                'theater_name': theater.name,
            })
        except Exception as e:
            return Response(
                {'error': f'Error al generar asientos: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class TicketViewSet(viewsets.ModelViewSet):
    queryset = Ticket.objects.all()
    serializer_class = TicketSerializer

    def get_permissions(self):
        if self.action in ['checkout', 'by_session', 'retrieve', 'apple_pass', 'google_wallet_link']:
            return [permissions.AllowAny()]
        elif self.action in ['validate', 'toggle_checkin', 'redeem']:
            return [permissions.IsAdminUser()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if self.action in ['retrieve', 'by_session', 'apple_pass', 'google_wallet_link']:
            return Ticket.objects.all()
        if not user or user.is_anonymous:
            return Ticket.objects.none()
        if user.is_staff or user.is_superuser:
            return Ticket.objects.all()
        return Ticket.objects.filter(user_email=user.email)

    def get_object(self):
        lookup_url_kwarg = self.lookup_url_kwarg or self.lookup_field
        lookup_value = str(self.kwargs[lookup_url_kwarg]).strip()
        from django.http import Http404
        from django.core.exceptions import ValidationError
        import uuid

        # 1. Primary Token Lookup: Only query token if lookup_value is a valid UUID
        try:
            uuid_val = uuid.UUID(lookup_value)
            ticket = Ticket.objects.filter(token=uuid_val).first()
            if ticket:
                return ticket
        except (ValueError, TypeError, ValidationError):
            pass

        # 2. Fallback to Primary Key (ID) or filter lookup
        user = self.request.user
        if user and user.is_authenticated and (user.is_staff or user.is_superuser):
            queryset = Ticket.objects.all()
        elif user and user.is_authenticated:
            queryset = Ticket.objects.filter(user_email=user.email)
        else:
            queryset = Ticket.objects.all()

        try:
            if lookup_value.isdigit():
                return queryset.get(pk=int(lookup_value))
            return queryset.get(**{self.lookup_field: lookup_value})
        except (Ticket.DoesNotExist, ValueError, ValidationError):
            raise Http404("No ticket matches the given query.")

    @action(detail=False, methods=['post'], url_path='validate')
    def validate(self, request):
        token = request.data.get('token')
        event_id = request.data.get('event_id')
        if not token:
            return Response({'error': 'Token QR no proporcionado.'}, status=400)
        
        try:
            with transaction.atomic():
                ticket = Ticket.objects.select_for_update(of=('self',)).select_related('event', 'seat', 'ga_zone').get(token=token)
                
                if ticket.status not in ['paid', 'used']:
                    return Response({
                        'status': 'error',
                        'message': 'Este boleto no ha sido pagado todavía.'
                    }, status=400)

                # Validar evento si se especificó event_id desde el escáner del staff
                if event_id and str(event_id).strip():
                    try:
                        expected_event_id = int(event_id)
                        if ticket.event_id != expected_event_id:
                            return Response({
                                'status': 'wrong_event',
                                'message': f'Este boleto pertenece a otro evento: "{ticket.event.title}".',
                                'ticket_event': ticket.event.title,
                                'ticket_event_id': ticket.event_id
                            }, status=400)
                    except (ValueError, TypeError):
                        pass

                from apps.tickets.utils import format_seat_assignment
                seat_code = f"{ticket.seat.row}{ticket.seat.number}" if ticket.seat else (ticket.ga_zone.name if ticket.ga_zone else ("Pase Meet & Greet" if ticket.event and ticket.event.event_type == 'meet_greet' else "General Sin Asiento"))
                seat_label = format_seat_assignment(ticket.seat) if ticket.seat else seat_code

                if ticket.is_scanned:
                    return Response({
                        'status': 'already_used',
                        'message': f'Boleto ya utilizado el {ticket.scanned_at.strftime("%d/%m/%Y %H:%M") if ticket.scanned_at else "anteriormente"}.',
                        'scanned_at': ticket.scanned_at.isoformat() if ticket.scanned_at else None,
                        'event': ticket.event.title,
                        'event_id': ticket.event_id,
                        'buyer': ticket.user_email,
                        'phone': ticket.user_phone or '',
                        'seat': seat_code,
                        'seat_label': seat_label,
                        'has_mg': getattr(ticket, 'has_mg', False)
                    }, status=400)
                    
                # Validar y marcar atómicamente
                ticket.is_scanned = True
                ticket.scanned_at = timezone.now()
                ticket.status = 'used'
                ticket.save(update_fields=['is_scanned', 'scanned_at', 'status'])
                
                return Response({
                    'status': 'success',
                    'message': 'Acceso Permitido',
                    'ticket_id': ticket.id,
                    'token': str(ticket.token),
                    'event': ticket.event.title,
                    'event_id': ticket.event_id,
                    'buyer': ticket.user_email,
                    'phone': ticket.user_phone or '',
                    'seat': seat_code,
                    'seat_label': seat_label,
                    'has_mg': getattr(ticket, 'has_mg', False),
                    'ticket_type': 'Numerado' if ticket.seat else ('General' if ticket.ga_zone else ('M&G' if ticket.event and ticket.event.event_type == 'meet_greet' else 'General')),
                    'scanned_at': ticket.scanned_at.isoformat()
                })
                
        except Ticket.DoesNotExist:
            return Response({'error': 'Boleto Inválido o Falsificado.'}, status=404)

    @action(detail=False, methods=['post'], url_path='redeem', permission_classes=[permissions.IsAuthenticated, permissions.IsAdminUser])
    def redeem(self, request):
        """
        Canje y redención atómica de boletos mediante payload de código QR o deep link.
        POST /api/tickets/tickets/redeem/
        Requiere autenticación con rol de Staff o Superuser.
        """
        qr_payload = (
            request.data.get('qr_payload') or
            request.data.get('token') or
            request.query_params.get('token')
        )
        if not qr_payload:
            return Response({
                "status": "BAD_REQUEST",
                "code": "TICKET_INVALID",
                "message": "qr_payload o token es requerido para procesar el canje."
            }, status=status.HTTP_400_BAD_REQUEST)

        # Si vino signature separada en request.data o query params
        sig = request.data.get('sig') or request.query_params.get('sig')
        ts = request.data.get('ts') or request.query_params.get('ts')
        if sig and 'sig=' not in str(qr_payload) and ':' not in str(qr_payload):
            if ts:
                qr_payload = f"{qr_payload}:{ts}:{sig}"
            else:
                qr_payload = f"{qr_payload}:{sig}"

        scanner_device_id = str(request.data.get('scanner_device_id', 'gate-scanner')).strip() or 'gate-scanner'
        location = str(request.data.get('location', 'Acceso Principal')).strip() or 'Acceso Principal'
        idempotency_key = (
            request.data.get('idempotency_key') or
            request.headers.get('X-Idempotency-Key')
        )

        from apps.tickets.access.checkin_engine import process_ticket_checkin

        result = process_ticket_checkin(
            qr_payload=qr_payload,
            scanner_device_id=scanner_device_id,
            location=location,
            operator=request.user if request.user.is_authenticated else None,
            idempotency_key=idempotency_key
        )

        return Response(result["data"], status=result["status_code"])

    @action(detail=True, methods=['post'], url_path='toggle_checkin')
    def toggle_checkin(self, request, pk=None):
        """
        Permite al personal del staff en puerta marcar o desmarcar el ingreso de un asistente manualmente.
        """
        ticket = self.get_object()
        ticket.is_scanned = not ticket.is_scanned
        if ticket.is_scanned:
            ticket.scanned_at = timezone.now()
            if ticket.status == 'paid':
                ticket.status = 'used'
        else:
            ticket.scanned_at = None
            if ticket.status == 'used':
                ticket.status = 'paid'
        ticket.save(update_fields=['is_scanned', 'scanned_at', 'status'])
        
        return Response({
            'status': 'success',
            'ticket_id': ticket.id,
            'is_scanned': ticket.is_scanned,
            'scanned_at': ticket.scanned_at.isoformat() if ticket.scanned_at else None,
            'message': f"Boleto #{ticket.id} ({ticket.user_email}) marcado como {'INGRESADO' if ticket.is_scanned else 'PENDIENTE'}."
        })

    @action(detail=True, methods=['get'], url_path='apple-pass', permission_classes=[permissions.AllowAny])
    def apple_pass(self, request, pk=None):
        """
        Descarga del paquete binario nativo Apple Wallet (.pkpass) firmado con PKCS#7.
        GET /api/tickets/{token}/apple-pass/
        """
        from django.http import HttpResponse
        from apps.tickets.services.apple_wallet import AppleWalletService

        ticket = self.get_object()

        if ticket.status == 'cancelled':
            return Response(
                {'error': 'Este boleto ha sido cancelado y no puede ser emitido para Apple Wallet.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        service = AppleWalletService()
        try:
            pkpass_bytes = service.generate_pass(ticket)
        except Exception as e:
            logger.error(f"[APPLE WALLET] Error generando pase para ticket #{ticket.id} ({ticket.token}): {e}", exc_info=True)
            return Response(
                {'error': 'No fue posible generar el pase de Apple Wallet en este momento. Intente más tarde.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        filename = f"ms-ambar-ticket-{ticket.id}.pkpass"
        response = HttpResponse(pkpass_bytes, content_type='application/vnd.apple.pkpass')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        return response

    @action(detail=True, methods=['get'], url_path='google-wallet-link', permission_classes=[permissions.AllowAny])
    def google_wallet_link(self, request, pk=None):
        """
        Emisión del enlace firmado (Save to Google Wallet) con JWT RS256.
        GET /api/tickets/{token}/google-wallet-link/
        """
        from django.shortcuts import redirect
        from apps.tickets.services.google_wallet import GoogleWalletService

        ticket = self.get_object()
        service = GoogleWalletService()
        result = service.generate_save_url(ticket)

        if request.query_params.get('redirect') == 'true':
            return redirect(result['save_url'])

        return Response(result)

    @action(detail=False, methods=['post'], url_path='checkout')
    def checkout(self, request):
        email = request.data.get('email')
        event_id = request.data.get('event_id')
        seat_ids = request.data.get('seat_ids', [])
        quantity = request.data.get('quantity', 1)
        phone = request.data.get('phone', '')
        has_mg = request.data.get('has_mg', False)
        coupon_code = request.data.get('coupon_code') or request.data.get('coupon')
        is_seatless = request.data.get('is_seatless', False)

        if not email or not event_id:
            logger.warning(f"[CHECKOUT/REJECTED] Email o ID de evento faltante. Email: {email}, EventID: {event_id}")
            return Response({'error': 'Email y ID de evento son requeridos.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            event = Event.objects.get(id=event_id)
        except Event.DoesNotExist:
            logger.warning(f"[CHECKOUT/REJECTED] Evento #{event_id} no encontrado.")
            return Response({'error': 'Evento no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

        start_of_today = timezone.localtime(timezone.now()).replace(hour=0, minute=0, second=0, microsecond=0)
        if event.date < start_of_today:
            logger.warning(f"[CHECKOUT/REJECTED] Intento de compra en evento finalizado #{event_id} por {email}")
            return Response({'error': 'Este evento ya ha finalizado. La venta de boletos se encuentra cerrada.'}, status=status.HTTP_400_BAD_REQUEST)

        # Validación estricta de corte de venta para taquilla física
        if event.is_cutoff_reached():
            logger.warning(
                f"[CHECKOUT/REJECTED] Venta web cerrada por corte de evento #{event_id} "
                f"(Online Active: {event.is_online_sales_active}, Cutoff: {event.cutoff_datetime}, TZ: {getattr(event, 'timezone', 'N/A')})"
            )
            try:
                from django.core.cache import cache
                cache.delete('active_events')
                cache.delete('ms_ambar_active_events_public')
                cache.delete(f'event_{event.id}')
            except Exception as cache_err:
                logger.warning(f"[CHECKOUT/CACHE] Error al invalidar caché tras corte de venta: {cache_err}")
            return Response({
                'error': 'Venta en línea finalizada por inicio del evento. Adquiere tus boletos directamente en la taquilla del recinto.',
                'code': 'ONLINE_SALES_CLOSED',
                'cutoff': True
            }, status=status.HTTP_400_BAD_REQUEST)

        # --- 1. Validar Cupón si se proporcionó ---
        coupon_obj = None
        if coupon_code:
            try:
                coupon_obj = Coupon.objects.get(code__iexact=coupon_code.strip())
                valid, msg = coupon_obj.is_valid_for_event(event, user_email=email)
                if not valid:
                    logger.warning(f"[CHECKOUT/REJECTED] Cupón inválido para {email}: {msg}")
                    return Response({'error': msg}, status=status.HTTP_400_BAD_REQUEST)
            except Coupon.DoesNotExist:
                logger.warning(f"[CHECKOUT/REJECTED] Código de cupón no existe: {coupon_code}")
                return Response({'error': 'El código de cupón ingresado no existe.'}, status=status.HTTP_404_NOT_FOUND)

        # --- 2. Resolver Butacas o Boletos Generales ---
        seats = []
        if event.event_type == 'meet_greet' or is_seatless:
            qty = int(quantity)
            if qty < 1:
                return Response({'error': 'La cantidad debe ser al menos 1.'}, status=status.HTTP_400_BAD_REQUEST)
            if is_seatless and event.event_type != 'meet_greet' and not event.allow_seatless_tickets:
                return Response({'error': 'Este evento no permite la venta de boletos generales sin asiento.'}, status=status.HTTP_400_BAD_REQUEST)
        else:
            if event.event_type != 'meet_greet' and not event.allow_numbered_tickets:
                return Response({'error': 'Este evento no permite la venta de boletos numerados reservables.'}, status=status.HTTP_400_BAD_REQUEST)
            if not seat_ids:
                return Response({'error': 'Debes seleccionar al menos un asiento o elegir la opción de boleto general sin asiento.'}, status=status.HTTP_400_BAD_REQUEST)

            occupied_seat_ids = Ticket.objects.filter(
                event=event,
                seat_id__in=seat_ids,
                status__in=['paid', 'reserved']
            ).values_list('seat_id', flat=True)

            if occupied_seat_ids:
                logger.warning(f"[CHECKOUT/REJECTED] Asientos ocupados {list(occupied_seat_ids)} intentados por {email}")
                return Response({'error': 'Uno o más asientos ya están reservados o pagados.'}, status=status.HTTP_400_BAD_REQUEST)

            # Desvincular de inmediato asientos asociados a boletos cancelados para liberar la tupla (event, seat)
            Ticket.objects.filter(event=event, seat_id__in=seat_ids, status='cancelled').update(seat=None)

            # Prevención de Asiento Huérfano (Orphan Seat Prevention / Soft Warning)
            allow_orphan_seat = bool(request.data.get('allow_orphan_seat', False))
            from apps.tickets.services.coupon_validator import check_orphan_seats
            no_orphans, orphan_err, orphan_seat_ids = check_orphan_seats(
                event,
                [int(s) for s in seat_ids if str(s).isdigit()],
                coupon=coupon_obj,
                return_details=True
            )
            if not no_orphans:
                if not allow_orphan_seat:
                    logger.warning(f"[CHECKOUT/ORPHAN_WARNING] Selección deja asiento huérfano (asientos: {orphan_seat_ids}): {orphan_err}")
                    return Response({
                        'code': 'ORPHAN_SEAT_WARNING',
                        'error': orphan_err,
                        'message': orphan_err,
                        'orphan_seat_ids': orphan_seat_ids
                    }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
                else:
                    logger.info(f"[CHECKOUT/ORPHAN_OVERRIDDEN] Asiento huérfano confirmado por comprador ({email}): {orphan_seat_ids}")

            for s_id in seat_ids:
                try:
                    seat = Seat.objects.get(id=s_id)
                    seats.append(seat)
                except Seat.DoesNotExist:
                    logger.warning(f"[CHECKOUT/REJECTED] Asiento con ID {s_id} no existe.")
                    return Response({'error': f'Asiento con ID {s_id} no existe.'}, status=status.HTTP_400_BAD_REQUEST)

            # Validación y ordenamiento de fila designada para cupones de cortesía
            if coupon_obj and coupon_obj.is_complimentary and coupon_obj.complimentary_allocation_mode == 'DESIGNATED_ROW':
                from apps.tickets.services.coupon_validator import determine_active_complimentary_row, normalize_row_name, is_seat_in_priority
                active_row_name, allowed_rows = determine_active_complimentary_row(event, coupon_obj)
                if allowed_rows:
                    norm_allowed = set(normalize_row_name(r) for r in allowed_rows)
                    matching_seats = []
                    other_seats = []
                    for s in seats:
                        seat_norm = normalize_row_name(s.row)
                        is_match = (
                            seat_norm in norm_allowed
                            or any(is_seat_in_priority(s.row, r) for r in allowed_rows)
                        )
                        if is_match:
                            matching_seats.append(s)
                        else:
                            other_seats.append(s)

                    req_matches = min(len(seats), getattr(coupon_obj, 'max_tickets', 1) or 1)
                    if len(matching_seats) < req_matches:
                        target_row_display = active_row_name or (allowed_rows[0] if allowed_rows else 'la fila designada')
                        err_msg = f"Este cupón de cortesía es válido exclusivamente en la {target_row_display}. Selecciona un asiento iluminado."
                        logger.warning(f"[CHECKOUT/REJECTED] Email: {email} | Error: {err_msg}")
                        return Response({
                            'error_code': 'DESIGNATED_ROW_REQUIRED',
                            'error': err_msg,
                            'detail': err_msg
                        }, status=status.HTTP_400_BAD_REQUEST)

                    # Colocar los asientos designados primero para absorber la cortesía
                    seats = matching_seats + other_seats

        # --- 3. Motor de Precios Unitarios y Liquidación Híbrida ---
        seat_map = {s.id: s for s in seats} if seats else {}
        pass_fees_to_buyer = True
        try:
            site_settings = SiteSettings.get()
            pass_fees_to_buyer = getattr(site_settings, 'pass_fees_to_buyer', True)
        except Exception as e:
            logger.warning(f"Fallo al obtener SiteSettings para pass_fees_to_buyer, usando default (True): {e}")

        from apps.tickets.services.pricing_engine import calculate_ticket_order_pricing
        pricing = calculate_ticket_order_pricing(
            event=event,
            seats=seats,
            quantity=quantity,
            has_mg=has_mg,
            coupon=coupon_obj,
            is_seatless=is_seatless,
            pass_fees_to_buyer=pass_fees_to_buyer
        )

        if not pricing.get('success'):
            error_code = pricing.get('error_code', 'INVALID_ORDER')
            error_msg = pricing.get('error', 'Error en el cálculo de precios.')
            logger.warning(f"[CHECKOUT/REJECTED] Email: {email} | Error: {error_msg} | ErrorCode: {error_code}")
            return Response({
                'error_code': error_code,
                'error': error_msg,
                'detail': error_msg,
                'max_tickets': pricing.get('max_tickets', 1)
            }, status=status.HTTP_400_BAD_REQUEST)

        logger.info(
            f"[CHECKOUT/INIT] [Email: {email} | EventID: {event.id} | TicketUUID: - | StripeID: -] "
            f"Iniciando proceso de compra. Asientos: {seat_ids}. Total estimado (base + cargos): ${pricing['grand_total']:.2f} MXN"
        )

        # --- CASO A: TOTAL == $0.00 MXN (100% CORTESÍA / BYPASS STRIPE) ---
        if pricing.get('is_free_order') and coupon_obj:
            import uuid
            import threading
            from apps.tickets.utils import send_ticket_email

            with transaction.atomic():
                coupon_locked = Coupon.objects.select_for_update(nowait=False).get(id=coupon_obj.id)
                if coupon_locked.times_used >= coupon_locked.max_uses:
                    logger.warning(f"[CHECKOUT/REJECTED] Cupón {coupon_locked.code} alcanzó límite máximo de usos durante atomic lock.")
                    return Response({'error': 'Este cupón acaba de alcanzar su límite máximo de redenciones.'}, status=status.HTTP_400_BAD_REQUEST)

                # Validar límite de canjes por correo bajo lock
                if coupon_locked.max_uses_per_email:
                    email_redemptions = coupon_locked.tickets.filter(
                        user_email__iexact=email.strip().lower(),
                        status__in=['paid', 'reserved']
                    ).values('stripe_session_id').distinct().count()
                    if email_redemptions >= coupon_locked.max_uses_per_email:
                        logger.warning(f"[CHECKOUT/REJECTED] Email {email} superó límite de canjes ({coupon_locked.max_uses_per_email}) para cupón {coupon_locked.code}")
                        return Response({
                            'error': f"El correo {email} ya ha alcanzado el límite máximo de {coupon_locked.max_uses_per_email} canje(s) para este cupón."
                        }, status=status.HTTP_400_BAD_REQUEST)

                coupon_locked.times_used += 1
                coupon_locked.save()

                vip_session_id = f"free_vip_{uuid.uuid4().hex}"
                created_vip_tickets = []

                if event.event_type == 'meet_greet' or is_seatless:
                    for _ in range(int(quantity)):
                        ticket = Ticket.objects.create(
                            event=event,
                            seat=None,
                            ga_zone=None,
                            used_coupon=coupon_locked,
                            user_email=email,
                            user_phone=phone,
                            status='paid',
                            has_mg=True if event.event_type == 'meet_greet' else has_mg,
                            stripe_session_id=vip_session_id,
                            amount_paid=0.00
                        )
                        created_vip_tickets.append(ticket)
                        logger.info(f"[TICKET/GENERATE] [Email: {ticket.user_email} | EventID: {ticket.event.id} | TicketUUID: {ticket.token} | StripeID: {ticket.stripe_session_id}] Boleto VIP generado. Asiento: Sin asiento, Tipo: VIP")
                else:
                    try:
                        locked_seats = list(Seat.objects.select_for_update(of=('self',), nowait=False).filter(id__in=[s.id for s in seats]))
                        already_taken = Ticket.objects.select_for_update(of=('self',)).filter(
                            event=event,
                            seat__in=locked_seats,
                            status__in=['paid', 'reserved']
                        ).exists()
                        if already_taken:
                            logger.warning(f"[CHECKOUT/REJECTED] Asientos ocupados concurrentemente durante lock: {[s.id for s in locked_seats]}")
                            return Response({
                                'error': 'Uno o más asientos acaban de ser ocupados por otra orden.',
                                'code': 'SEAT_ALREADY_TAKEN'
                            }, status=status.HTTP_409_CONFLICT)

                        # Purgar boletos cancelados previos para evitar violación de unique_together
                        Ticket.objects.filter(event=event, seat__in=locked_seats, status='cancelled').delete()

                        for seat in locked_seats:
                            ticket = Ticket.objects.create(
                                event=event,
                                seat=seat,
                                ga_zone=None,
                                used_coupon=coupon_locked,
                                user_email=email,
                                user_phone=phone,
                                status='paid',
                                has_mg=has_mg,
                                stripe_session_id=vip_session_id,
                                amount_paid=0.00
                            )
                            created_vip_tickets.append(ticket)
                            logger.info(f"[TICKET/GENERATE] [Email: {ticket.user_email} | EventID: {ticket.event.id} | TicketUUID: {ticket.token} | StripeID: {ticket.stripe_session_id}] Boleto VIP generado. Asiento: {ticket.seat.row}{ticket.seat.number if ticket.seat else 'Sin asiento'}, Tipo: VIP")
                    except IntegrityError as ie:
                        logger.error(f"[CHECKOUT/INTEGRITY_ERROR] Colisión de clave única al emitir cortesía VIP para {email}: {ie}")
                        return Response({
                            'error': 'Uno o más asientos acaban de ser tomados en otra transacción concurrente. Por favor selecciona otros asientos.',
                            'code': 'SEAT_COLLISION'
                        }, status=status.HTTP_409_CONFLICT)

                try:
                    from apps.blog.utils import add_buyer_to_event_marketing_list
                    add_buyer_to_event_marketing_list(email, event)
                except Exception as e:
                    delivery_logger.warning(f"Error registering VIP buyer to marketing list: {e}")

                vip_ticket_ids = [t.id for t in created_vip_tickets]

                def deliver_vip_tickets(ticket_ids_list):
                    from django.db import close_old_connections
                    close_old_connections()
                    try:
                        tickets_to_send = Ticket.objects.filter(id__in=ticket_ids_list).select_related('event', 'event__theater', 'seat', 'ga_zone', 'used_coupon')
                        for t in tickets_to_send:
                            try:
                                send_ticket_email(t)
                                delivery_logger.info(f"[Delivery/VIP] ✅ Boleto gratuito VIP {t.token} entregado a {t.user_email}")
                            except Exception as exc:
                                delivery_logger.error(f"[Delivery/VIP] ❌ Falla enviando boleto {t.token}: {exc}")
                    finally:
                        close_old_connections()

                if getattr(settings, 'TESTING', False):
                    deliver_vip_tickets(vip_ticket_ids)
                else:
                    threading.Thread(
                        target=deliver_vip_tickets,
                        args=(vip_ticket_ids,),
                        daemon=False,
                        name=f"vip-ticket-delivery-{vip_session_id[:8]}"
                    ).start()

                serializer = self.get_serializer(created_vip_tickets, many=True)
                return Response({
                    'status': 'success',
                    'session_id': vip_session_id,
                    'session_url': None,
                    'redirect_url': f"/orden-completada/?session_id={vip_session_id}",
                    'tickets': serializer.data,
                    'pricing': pricing,
                    'message': '¡Felicidades! Tu entrada VIP gratuita ha sido reservada con éxito.'
                }, status=status.HTTP_200_OK)

        # --- CASO B: TOTAL > $0.00 MXN (ORDEN HÍBRIDA O REGULAR CON STRIPE) ---
        from apps.shop.utils import create_ticket_checkout_session

        success_url = f"{settings.FRONTEND_URL}/comprar-boletos"
        cancel_url = f"{settings.FRONTEND_URL}/comprar-boletos"

        use_mock = False
        if getattr(settings, 'TESTING', False):
            use_mock = True
        else:
            stripe_key = getattr(settings, 'STRIPE_SECRET_KEY', '')
            webhook_secret = getattr(settings, 'STRIPE_WEBHOOK_SECRET', '')
            placeholder_patterns = ['change_me', 'replace_me', 'test_mock', 'placeholder', 'your_']
            no_key = not stripe_key
            bad_key = any(p in stripe_key for p in placeholder_patterns)
            no_webhook = not webhook_secret or any(p in webhook_secret for p in placeholder_patterns)
            if no_key or bad_key or no_webhook:
                use_mock = True

        session_id = None
        session_url = None
        client_secret = None

        if not use_mock:
            try:
                session = create_ticket_checkout_session(
                    event=event,
                    seats=seats,
                    user_email=email,
                    success_url=success_url,
                    cancel_url=cancel_url,
                    quantity=quantity,
                    has_mg=has_mg,
                    phone=phone,
                    is_seatless=is_seatless,
                    coupon=coupon_obj
                )
                session_id = session.id
                session_url = session.url
                client_secret = getattr(session, 'client_secret', None) or session_id
            except Exception as e:
                logger.error(f"[CHECKOUT/STRIPE_ERROR] Error al crear sesión de checkout de Stripe: {e}", exc_info=True)
                if getattr(settings, 'TESTING', False):
                    delivery_logger.warning("Fallo en Stripe durante TESTING, cayendo en mock.")
                    use_mock = True
                else:
                    return Response({
                        'error': 'No se pudo inicializar la pasarela de pagos seguros. Por favor intenta de nuevo en unos momentos.',
                        'code': 'STRIPE_GATEWAY_ERROR',
                        'detail': str(e)
                    }, status=status.HTTP_502_BAD_GATEWAY)

        if use_mock:
            import uuid
            import threading
            from apps.tickets.utils import send_ticket_email

            mock_session_id = f"mock_{uuid.uuid4().hex}"
            session_id = mock_session_id
            session_url = f"{success_url}?success=true&session_id={mock_session_id}"
            client_secret = mock_session_id

            created_mock_tickets = []

            with transaction.atomic():
                if coupon_obj:
                    coupon_locked = Coupon.objects.select_for_update(nowait=False).get(id=coupon_obj.id)
                    coupon_locked.times_used += 1
                    coupon_locked.save()

                if event.event_type == 'meet_greet' or is_seatless:
                    for item in pricing['items']:
                        is_comp = item['is_complimentary']
                        ticket = Ticket.objects.create(
                            event=event,
                            seat=None,
                            ga_zone=None,
                            used_coupon=coupon_obj if is_comp else None,
                            user_email=email,
                            user_phone=phone,
                            status='paid',
                            has_mg=True if event.event_type == 'meet_greet' else has_mg,
                            stripe_session_id=mock_session_id,
                            amount_paid=0.00 if is_comp else item['final_price']
                        )
                        created_mock_tickets.append(ticket)
                        tipo_boleto = "VIP" if (is_comp or ticket.has_mg) else "Seatless"
                        logger.info(f"[TICKET/GENERATE] [Email: {ticket.user_email} | EventID: {ticket.event.id} | TicketUUID: {ticket.token} | StripeID: {ticket.stripe_session_id}] Boleto Mock generado. Asiento: Sin asiento, Tipo: {tipo_boleto}")
                else:
                    try:
                        # Desvincular de forma segura boletos cancelados previos de estas butacas
                        seat_objs = [seat_map[item['seat_id']] for item in pricing['items'] if item.get('seat_id') in seat_map]
                        Ticket.objects.filter(event=event, seat__in=seat_objs, status='cancelled').update(seat=None)

                        for item in pricing['items']:
                            seat = seat_map.get(item['seat_id'])
                            is_comp = item['is_complimentary']
                            # Asegurar desvinculación a nivel butaca individual
                            Ticket.objects.filter(event=event, seat=seat, status='cancelled').update(seat=None)
                            ticket = Ticket.objects.create(
                                event=event,
                                seat=seat,
                                ga_zone=None,
                                used_coupon=coupon_obj if is_comp else None,
                                user_email=email,
                                user_phone=phone,
                                status='paid',
                                has_mg=has_mg,
                                stripe_session_id=mock_session_id,
                                amount_paid=0.00 if is_comp else item['final_price']
                            )
                            created_mock_tickets.append(ticket)
                            tipo_boleto = "VIP" if (is_comp or ticket.has_mg) else "General"
                            logger.info(f"[TICKET/GENERATE] [Email: {ticket.user_email} | EventID: {ticket.event.id} | TicketUUID: {ticket.token} | StripeID: {ticket.stripe_session_id}] Boleto Mock generado. Asiento: {ticket.seat.row}{ticket.seat.number if ticket.seat else 'Sin asiento'}, Tipo: {tipo_boleto}")
                    except IntegrityError as ie:
                        logger.error(f"[CHECKOUT/INTEGRITY_ERROR] Colisión de clave única en mock checkout para {email}: {ie}")
                        return Response({
                            'error': 'Uno o más asientos acaban de ser tomados en otra transacción concurrente. Por favor selecciona otros asientos.',
                            'code': 'SEAT_COLLISION'
                        }, status=status.HTTP_409_CONFLICT)

            try:
                from apps.blog.utils import add_buyer_to_event_marketing_list
                add_buyer_to_event_marketing_list(email, event)
            except Exception as e:
                delivery_logger.warning(f"Error registering mock buyer to marketing list: {e}")

            delivery_logger.info(
                f"[Checkout/Mock] Creados {len(created_mock_tickets)} boleto(s) para {email}. Iniciando entrega SMTP..."
            )

            mock_ticket_ids = [t.id for t in created_mock_tickets]

            def deliver_tickets(ticket_ids_list):
                from django.db import close_old_connections
                close_old_connections()
                try:
                    tickets_to_send = Ticket.objects.filter(id__in=ticket_ids_list).select_related('event', 'event__theater', 'seat', 'ga_zone', 'used_coupon')
                    for t in tickets_to_send:
                        try:
                            send_ticket_email(t)
                            delivery_logger.info(f"[Delivery] ✅ Boleto {t.token} entregado exitosamente a {t.user_email}")
                        except Exception as exc:
                            delivery_logger.error(f"[Delivery] ❌ FALLA al enviar boleto {t.token} a {t.user_email}: {exc}", exc_info=True)
                finally:
                    close_old_connections()

            if getattr(settings, 'TESTING', False):
                deliver_tickets(mock_ticket_ids)
            else:
                threading.Thread(
                    target=deliver_tickets,
                    args=(mock_ticket_ids,),
                    daemon=False,
                    name=f"ticket-delivery-{mock_session_id[:8]}"
                ).start()
        else:
            # Pre-creación de boletos reservados para Stripe Real bajo transacción atómica
            try:
                with transaction.atomic():
                    if event.event_type != 'meet_greet' and not is_seatless:
                        seat_objs = [seat_map[item['seat_id']] for item in pricing['items'] if item.get('seat_id') in seat_map]
                        locked_seats = list(Seat.objects.select_for_update(of=('self',), nowait=False).filter(id__in=[s.id for s in seat_objs]))

                        existing_active = Ticket.objects.select_for_update(of=('self',)).filter(
                            event=event,
                            seat__in=locked_seats,
                            status__in=['paid', 'reserved']
                        )
                        if existing_active.exists():
                            occupied_ids = list(existing_active.values_list('seat_id', flat=True))
                            logger.warning(f"[CHECKOUT/CONFLICT] Asientos ya ocupados durante reserva de Stripe: {occupied_ids}")
                            return Response({
                                'error': 'Uno o más asientos acaban de ser ocupados por otra orden.',
                                'code': 'SEAT_ALREADY_TAKEN',
                                'occupied_seats': occupied_ids
                            }, status=status.HTTP_409_CONFLICT)

                        # Purgar de forma segura boletos cancelados previos para evitar violación de unique_together
                        Ticket.objects.filter(event=event, seat__in=locked_seats, status='cancelled').delete()

                        for item in pricing['items']:
                            seat = seat_map.get(item['seat_id'])
                            is_comp = item['is_complimentary']
                            Ticket.objects.create(
                                event=event,
                                seat=seat,
                                ga_zone=None,
                                used_coupon=coupon_obj if is_comp else None,
                                user_email=email,
                                user_phone=phone,
                                status='reserved',
                                has_mg=has_mg,
                                stripe_session_id=session_id,
                                amount_paid=0.00 if is_comp else None
                            )
                    elif is_seatless and event.event_type != 'meet_greet':
                        for item in pricing['items']:
                            is_comp = item['is_complimentary']
                            Ticket.objects.create(
                                event=event,
                                seat=None,
                                ga_zone=None,
                                used_coupon=coupon_obj if is_comp else None,
                                user_email=email,
                                user_phone=phone,
                                status='reserved',
                                has_mg=has_mg,
                                stripe_session_id=session_id,
                                amount_paid=0.00 if is_comp else None
                            )
            except IntegrityError as ie:
                logger.error(f"[CHECKOUT/INTEGRITY_ERROR] Colisión de clave única al crear boletos reservados para {email}: {ie}")
                return Response({
                    'error': 'Uno o más asientos acaban de ser tomados en otra transacción concurrente. Por favor selecciona otros asientos.',
                    'code': 'SEAT_COLLISION'
                }, status=status.HTTP_409_CONFLICT)

        serializer_data = self.get_serializer(created_mock_tickets, many=True).data if use_mock else []
        return Response({
            'status': 'success',
            'session_id': session_id,
            'session_url': session_url,
            'client_secret': client_secret,
            'pricing': pricing,
            'tickets': serializer_data
        }, status=status.HTTP_200_OK)

    @action(detail=False, methods=['get'], url_path='by_session')
    def by_session(self, request):
        session_id = request.query_params.get('session_id')
        if not session_id:
            return Response({'error': 'session_id es requerido.'}, status=status.HTTP_400_BAD_REQUEST)
        
        tickets = Ticket.objects.filter(stripe_session_id=session_id)
        
        # Sync fallback: check Stripe directly if webhook was delayed/blocked
        if not session_id.startswith('mock_') and not session_id.startswith('free_vip_'):
            is_unpaid = not tickets.exists() or any(t.status == 'reserved' for t in tickets)
            if is_unpaid:
                try:
                    import stripe
                    from django.conf import settings
                    from apps.shop.views import handle_successful_payment
                    
                    stripe.api_key = getattr(settings, 'STRIPE_SECRET_KEY', '')
                    session = stripe.checkout.Session.retrieve(session_id)
                    if session.get('payment_status') == 'paid':
                        handle_successful_payment(session)
                        tickets = Ticket.objects.filter(stripe_session_id=session_id)
                except Exception as e:
                    import logging
                    logging.getLogger("apps").warning(f"Error checking Stripe session synchronously: {e}")

        serializer = self.get_serializer(tickets, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'], url_path='send_delivery_email', permission_classes=[permissions.AllowAny])
    def send_delivery_email(self, request, pk=None):
        """
        Gatillo explícito de reenvío de boleto por ID.
        Nectar Pro Sandbox: Permite forzar la entrega SMTP desde interfaces controladas.
        """
        # Nota: El método get_object() ya resuelve búsquedas por PK o por Token UUID
        try:
            ticket = self.get_object()
        except Exception:
            # Fallback directo al modelo si el queryset de usuario restringe el objeto anónimo en Staging
            try:
                ticket = Ticket.objects.get(pk=pk)
            except Ticket.DoesNotExist:
                return Response({'error': 'Boleto no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

        if ticket.status != 'paid':
            return Response({'error': 'No se puede enviar un boleto que no ha sido pagado.'}, status=status.HTTP_400_BAD_REQUEST)

        from apps.tickets.utils import send_ticket_email, send_ticket_whatsapp
        try:
            send_ticket_email(ticket)
            if ticket.user_phone:
                send_ticket_whatsapp(ticket)
            return Response({
                'status': 'success',
                'message': f'Boleto enviado con éxito a {ticket.user_email}',
                'token': str(ticket.token)
            }, status=status.HTTP_200_OK)
        except Exception as e:
            import logging
            logging.getLogger("apps").error(f"Error forzando entrega SMTP en Staging: {str(e)}")
            return Response({'error': f'Falla en el servidor SMTP: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)        


class SiteSettingsView(APIView):
    """
    Retorna y actualiza la configuración global del sitio (singleton).
    GET  /api/tickets/settings/ — Público
    POST /api/tickets/settings/ — Solo admins (staff)
    """

    def get_permissions(self):
        if self.request.method == 'GET':
            return [permissions.AllowAny()]
        return [permissions.IsAdminUser()]

    def get(self, request):
        settings_obj = SiteSettings.get()
        serializer = SiteSettingsSerializer(settings_obj, context={'request': request})
        return Response(serializer.data)

    def post(self, request):
        settings_obj = SiteSettings.get()
        serializer = SiteSettingsSerializer(settings_obj, data=request.data, partial=True, context={'request': request})
        if serializer.is_valid():
            serializer.save()
            try:
                from django.core.cache import cache
                cache.delete('ms_ambar_active_theme_global')
            except Exception as exc:
                logger.error(f"Error al invalidar caché 'ms_ambar_active_theme_global': {exc}", exc_info=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ActiveThemeView(APIView):
    """
    Retorna la configuración de tema visual activa para el sitio.
    Si hay un evento activo o si se especifica ?event_id= o ?slug=, retorna su tema.
    De lo contrario, retorna el tema global por defecto de SiteSettings.
    GET /api/tickets/theme/active/
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        event_id = request.query_params.get('event_id')
        slug = request.query_params.get('slug')

        from django.core.cache import cache
        if not event_id and not slug:
            cache_key = 'ms_ambar_active_theme_global'
            cached_theme = cache.get(cache_key)
            if cached_theme:
                return Response(cached_theme)

        event = None
        if event_id:
            event = Event.objects.filter(id=event_id, is_active=True).first()
        elif slug:
            event = Event.objects.filter(slug=slug, is_active=True).first()

        if event:
            theme_data = event.get_theme_config()
            theme_data['event_id'] = event.id
            theme_data['event_title'] = event.title
        else:
            theme_data = SiteSettings.get().get_theme_config()
            theme_data['event_id'] = None
            theme_data['event_title'] = None
            try:
                cache.set('ms_ambar_active_theme_global', theme_data, timeout=86400)
            except Exception as exc:
                logger.error(f"Error al guardar caché 'ms_ambar_active_theme_global': {exc}", exc_info=True)

        return Response(theme_data)


class CurrentThemeView(APIView):
    """
    Endpoint autoritativo de Tema PaaS:
    GET   /api/theme/current/ — Público, cacheado en Redis con Cache-Control.
    PATCH /api/theme/current/ — Solo administradores (IsAdminUser), validación estricta HEX/Enum/URL e invalidación automática de caché.
    """
    CACHE_KEY = 'ms_ambar_theme_current_v1'

    def get_permissions(self):
        if self.request.method == 'GET':
            return [permissions.AllowAny()]
        return [permissions.IsAdminUser()]

    def get(self, request):
        from django.core.cache import cache
        cached = cache.get(self.CACHE_KEY)
        if cached:
            res = Response(cached)
            res['Cache-Control'] = 'public, max-age=60, stale-while-revalidate=300'
            return res

        theme_data = SiteSettings.get().get_theme_config()
        try:
            cache.set(self.CACHE_KEY, theme_data, timeout=86400)
        except Exception as exc:
            logger.error(f"Error al guardar caché '{self.CACHE_KEY}': {exc}", exc_info=True)

        res = Response(theme_data)
        res['Cache-Control'] = 'public, max-age=60, stale-while-revalidate=300'
        return res

    def patch(self, request):
        from django.core.cache import cache
        settings_obj = SiteSettings.get()
        serializer = SiteThemeConfigSerializer(
            settings_obj, data=request.data, partial=True, context={'request': request}
        )
        if serializer.is_valid():
            serializer.save()
            try:
                cache.delete(self.CACHE_KEY)
                cache.delete('ms_ambar_active_theme_global')
            except Exception as exc:
                logger.error(f"Error al invalidar caché de tema: {exc}", exc_info=True)
            return Response(settings_obj.get_theme_config(), status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ResetThemeView(APIView):
    """
    POST /api/theme/reset/ — Restaura los tokens visuales de SiteSettings al preset por defecto (Ámbar Imperial).
    Protegido con IsAdminUser.
    """
    permission_classes = [permissions.IsAdminUser]

    def post(self, request):
        from django.core.cache import cache
        settings_obj = SiteSettings.get()
        settings_obj.preset_name = 'ambar-imperial'
        settings_obj.bg_primary = '#080C0A'
        settings_obj.bg_surface = '#0C0F0D'
        settings_obj.text_primary = '#F4F6F0'
        settings_obj.text_muted = '#9CA3AF'
        settings_obj.accent_primary = '#E5A93B'
        settings_obj.accent_secondary = '#22A6B7'
        settings_obj.font_heading = 'cormorant'
        settings_obj.font_body = 'outfit'
        settings_obj.border_radius_scale = 'soft'
        settings_obj.surface_style = 'glass_subtle'
        settings_obj.button_variant = 'solid'
        settings_obj.button_bg = '#E5A93B'
        settings_obj.button_bg_end = '#22A6B7'
        settings_obj.button_text = '#080C0A'
        settings_obj.button_shape = 'ROUNDED'
        settings_obj.button_style = 'SOLID'
        settings_obj.button_animation = 'MAGNETIC_LIFT'
        settings_obj.logo_url = '/logos/ms_ambar_logo_b.png'
        settings_obj.favicon_url = '/favicon.ico'
        # Sync legacy fields
        settings_obj.theme_mode = 'global'
        settings_obj.primary_color = '#E5A93B'
        settings_obj.secondary_color = '#22A6B7'
        settings_obj.background_start = '#080C0A'
        settings_obj.background_end = '#040605'
        settings_obj.accent_color = '#9F2B00'
        settings_obj.card_background = '#0C0F0D'
        settings_obj.text_color = '#F4F6F0'
        settings_obj.button_hover_bg = '#FFC048'
        settings_obj.button_hover_text = '#080C0A'
        settings_obj.button_focus_ring = '#E5A93B'
        settings_obj.card_hover_bg = '#121714'
        settings_obj.card_hover_border = '#E5A93B'
        settings_obj.card_focus_ring = '#22A6B7'
        settings_obj.element_hover_color = '#FFC048'
        settings_obj.element_focus_ring = '#E5A93B'
        settings_obj.font_preset = 'cormorant'
        settings_obj.card_style = 'rounded-2xl'
        settings_obj.background_pattern = 'stars'
        settings_obj.custom_css = ''
        settings_obj.section_themes = {}
        settings_obj.save()

        try:
            cache.delete(CurrentThemeView.CACHE_KEY)
            cache.delete('ms_ambar_active_theme_global')
        except Exception as exc:
            logger.error(f"Error al invalidar caché tras reset de tema: {exc}", exc_info=True)

        return Response(settings_obj.get_theme_config(), status=status.HTTP_200_OK)


class TicketManagementViewSet(viewsets.ModelViewSet):
    """
    ViewSet Administrativo (/api/tickets/admin/tickets/):
    Gestión, auditoría y control transaccional de tickets para Staff y Administradores.
    """
    permission_classes = [permissions.IsAdminUser]
    serializer_class = AdminTicketSerializer
    queryset = Ticket.objects.all().select_related('event', 'seat', 'ga_zone', 'used_coupon')

    def get_queryset(self):
        from django.db import models
        import re
        import uuid

        qs = Ticket.objects.all().select_related('event', 'seat', 'ga_zone', 'used_coupon')

        # 1. Filtro por Evento
        event_id = self.request.query_params.get('event_id')
        if event_id and str(event_id).isdigit():
            qs = qs.filter(event_id=int(event_id))

        # 2. Filtro por Estatus Canónico
        status_param = self.request.query_params.get('status')
        if status_param:
            status_upper = status_param.strip().upper()
            if status_upper == 'ACTIVE':
                qs = qs.filter(status='paid', is_scanned=False).exclude(used_coupon__is_complimentary=True).exclude(used_coupon__discount_type='free_vip')
            elif status_upper == 'CHECKED_IN':
                qs = qs.filter(models.Q(is_scanned=True) | models.Q(status='used'))
            elif status_upper == 'CANCELLED':
                qs = qs.filter(status='cancelled')
            elif status_upper == 'COMPLIMENTARY':
                qs = qs.filter(models.Q(used_coupon__is_complimentary=True) | models.Q(used_coupon__discount_type='free_vip'))

        # 3. Filtro por Tipo de Entrada
        ticket_type = self.request.query_params.get('type')
        if ticket_type:
            t_upper = ticket_type.strip().upper()
            if t_upper == 'NUMBERED':
                qs = qs.filter(seat__isnull=False)
            elif t_upper == 'GENERAL':
                qs = qs.filter(seat__isnull=True, has_mg=False)
            elif t_upper == 'MG':
                qs = qs.filter(has_mg=True)
            elif t_upper == 'COMPLIMENTARY':
                qs = qs.filter(models.Q(used_coupon__is_complimentary=True) | models.Q(used_coupon__discount_type='free_vip'))

        # 4. Buscador en tiempo real (por nombre, correo, folio, teléfono o token QR)
        search = self.request.query_params.get('search') or self.request.query_params.get('q')
        if search:
            search_clean = search.strip()
            folio_match = re.search(r'TKT-0*(\d+)', search_clean, re.IGNORECASE)
            id_filter = int(folio_match.group(1)) if folio_match else (int(search_clean) if search_clean.isdigit() else None)

            query = (
                models.Q(user_email__icontains=search_clean) |
                models.Q(user_phone__icontains=search_clean) |
                models.Q(event__title__icontains=search_clean) |
                models.Q(used_coupon__code__icontains=search_clean)
            )

            try:
                uuid_val = uuid.UUID(search_clean)
                query |= models.Q(token=uuid_val)
            except (ValueError, TypeError):
                pass

            if id_filter:
                query |= models.Q(id=id_filter)

            qs = qs.filter(query)

        return qs.order_by('-id')

    @action(detail=True, methods=['post'], url_path='check-in')
    def check_in(self, request, pk=None):
        """
        POST /{id}/check-in/: Valida y marca boleto usado con timestamp geolocalizado.
        """
        lat = request.data.get('latitude')
        lng = request.data.get('longitude')
        loc_label = request.data.get('location_label', '')

        with transaction.atomic():
            ticket = Ticket.objects.select_for_update(of=('self',)).select_related('event', 'seat', 'ga_zone', 'used_coupon').get(pk=pk)

            if ticket.status == 'cancelled':
                return Response({
                    'error': 'No es posible hacer check-in de un boleto cancelado.',
                    'ticket_id': ticket.id,
                    'status': 'CANCELLED'
                }, status=status.HTTP_400_BAD_REQUEST)

            now = timezone.now()
            already_scanned = bool(ticket.is_scanned or ticket.status == 'used')

            ticket.is_scanned = True
            ticket.scanned_at = now
            ticket.status = 'used'
            ticket.save(update_fields=['is_scanned', 'scanned_at', 'status'])

            logger.info(
                f"[ADMIN/CHECK-IN] Ticket #{ticket.id} ({ticket.user_email}) marcado como CHECKED_IN por admin {request.user.username}. "
                f"Geo: {lat}, {lng} ({loc_label}) - Previo: {already_scanned}"
            )

        serializer = self.get_serializer(ticket)
        return Response({
            'status': 'success',
            'message': 'Ingreso validado exitosamente' if not already_scanned else 'Check-in actualizado exitosamente',
            'already_scanned': already_scanned,
            'geolocation': {
                'latitude': lat,
                'longitude': lng,
                'label': loc_label,
                'timestamp': now.isoformat()
            },
            'ticket': serializer.data
        }, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='reassign')
    def reassign(self, request, pk=None):
        """
        POST /{id}/reassign/: Reasigna butaca de forma atómica (select_for_update()).
        """
        from apps.tickets.utils import format_seat_assignment

        new_seat_id = request.data.get('new_seat_id') or request.data.get('seat_id')
        if not new_seat_id:
            return Response({'error': 'El parámetro new_seat_id es obligatorio.'}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            ticket = Ticket.objects.select_for_update(of=('self',)).select_related('event', 'seat').get(pk=pk)

            if ticket.status == 'cancelled':
                return Response({'error': 'No se puede reasignar un boleto cancelado.'}, status=status.HTTP_400_BAD_REQUEST)

            try:
                new_seat = Seat.objects.select_for_update().get(pk=new_seat_id)
            except Seat.DoesNotExist:
                return Response({'error': f'El asiento con ID {new_seat_id} no existe.'}, status=status.HTTP_404_NOT_FOUND)

            # Validar recinto si aplica
            if ticket.event.theater_id and new_seat.theater_id != ticket.event.theater_id:
                return Response({'error': 'El nuevo asiento no pertenece al recinto de este evento.'}, status=status.HTTP_400_BAD_REQUEST)

            # Validar colisión de asiento con otro boleto activo
            conflict = Ticket.objects.select_for_update().filter(
                event=ticket.event,
                seat=new_seat,
                status__in=['paid', 'reserved', 'used']
            ).exclude(pk=ticket.pk).first()

            if conflict:
                return Response({
                    'error': f'El asiento seleccionado ya está asignado al boleto #{conflict.id} ({conflict.user_email}).'
                }, status=status.HTTP_409_CONFLICT)

            old_seat = ticket.seat
            old_display = format_seat_assignment(old_seat) if old_seat else 'Sin Asiento'

            ticket.seat = new_seat
            ticket.save(update_fields=['seat'])

            new_display = format_seat_assignment(new_seat)
            logger.info(
                f"[ADMIN/REASSIGN] Ticket #{ticket.id} ({ticket.user_email}) reasignado: '{old_display}' → '{new_display}' por {request.user.username}."
            )

        serializer = self.get_serializer(ticket)
        return Response({
            'status': 'success',
            'message': f'Butaca reasignada con éxito de {old_display} a {new_display}.',
            'old_seat': old_display,
            'new_seat': new_display,
            'ticket': serializer.data
        }, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='cancel')
    def cancel(self, request, pk=None):
        """
        POST /{id}/cancel/: Cancela y libera la butaca en la matriz del recinto.
        """
        reason = request.data.get('reason', 'Cancelación administrativa')

        with transaction.atomic():
            ticket = Ticket.objects.select_for_update(of=('self',)).select_related('event', 'seat').get(pk=pk)

            if ticket.status == 'cancelled':
                return Response({
                    'status': 'already_cancelled',
                    'message': 'Este boleto ya se encontraba cancelado previamente.'
                }, status=status.HTTP_200_OK)

            old_seat = ticket.seat
            ticket.status = 'cancelled'
            ticket.seat = None
            ticket.save(update_fields=['status', 'seat'])

            logger.info(
                f"[ADMIN/CANCEL] Ticket #{ticket.id} ({ticket.user_email}) cancelado por admin {request.user.username}. Motivo: {reason}."
            )

        serializer = self.get_serializer(ticket)
        return Response({
            'status': 'success',
            'message': f'Boleto #{ticket.id} cancelado y butaca liberada exitosamente.',
            'ticket': serializer.data
        }, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='resend-email')
    def resend_email(self, request, pk=None):
        """
        POST /{id}/resend-email/: Reenvía el correo transaccional con pase digital y QR.
        Permite opcionalmente actualizar el email de destino si se provee en el body.
        """
        try:
            ticket = Ticket.objects.select_related('event', 'event__theater', 'seat', 'ga_zone', 'used_coupon').get(pk=pk)
        except Ticket.DoesNotExist:
            return Response({'error': 'Boleto no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

        target_email = request.data.get('email')
        if target_email and str(target_email).strip():
            clean_email = str(target_email).strip()
            if clean_email != ticket.user_email:
                ticket.user_email = clean_email
                ticket.save(update_fields=['user_email'])

        try:
            from apps.tickets.utils import send_ticket_email
            send_ticket_email(ticket)
            return Response({
                'status': 'success',
                'message': f'Correo transaccional reenviado exitosamente a {ticket.user_email}.',
                'recipient': ticket.user_email
            }, status=status.HTTP_200_OK)
        except Exception as exc:
            logger.error(f"Falla reenviando correo para Ticket #{ticket.id}: {exc}", exc_info=True)
            return Response({
                'error': f'Error al despachar el correo: {str(exc)}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=False, methods=['get'], url_path='reserved-sessions')
    def reserved_sessions(self, request):
        """
        GET /api/tickets/admin/tickets/reserved-sessions/
        Lista todas las reservaciones en estado 'reserved' para auditoría y control de butacas atascadas.
        """
        from apps.tickets.services.reservation_engine import get_reserved_sessions
        event_id = request.query_params.get('event_id')
        sessions = get_reserved_sessions(event_id=event_id)
        return Response({
            'status': 'success',
            'count': len(sessions),
            'sessions': sessions
        }, status=status.HTTP_200_OK)

    @action(detail=False, methods=['post'], url_path='release-seats')
    def release_seats(self, request):
        """
        POST /api/tickets/admin/tickets/release-seats/
        Liberación atómica de butacas en estado 'reserved':
        Acepta ticket_ids, stripe_session_id o release_all_expired=True.
        """
        from apps.tickets.services.reservation_engine import release_reservations
        ticket_ids = request.data.get('ticket_ids')
        stripe_session_id = request.data.get('stripe_session_id')
        release_all_expired = request.data.get('release_all_expired', False)
        timeout_minutes = int(request.data.get('timeout_minutes', 15))

        result = release_reservations(
            ticket_ids=ticket_ids,
            stripe_session_id=stripe_session_id,
            release_all_expired=release_all_expired,
            timeout_minutes=timeout_minutes,
            admin_user=request.user if request.user.is_authenticated else None
        )

        if result.get('status') == 'error':
            return Response(result, status=status.HTTP_400_BAD_REQUEST)

        return Response(result, status=status.HTTP_200_OK)


class TicketCheckInView(APIView):
    """
    Endpoint transaccional de escaneo y check-in atómico en puerta para torniquetes y dispositivos móviles del staff.
    POST /api/tickets/scanner/check-in/
    
    Payload recibido:
    {
        "qr_payload": "3157397a-...:1774843200:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "scanner_device_id": "door-1",
        "location": "Acceso Principal",
        "idempotency_key": "scanner-uuid-123"
    }
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        qr_payload = request.data.get('qr_payload') or request.data.get('token')
        if not qr_payload:
            return Response({
                "status": "BAD_REQUEST",
                "message": "qr_payload es requerido para procesar el check-in."
            }, status=status.HTTP_400_BAD_REQUEST)

        scanner_device_id = str(request.data.get('scanner_device_id', 'door-1')).strip() or 'door-1'
        location = str(request.data.get('location', 'Acceso Principal')).strip() or 'Acceso Principal'
        idempotency_key = (
            request.data.get('idempotency_key') or
            request.headers.get('X-Idempotency-Key')
        )

        from apps.tickets.access.checkin_engine import process_ticket_checkin

        result = process_ticket_checkin(
            qr_payload=qr_payload,
            scanner_device_id=scanner_device_id,
            location=location,
            operator=request.user if request.user.is_authenticated else None,
            idempotency_key=idempotency_key
        )

        return Response(result["data"], status=result["status_code"])




