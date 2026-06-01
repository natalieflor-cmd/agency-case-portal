import ssl
import socket
from datetime import datetime, timedelta, timezone
from io import StringIO
from unittest.mock import patch, MagicMock

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings

from case_management.management.commands.check_certificate_expiry import (
    check_domain,
    get_certificate_expiry,
    send_expiry_alert,
)


def _make_cert(days_from_now):
    """Create a mock certificate dict expiring in `days_from_now` days."""
    expiry = datetime.now(timezone.utc) + timedelta(days=days_from_now)
    return {'notAfter': expiry.strftime('%b %d %H:%M:%S %Y GMT')}


class GetCertificateExpiryTests(TestCase):
    @patch(
        'case_management.management.commands.check_certificate_expiry'
        '.ssl.create_default_context'
    )
    @patch(
        'case_management.management.commands.check_certificate_expiry'
        '.socket.create_connection'
    )
    def test_returns_expiry_datetime(self, mock_conn, mock_ctx):
        cert = _make_cert(60)
        mock_ssock = MagicMock()
        mock_ssock.getpeercert.return_value = cert
        mock_ssock.__enter__ = MagicMock(return_value=mock_ssock)
        mock_ssock.__exit__ = MagicMock(return_value=False)

        mock_sock = MagicMock()
        mock_sock.__enter__ = MagicMock(return_value=mock_sock)
        mock_sock.__exit__ = MagicMock(return_value=False)
        mock_conn.return_value = mock_sock

        mock_context = MagicMock()
        mock_context.wrap_socket.return_value = mock_ssock
        mock_ctx.return_value = mock_context

        result = get_certificate_expiry('example.com')
        self.assertIsInstance(result, datetime)
        self.assertEqual(result.tzinfo, timezone.utc)


class CheckDomainTests(TestCase):
    @patch(
        'case_management.management.commands.check_certificate_expiry'
        '.get_certificate_expiry'
    )
    def test_valid_certificate(self, mock_get_expiry):
        expiry = datetime.now(timezone.utc) + timedelta(days=90)
        mock_get_expiry.return_value = expiry

        result = check_domain('example.com')
        self.assertEqual(result['hostname'], 'example.com')
        self.assertIsNone(result['error'])
        self.assertAlmostEqual(result['days_remaining'], 90, delta=1)
        self.assertEqual(result['expiry_date'], expiry)

    @patch(
        'case_management.management.commands.check_certificate_expiry'
        '.get_certificate_expiry'
    )
    def test_connection_error(self, mock_get_expiry):
        mock_get_expiry.side_effect = socket.timeout('Connection timed out')

        result = check_domain('unreachable.example.com')
        self.assertEqual(result['hostname'], 'unreachable.example.com')
        self.assertIsNotNone(result['error'])
        self.assertIn('timed out', result['error'])
        self.assertIsNone(result['days_remaining'])
        self.assertIsNone(result['expiry_date'])

    @patch(
        'case_management.management.commands.check_certificate_expiry'
        '.get_certificate_expiry'
    )
    def test_ssl_error(self, mock_get_expiry):
        mock_get_expiry.side_effect = ssl.SSLError('certificate verify failed')

        result = check_domain('bad-cert.example.com')
        self.assertIsNotNone(result['error'])
        self.assertIn('certificate verify failed', result['error'])


class SendExpiryAlertTests(TestCase):
    @override_settings(
        CERT_MONITOR_ALERT_EMAILS=['admin@example.com'],
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    )
    def test_sends_email_on_critical(self):
        results = [
            {
                'hostname': 'expiring.example.com',
                'expiry_date': datetime.now(timezone.utc) + timedelta(days=5),
                'days_remaining': 5,
                'error': None,
            }
        ]
        sent = send_expiry_alert(results, warning_days=30, critical_days=14)
        self.assertTrue(sent)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('CRITICAL', mail.outbox[0].body)
        self.assertIn('expiring.example.com', mail.outbox[0].body)

    @override_settings(
        CERT_MONITOR_ALERT_EMAILS=['admin@example.com'],
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    )
    def test_sends_email_on_warning(self):
        results = [
            {
                'hostname': 'warning.example.com',
                'expiry_date': datetime.now(timezone.utc) + timedelta(days=20),
                'days_remaining': 20,
                'error': None,
            }
        ]
        sent = send_expiry_alert(results, warning_days=30, critical_days=14)
        self.assertTrue(sent)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('WARNING', mail.outbox[0].body)

    @override_settings(
        CERT_MONITOR_ALERT_EMAILS=['admin@example.com'],
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    )
    def test_sends_email_on_error(self):
        results = [
            {
                'hostname': 'error.example.com',
                'expiry_date': None,
                'days_remaining': None,
                'error': 'Connection refused',
            }
        ]
        sent = send_expiry_alert(results, warning_days=30, critical_days=14)
        self.assertTrue(sent)
        self.assertIn('ERROR', mail.outbox[0].body)

    @override_settings(
        CERT_MONITOR_ALERT_EMAILS=['admin@example.com'],
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    )
    def test_no_email_when_all_ok(self):
        results = [
            {
                'hostname': 'ok.example.com',
                'expiry_date': datetime.now(timezone.utc) + timedelta(days=90),
                'days_remaining': 90,
                'error': None,
            }
        ]
        sent = send_expiry_alert(results, warning_days=30, critical_days=14)
        self.assertFalse(sent)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(CERT_MONITOR_ALERT_EMAILS=[])
    def test_no_email_when_no_recipients(self):
        results = [
            {
                'hostname': 'expiring.example.com',
                'expiry_date': datetime.now(timezone.utc) + timedelta(days=5),
                'days_remaining': 5,
                'error': None,
            }
        ]
        sent = send_expiry_alert(results, warning_days=30, critical_days=14)
        self.assertFalse(sent)


class CheckCertificateExpiryCommandTests(TestCase):
    @patch(
        'case_management.management.commands.check_certificate_expiry'
        '.check_domain'
    )
    @override_settings(CERT_MONITOR_DOMAINS=['example.com'])
    def test_command_ok_output(self, mock_check):
        mock_check.return_value = {
            'hostname': 'example.com',
            'expiry_date': datetime.now(timezone.utc) + timedelta(days=90),
            'days_remaining': 90,
            'error': None,
        }
        out = StringIO()
        call_command('check_certificate_expiry', '--no-email', stdout=out)
        output = out.getvalue()
        self.assertIn('OK', output)
        self.assertIn('All certificates are valid', output)

    @patch(
        'case_management.management.commands.check_certificate_expiry'
        '.check_domain'
    )
    @override_settings(CERT_MONITOR_DOMAINS=['expiring.example.com'])
    def test_command_warning_output(self, mock_check):
        mock_check.return_value = {
            'hostname': 'expiring.example.com',
            'expiry_date': datetime.now(timezone.utc) + timedelta(days=25),
            'days_remaining': 25,
            'error': None,
        }
        out = StringIO()
        err = StringIO()
        call_command(
            'check_certificate_expiry', '--no-email', stdout=out, stderr=err
        )
        self.assertIn('WARNING', err.getvalue())
        self.assertIn('require attention', err.getvalue())

    @patch(
        'case_management.management.commands.check_certificate_expiry'
        '.check_domain'
    )
    @override_settings(CERT_MONITOR_DOMAINS=['critical.example.com'])
    def test_command_critical_output(self, mock_check):
        mock_check.return_value = {
            'hostname': 'critical.example.com',
            'expiry_date': datetime.now(timezone.utc) + timedelta(days=7),
            'days_remaining': 7,
            'error': None,
        }
        out = StringIO()
        err = StringIO()
        call_command(
            'check_certificate_expiry', '--no-email', stdout=out, stderr=err
        )
        self.assertIn('CRITICAL', err.getvalue())

    @patch(
        'case_management.management.commands.check_certificate_expiry'
        '.check_domain'
    )
    def test_command_with_domains_flag(self, mock_check):
        mock_check.return_value = {
            'hostname': 'flag.example.com',
            'expiry_date': datetime.now(timezone.utc) + timedelta(days=90),
            'days_remaining': 90,
            'error': None,
        }
        out = StringIO()
        call_command(
            'check_certificate_expiry',
            '--domains',
            'flag.example.com',
            '--no-email',
            stdout=out,
        )
        mock_check.assert_called_once_with('flag.example.com')
        self.assertIn('OK', out.getvalue())

    @override_settings(CERT_MONITOR_DOMAINS=[])
    def test_command_no_domains_configured(self):
        err = StringIO()
        call_command('check_certificate_expiry', stderr=err)
        self.assertIn('No domains configured', err.getvalue())

    @patch(
        'case_management.management.commands.check_certificate_expiry'
        '.check_domain'
    )
    @override_settings(CERT_MONITOR_DOMAINS=['error.example.com'])
    def test_command_error_output(self, mock_check):
        mock_check.return_value = {
            'hostname': 'error.example.com',
            'expiry_date': None,
            'days_remaining': None,
            'error': 'Connection refused',
        }
        out = StringIO()
        err = StringIO()
        call_command(
            'check_certificate_expiry', '--no-email', stdout=out, stderr=err
        )
        self.assertIn('ERROR', err.getvalue())
        self.assertIn('require attention', err.getvalue())

    @patch(
        'case_management.management.commands.check_certificate_expiry'
        '.check_domain'
    )
    def test_command_custom_warning_days(self, mock_check):
        mock_check.return_value = {
            'hostname': 'example.com',
            'expiry_date': datetime.now(timezone.utc) + timedelta(days=50),
            'days_remaining': 50,
            'error': None,
        }
        out = StringIO()
        err = StringIO()
        call_command(
            'check_certificate_expiry',
            '--domains',
            'example.com',
            '--warning-days',
            '60',
            '--no-email',
            stdout=out,
            stderr=err,
        )
        self.assertIn('WARNING', err.getvalue())
