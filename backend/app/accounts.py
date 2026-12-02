"""Password change / reset for every role, and Google sign-in for individuals."""

import hashlib
import json
import os
import secrets
from datetime import timedelta
from html import escape
from http.client import HTTPSConnection
from urllib.parse import quote

from flask import current_app, jsonify
from flask_jwt_extended import create_access_token

from .extensions import db
from .models import (Organization, User, Course, Exam, Question, SelfAttempt, SourceDocument, Booking,
                     Submission, Enrollment, Availability, Notification, ExamInvitation, PasswordReset, utcnow)
from .authz import roles_required, current_user
from .emailer import send_email
from .ratelimit import rate_limit, allow
from .routes import api, payload, fail

RESET_MINUTES = 30
GENERIC = 'If an account exists for these details, we have emailed a link to reset the password.'


def _check_new_password(value, old=None):
    if not isinstance(value, str) or not 8 <= len(value) <= 128:
        return 'New password must be 8 to 128 characters'
    if old is not None and value == old:
        return 'Choose a password different from the current one'
    return None


def _fresh_token(user):
    return create_access_token(identity=str(user.id))


@api.post('/auth/change-password')
@roles_required('admin', 'examiner', 'student', 'individual')
@rate_limit(10, 60, per_user=True)
def change_password():
    u = current_user()
    d = payload()
    # A Google-only account has no password it knows yet, so it may set a first one.
    if u.password_set and not u.verify_password(str(d.get('current_password', ''))):
        return fail('Current password is incorrect', 400)
    problem = _check_new_password(d.get('new_password'), d.get('current_password') if u.password_set else None)
    if problem:
        return fail(problem)
    u.set_password(d['new_password'])
    u.password_set = True
    u.password_changed_at = utcnow()
    db.session.commit()
    # Every older token (other devices) stops working; hand back a new one for this session.
    return jsonify(message='Password updated', access_token=_fresh_token(u))


@api.post('/auth/forgot-password')
@rate_limit(8, 900)
def forgot_password():
    d = payload()
    email = str(d.get('email', '')).strip().lower()
    code = str(d.get('college_code', '')).strip().upper()
    if '@' not in email or len(email) > 190:
        return fail('Enter a valid email')
    if not allow(f'forgot:{code}:{email}', 3, 3600):
        return jsonify(message=GENERIC)  # same answer, no email, so nobody learns anything
    if code:
        org = Organization.query.filter_by(code=code, is_active=True).first()
        user = User.query.filter_by(organization_id=org.id, email=email).first() if org else None
        if user and user.role == 'individual':
            user = None
    else:
        user = User.query.filter_by(email=email, role='individual').first()
    if user is not None:
        PasswordReset.query.filter_by(user_id=user.id, used_at=None, purpose='reset').update({'used_at': utcnow()})
        token = secrets.token_urlsafe(32)
        db.session.add(PasswordReset(user_id=user.id, token_hash=hashlib.sha256(token.encode()).hexdigest(),
                                     expires_at=utcnow() + timedelta(minutes=RESET_MINUTES)))
        db.session.commit()
        link = f"{current_app.config['FRONTEND_ORIGIN'].rstrip('/')}/reset-password/{quote(token)}"
        send_email(
            user.email, 'Reset your EXAMLY password',
            f'Hi {user.name},\n\nUse this link to choose a new password (valid for {RESET_MINUTES} minutes):\n{link}\n\n'
            'If you did not ask for this, you can ignore this email; your password stays the same.',
            f'<p>Hi {escape(user.name)},</p><p><a href="{escape(link)}">Choose a new password</a> '
            f'(valid for {RESET_MINUTES} minutes).</p><p>If you did not ask for this, ignore this email; '
            'your password stays the same.</p>')
    return jsonify(message=GENERIC)


@api.post('/auth/reset-password')
@rate_limit(10, 900)
def reset_password():
    d = payload()
    problem = _check_new_password(d.get('new_password'))
    if problem:
        return fail(problem)
    digest = hashlib.sha256(str(d.get('token', '')).encode()).hexdigest()
    reset = PasswordReset.query.filter_by(token_hash=digest, used_at=None, purpose='reset').with_for_update().first()
    if reset is None or reset.expires_at < utcnow() or not reset.user.organization.is_active:
        return fail('This reset link is invalid or has expired. Request a new one.', 400)
    reset.user.set_password(d['new_password'])
    reset.user.password_set = True
    reset.user.password_changed_at = utcnow()
    reset.used_at = utcnow()
    PasswordReset.query.filter_by(user_id=reset.user_id, used_at=None, purpose='reset').update({'used_at': utcnow()})
    db.session.commit()
    return jsonify(message='Password updated. You can sign in now.')


# ------------------------------------------------------------------ Google

def verify_google_credential(credential):
    """Return the verified Google claims for an ID token, or None.

    Uses Google's tokeninfo endpoint, which checks the signature and expiry for us
    (no extra libraries). The audience must be our own client id.
    """
    client_id = os.environ.get('GOOGLE_CLIENT_ID')
    if not client_id or not isinstance(credential, str) or not 20 < len(credential) < 4096:
        return None
    try:
        connection = HTTPSConnection('oauth2.googleapis.com', timeout=10)
        connection.request('GET', '/tokeninfo?id_token=' + quote(credential))
        response = connection.getresponse()
        info = json.loads(response.read() or b'{}')
        connection.close()
    except (OSError, ValueError):
        return None
    if response.status != 200 or info.get('aud') != client_id:
        return None
    if info.get('iss') not in ('accounts.google.com', 'https://accounts.google.com'):
        return None
    if str(info.get('email_verified')).lower() != 'true' or not info.get('email') or not info.get('sub'):
        return None
    return info


@api.get('/public-config')
def public_config():
    return jsonify(google_client_id=os.environ.get('GOOGLE_CLIENT_ID') or None)


@api.post('/individual/google')
@rate_limit(20, 60)
def individual_google():
    info = verify_google_credential(payload().get('credential'))
    if info is None:
        return fail('Google sign-in could not be verified', 401)
    email, sub = info['email'].lower(), str(info['sub'])
    user = User.query.filter_by(google_sub=sub).first()
    if user is None:
        user = User.query.filter_by(email=email, role='individual').first()
        if user is not None:
            # An existing password account is now proven to belong to this Google user. Anyone
            # who pre-registered this address with a password of their own is locked out.
            user.google_sub = sub
            user.set_password(secrets.token_urlsafe(32))
            user.password_set = False
            user.password_changed_at = utcnow()
        else:
            name = (info.get('name') or email.split('@')[0])[:120]
            org = Organization(name=name[:150] + ' (personal)', code='SOLO-' + secrets.token_hex(5).upper())
            db.session.add(org)
            db.session.flush()
            user = User(organization_id=org.id, name=name, email=email, role='individual', google_sub=sub, password_set=False)
            user.set_password(secrets.token_urlsafe(32))
            db.session.add_all([user, Course(organization_id=org.id, code='SELF', title='My practice')])
        db.session.commit()
    if user.role != 'individual':
        return fail('Google sign-in is for individual accounts only', 403)
    return jsonify(user=user.to_dict(), access_token=_fresh_token(user))


DELETE_MINUTES = 30


@api.post('/auth/delete-account/request')
@roles_required('individual', 'student', 'examiner')
@rate_limit(3, 3600, per_user=True)
def delete_account_request():
    """Step 1: email a one-time confirmation link. Nothing is deleted yet."""
    u = current_user()
    # Google-only accounts have no password yet; for them the emailed link is the check.
    if u.password_set and not u.verify_password(str(payload().get('password', ''))):
        return fail('Password is incorrect', 400)
    PasswordReset.query.filter_by(user_id=u.id, used_at=None, purpose='delete').update({'used_at': utcnow()})
    token = secrets.token_urlsafe(32)
    db.session.add(PasswordReset(user_id=u.id, purpose='delete', token_hash=hashlib.sha256(token.encode()).hexdigest(),
                                 expires_at=utcnow() + timedelta(minutes=DELETE_MINUTES)))
    db.session.commit()
    link = f"{current_app.config['FRONTEND_ORIGIN'].rstrip('/')}/confirm-delete/{quote(token)}"
    sent = send_email(
        u.email, 'Confirm deleting your EXAMLY account',
        f'Hi {u.name},\n\nYou asked to permanently delete your EXAMLY account. Open this link within '
        f'{DELETE_MINUTES} minutes to confirm:\n{link}\n\nEverything is erased and cannot be recovered. '
        'If this was not you, ignore this email and change your password.',
        f'<p>Hi {escape(u.name)},</p><p>You asked to permanently delete your EXAMLY account. '
        f'<a href="{escape(link)}">Confirm deletion</a> (valid for {DELETE_MINUTES} minutes).</p>'
        '<p>Everything is erased and cannot be recovered. If this was not you, ignore this email '
        'and change your password.</p>')
    if not sent and not current_app.config.get('TESTING') and not os.environ.get('FLASK_DEBUG') == '1':
        return fail('We could not send the confirmation email. Please try again later.', 502)
    return jsonify(message=f'We emailed a confirmation link to {u.email}. Your account is deleted only after you open it.')


def _erase_individual(user):
    from .retention import purge_source
    org_id = user.organization_id
    exam_ids = [e.id for e in Exam.query.filter_by(organization_id=org_id)]
    for doc in SourceDocument.query.filter(SourceDocument.exam_id.in_(exam_ids)).all() if exam_ids else []:
        purge_source(doc)
    if exam_ids:
        SelfAttempt.query.filter(SelfAttempt.exam_id.in_(exam_ids)).delete(synchronize_session=False)
        Question.query.filter(Question.exam_id.in_(exam_ids)).delete(synchronize_session=False)
        ExamInvitation.query.filter(ExamInvitation.exam_id.in_(exam_ids)).delete(synchronize_session=False)
        Exam.query.filter(Exam.id.in_(exam_ids)).delete(synchronize_session=False)
    SelfAttempt.query.filter_by(user_id=user.id).delete()
    Course.query.filter_by(organization_id=org_id).delete()
    return org_id


def _erase_college_member(user):
    """A student or examiner leaves; the college keeps its courses, exams and questions."""
    from .retention import purge_source
    if user.role == 'student':
        booking_ids = [b.id for b in Booking.query.filter_by(student_id=user.id)]
        if booking_ids:
            Submission.query.filter(Submission.booking_id.in_(booking_ids)).delete(synchronize_session=False)
        Booking.query.filter_by(student_id=user.id).delete()
        Enrollment.query.filter_by(student_id=user.id).delete()
    else:
        for doc in SourceDocument.query.filter_by(uploaded_by=user.id).all():
            purge_source(doc)
        Exam.query.filter_by(examiner_id=user.id).update({'examiner_id': None})  # exam becomes unassigned
        Availability.query.filter_by(examiner_id=user.id).delete()
        ExamInvitation.query.filter_by(examiner_id=user.id).delete()


@api.post('/auth/delete-account/confirm')
@rate_limit(10, 900)
def delete_account_confirm():
    """Step 2: the emailed token erases the account and every row and file that belongs to it."""
    digest = hashlib.sha256(str(payload().get('token', '')).encode()).hexdigest()
    token = PasswordReset.query.filter_by(token_hash=digest, used_at=None, purpose='delete').with_for_update().first()
    if token is None or token.expires_at < utcnow() or token.user.role not in ('individual', 'student', 'examiner'):
        return fail('This confirmation link is invalid or has expired. Request a new one from your account page.', 400)
    user = token.user
    try:
        org_id = _erase_individual(user) if user.role == 'individual' else _erase_college_member(user)
    except Exception:
        db.session.rollback()
        return fail('Could not remove your files from storage. Nothing was deleted; please try again.', 502)
    uid, individual = user.id, user.role == 'individual'
    Notification.query.filter_by(recipient_id=uid).delete()
    PasswordReset.query.filter_by(user_id=uid).delete()
    db.session.expunge(token)
    db.session.expunge(user)
    User.query.filter_by(id=uid).delete()
    if individual:
        Organization.query.filter_by(id=org_id).delete()
    db.session.commit()
    return jsonify(message='Your account and all of its data have been deleted.')