import ssl
import socket
import logging
from datetime import datetime, timezone

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand

logger = logging.getLogger(__name__)

DEFAULT_WARNING_DAYS = 30
DEFAULT_CRITICAL_DAYS = 14
DEFAULT_PORT = 443
DEFAULT_TIMEOUT = 10


def get_certificate_expiry(hostname, port=DEFAULT_PORT, timeout=DEFAULT_TIMEOUT):
    """Connect to hostname and return the certificate's expiry datetime (UTC)."""
    context = ssl.create_default_context()
    with socket.create_connection((hostname, port), timeout=timeout) as sock:
        with context.wrap_socket(sock, server_hostname=hostname) as ssock:
            cert = ssock.getpeercert()
    expiry_str = cert['notAfter']
    return datetime.strptime(expiry_str, '%b %d %H:%M:%S %Y %Z').replace(
        tzinfo=timezone.utc
    )


def check_domain(hostname, port=DEFAULT_PORT, timeout=DEFAULT_TIMEOUT):
    """
    Check a single domain's certificate expiry.

    Returns a dict with:
      - hostname: the checked domain
      - expiry_date: datetime or None on error
      - days_remaining: int or None on error
      - error: error message string or None
    """
    try:
        expiry_date = get_certificate_expiry(hostname, port, timeout)
        days_remaining = (expiry_date - datetime.now(timezone.utc)).days
        return {
            'hostname': hostname,
            'expiry_date': expiry_date,
            'days_remaining': days_remaining,
            'error': None,
        }
    except Exception as e:
        return {
            'hostname': hostname,
            'expiry_date': None,
            'days_remaining': None,
            'error': str(e),
        }


def send_expiry_alert(results, warning_days, critical_days):
    """Send an email alert for certificates that are expiring soon or have errors."""
    alerts = []
    for result in results:
        if result['error']:
            alerts.append(
                f"ERROR: Could not check {result['hostname']}: {result['error']}"
            )
        elif result['days_remaining'] <= critical_days:
            alerts.append(
                f"CRITICAL: {result['hostname']} expires in "
                f"{result['days_remaining']} days "
                f"(on {result['expiry_date'].strftime('%Y-%m-%d')})"
            )
        elif result['days_remaining'] <= warning_days:
            alerts.append(
                f"WARNING: {result['hostname']} expires in "
                f"{result['days_remaining']} days "
                f"(on {result['expiry_date'].strftime('%Y-%m-%d')})"
            )

    if not alerts:
        return False

    subject = "Certificate Expiration Alert - CaseFile"
    body = (
        "The following SSL/TLS certificate issues were detected:\n\n"
        + "\n".join(alerts)
        + "\n\nPlease take action to renew the affected certificates."
    )

    admin_emails = getattr(settings, 'CERT_MONITOR_ALERT_EMAILS', [])
    if not admin_emails:
        admin_emails = [
            email for _, email in getattr(settings, 'ADMINS', [])
        ]

    if admin_emails:
        send_mail(
            subject=subject,
            message=body,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', None),
            recipient_list=admin_emails,
            fail_silently=True,
        )
        return True

    return False


class Command(BaseCommand):
    help = (
        'Check SSL/TLS certificate expiration dates for monitored domains '
        'and send alerts when certificates are approaching expiry.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--domains',
            nargs='+',
            help='Specific domains to check (overrides settings).',
        )
        parser.add_argument(
            '--warning-days',
            type=int,
            default=None,
            help='Days before expiry to trigger a warning (default: 30).',
        )
        parser.add_argument(
            '--critical-days',
            type=int,
            default=None,
            help='Days before expiry to trigger a critical alert (default: 14).',
        )
        parser.add_argument(
            '--no-email',
            action='store_true',
            default=False,
            help='Suppress email notifications (log only).',
        )

    def handle(self, *args, **options):
        domains = options['domains'] or getattr(
            settings, 'CERT_MONITOR_DOMAINS', []
        )
        warning_days = options['warning_days'] or getattr(
            settings, 'CERT_MONITOR_WARNING_DAYS', DEFAULT_WARNING_DAYS
        )
        critical_days = options['critical_days'] or getattr(
            settings, 'CERT_MONITOR_CRITICAL_DAYS', DEFAULT_CRITICAL_DAYS
        )

        if not domains:
            self.stderr.write(
                self.style.WARNING(
                    'No domains configured. Set CERT_MONITOR_DOMAINS in settings '
                    'or pass --domains.'
                )
            )
            return

        self.stdout.write(
            f"Checking {len(domains)} domain(s) for certificate expiration..."
        )

        results = []
        for domain in domains:
            result = check_domain(domain)
            results.append(result)

            if result['error']:
                self.stderr.write(
                    self.style.ERROR(
                        f"  {domain}: ERROR - {result['error']}"
                    )
                )
                logger.error(
                    "Certificate check failed for %s: %s",
                    domain,
                    result['error'],
                )
            elif result['days_remaining'] <= critical_days:
                self.stderr.write(
                    self.style.ERROR(
                        f"  {domain}: CRITICAL - expires in "
                        f"{result['days_remaining']} days"
                    )
                )
                logger.critical(
                    "Certificate for %s expires in %d days (on %s)",
                    domain,
                    result['days_remaining'],
                    result['expiry_date'].strftime('%Y-%m-%d'),
                )
            elif result['days_remaining'] <= warning_days:
                self.stderr.write(
                    self.style.WARNING(
                        f"  {domain}: WARNING - expires in "
                        f"{result['days_remaining']} days"
                    )
                )
                logger.warning(
                    "Certificate for %s expires in %d days (on %s)",
                    domain,
                    result['days_remaining'],
                    result['expiry_date'].strftime('%Y-%m-%d'),
                )
            else:
                self.stdout.write(
                    self.style.SUCCESS(
                        f"  {domain}: OK - expires in "
                        f"{result['days_remaining']} days"
                    )
                )
                logger.info(
                    "Certificate for %s is valid for %d more days",
                    domain,
                    result['days_remaining'],
                )

        if not options['no_email']:
            email_sent = send_expiry_alert(results, warning_days, critical_days)
            if email_sent:
                self.stdout.write("Alert email sent to administrators.")

        expiring = [
            r
            for r in results
            if r['error'] or (r['days_remaining'] is not None and r['days_remaining'] <= warning_days)
        ]
        if expiring:
            self.stderr.write(
                self.style.ERROR(
                    f"\n{len(expiring)} domain(s) require attention."
                )
            )
        else:
            self.stdout.write(
                self.style.SUCCESS("\nAll certificates are valid.")
            )
