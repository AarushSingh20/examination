"""Individual (self-study) accounts.

An individual is a User with role 'individual' inside a private one-person
Organization. They upload PDFs, build a question paper with the same RAG tools
examiners use, press Ready, and then attempt the exam whenever they like. There is no
start time: the countdown begins when an attempt is started and is enforced here, on
the server, so refreshing the page cannot give extra time.
"""

import secrets
from datetime import timedelta

from flask import jsonify
from flask_jwt_extended import create_access_token
from sqlalchemy import func

from .extensions import db
from .models import Organization, User, Course, Exam, Question, SelfAttempt, utcnow
from .authz import roles_required, current_user
from .ratelimit import rate_limit, locked_out, record_failure, clear_failures
from .routes import api, payload, fail, positive_int

MAX_MINUTES = 300
MAX_EXAMS = 50  # per individual, to keep storage and AI usage bounded
GRACE = timedelta(seconds=30)  # allowance for network delay when the timer hits zero


def _mine(exam_id):
    u = current_user()
    return Exam.query.filter_by(id=exam_id, examiner_id=u.id, organization_id=u.organization_id).first()


def _finish_expired(user_id):
    """Close attempts whose time ran out without being submitted."""
    stale = SelfAttempt.query.filter(
        SelfAttempt.user_id == user_id, SelfAttempt.status == 'IN_PROGRESS',
        SelfAttempt.expires_at < utcnow() - GRACE).all()
    for a in stale:
        a.status, a.score = 'EXPIRED', 0
    if stale:
        db.session.commit()


@api.post('/individual/register')
@rate_limit(10, 60)
def individual_register():
    d = payload()
    name, email, password = str(d.get('name', '')).strip(), str(d.get('email', '')).strip().lower(), str(d.get('password', ''))
    if not 2 <= len(name) <= 120:
        return fail('Name must be 2 to 120 characters')
    if '@' not in email or len(email) > 190 or len(password) < 8:
        return fail('Valid email and password (minimum 8 characters) required')
    if User.query.filter_by(email=email, role='individual').first():
        return fail('An account with this email already exists', 409)
    org = Organization(name=name[:150] + ' (personal)', code='SOLO-' + secrets.token_hex(5).upper())
    db.session.add(org)
    db.session.flush()
    user = User(organization_id=org.id, name=name, email=email, role='individual')
    user.set_password(password)
    db.session.add_all([user, Course(organization_id=org.id, code='SELF', title='My practice')])
    db.session.commit()
    return jsonify(user=user.to_dict(), access_token=create_access_token(identity=str(user.id))), 201


@api.post('/individual/login')
@rate_limit(10, 60)
def individual_login():
    d = payload()
    email = str(d.get('email', '')).strip().lower()
    user = User.query.filter_by(email=email, role='individual').first()
    throttle = f'login:individual:{email}'
    if locked_out(throttle):
        return fail('Too many failed attempts. Try again in a few minutes.', 429)
    if not user or not user.verify_password(str(d.get('password', ''))):
        record_failure(throttle)
        return fail('Invalid email or password', 401)
    clear_failures(throttle)
    return jsonify(user=user.to_dict(), access_token=create_access_token(identity=str(user.id)))


def _exam_card(exam):
    attempts = SelfAttempt.query.filter_by(exam_id=exam.id, user_id=exam.examiner_id)
    done = attempts.filter(SelfAttempt.status == 'SUBMITTED')
    best = done.with_entities(func.max(SelfAttempt.score)).scalar()
    open_attempt = attempts.filter(SelfAttempt.status == 'IN_PROGRESS').first()
    return {'id': exam.id, 'title': exam.title, 'status': 'ready' if exam.status == 'published' else 'draft',
            'duration_minutes': exam.duration_minutes, 'total_marks': exam.total_marks,
            'questions': Question.query.filter_by(exam_id=exam.id).count(),
            'attempts': done.count(), 'best_score': best,
            'open_attempt_id': open_attempt.id if open_attempt else None}


@api.get('/individual/exams')
@roles_required('individual')
def individual_exams():
    u = current_user()
    _finish_expired(u.id)
    rows = Exam.query.filter_by(examiner_id=u.id, organization_id=u.organization_id).order_by(Exam.id.desc())
    return jsonify([_exam_card(e) for e in rows])


@api.post('/individual/exams')
@roles_required('individual')
def individual_create_exam():
    u = current_user()
    title = str(payload().get('title', '')).strip()
    if not 2 <= len(title) <= 180:
        return fail('Give the exam a title of 2 to 180 characters')
    if Exam.query.filter_by(examiner_id=u.id).count() >= MAX_EXAMS:
        return fail(f'You can have at most {MAX_EXAMS} exams. Delete or reuse an existing one.', 409)
    course = Course.query.filter_by(organization_id=u.organization_id).first()
    exam = Exam(organization_id=u.organization_id, title=title, course_id=course.id, examiner_id=u.id,
                duration_minutes=30, total_marks=0, status='draft')
    db.session.add(exam)
    db.session.commit()
    return jsonify(_exam_card(exam)), 201


@api.post('/individual/exams/<int:exam_id>/ready')
@roles_required('individual')
def individual_ready(exam_id):
    """Lock the paper and set how long an attempt lasts."""
    exam = _mine(exam_id)
    if exam is None:
        return fail('Exam not found', 404)
    minutes = positive_int(payload().get('duration_minutes'))
    if not minutes or minutes > MAX_MINUTES:
        return fail(f'Choose a duration between 1 and {MAX_MINUTES} minutes')
    marks = db.session.query(func.coalesce(func.sum(Question.marks), 0)).filter_by(exam_id=exam.id).scalar()
    if not marks:
        return fail('Add at least one question before marking the exam ready', 409)
    exam.duration_minutes, exam.total_marks, exam.status = minutes, int(marks), 'published'
    db.session.commit()
    return jsonify(_exam_card(exam))


@api.post('/individual/exams/<int:exam_id>/draft')
@roles_required('individual')
def individual_back_to_draft(exam_id):
    exam = _mine(exam_id)
    if exam is None:
        return fail('Exam not found', 404)
    if SelfAttempt.query.filter_by(exam_id=exam.id, status='IN_PROGRESS').first():
        return fail('Finish or wait out the running attempt first', 409)
    exam.status = 'draft'
    db.session.commit()
    return jsonify(_exam_card(exam))


@api.post('/individual/exams/<int:exam_id>/attempts')
@roles_required('individual')
def individual_start(exam_id):
    """Start now (or resume a running attempt). The timer begins here."""
    u = current_user()
    # Lock the exam row so two simultaneous start requests cannot both create an attempt.
    exam = Exam.query.filter_by(id=exam_id, examiner_id=u.id, organization_id=u.organization_id).with_for_update().first()
    if exam is None:
        return fail('Exam not found', 404)
    if exam.status != 'published':
        return fail('Mark the exam ready before attempting it', 409)
    _finish_expired(u.id)
    attempt = (SelfAttempt.query.filter_by(exam_id=exam.id, user_id=u.id, status='IN_PROGRESS')
               .filter(SelfAttempt.expires_at > utcnow()).first())
    if attempt is None:
        # An unsubmitted attempt past its time but inside the grace window is closed first.
        for old in SelfAttempt.query.filter_by(exam_id=exam.id, user_id=u.id, status='IN_PROGRESS'):
            old.status, old.score = 'EXPIRED', 0
        questions = Question.query.filter_by(exam_id=exam.id).order_by(Question.id).all()
        now = utcnow()
        attempt = SelfAttempt(exam_id=exam.id, user_id=u.id, started_at=now,
                              expires_at=now + timedelta(minutes=exam.duration_minutes),
                              max_score=sum(q.marks for q in questions))
        db.session.add(attempt)
        db.session.commit()
    questions = Question.query.filter_by(exam_id=exam.id).order_by(Question.id).all()
    result = attempt.to_dict()
    result['server_now'] = utcnow().isoformat() + 'Z'
    result['questions'] = [q.to_dict() for q in questions]
    response = jsonify(result)
    response.cache_control.no_store = True
    return response, 201


@api.post('/individual/attempts/<int:attempt_id>/submit')
@roles_required('individual')
def individual_submit(attempt_id):
    u = current_user()
    attempt = SelfAttempt.query.filter_by(id=attempt_id, user_id=u.id).with_for_update().first()
    if attempt is None:
        return fail('Attempt not found', 404)
    if attempt.status != 'IN_PROGRESS':
        return fail('This attempt is already finished', 409)
    now = utcnow()
    if now > attempt.expires_at + GRACE:
        attempt.status, attempt.score = 'EXPIRED', 0
        db.session.commit()
        return fail('Time is up. This attempt was closed without a score.', 410)
    answers = payload().get('answers')
    if not isinstance(answers, dict):
        return fail('Answers must be an object keyed by question ID')
    questions = Question.query.filter_by(exam_id=attempt.exam_id).all()
    attempt.answers = {str(k): v for k, v in answers.items() if type(v) is int}
    attempt.score = sum(q.marks for q in questions if attempt.answers.get(str(q.id)) == q.correct_index)
    attempt.submitted_at, attempt.status = now, 'SUBMITTED'
    db.session.commit()
    return jsonify(attempt.to_dict())


@api.get('/individual/attempts')
@roles_required('individual')
def individual_attempts():
    u = current_user()
    _finish_expired(u.id)
    rows = SelfAttempt.query.filter_by(user_id=u.id).order_by(SelfAttempt.id.desc()).limit(200)
    return jsonify([a.to_dict() for a in rows])


@api.get('/individual/attempts/<int:attempt_id>')
@roles_required('individual')
def individual_review(attempt_id):
    """Answers and the correct options, only once the attempt is over."""
    u = current_user()
    _finish_expired(u.id)
    attempt = SelfAttempt.query.filter_by(id=attempt_id, user_id=u.id).first()
    if attempt is None:
        return fail('Attempt not found', 404)
    if attempt.status == 'IN_PROGRESS':
        return fail('Finish the attempt to see the answers', 409)
    questions = Question.query.filter_by(exam_id=attempt.exam_id).order_by(Question.id).all()
    result = attempt.to_dict()
    result['questions'] = [dict(q.to_dict(include_answer=True), chosen=(attempt.answers or {}).get(str(q.id)))
                           for q in questions]
    return jsonify(result)