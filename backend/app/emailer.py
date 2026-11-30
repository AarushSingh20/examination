"""Sends transactional email through Resend (https://resend.com).

Set RESEND_API_KEY and RESEND_FROM (e.g. 'EXAMLY <no-reply@yourdomain.com>') in .env.
Without them nothing is sent; with FLASK_DEBUG=1 the message is printed to the console so
the reset flow can be tried locally.
"""

import json
import logging
import os
from http.client import HTTPSConnection

log = logging.getLogger(__name__)


def send_email(to, subject, text, html):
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