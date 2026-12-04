"""Sends transactional email through Brevo (https://www.brevo.com), over its HTTPS API.

Set BREVO_API_KEY and BREVO_SENDER (a sender you verified in Brevo, e.g. "EXAMLY <you@gmail.com>").
HTTPS is used on purpose: hosts such as Render's free tier block outbound SMTP ports.
With nothing configured no email is sent; with FLASK_DEBUG=1 the message is printed to the console.
"""

import json
import logging
import os
from email.utils import parseaddr
from http.client import HTTPSConnection

log = logging.getLogger(__name__)


def send_email(to, subject, text, html):
    key, sender = os.environ.get('BREVO_API_KEY'), os.environ.get('BREVO_SENDER')
    if not key or not sender:
        if os.environ.get('FLASK_DEBUG') == '1':
            print(f'\n--- email to {to} (Brevo not configured) ---\n{subject}\n{text}\n---\n')
        else:
            log.warning('Email not sent: set BREVO_API_KEY and BREVO_SENDER')
        return False
    name, address = parseaddr(sender)
    body = json.dumps({
        'sender': {'name': name or 'EXAMLY', 'email': address},
        'to': [{'email': to}],
        'subject': subject,
        'textContent': text,
        'htmlContent': html,
    })
    connection = None
    try:
        connection = HTTPSConnection('api.brevo.com', timeout=10)
        connection.request('POST', '/v3/smtp/email', body, {
            'api-key': key, 'Content-Type': 'application/json', 'Accept': 'application/json'})
        response = connection.getresponse()
        detail = response.read()
        if response.status >= 300:
            log.error('Brevo rejected the email (HTTP %s): %s', response.status, detail[:300])
            return False
        return True
    except OSError:
        log.exception('Could not reach Brevo')
        return False
    finally:
        if connection:
            connection.close()