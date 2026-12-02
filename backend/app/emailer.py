"""Sends transactional email.

Two providers, tried in this order:
  1. SMTP  - SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD, optional SMTP_FROM.
     Works without owning a domain (e.g. Gmail + an app password) and reaches anyone.
  2. Resend - RESEND_API_KEY and RESEND_FROM. Reaches anyone only after you verify a domain.
With neither configured nothing is sent; with FLASK_DEBUG=1 the message is printed to the console.
"""

import json
import logging
import os
import smtplib
from email.message import EmailMessage
from http.client import HTTPSConnection

log = logging.getLogger(__name__)


def _send_smtp(to, subject, text, html):
    user, password = os.environ.get('SMTP_USER', ''), os.environ.get('SMTP_PASSWORD', '')
    message = EmailMessage()
    message['From'] = os.environ.get('SMTP_FROM') or f'EXAMLY <{user}>'
    message['To'] = to
    message['Subject'] = subject
    message.set_content(text)
    message.add_alternative(html, subtype='html')
    try:
        with smtplib.SMTP(os.environ['SMTP_HOST'], int(os.environ.get('SMTP_PORT', '587')), timeout=15) as server:
            server.starttls()
            if user:
                server.login(user, password)
            server.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        log.exception('SMTP send failed')
        return False


def send_email(to, subject, text, html):
    if os.environ.get('SMTP_HOST'):
        return _send_smtp(to, subject, text, html)
    key, sender = os.environ.get('RESEND_API_KEY'), os.environ.get('RESEND_FROM')
    if not key or not sender:
        if os.environ.get('FLASK_DEBUG') == '1':
            print(f'\n--- email to {to} (Resend not configured) ---\n{subject}\n{text}\n---\n')
        else:
            log.warning('Email not sent: set RESEND_API_KEY and RESEND_FROM')
        return False
    body = json.dumps({'from': sender, 'to': [to], 'subject': subject, 'text': text, 'html': html})
    try:
        connection = HTTPSConnection('api.resend.com', timeout=10)
        connection.request('POST', '/emails', body, {
            'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'})
        response = connection.getresponse()
        response.read()
        if response.status >= 300:
            log.error('Resend rejected the email (HTTP %s)', response.status)
            return False
        return True
    except OSError:
        log.exception('Could not reach Resend')
        return False
    finally:
        try:
            connection.close()
        except Exception:
            pass