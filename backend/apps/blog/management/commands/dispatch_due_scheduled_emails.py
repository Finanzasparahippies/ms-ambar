import signal
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.blog.scheduling import dispatch_due_scheduled_emails


class Command(BaseCommand):
    help = "Despacha de forma atómica e idempotente las campañas de correo programadas cuya fecha/hora ya venció."

    def add_arguments(self, parser):
        parser.add_argument(
            '--once',
            action='store_true',
            help='Ejecuta un solo ciclo de despacho y termina (ideal para cron o pruebas).',
        )
        parser.add_argument(
            '--loop',
            action='store_true',
            help='Ejecuta en bucle continuo como worker ligero.',
        )
        parser.add_argument(
            '--interval',
            type=int,
            default=30,
            help='Segundos entre ciclos cuando se usa --loop (por defecto: 30).',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=10,
            help='Máximo de campañas a reclamar por ciclo (por defecto: 10).',
        )
        parser.add_argument(
            '--base-url',
            type=str,
            default=None,
            help='URL base para resolver enlaces y media en el HTML del correo.',
        )

    def handle(self, *args, **options):
        run_loop = options['loop'] and not options['once']
        interval = max(5, options['interval'])
        limit = max(1, options['limit'])
        base_url = options['base_url']

        if not run_loop:
            close_old_connections()
            summary = dispatch_due_scheduled_emails(base_url=base_url, limit=limit)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Ciclo completado: claimed={summary['claimed']} sent={summary['sent']} "
                    f"retried={summary['retried']} failed={summary['failed']}"
                )
            )
            return

        running = True

        def _stop_handler(signum, frame):
            nonlocal running
            running = False

        signal.signal(signal.SIGTERM, _stop_handler)
        signal.signal(signal.SIGINT, _stop_handler)

        self.stdout.write(self.style.SUCCESS(f"Scheduler de correos iniciado (intervalo={interval}s, limit={limit})"))
        while running:
            try:
                close_old_connections()
                summary = dispatch_due_scheduled_emails(base_url=base_url, limit=limit)
                if summary['claimed'] > 0:
                    self.stdout.write(
                        f"Despacho: claimed={summary['claimed']} sent={summary['sent']} "
                        f"retried={summary['retried']} failed={summary['failed']}"
                    )
            except Exception as exc:
                self.stderr.write(f"Error en ciclo del scheduler: {exc}")

            # Sleep in 1s increments for responsive SIGTERM shutdown
            for _ in range(interval):
                if not running:
                    break
                time.sleep(1)

        self.stdout.write("Scheduler de correos detenido limpiamente.")
