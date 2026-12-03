"""College email verification (6-digit code) and college logo upload."""

import hashlib
import hmac
import os
import secrets
import string
from datetime import timedelta
from html import escape
from io import BytesIO

from flask import Response, current_app, jsonify, request
from flask_jwt_extended import create_access_token
from PIL import Image, ImageOps, UnidentifiedImageError

from .authz import current_user, roles_required
from .emailer import send_email
from .extensions import db
from .models import Organization, PasswordReset, User, utcnow
from .ratelimit import allow, rate_limit
from .routes import api, fail, payload

CODE_MINUTES = 15
MAX_ATTEMPTS = 5
LOGO_MAX_BYTES = 2 * 1024 * 1024
LOGO_SIZE = 256
Image.MAX_IMAGE_PIXELS = 25_000_000  # refuse decompression bombs

VERIFY_GENERIC = 'If this registration is still waiting for verification, a new code has been sent.'


def _hash(user_id, code):
    return hashlib.sha256(f'verify:{user_id}:{code}'.encode()).hexdigest()


def issue_code(user):
    """Create a fresh code (older ones stop working) and email it. Returns True if it could be sent."""
    PasswordReset.query.filter_by(user_id=user.id, purpose='verify', used_at=None).update({'used_at': utcnow()})
    while True:
        code = ''.join(secrets.choice(string.digits) for _ in range(6))
        digest = _hash(user.id, code)
        if not PasswordReset.query.filter_by(token_hash=digest).first():
            break
    db.session.add(PasswordReset(user_id=user.id, token_hash=digest, purpose='verify',
                                 expires_at=utcnow() + timedelta(minutes=CODE_MINUTES)))
    db.session.commit()
    sent = send_email(
        user.email, 'Your EXAMLY verification code',
        f'Hi {user.name},\n\nYour EXAMLY verification code is {code}\n\n'
        f'It is valid for {CODE_MINUTES} minutes. If you did not register a college on EXAMLY, ignore this email.',
        f'<p>Hi {escape(user.name)},</p><p>Your EXAMLY verification code is</p>'
        f'<p style="font-size:30px;letter-spacing:6px;font-weight:700">{code}</p>'
        f'<p>It is valid for {CODE_MINUTES} minutes. If you did not register a college on EXAMLY, ignore this email.</p>')
    # With FLASK_DEBUG=1 and no email provider the code is printed to the console instead.
    return bool(sent) or os.environ.get('FLASK_DEBUG') == '1'


def discard_unverified(org):
    """Remove a registration that never got verified (or whose email could not be sent)."""
    ids = [u.id for u in User.query.filter_by(organization_id=org.id).all()]
    if ids:
        PasswordReset.query.filter(PasswordReset.user_id.in_(ids)).delete(synchronize_session=False)
        User.query.filter(User.id.in_(ids)).delete(synchronize_session=False)
    db.session.delete(org)
    db.session.commit()


def _pending_admin(college_code, email):
    org = Organization.query.filter_by(code=str(college_code or '').strip().upper(), is_active=True).first()
    if not org:
        return None
    return User.query.filter_by(organization_id=org.id, email=str(email or '').strip().lower(),
                                role='admin', email_verified=False).first()


@api.post('/orgs/verify-email')
@rate_limit(15, 900)
def verify_college_email():
    d = payload()
    code = ''.join(ch for ch in str(d.get('code', '')) if ch.isdigit())
    user = _pending_admin(d.get('college_code'), d.get('email'))
    problem = 'That code is not valid or has expired. Ask for a new one.'
    if not user or len(code) != 6:
        return fail(problem)
    record = (PasswordReset.query.filter_by(user_id=user.id, purpose='verify', used_at=None)
              .order_by(PasswordReset.id.desc()).first())
    if record is None or record.expires_at < utcnow():
        return fail(problem)
    if record.attempts >= MAX_ATTEMPTS:
        record.used_at = utcnow()
        db.session.commit()
        return fail('Too many wrong codes. Ask for a new code.', 429)
    if not hmac.compare_digest(record.token_hash, _hash(user.id, code)):
        record.attempts += 1
        db.session.commit()
        return fail('That code is not correct')
    record.used_at = utcnow()
    user.email_verified = True
    db.session.commit()
    return jsonify(user=user.to_dict(), college_code=user.organization.code,
                   access_token=create_access_token(identity=str(user.id)))


@api.post('/orgs/resend-code')
@rate_limit(6, 3600)
def resend_college_code():
    d = payload()
    user = _pending_admin(d.get('college_code'), d.get('email'))
    if user and allow(f'resend:{user.id}', 3, 3600):
        issue_code(user)
    return jsonify(message=VERIFY_GENERIC)


# ---------- college logo ----------

@api.put('/org/logo')
@roles_required('admin')
@rate_limit(10, 3600, per_user=True)
def upload_logo():
    upload = request.files.get('logo') if request.mimetype == 'multipart/form-data' else None
    if upload is None:
        return fail('Choose an image file')
    raw = upload.read(LOGO_MAX_BYTES + 1)
    if len(raw) > LOGO_MAX_BYTES:
        return fail('The logo must be 2 MB or smaller', 413)
    try:
        image = Image.open(BytesIO(raw))
        if image.format not in ('PNG', 'JPEG', 'WEBP'):
            return fail('Use a PNG, JPG or WEBP image')
        image.load()
        image = ImageOps.exif_transpose(image).convert('RGBA')
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return fail('That file is not a valid PNG, JPG or WEBP image')
    image.thumbnail((LOGO_SIZE, LOGO_SIZE))
    out = BytesIO()
    image.save(out, 'PNG', optimize=True)
    org = current_user().organization
    org.logo_data = out.getvalue()
    org.logo_type = 'image/png'
    org.logo_updated_at = utcnow()
    db.session.commit()
    return jsonify(organization=org.to_dict())


@api.delete('/org/logo')
@roles_required('admin')
def delete_logo():
    org = current_user().organization
    org.logo_data = None
    org.logo_type = None
    org.logo_updated_at = None
    db.session.commit()
    return jsonify(organization=org.to_dict())


@api.get('/org/logo')
@roles_required('admin', 'examiner', 'student')
def get_logo():
    org = current_user().organization
    if org.logo_updated_at is None or not org.logo_data:
        return fail('No logo uploaded', 404)
    return Response(org.logo_data, mimetype=org.logo_type or 'image/png',
                    headers={'Cache-Control': 'private, max-age=86400'})