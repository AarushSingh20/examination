import json
import secrets
import string
from .question_generation import build_generation_messages, validate_drafts
import re
from collections import Counter
from heapq import nlargest
import hashlib
import os
from http.client import HTTPSConnection, HTTPException
from io import BytesIO
from pathlib import PureWindowsPath
from urllib.parse import urlsplit
from datetime import datetime, timedelta
from pypdf import PdfReader
from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token
from sqlalchemy import func
from .extensions import db
from .models import Organization, User, Course, Enrollment, Exam, ExamInvitation, Notification, SourceDocument, Availability, ExamSlot, Booking, Question, Submission, SourceChunk, utcnow
from .authz import roles_required, current_user
from . import rag
from .ratelimit import rate_limit, locked_out, record_failure, clear_failures

MAX_SOURCES_PER_EXAM = 20
api = Blueprint('routes', __name__)


def org_id():
    return current_user().organization_id


def in_org(model, ident):
    """Row of model (User/Course/Exam) only if it belongs to the caller's college."""
    if ident is None:
        return None
    row = db.session.get(model, ident)
    return row if row is not None and row.organization_id == org_id() else None


def new_college_code(name):
    prefix = ''.join(c for c in name.upper() if c.isalnum())[:3].ljust(3, 'X')
    while True:
        code = prefix + '-' + ''.join(secrets.choice(string.digits) for _ in range(4))
        if not Organization.query.filter_by(code=code).first():
            return code


def ensure_join_token(exam):
    """Create the student sign-up link only once the exam is published AND has a slot."""
    if exam.status == 'published' and exam.join_token is None and ExamSlot.query.filter_by(exam_id=exam.id).first():
        exam.join_token = secrets.token_urlsafe(18)


def clean_roll_no(value):
    roll = str(value or '').strip()
    return roll if 1 <= len(roll) <= 40 else None


def payload():
    return request.get_json(silent=True) or {}


def fail(message, status=400):
    return jsonify(error=message), status


def required(data, *keys):
    return all(data.get(key) is not None and str(data[key]).strip() for key in keys)


def positive_int(value):
    try:
        n = int(value)
        return n if n > 0 else None
    except (ValueError, TypeError):
        return None


def iso_utc(value):
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if dt.tzinfo is None:
            raise ValueError('Timezone required')
        from datetime import timezone
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None

@api.post('/orgs/register')
@rate_limit(5, 60)
def register_college():
    """Register a college; the person registering becomes its first admin."""
    d = payload()
    if not required(d, 'college_name', 'admin_name', 'email', 'password'):
        return fail('College name, your name, email and password required')
    email = str(d['email']).strip().lower()
    password = str(d['password'])
    name = str(d['college_name']).strip()
    if '@' not in email or len(password) < 8:
        return fail('Valid email and password (minimum 8 characters) required')
    if not 2 <= len(name) <= 160:
        return fail('College name must be 2 to 160 characters')
    org = Organization(name=name, code=new_college_code(name))
    db.session.add(org)
    db.session.flush()
    admin = User(organization_id=org.id, name=str(d['admin_name']).strip(), email=email, role='admin',
                 email_verified=False)
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    # No sign-in yet: the admin confirms the email with a 6-digit code first.
    from .college_extras import issue_code, discard_unverified
    if not issue_code(admin):
        discard_unverified(org)
        return fail('We could not send the verification email. Check the address and try again in a moment.', 503)
    return jsonify(verification_required=True, email=email, college_code=org.code), 201

@api.post('/auth/login')
@rate_limit(10, 60)
def login():
    d = payload()
    email = str(d.get('email', '')).strip().lower()
    org = Organization.query.filter_by(code=str(d.get('college_code', '')).strip().upper(), is_active=True).first()
    user = User.query.filter_by(organization_id=org.id, email=email).first() if org else None
    throttle = f"login:{str(d.get('college_code', '')).strip().upper()}:{email}"
    if locked_out(throttle):
        return fail('Too many failed attempts. Try again in a few minutes.', 429)
    if not user or not user.verify_password(str(d.get('password', ''))):
        record_failure(throttle)
        return fail('Invalid college code, email or password', 401)
    clear_failures(throttle)
    if not user.email_verified:
        return jsonify(error='Please verify your email first. We sent a 6-digit code when you registered.',
                       verification_required=True, email=user.email, college_code=org.code), 403
    wanted = d.get('role')
    if wanted and wanted != user.role:
        return fail(f'This account is not a {wanted} account. Choose the role you registered with.', 403)
    return jsonify(user=user.to_dict(), access_token=create_access_token(identity=str(user.id)))

@api.get('/auth/me')
@roles_required('admin', 'examiner', 'student', 'individual')
def me():
    return jsonify(current_user().to_dict())

@api.get('/dashboard')
@roles_required('admin', 'examiner', 'student')
def dashboard():
    u = current_user()
    oid = u.organization_id
    if u.role == 'admin':
        return jsonify(stats={'Students': User.query.filter_by(organization_id=oid, role='student').count(),
                              'Examiners': User.query.filter_by(organization_id=oid, role='examiner').count(),
                              'Courses': Course.query.filter_by(organization_id=oid).count(),
                              'Exams': Exam.query.filter_by(organization_id=oid).count(),
                              'Bookings': Booking.query.join(ExamSlot).join(Exam).filter(Exam.organization_id == oid).count()},
                       college=u.organization.to_dict(),
                       recent_exams=[e.to_dict() for e in Exam.query.filter_by(organization_id=oid).order_by(Exam.id.desc()).limit(6)])
    if u.role == 'examiner':
        exams = Exam.query.filter_by(examiner_id=u.id).all()
        ids = [e.id for e in exams]
        return jsonify(stats={'Assigned exams': len(exams), 'Published exams': sum(e.status == 'published' for e in exams),
                              'Questions': Question.query.filter(Question.exam_id.in_(ids)).count() if ids else 0,
                              'Availability': Availability.query.filter_by(examiner_id=u.id).count()},
                       college=u.organization.to_dict(),
                       recent_exams=[e.to_dict() for e in exams[:6]])
    bookings = Booking.query.filter_by(student_id=u.id).all()
    results = Submission.query.join(Booking).filter(Booking.student_id == u.id).all()
    return jsonify(stats={'Courses': Enrollment.query.filter_by(student_id=u.id).count(),
                          'Bookings': len(bookings), 'Completed': len(results),
                          'Available exams': Exam.query.filter_by(status='published', organization_id=oid).count()},
                   college=u.organization.to_dict(),
                   bookings=[b.to_dict() for b in bookings[:6]], results=[r.to_dict() for r in results[:6]])

@api.get('/users')
@roles_required('admin')
def list_users():
    return jsonify([u.to_dict() for u in User.query.filter_by(organization_id=org_id()).order_by(User.id.desc()).all()])

@api.post('/users/examiners')
@roles_required('admin')
def create_examiner():
    d = payload()
    if not required(d, 'name', 'email', 'password') or len(str(d.get('password', ''))) < 8:
        return fail('Name, email, password (minimum 8 characters) required')
    email = str(d['email']).strip().lower()
    if '@' not in email:
        return fail('Valid email required')
    if User.query.filter_by(organization_id=org_id(), email=email).first():
        return fail('Email already registered', 409)
    u = User(organization_id=org_id(), name=str(d['name']).strip(), email=email, role='examiner')
    u.set_password(str(d['password']))
    db.session.add(u)
    db.session.commit()
    return jsonify(u.to_dict()), 201

@api.post('/users/<int:user_id>/reset-password')
@roles_required('admin')
@rate_limit(20, 3600, per_user=True)
def admin_reset_password(user_id):
    """Admin sets a one-time temporary password for a student or examiner of the same college."""
    target = User.query.filter_by(id=user_id, organization_id=org_id()).first()
    if target is None or target.role not in ('student', 'examiner'):
        return fail('User not found', 404)
    alphabet = 'abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    temporary = ''.join(secrets.choice(alphabet) for _ in range(12))
    target.set_password(temporary)
    target.password_set = True
    target.password_changed_at = utcnow()  # signs them out everywhere
    db.session.commit()
    return jsonify(user=target.to_dict(), temporary_password=temporary)

@api.get('/courses')
@roles_required('admin', 'examiner', 'student')
def courses():
    return jsonify([c.to_dict() for c in Course.query.filter_by(organization_id=org_id()).order_by(Course.code).all()])

@api.post('/courses')
@roles_required('admin')
def create_course():
    d = payload()
    if not required(d, 'code', 'title'):
        return fail('Course code and title required')
    c = Course(organization_id=org_id(), code=str(d['code']).strip().upper(), title=str(d['title']).strip(), description=str(d.get('description', '')))
    db.session.add(c)
    db.session.commit()
    return jsonify(c.to_dict()), 201

@api.put('/courses/<int:course_id>')
@roles_required('admin')
def update_course(course_id):
    c = in_org(Course, course_id)
    if not c:
        return fail('Course not found', 404)
    d = payload()
    for field in ('code', 'title', 'description'):
        if field in d:
            setattr(c, field, str(d[field]).strip())
    if not c.code or not c.title:
        return fail('Code and title cannot be empty')
    db.session.commit()
    return jsonify(c.to_dict())

@api.delete('/courses/<int:course_id>')
@roles_required('admin')
def delete_course(course_id):
    c = in_org(Course, course_id)
    if not c:
        return fail('Course not found', 404)
    if Exam.query.filter_by(course_id=c.id).first() or Enrollment.query.filter_by(course_id=c.id).first():
        return fail('Course has exams or enrollments; remove dependencies first', 409)
    db.session.delete(c)
    db.session.commit()
    return '', 204

@api.post('/enrollments')
@roles_required('admin', 'student')
def enroll():
    d = payload()
    u = current_user()
    course_id = positive_int(d.get('course_id'))
    student_id = positive_int(d.get('student_id')) if u.role == 'admin' else u.id
    if not course_id or not in_org(Course, course_id):
        return fail('Valid course required')
    student = in_org(User, student_id)
    if not student or student.role != 'student':
        return fail('Valid student required')
    if Enrollment.query.filter_by(student_id=student_id, course_id=course_id).first():
        return fail('Already enrolled', 409)
    db.session.add(Enrollment(student_id=student_id, course_id=course_id))
    db.session.commit()
    return jsonify(message='Enrollment created'), 201

@api.get('/enrollments/me')
@roles_required('student')
def my_enrollments():
    course_ids = [e.course_id for e in Enrollment.query.filter_by(student_id=current_user().id)]
    return jsonify([c.to_dict() for c in Course.query.filter(Course.id.in_(course_ids)).all()])

@api.get('/exams')
@roles_required('admin', 'examiner', 'student', 'individual')
def exams():
    u = current_user()
    q = Exam.query.filter_by(organization_id=u.organization_id)
    if u.role in ('examiner', 'individual'):
        q = q.filter_by(examiner_id=u.id)
    elif u.role == 'student':
        enrolled = db.session.query(Enrollment.course_id).filter_by(student_id=u.id)
        q = q.filter(Exam.status == 'published', Exam.course_id.in_(enrolled))
    rows = q.order_by(Exam.id.desc()).all()
    schedule = {}
    slots = (db.session.query(ExamSlot.exam_id, ExamSlot.starts_at)
             .filter(ExamSlot.exam_id.in_(q.with_entities(Exam.id)))
             .order_by(ExamSlot.starts_at, ExamSlot.id))
    for exam_id, start in slots:
        schedule.setdefault(exam_id, []).append(start)
    result = []
    for exam in rows:
        item = exam.to_dict()
        if u.role in ('admin', 'examiner'):
            item['join_token'] = exam.join_token
        item['slots'] = [
            {'starts_at': start.isoformat() + 'Z',
             'ends_at': (start + timedelta(minutes=exam.duration_minutes)).isoformat() + 'Z'}
            for start in schedule.get(exam.id, [])
        ]
        result.append(item)
    return jsonify(result)

@api.post('/exams')
@roles_required('admin')
def create_exam():
    d = payload()
    if not required(d, 'title', 'course_id'):
        return fail('Title and course required')
    course = in_org(Course, positive_int(d['course_id']))
    duration = positive_int(d.get('duration_minutes', 60))
    marks = positive_int(d.get('total_marks', 100))
    if not course or not duration or not marks:
        return fail('Invalid course, duration or marks')

    examiner_id = None
    requested_id = d.get('examiner_id')
    if requested_id not in (None, ''):
        raw_id = str(requested_id)
        if len(raw_id) > 10 or not raw_id.isascii() or not raw_id.isdecimal():
            return fail('Invalid examiner')
        examiner = in_org(User, int(raw_id))
        if examiner is None or examiner.role != 'examiner':
            return fail('Invalid examiner')
        examiner_id = examiner.id

    e = Exam(organization_id=org_id(), title=str(d['title']).strip(), course_id=course.id,
             examiner_id=examiner_id, duration_minutes=duration, total_marks=marks)
    db.session.add(e)
    db.session.commit()
    return jsonify(e.to_dict()), 201

@api.patch('/exams/<int:exam_id>')
@roles_required('admin')
def edit_exam(exam_id):
    exam = Exam.query.filter_by(id=exam_id, organization_id=org_id()).with_for_update().first()
    if exam is None:
        return fail('Exam not found', 404)
    changes = request.get_json(silent=True)
    allowed = {'title', 'course_id', 'examiner_id', 'duration_minutes', 'total_marks'}
    if not isinstance(changes, dict) or not changes or changes.keys() - allowed:
        return fail('Choose a valid exam detail to update')
    if 'title' in changes:
        title = changes['title']
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 180:
            return fail('Enter a title of 1 to 180 characters')
        changes['title'] = title.strip()
    for field in changes.keys() - {'title'}:
        value = changes[field]
        if field == 'examiner_id' and value is None:
            continue
        if type(value) is not int or not 1 <= value <= 2147483647:
            return fail('Course, examiner, duration and marks must be valid positive integers')
    changes = {key: value for key, value in changes.items() if getattr(exam, key) != value}
    if 'course_id' in changes and not in_org(Course, changes['course_id']):
        return fail('Course not found')
    if changes.get('examiner_id') is not None:
        examiner = in_org(User, changes['examiner_id'])
        if not examiner or examiner.role != 'examiner':
            return fail('Select an examiner account')
    if changes.keys() & {'examiner_id', 'duration_minutes', 'course_id'}:
        if ExamSlot.query.filter_by(exam_id=exam_id).first():
            return fail('Existing slots use this course, examiner and duration. You can edit the title or total marks.', 409)
        if exam.status == 'published' and changes.get('examiner_id', exam.examiner_id) is None:
            return fail('A published exam needs an examiner', 409)
        if changes.keys() & {'duration_minutes', 'examiner_id'}:
            active = ExamInvitation.query.filter_by(exam_id=exam_id).filter(
                (ExamInvitation.status == 'ACCEPTED') |
                ((ExamInvitation.status == 'PENDING') & (ExamInvitation.expires_at > utcnow())))
            if active.first():
                return fail('An active or accepted invitation already uses this examiner and duration.', 409)
    for key, value in changes.items():
        setattr(exam, key, value)
    db.session.commit()
    return jsonify(exam.to_dict())


@api.patch('/exams/<int:exam_id>/status')
@roles_required('admin')
def change_status(exam_id):
    e = Exam.query.filter_by(id=exam_id, organization_id=org_id()).with_for_update().first()
    if not e:
        return fail('Exam not found', 404)
    status = payload().get('status')
    if status not in ('draft', 'published', 'closed'):
        return fail('Invalid status')
    if status == 'published' and e.examiner_id is None:
        return fail('Assign an examiner before publishing')
    if status == 'published' and not ExamSlot.query.filter_by(exam_id=e.id).first():
        return fail('Book a slot for this exam first. Open the Slots page, add a date and time, then publish.')
    if status == 'published' and not Question.query.filter_by(exam_id=e.id).first():
        return fail('Add at least one question before publishing')
    e.status = status
    ensure_join_token(e)
    db.session.commit()
    return jsonify(e.to_dict())

@api.get('/availability')
@roles_required('admin', 'examiner')
def availability():
    u = current_user()
    q = (Availability.query.join(User, User.id == Availability.examiner_id).filter(User.organization_id == u.organization_id)
         if u.role == 'admin' else Availability.query.filter_by(examiner_id=u.id))
    return jsonify([a.to_dict() for a in q.order_by(Availability.starts_at.desc()).all()])

@api.post('/availability')
@roles_required('examiner')
def create_availability():
    d = payload()
    start, end = iso_utc(d.get('starts_at')), iso_utc(d.get('ends_at'))
    if not start or not end or start >= end or start <= utcnow():
        return fail('Valid future UTC start/end required (ISO 8601 with timezone)')
    a = Availability(examiner_id=current_user().id, starts_at=start, ends_at=end)
    db.session.add(a)
    db.session.commit()
    return jsonify(a.to_dict()), 201

@api.get('/slots')
@roles_required('admin', 'examiner', 'student')
def slots():
    u = current_user()
    q = ExamSlot.query.join(Exam).filter(Exam.organization_id == u.organization_id)
    if u.role == 'examiner':
        q = q.filter(Exam.examiner_id == u.id)
    elif u.role == 'student':
        enrolled = db.session.query(Enrollment.course_id).filter_by(student_id=u.id)
        q = q.filter(Exam.status == 'published', Exam.course_id.in_(enrolled), ExamSlot.starts_at > utcnow())
    return jsonify([s.to_dict() for s in q.order_by(ExamSlot.starts_at).all()])

@api.post('/slots')
@roles_required('admin')
def create_slot():
    d = payload()
    e = Exam.query.filter_by(id=positive_int(d.get('exam_id')), organization_id=org_id()).with_for_update().first()
    starts = iso_utc(d.get('starts_at'))
    capacity = positive_int(d.get('capacity'))
    if not e or not starts or starts <= utcnow() or not capacity:
        return fail('Valid exam, future start (with timezone), capacity required')
    if e.examiner_id is None:
        return fail('Assign an examiner before scheduling a slot')
    User.query.filter_by(id=e.examiner_id).with_for_update().one()
    if examiner_has_conflict(e.examiner_id, starts, starts + timedelta(minutes=e.duration_minutes),
                             except_exam=e.id):
        return fail('Examiner already has an overlapping assignment', 409)
    # If examiner has published availability, slot must fit one of their windows.
    windows = Availability.query.filter_by(examiner_id=e.examiner_id).all()
    if windows and not any(a.starts_at <= starts and starts + timedelta(minutes=e.duration_minutes) <= a.ends_at for a in windows):
        return fail('Slot must fit examiner availability')
    s = ExamSlot(exam_id=e.id, starts_at=starts, capacity=capacity)
    db.session.add(s)
    db.session.flush()
    ensure_join_token(e)
    db.session.commit()
    return jsonify(s.to_dict()), 201

@api.get('/bookings')
@roles_required('admin', 'examiner', 'student')
def bookings():
    u = current_user()
    q = Booking.query
    if u.role == 'admin':
        q = q.join(ExamSlot).join(Exam).filter(Exam.organization_id == u.organization_id)
    elif u.role == 'student':
        q = q.filter_by(student_id=u.id)
    elif u.role == 'examiner':
        q = q.join(ExamSlot).join(Exam).filter(Exam.examiner_id == u.id)
    return jsonify([b.to_dict() for b in q.order_by(Booking.id.desc()).all()])

@api.post('/bookings')
@roles_required('student')
def create_booking():
    slot_id = positive_int(payload().get('slot_id'))
    if not slot_id:
        return fail('Slot required')
    # Serialize booking attempts on the slot row under PostgreSQL.
    slot = db.session.query(ExamSlot).filter_by(id=slot_id).with_for_update().first()
    if not slot or slot.exam.status != 'published' or slot.starts_at <= utcnow():
        db.session.rollback()
        return fail('Slot unavailable', 404)
    u = current_user()
    if not Enrollment.query.filter_by(student_id=u.id, course_id=slot.exam.course_id).first():
        db.session.rollback()
        return fail('Enroll in the course first', 403)
    if Booking.query.filter_by(student_id=u.id, slot_id=slot.id).first():
        db.session.rollback()
        return fail('Already booked', 409)
    if Booking.query.filter_by(slot_id=slot.id).count() >= slot.capacity:
        db.session.rollback()
        return fail('Slot is full', 409)
    # One booking per exam, even when multiple slots exist.
    already = Booking.query.join(ExamSlot).filter(Booking.student_id == u.id, ExamSlot.exam_id == slot.exam_id).first()
    if already:
        db.session.rollback()
        return fail('You already booked this exam', 409)
    b = Booking(slot_id=slot.id, student_id=u.id)
    db.session.add(b)
    db.session.commit()
    return jsonify(b.to_dict()), 201

@api.get('/exams/<int:exam_id>/questions')
@roles_required('admin', 'examiner', 'student', 'individual')
def questions(exam_id):
    e = in_org(Exam, exam_id)
    if not e:
        return fail('Exam not found', 404)
    u = current_user()
    if u.role in ('examiner', 'individual') and e.examiner_id != u.id:
        return fail('Access denied', 403)
    if u.role == 'student':
        if e.status != 'published':
            return fail('Exam not available', 403)
        booked = Booking.query.join(ExamSlot).filter(Booking.student_id == u.id, ExamSlot.exam_id == e.id).first()
        if not booked:
            return fail('Book exam first', 403)
        if utcnow() < booked.slot.starts_at or utcnow() > booked.slot.starts_at + __import__('datetime').timedelta(minutes=e.duration_minutes):
            return fail('Exam can only be attempted during the booked time window', 403)
    return jsonify([q.to_dict(include_answer=u.role != 'student') for q in Question.query.filter_by(exam_id=e.id).all()])

@api.post('/exams/<int:exam_id>/questions')
@roles_required('admin', 'examiner', 'individual')
def add_question(exam_id):
    e = in_org(Exam, exam_id)
    if not e:
        return fail('Exam not found', 404)
    u = current_user()
    if u.role in ('examiner', 'individual') and e.examiner_id != u.id:
        return fail('Access denied', 403)
    if e.status != 'draft':
        return fail('Only draft exams can be edited', 409)
    d = payload()
    options = d.get('options')
    index = d.get('correct_index')
    marks = positive_int(d.get('marks', 1))
    if not isinstance(options, list) or len(options) < 2 or len(options) > 6 or not all(isinstance(o, str) and o.strip() for o in options):
        return fail('Provide 2 to 6 non-empty options')
    if type(index) is not int or not 0 <= index < len(options) or not required(d, 'prompt') or not marks:
        return fail('Invalid prompt, correct option index or marks')
    q = Question(exam_id=e.id, prompt=str(d['prompt']).strip(), options=options, correct_index=index, marks=marks)
    db.session.add(q)
    db.session.commit()
    return jsonify(q.to_dict(include_answer=True)), 201

@api.post('/bookings/<int:booking_id>/submit')
@roles_required('student')
def submit(booking_id):
    # Lock booking to avoid racing duplicate submissions.
    b = Booking.query.filter_by(id=booking_id, student_id=current_user().id).with_for_update().first()
    if not b:
        return fail('Booking not found', 404)
    if Submission.query.filter_by(booking_id=b.id).first():
        return fail('Already submitted', 409)
    from datetime import timedelta
    now = utcnow()
    if not b.slot.starts_at <= now <= b.slot.starts_at + timedelta(minutes=b.slot.exam.duration_minutes):
        return fail('Exam submission is outside the scheduled time window', 403)
    answers = payload().get('answers')
    if not isinstance(answers, dict):
        return fail('Answers must be an object keyed by question ID')
    questions = Question.query.filter_by(exam_id=b.slot.exam_id).all()
    score = sum(q.marks for q in questions if type(answers.get(str(q.id))) is int and answers[str(q.id)] == q.correct_index)
    max_score = sum(q.marks for q in questions)
    switches = payload().get('tab_switches', 0)
    switches = switches if type(switches) is int and 0 <= switches <= 999 else 0
    submission = Submission(booking_id=b.id, answers=answers, score=score, max_score=max_score, tab_switches=switches)
    db.session.add(submission)
    db.session.commit()
    return jsonify(submission.to_dict()), 201

@api.get('/results')
@roles_required('admin', 'examiner', 'student')
def results():
    u = current_user()
    q = Submission.query.join(Booking).join(ExamSlot).join(Exam).filter(Exam.organization_id == u.organization_id)
    if u.role == 'student':
        q = q.filter(Booking.student_id == u.id)
    elif u.role == 'examiner':
        q = q.filter(Exam.examiner_id == u.id)
    return jsonify([s.to_dict() for s in q.order_by(Submission.id.desc()).all()])


@api.get('/exams/<int:exam_id>/roster')
@roles_required('admin', 'examiner')
def exam_roster(exam_id):
    """Two separate lists for one exam: students enrolled in its course, and
    students who actually attended (submitted) with the marks they obtained."""
    u = current_user()
    exam = Exam.query.filter_by(id=exam_id, organization_id=u.organization_id).first()
    if exam is None or (u.role == 'examiner' and exam.examiner_id != u.id):
        return fail('Exam not found', 404)

    booked = {}
    for b in Booking.query.join(ExamSlot).filter(ExamSlot.exam_id == exam.id):
        booked[b.student_id] = b
    done = {sub.booking.student_id: sub for sub in
            Submission.query.join(Booking).join(ExamSlot).filter(ExamSlot.exam_id == exam.id)}

    enrolled = []
    for st in (User.query.join(Enrollment, Enrollment.student_id == User.id)
               .filter(Enrollment.course_id == exam.course_id, User.organization_id == u.organization_id)
               .order_by(User.name)):
        b = booked.get(st.id)
        enrolled.append({'student_id': st.id, 'name': st.name, 'email': st.email, 'roll_no': st.roll_no,
                         'status': 'Attended' if st.id in done else 'Booked' if b else 'Not booked',
                         'slot': b.slot.starts_at.isoformat() + 'Z' if b else None})

    attended = []
    for sid, sub in done.items():
        st = sub.booking.student
        attended.append({'student_id': sid, 'name': st.name, 'email': st.email, 'roll_no': st.roll_no,
                         'score': sub.score, 'max_score': sub.max_score, 'tab_switches': sub.tab_switches,
                         'submitted_at': sub.submitted_at.isoformat() + 'Z'})
    attended.sort(key=lambda r: (-r['score'], r['name']))
    return jsonify(exam={'id': exam.id, 'title': exam.title, 'total_marks': exam.total_marks},
                   enrolled=enrolled, attended=attended)


def examiner_has_conflict(examiner_id, start, end, *, except_exam=None):
    accepted = ExamInvitation.query.filter(
        ExamInvitation.examiner_id == examiner_id,
        ExamInvitation.status == 'ACCEPTED',
        ExamInvitation.starts_at < end,
        ExamInvitation.ends_at > start,
    )
    if except_exam is not None:
        accepted = accepted.filter(ExamInvitation.exam_id != except_exam)
    if accepted.first() is not None:
        return True

    # Slots made by the original scheduling workflow have no invitation.
    slots = db.session.query(ExamSlot.starts_at, Exam.duration_minutes).join(
        Exam, Exam.id == ExamSlot.exam_id
    ).filter(Exam.examiner_id == examiner_id, ExamSlot.starts_at < end)
    if except_exam is not None:
        slots = slots.filter(Exam.id != except_exam)
    return any(start - slot_start < timedelta(minutes=minutes) for slot_start, minutes in slots)


@api.post('/exams/<int:exam_id>/invitations')
@roles_required('admin')
def send_invitation(exam_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return fail('Provide an examiner_id and starts_at in a JSON object')

    raw_id = str(data.get('examiner_id', ''))
    if not (0 < len(raw_id) <= 10 and raw_id.isascii() and raw_id.isdecimal()):
        return fail('Select a valid examiner')
    examiner_id = int(raw_id)
    if not 1 <= examiner_id <= 2147483647:
        return fail('Select a valid examiner')

    exam = Exam.query.filter_by(id=exam_id, organization_id=org_id()).with_for_update().first()
    if exam is None:
        return fail('Exam not found', 404)
    if exam.status != 'draft' or exam.examiner_id is not None:
        return fail('Invitations require an unassigned draft exam', 409)

    examiner = in_org(User, examiner_id)
    if examiner is None or examiner.role != 'examiner':
        return fail('Select a valid examiner')

    now = utcnow()
    start = iso_utc(data.get('starts_at'))
    if start is None or start <= now:
        return fail('Choose a future start time with a timezone')
    try:
        end = start + timedelta(minutes=exam.duration_minutes)
    except OverflowError:
        return fail('Exam end time is out of range')

    window = Availability.query.filter(
        Availability.examiner_id == examiner_id,
        Availability.starts_at <= start,
        Availability.ends_at >= end,
    ).first()
    if window is None:
        return fail('Examiner availability must cover the full exam', 409)
    if examiner_has_conflict(examiner_id, start, end):
        return fail('Examiner already has an overlapping assignment', 409)

    pending = ExamInvitation.query.filter_by(
        exam_id=exam.id, examiner_id=examiner_id, status='PENDING'
    ).first()
    if pending is not None:
        if pending.expires_at > now:
            return fail('A pending invitation already exists for this examiner and exam', 409)
        pending.status = 'EXPIRED'
        db.session.flush()

    invitation = ExamInvitation(
        exam_id=exam.id, examiner_id=examiner_id, invited_by=current_user().id,
        starts_at=start, ends_at=end, expires_at=start, status='PENDING',
    )
    db.session.add(invitation)
    db.session.flush()  # The new invitation ID is needed by its notification.
    db.session.add(Notification(
        recipient_id=examiner_id, invitation_id=invitation.id,
        kind='INVITATION_RECEIVED', title='New exam invitation',
        body=f'You have been invited to examine {exam.title}. Open Invitations to respond.',
    ))
    db.session.commit()
    return jsonify(
        id=invitation.id, exam_id=invitation.exam_id, examiner_id=invitation.examiner_id,
        status=invitation.status, starts_at=invitation.starts_at.isoformat() + 'Z',
        ends_at=invitation.ends_at.isoformat() + 'Z',
        expires_at=invitation.expires_at.isoformat() + 'Z',
    ), 201


@api.get('/invitations')
@roles_required('examiner', 'admin')
def list_invitations():
    user = current_user()
    query = db.session.query(ExamInvitation, Exam.title, User.name).join(
        Exam, Exam.id == ExamInvitation.exam_id
    ).join(User, User.id == ExamInvitation.examiner_id)
    query = query.filter(Exam.organization_id == user.organization_id)
    if user.role == 'examiner':
        query = query.filter(ExamInvitation.examiner_id == user.id)
    now = utcnow()
    result = []
    for invite, title, examiner in query.order_by(ExamInvitation.id.desc()):
        status = invite.status
        if status == 'PENDING' and invite.expires_at <= now:
            status = 'EXPIRED'
        result.append({
            'id': invite.id, 'exam_id': invite.exam_id, 'exam': title,
            'examiner_id': invite.examiner_id, 'examiner': examiner, 'status': status,
            'starts_at': invite.starts_at.isoformat() + 'Z',
            'ends_at': invite.ends_at.isoformat() + 'Z',
            'expires_at': invite.expires_at.isoformat() + 'Z',
            'responded_at': invite.responded_at.isoformat() + 'Z' if invite.responded_at else None,
        })
    return jsonify(result)


@api.post('/invitations/<int:invitation_id>/response')
@roles_required('examiner')
def respond_to_invitation(invitation_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get('decision') not in ('accept', 'decline'):
        return fail('Choose accept or decline')

    examiner_id = current_user().id
    owned = ExamInvitation.query.filter_by(id=invitation_id, examiner_id=examiner_id)
    target = owned.with_entities(ExamInvitation.exam_id).first()
    if target is None:
        return fail('Invitation not found', 404)

    # Exam lock serializes competing responses; examiner lock serializes bookings
    # across different exams. Read the invitation state after acquiring both.
    exam = Exam.query.filter_by(id=target.exam_id).with_for_update().one()
    User.query.filter_by(id=examiner_id).with_for_update().one()
    invite = owned.populate_existing().with_for_update().one()
    decision = 'ACCEPTED' if data['decision'] == 'accept' else 'DECLINED'
    if invite.status == decision:
        return jsonify(id=invite.id, status=invite.status)
    if invite.status != 'PENDING':
        return fail('Invitation is already ' + invite.status.lower(), 409)

    now = utcnow()
    if invite.expires_at <= now:
        invite.status = 'EXPIRED'
        db.session.commit()
        return fail('Invitation has expired', 409)

    if decision == 'ACCEPTED':
        if exam.status != 'draft' or exam.examiner_id is not None:
            return fail('Exam is no longer an unassigned draft', 409)
        window = Availability.query.filter(
            Availability.examiner_id == examiner_id,
            Availability.starts_at <= invite.starts_at,
            Availability.ends_at >= invite.ends_at,
        ).first()
        if window is None:
            return fail('Your availability no longer covers the exam', 409)
        if examiner_has_conflict(examiner_id, invite.starts_at, invite.ends_at):
            return fail('You already have an overlapping assignment', 409)
        exam.examiner_id = examiner_id
        others = ExamInvitation.query.filter(
            ExamInvitation.exam_id == exam.id, ExamInvitation.id != invite.id,
            ExamInvitation.status == 'PENDING',
        )
        others.filter(ExamInvitation.expires_at <= now).update({'status': 'EXPIRED'})
        others.filter(ExamInvitation.expires_at > now).update({'status': 'CANCELLED'})

    invite.status = decision
    invite.responded_at = now
    db.session.add(Notification(
        recipient_id=invite.invited_by, invitation_id=invite.id,
        kind='INVITATION_' + decision, title='Examiner response',
        body=f'{current_user().name} {decision.lower()} the invitation for {exam.title}.',
    ))
    db.session.commit()
    return jsonify(id=invite.id, status=invite.status)


@api.get('/notifications')
@roles_required('admin', 'examiner')
def list_notifications():
    inbox = Notification.query.filter_by(recipient_id=current_user().id)
    page = inbox
    before_id = request.args.get('before_id')
    if before_id is not None:
        cursor = request.args.get('before_id', type=int)
        if cursor is None or not 1 <= cursor <= 2147483647:
            return fail('Invalid notification cursor')
        page = page.filter(Notification.id < cursor)

    page_size = 30
    rows = page.order_by(Notification.id.desc()).limit(page_size + 1).all()
    return jsonify(
        items=[row.to_dict() for row in rows[:page_size]],
        unread_count=inbox.filter_by(is_read=False).count(),
        next_before_id=rows[page_size - 1].id if len(rows) > page_size else None,
    )


@api.patch('/notifications/<int:notification_id>/read')
@roles_required('admin', 'examiner')
def read_notification(notification_id):
    note = Notification.query.filter_by(
        id=notification_id, recipient_id=current_user().id
    ).first()
    if note is None:
        return fail('Notification not found', 404)
    if not note.is_read:
        note.is_read = True
        db.session.commit()
    return jsonify(note.to_dict())


PDF_BYTE_LIMIT = 20 * 1024 * 1024


def storage_connection():
    project = urlsplit(os.environ.get('SUPABASE_URL', ''))
    secret = os.environ.get('SUPABASE_SECRET_KEY', '')
    if project.scheme != 'https' or not project.hostname or not secret.startswith('sb_secret_'):
        raise RuntimeError('Private storage configuration missing')
    return HTTPSConnection(project.hostname, timeout=60), secret


def store_source_pdf(key, contents):
    connection, secret = storage_connection()
    try:
        connection.request('POST', '/storage/v1/object/exam-source-pdfs/' + key, body=contents,
                           headers={'apikey': secret, 'Content-Type': 'application/pdf',
                                    'x-upsert': 'true'})
        response = connection.getresponse()
        if not 200 <= response.status < 300:
            raise RuntimeError('Private storage rejected upload')
    finally:
        connection.close()


def source_summary(doc):
    from .retention import expires_at
    return {'id': doc.id, 'exam_id': doc.exam_id, 'filename': doc.original_filename,
            'status': doc.status, 'page_count': doc.page_count,
            'expires_at': expires_at(doc).isoformat() + 'Z'}


@api.route('/exams/<int:exam_id>/sources', methods=['GET', 'POST'])
@roles_required('examiner', 'individual')
def exam_sources(exam_id):
    owner = current_user().id
    assigned = Exam.query.filter_by(id=exam_id, examiner_id=owner)
    if assigned.first() is None:
        return fail('Assigned exam not found', 404)
    if request.method == 'GET':
        from .retention import purge_expired_sources
        purge_expired_sources(limit=20)  # lazy clean-up, in case the scheduled job has not run
        docs = SourceDocument.query.filter_by(exam_id=exam_id).order_by(SourceDocument.id.desc())
        return jsonify([source_summary(doc) for doc in docs])

    # Allow room for the multipart form headers in addition to the PDF bytes.
    request.max_content_length = PDF_BYTE_LIMIT + 1024 * 1024
    if request.mimetype != 'multipart/form-data':
        return fail('Use a multipart form with a PDF in the file field', 415)
    upload = request.files.get('file')
    if upload is None:
        return fail('Select a PDF')
    name = PureWindowsPath(upload.filename or '').name
    if not name.lower().endswith('.pdf') or len(name) > 255:
        return fail('Select a PDF with a filename of at most 255 characters', 415)
    contents = upload.stream.read(PDF_BYTE_LIMIT + 1)
    if len(contents) > PDF_BYTE_LIMIT:
        return fail('PDF exceeds the 20 MB limit', 413)
    if not contents.startswith(b'%PDF-'):
        return fail('Invalid PDF file', 415)
    try:
        reader = PdfReader(BytesIO(contents))
        if reader.is_encrypted:
            return fail('Upload an unlocked PDF')
        pages = len(reader.pages)
    except Exception:
        return fail('Could not read this PDF', 422)
    if not pages:
        return fail('PDF has no pages', 422)

    if SourceDocument.query.filter_by(exam_id=exam_id).count() >= MAX_SOURCES_PER_EXAM:
        return fail(f'An exam can have at most {MAX_SOURCES_PER_EXAM} PDFs', 409)

    # Serialize same-exam uploads and recheck assignment before saving.
    if assigned.with_for_update().first() is None:
        return fail('Assigned exam not found', 404)
    digest = hashlib.sha256(contents).hexdigest()
    key = f'exams/{exam_id}/{digest}.pdf'
    existing = SourceDocument.query.filter_by(storage_key=key).first()
    if existing:
        return jsonify(source_summary(existing)), 200

    doc = SourceDocument(exam_id=exam_id, uploaded_by=owner, original_filename=name,
                         storage_key=key, sha256=digest, page_count=pages, status='UPLOADED')
    db.session.add(doc)
    db.session.flush()
    try:
        store_source_pdf(key, contents)
    except (RuntimeError, OSError, HTTPException, ValueError):
        db.session.rollback()
        return fail('Could not save PDF to private storage. Check backend storage settings.', 502)
    db.session.commit()
    return jsonify(source_summary(doc)), 201


def page_chunks(text, source_id, page_number):
    """Split one page into word windows and retain its citation metadata."""
    words = text.split()
    window = 180
    overlap = 30
    chunks = []
    for start in range(0, len(words), window - overlap):
        end = min(start + window, len(words))
        chunks.append({
            'source_id': source_id,
            'page': page_number,
            'number': len(chunks) + 1,
            'text': ' '.join(words[start:end]),
        })
        if end == len(words):
            break
    return chunks


def matching_passages(reader, source_id, terms):
    """Return five passages containing every requested keyword in this source."""
    def matches():
        for page_number, page in enumerate(reader.pages, start=1):
            for chunk in page_chunks(page.extract_text() or '', source_id, page_number):
                counts = Counter(re.findall(r'\w+', chunk['text'].casefold()))
                if terms.issubset(counts):
                    yield sum(counts[word] for word in terms), chunk

    ranked = nlargest(5, matches(), key=lambda item: item[0])
    return [chunk for _, chunk in ranked]


def gemini_failure(response):
    status = response.status
    try:
        payload = json.loads(response.read(16384))
        error = payload.get('error', {})
        reasons = {d.get('reason') for d in error.get('details', []) if isinstance(d, dict)}
    except (ValueError, AttributeError, TypeError):
        reasons = set()
    if 'API_KEY_INVALID' in reasons:
        detail = 'API key rejected. Update GEMINI_API_KEY and restart Flask.'
    else:
        detail = {
            400: 'Request rejected. Check model configuration and project eligibility.',
            401: 'Authentication failed. Check the backend API key.',
            403: 'Access denied. Check the API key restrictions and project permissions.',
            404: 'Model unavailable for this project. Check GEMINI_MODEL in the backend.',
            429: 'Rate or quota limit reached. Check the project quota before retrying.',
        }.get(status, 'Provider temporarily unavailable. Try again later.' if status >= 500
              else 'Provider rejected this request.')
    return fail(f'Gemini HTTP {status}: {detail}', 429 if status == 429 else 502)


def gemini_drafts(source_id, passages):
    if not passages:
        return jsonify(questions=[])
    key = os.environ.get('GEMINI_API_KEY')
    if not key:
        return fail('Configure GEMINI_API_KEY on the backend', 503)
    system, evidence = build_generation_messages(source_id, passages)
    body = {
        'systemInstruction': {'parts': [{'text': system['content'] +
            ' Choose a quote that directly answers the question and use it verbatim as the answer.'}]},
        'contents': [{'role': 'user', 'parts': [{'text': evidence['content']}]}],
        'generationConfig': {'responseMimeType': 'application/json', 'temperature': 0.2},
    }
    connection = HTTPSConnection('generativelanguage.googleapis.com', timeout=60)
    try:
        model = os.environ.get('GEMINI_MODEL', 'gemini-3.5-flash-lite').strip()
        if not re.fullmatch(r'[A-Za-z0-9._-]+', model):
            return fail('Invalid backend GEMINI_MODEL name', 503)
        connection.request('POST', f'/v1beta/models/{model}:generateContent',
                           body=json.dumps(body).encode(), headers={
                               'Content-Type': 'application/json', 'x-goog-api-key': key})
        response = connection.getresponse()
        if response.status != 200:
            return gemini_failure(response)
        candidate = json.loads(response.read())['candidates'][0]
        if candidate.get('finishReason') != 'STOP':
            return fail('Gemini could not complete a draft for these passages.', 422)
        raw = ''.join(part['text'] for part in candidate['content']['parts']
                      if 'text' in part and not part.get('thought'))
        drafts = validate_drafts(json.loads(raw), source_id, passages)
        for draft in drafts:
            draft['answer'] = draft['quote']
        result = jsonify(questions=drafts)
        result.cache_control.no_store = True
        return result
    except (OSError, HTTPException):
        return fail('Could not reach Gemini. Try again later.', 503)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return fail('Could not verify the generated citations. Try another topic.', 422)
    finally:
        connection.close()


@api.post('/exams/<int:exam_id>/sources/<int:source_id>/drafts', defaults={'page_number': None})
@api.get('/exams/<int:exam_id>/sources/<int:source_id>/search', defaults={'page_number': None})
@api.get('/exams/<int:exam_id>/sources/<int:source_id>/pages/<int:page_number>')
@roles_required('examiner', 'individual')
def source_page(exam_id, source_id, page_number):
    examiner_id = current_user().id
    doc = (SourceDocument.query.join(Exam, Exam.id == SourceDocument.exam_id)
           .filter(SourceDocument.id == source_id, Exam.id == exam_id,
                   Exam.examiner_id == examiner_id, SourceDocument.uploaded_by == examiner_id)
           .first())
    if doc is None:
        return fail('Source not found for this examiner and exam', 404)
    if page_number is None:
        query = request.args.get('q', '').strip()
        if len(query) > 200:
            return fail('Use a search of 200 characters or fewer')
        terms = set(re.findall(r'\w+', query.casefold()))
        if not terms:
            return fail('Enter one or more keywords')
    elif not 1 <= page_number <= doc.page_count:
        return fail('Page outside the PDF', 404)

    try:
        connection, secret = storage_connection()
        try:
            path = '/storage/v1/object/authenticated/exam-source-pdfs/' + doc.storage_key
            connection.request('GET', path, headers={'apikey': secret})
            response = connection.getresponse()
            if response.status != 200:
                return fail('Could not download the selected PDF', 502)
            contents = response.read(PDF_BYTE_LIMIT + 1)
        finally:
            connection.close()
    except (OSError, RuntimeError, HTTPException, ValueError):
        return fail('Private storage is unavailable', 502)
    if len(contents) > PDF_BYTE_LIMIT or hashlib.sha256(contents).hexdigest() != doc.sha256:
        return fail('Stored PDF does not match the uploaded source', 502)
    try:
        reader = PdfReader(BytesIO(contents))
        if page_number is None:
            matches = matching_passages(reader, doc.id, terms)
        else:
            text = (reader.pages[page_number - 1].extract_text() or '').strip()
    except Exception:
        return fail('Could not extract text from this PDF', 422)

    if page_number is None:
        if request.method == 'POST':
            return gemini_drafts(doc.id, matches)
        result = jsonify(source_id=doc.id, matches=matches)
        result.cache_control.no_store = True
        return result
    result = jsonify(source_id=doc.id, page=page_number, text=text,
                     chunks=page_chunks(text, doc.id, page_number))
    result.cache_control.no_store = True
    return result


# --------------------------------------------------------------------------
# RAG: index uploaded PDFs, then generate a question paper from them.
# --------------------------------------------------------------------------

def owned_exam(exam_id):
    """The exam if it is assigned to the signed-in examiner, else None."""
    return Exam.query.filter_by(id=exam_id, examiner_id=current_user().id).first()


def download_source_pdf(doc):
    """Return (bytes, None) or (None, error_response) for a stored source PDF."""
    try:
        connection, secret = storage_connection()
        try:
            connection.request('GET', '/storage/v1/object/authenticated/exam-source-pdfs/' + doc.storage_key,
                               headers={'apikey': secret})
            response = connection.getresponse()
            if response.status != 200:
                return None, fail('Could not download the selected PDF', 502)
            contents = response.read(PDF_BYTE_LIMIT + 1)
        finally:
            connection.close()
    except (OSError, RuntimeError, HTTPException, ValueError):
        return None, fail('Private storage is unavailable', 502)
    if len(contents) > PDF_BYTE_LIMIT or hashlib.sha256(contents).hexdigest() != doc.sha256:
        return None, fail('Stored PDF does not match the uploaded source', 502)
    return contents, None


@api.post('/exams/<int:exam_id>/sources/<int:source_id>/index')
@roles_required('examiner', 'individual')
@rate_limit(20, 60, per_user=True)
def index_source(exam_id, source_id):
    """Chunk, embed and store a PDF so it can be searched semantically."""
    if owned_exam(exam_id) is None:
        return fail('Assigned exam not found', 404)
    doc = (SourceDocument.query.filter_by(id=source_id, exam_id=exam_id, uploaded_by=current_user().id)
           .with_for_update().first())
    if doc is None:
        return fail('Source not found for this examiner and exam', 404)
    if doc.status == 'PROCESSING':
        return fail('This PDF is already being indexed', 409)
    if doc.status == 'READY':
        return jsonify(source_summary(doc))
    doc.status = 'PROCESSING'
    db.session.commit()

    def finish(status, message=None, code=502, summary=None):
        db.session.rollback()
        doc.status = status
        db.session.commit()
        return fail(message, code) if message else jsonify(summary)

    contents, error = download_source_pdf(doc)
    if error is not None:
        db.session.rollback()
        doc.status = 'FAILED'
        db.session.commit()
        return error
    try:
        reader = PdfReader(BytesIO(contents))
        count = rag.index_document(doc, reader)
        doc.status = 'READY'
        db.session.commit()
    except rag.RagError as exc:
        return finish('FAILED', exc.message, exc.status)
    except Exception:
        return finish('FAILED', 'Could not index this PDF', 422)
    summary = source_summary(doc)
    summary['chunks'] = count
    return jsonify(summary)


@api.post('/exams/<int:exam_id>/paper/generate')
@roles_required('examiner', 'individual')
@rate_limit(10, 60, per_user=True)
def generate_paper(exam_id):
    """Draft MCQs from the selected indexed PDFs. Nothing is saved until approved."""
    exam = owned_exam(exam_id)
    if exam is None:
        return fail('Assigned exam not found', 404)
    if exam.status != 'draft':
        return fail('Only draft exams can be edited', 409)
    d = payload()
    topic = d.get('topic')
    count = d.get('count', 5)
    difficulty = d.get('difficulty', 'medium')
    raw_ids = d.get('source_ids')
    if not isinstance(topic, str) or not 2 <= len(topic.strip()) <= 300:
        return fail('Enter a topic of 2 to 300 characters')
    if type(count) is not int or not 1 <= count <= rag.MAX_QUESTIONS:
        return fail(f'Choose between 1 and {rag.MAX_QUESTIONS} questions')
    if difficulty not in ('easy', 'medium', 'hard'):
        return fail('Difficulty must be easy, medium or hard')
    if (not isinstance(raw_ids, list) or not raw_ids or len(raw_ids) > 20
            or not all(type(i) is int for i in raw_ids)):
        return fail('Select at least one PDF')
    ready = [doc.id for doc in SourceDocument.query.filter(
        SourceDocument.exam_id == exam.id, SourceDocument.id.in_(raw_ids),
        SourceDocument.status == 'READY')]
    if len(ready) != len(set(raw_ids)):
        return fail('Every selected PDF must belong to this exam and be indexed', 409)
    try:
        drafts, dropped, used = rag.generate_paper(ready, topic.strip(), count, difficulty)
    except rag.RagError as exc:
        return fail(exc.message, exc.status)
    result = jsonify(questions=drafts, dropped=dropped, passages_used=used)
    result.cache_control.no_store = True
    return result


@api.post('/exams/<int:exam_id>/questions/bulk')
@roles_required('examiner', 'individual')
def add_questions_bulk(exam_id):
    """Save reviewed drafts as normal MCQs, all or nothing."""
    exam = Exam.query.filter_by(id=exam_id, examiner_id=current_user().id).with_for_update().first()
    if exam is None:
        return fail('Assigned exam not found', 404)
    if exam.status != 'draft':
        return fail('Only draft exams can be edited', 409)
    items = payload().get('questions')
    if not isinstance(items, list) or not 1 <= len(items) <= 50:
        return fail('Provide 1 to 50 questions')
    rows = []
    for item in items:
        if not isinstance(item, dict):
            return fail('Invalid question')
        options, index = item.get('options'), item.get('correct_index')
        marks = positive_int(item.get('marks', 1))
        prompt = item.get('prompt')
        if (not isinstance(prompt, str) or not prompt.strip() or not marks
                or not isinstance(options, list) or not 2 <= len(options) <= 6
                or not all(isinstance(o, str) and o.strip() for o in options)
                or type(index) is not int or not 0 <= index < len(options)):
            return fail('Each question needs a prompt, 2 to 6 options, a valid correct option and marks')
        rows.append(Question(exam_id=exam.id, prompt=prompt.strip(),
                             options=[o.strip() for o in options], correct_index=index, marks=marks))
    db.session.add_all(rows)
    db.session.commit()
    return jsonify(created=len(rows)), 201


# --------------------------------------------------------------------------
# Student sign-up link: /join/<token>. Created after publish + slot.
# --------------------------------------------------------------------------

def exam_for_join(token):
    """(exam, None) for an open link, else (None, error_response)."""
    exam = Exam.query.filter_by(join_token=token).first() if token else None
    org = db.session.get(Organization, exam.organization_id) if exam else None
    if exam is None or not org.is_active:
        return None, fail('This link is not valid', 404)
    if exam.status != 'published':
        return None, fail('Registration for this exam is closed', 410)
    return exam, None


@api.get('/join/<token>')
@rate_limit(30, 60)
def join_info(token):
    exam, error = exam_for_join(token)
    if error is not None:
        return error
    org = db.session.get(Organization, exam.organization_id)
    return jsonify(exam={'title': exam.title, 'course': exam.course.title, 'course_code': exam.course.code},
                   college=org.to_dict())


@api.post('/join/<token>/register')
@rate_limit(10, 60)
def join_register(token):
    """New student signs up through the exam link and is enrolled in the exam's course."""
    exam, error = exam_for_join(token)
    if error is not None:
        return error
    d = payload()
    if not required(d, 'name', 'roll_no', 'email', 'password'):
        return fail('Name, roll number, email and password required')
    email = str(d['email']).strip().lower()
    password = str(d['password'])
    roll_no = clean_roll_no(d['roll_no'])
    if '@' not in email or len(password) < 8:
        return fail('Valid email and password (minimum 8 characters) required')
    if roll_no is None:
        return fail('Roll number must be 1 to 40 characters')
    if User.query.filter_by(organization_id=exam.organization_id, email=email).first():
        return fail('This email is already registered. Sign in instead.', 409)
    if User.query.filter_by(organization_id=exam.organization_id, roll_no=roll_no).first():
        return fail('This roll number is already registered', 409)
    user = User(organization_id=exam.organization_id, name=str(d['name']).strip(), email=email,
                roll_no=roll_no, role='student')
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    db.session.add(Enrollment(student_id=user.id, course_id=exam.course_id))
    db.session.commit()
    return jsonify(user=user.to_dict(), access_token=create_access_token(identity=str(user.id))), 201


@api.post('/join/<token>/enroll')
@roles_required('student')
def join_enroll(token):
    """A student who already has an account joins the exam's course via the link."""
    exam, error = exam_for_join(token)
    if error is not None:
        return error
    user = current_user()
    if user.organization_id != exam.organization_id:
        return fail('This exam belongs to a different college', 403)
    if not Enrollment.query.filter_by(student_id=user.id, course_id=exam.course_id).first():
        db.session.add(Enrollment(student_id=user.id, course_id=exam.course_id))
        db.session.commit()
    return jsonify(enrolled=True, exam={'title': exam.title, 'course': exam.course.title})


@api.post('/exams/<int:exam_id>/join-link/regenerate')
@roles_required('admin')
def regenerate_join_link(exam_id):
    """Replace the link (for example if it leaked); the old one stops working."""
    exam = Exam.query.filter_by(id=exam_id, organization_id=org_id()).with_for_update().first()
    if exam is None or exam.join_token is None:
        return fail('This exam has no link yet', 404)
    exam.join_token = secrets.token_urlsafe(18)
    db.session.commit()
    return jsonify(join_token=exam.join_token)


from . import individual  # noqa: E402,F401  (registers the /individual routes on `api`)
from . import accounts  # noqa: E402,F401  (password and Google sign-in routes)
from . import college_extras  # noqa: E402,F401  (college email verification and logo)