from datetime import datetime, timedelta, timezone
import sqlalchemy as sa
from sqlalchemy.types import TypeDecorator
from werkzeug.security import generate_password_hash, check_password_hash
from .extensions import db


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)

EMBEDDING_DIM = 768


class EmbeddingVector(TypeDecorator):
    """pgvector column on PostgreSQL; JSON list elsewhere (SQLite tests)."""

    impl = sa.JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == 'postgresql':
            from pgvector.sqlalchemy import Vector
            return dialect.type_descriptor(Vector(EMBEDDING_DIM))
        return dialect.type_descriptor(sa.JSON())


class Organization(db.Model):
    """A college / school. Every user, course and exam belongs to exactly one."""
    __tablename__ = 'organizations'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    code = db.Column(db.String(24), unique=True, nullable=False, index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    # College logo, resized to at most 256 px PNG on upload. Deferred so it is not loaded with every user.
    logo_data = db.deferred(db.Column(db.LargeBinary))
    logo_type = db.Column(db.String(30))
    logo_updated_at = db.Column(db.DateTime)

    def to_dict(self):
        return {'id': self.id, 'name': self.name, 'code': self.code,
                'has_logo': self.logo_updated_at is not None,
                'logo_version': int(self.logo_updated_at.timestamp()) if self.logo_updated_at else 0}


class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(190), nullable=False, index=True)
    roll_no = db.Column(db.String(40))
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='student', index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    # Tokens issued before this moment are rejected (set on password change/reset).
    password_changed_at = db.Column(db.DateTime)
    google_sub = db.Column(db.String(64), unique=True)
    # False for accounts created through Google until the person chooses a password themselves.
    password_set = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    # College admins must confirm their email with a code before they can sign in.
    email_verified = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    organization = db.relationship('Organization')

    __table_args__ = (
        db.UniqueConstraint('organization_id', 'email', name='uq_user_org_email'),
        db.Index('uq_user_org_roll_no', 'organization_id', 'roll_no', unique=True,
                 postgresql_where=db.text('roll_no IS NOT NULL'),
                 sqlite_where=db.text('roll_no IS NOT NULL')),
    )

    def set_password(self, value):
        self.password_hash = generate_password_hash(value)

    def verify_password(self, value):
        return check_password_hash(self.password_hash, value)

    def to_dict(self):
        return {'id': self.id, 'name': self.name, 'email': self.email, 'role': self.role,
                'roll_no': self.roll_no, 'has_password': self.password_set,
                'organization': self.organization.to_dict()}

class Course(db.Model):
    __tablename__ = 'courses'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False, index=True)
    code = db.Column(db.String(30), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=utcnow)
    __table_args__ = (db.UniqueConstraint('organization_id', 'code', name='uq_course_org_code'),)

    def to_dict(self):
        return {'id': self.id, 'code': self.code, 'title': self.title, 'description': self.description}

class Enrollment(db.Model):
    __tablename__ = 'enrollments'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('courses.id'), nullable=False)
    __table_args__ = (db.UniqueConstraint('student_id', 'course_id', name='uq_enrollment'),)

class Exam(db.Model):
    __tablename__ = 'exams'
    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey('organizations.id'), nullable=False, index=True)
    title = db.Column(db.String(180), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('courses.id'), nullable=False)
    examiner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    duration_minutes = db.Column(db.Integer, nullable=False, default=60)
    total_marks = db.Column(db.Integer, nullable=False, default=100)
    status = db.Column(db.String(20), nullable=False, default='draft')
    # Unguessable token for the student sign-up link; created once the exam is published and has a slot.
    join_token = db.Column(db.String(64), unique=True, index=True)
    created_at = db.Column(db.DateTime, default=utcnow)
    course = db.relationship('Course')
    examiner = db.relationship('User')

    def to_dict(self):
        return {'id': self.id, 'title': self.title, 'course_id': self.course_id,
                'course': self.course.title, 'examiner_id': self.examiner_id,
                'examiner': self.examiner.name if self.examiner else None, 'duration_minutes': self.duration_minutes,
                'total_marks': self.total_marks, 'status': self.status}

class Availability(db.Model):
    __tablename__ = 'examiner_availability'
    id = db.Column(db.Integer, primary_key=True)
    examiner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    starts_at = db.Column(db.DateTime, nullable=False)
    ends_at = db.Column(db.DateTime, nullable=False)
    examiner = db.relationship('User')

    def to_dict(self):
        return {'id': self.id, 'examiner_id': self.examiner_id, 'starts_at': self.starts_at.isoformat()+'Z', 'ends_at': self.ends_at.isoformat()+'Z'}

class ExamSlot(db.Model):
    __tablename__ = 'exam_slots'
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('exams.id'), nullable=False)
    starts_at = db.Column(db.DateTime, nullable=False)
    capacity = db.Column(db.Integer, nullable=False, default=30)
    exam = db.relationship('Exam')

    def to_dict(self):
        booked = db.session.query(Booking).filter_by(slot_id=self.id).count()
        return {'id': self.id, 'exam_id': self.exam_id, 'exam': self.exam.title,
                'starts_at': self.starts_at.isoformat()+'Z', 'capacity': self.capacity,
                'booked': booked, 'available': max(0, self.capacity-booked)}

class Booking(db.Model):
    __tablename__ = 'bookings'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    slot_id = db.Column(db.Integer, db.ForeignKey('exam_slots.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)
    slot = db.relationship('ExamSlot')
    student = db.relationship('User')
    __table_args__ = (db.UniqueConstraint('student_id', 'slot_id', name='uq_student_slot'),)

    def to_dict(self):
        return {'id': self.id, 'slot_id': self.slot_id, 'exam_id': self.slot.exam_id,
                'exam': self.slot.exam.title, 'student': self.student.name,
                'starts_at': self.slot.starts_at.isoformat()+'Z',
                'ends_at': (self.slot.starts_at + timedelta(minutes=self.slot.exam.duration_minutes)).isoformat()+'Z',
                'duration_minutes': self.slot.exam.duration_minutes}

class Question(db.Model):
    __tablename__ = 'questions'
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('exams.id'), nullable=False)
    prompt = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=False)
    correct_index = db.Column(db.Integer, nullable=False)
    marks = db.Column(db.Integer, nullable=False, default=1)

    def to_dict(self, include_answer=False):
        result = {'id': self.id, 'exam_id': self.exam_id, 'prompt': self.prompt,
                  'options': self.options, 'marks': self.marks}
        if include_answer:
            result['correct_index'] = self.correct_index
        return result

class Submission(db.Model):
    __tablename__ = 'submissions'
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('bookings.id'), nullable=False, unique=True)
    answers = db.Column(db.JSON, nullable=False)
    score = db.Column(db.Integer, nullable=False)
    max_score = db.Column(db.Integer, nullable=False)
    submitted_at = db.Column(db.DateTime, default=utcnow)
    # How many times the student left the exam tab/window (reported by the browser, advisory only).
    tab_switches = db.Column(db.Integer, nullable=False, default=0, server_default='0')
    booking = db.relationship('Booking')

    def to_dict(self):
        return {'id': self.id, 'booking_id': self.booking_id, 'exam': self.booking.slot.exam.title,
                'score': self.score, 'max_score': self.max_score,
                'submitted_at': self.submitted_at.isoformat()+'Z'}


class ExamInvitation(db.Model):
    """A request to staff an exam during a proposed UTC time window."""

    __tablename__ = 'exam_invitations'

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('exams.id'), nullable=False)
    examiner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    invited_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    starts_at = db.Column(db.DateTime, nullable=False)
    ends_at = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(16), nullable=False, default='PENDING')
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)
    responded_at = db.Column(db.DateTime)

    __table_args__ = (
        db.CheckConstraint('ends_at > starts_at', name='ck_exam_invitation_window'),
        db.CheckConstraint(
            "status IN ('PENDING', 'ACCEPTED', 'DECLINED', 'EXPIRED', 'CANCELLED')",
            name='ck_exam_invitation_status',
        ),
        db.Index(
            'uq_exam_invitation_pending', 'exam_id', 'examiner_id', unique=True,
            postgresql_where=db.text("status = 'PENDING'"),
            sqlite_where=db.text("status = 'PENDING'"),
        ),
        db.Index(
            'uq_exam_invitation_accepted', 'exam_id', unique=True,
            postgresql_where=db.text("status = 'ACCEPTED'"),
            sqlite_where=db.text("status = 'ACCEPTED'"),
        ),
    )


class Notification(db.Model):
    __tablename__ = 'notifications'

    id = db.Column(db.Integer, primary_key=True)
    recipient_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    kind = db.Column(db.String(48), nullable=False)
    invitation_id = db.Column(db.Integer, db.ForeignKey('exam_invitations.id'))
    title = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (
        db.Index('ix_notifications_recipient_created', 'recipient_id', 'created_at'),
        db.UniqueConstraint(
            'recipient_id', 'invitation_id', 'kind', name='uq_notification_invite_event'
        ),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'kind': self.kind,
            'invitation_id': self.invitation_id,
            'title': self.title,
            'body': self.body,
            'is_read': self.is_read,
            'created_at': self.created_at.isoformat() + 'Z',
        }


class SourceDocument(db.Model):
    """An uploaded PDF belonging to one exam; selection is per generation request."""

    __tablename__ = 'source_documents'

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('exams.id'), nullable=False, index=True)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    storage_key = db.Column(db.String(512), nullable=False, unique=True)
    sha256 = db.Column(db.String(64), nullable=False)
    status = db.Column(db.String(16), nullable=False, default='UPLOADED')
    page_count = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (
        db.CheckConstraint(
            "status IN ('UPLOADED', 'PROCESSING', 'READY', 'FAILED')",
            name='ck_source_document_status',
        ),
        db.CheckConstraint('page_count IS NULL OR page_count > 0',
                           name='ck_source_document_page_count'),
    )


class SourceChunk(db.Model):
    """A page-aware text chunk of a source PDF with its embedding (RAG index)."""

    __tablename__ = 'source_chunks'

    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(db.Integer, db.ForeignKey('source_documents.id', ondelete='CASCADE'),
                          nullable=False, index=True)
    page = db.Column(db.Integer, nullable=False)
    number = db.Column(db.Integer, nullable=False)  # chunk number within the page
    text = db.Column(db.Text, nullable=False)
    embedding = db.Column(EmbeddingVector, nullable=False)

    __table_args__ = (
        db.UniqueConstraint('source_id', 'page', 'number', name='uq_source_chunk_position'),
    )


class SelfAttempt(db.Model):
    """One run of a personal (individual) exam. The clock starts when it is created."""
    __tablename__ = 'self_attempts'
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('exams.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    started_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)
    submitted_at = db.Column(db.DateTime)
    answers = db.Column(db.JSON)
    score = db.Column(db.Integer)
    max_score = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(12), nullable=False, default='IN_PROGRESS')  # IN_PROGRESS | SUBMITTED | EXPIRED
    exam = db.relationship('Exam')

    def to_dict(self):
        return {'id': self.id, 'exam_id': self.exam_id, 'exam': self.exam.title, 'status': self.status,
                'started_at': self.started_at.isoformat() + 'Z', 'expires_at': self.expires_at.isoformat() + 'Z',
                'submitted_at': self.submitted_at.isoformat() + 'Z' if self.submitted_at else None,
                'score': self.score, 'max_score': self.max_score}


class PasswordReset(db.Model):
    """One-time password reset link. Only a SHA-256 of the token is stored."""
    __tablename__ = 'password_resets'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    used_at = db.Column(db.DateTime)
    # 'reset' = password reset link, 'delete' = account deletion confirmation link
    # 'verify' = 6-digit email verification code for a new college admin
    purpose = db.Column(db.String(16), nullable=False, default='reset', server_default='reset')
    attempts = db.Column(db.Integer, nullable=False, default=0, server_default='0')
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    user = db.relationship('User')