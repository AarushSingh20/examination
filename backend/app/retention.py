"""Automatic deletion of uploaded PDFs after RETENTION_DAYS, and shared purge helpers."""

from datetime import timedelta

from .extensions import db
from .models import SourceDocument, SourceChunk, utcnow

RETENTION_DAYS = 30


def expires_at(doc):
    return doc.created_at + timedelta(days=RETENTION_DAYS)


def delete_storage_object(key):
    """Remove one PDF from Supabase Storage. A missing object counts as deleted."""
    from .routes import storage_connection
    connection, secret = storage_connection()
    try:
        connection.request('DELETE', '/storage/v1/object/exam-source-pdfs/' + key,
                           headers={'apikey': secret})
        response = connection.getresponse()
        response.read()
        if response.status >= 300 and response.status != 404:
            raise RuntimeError(f'Storage refused delete (HTTP {response.status})')
    finally:
        connection.close()


def purge_source(doc):
    """Delete a PDF everywhere: storage object first, then its chunks and row.
    Raises if storage fails, so nothing is orphaned in the bucket."""
    delete_storage_object(doc.storage_key)
    SourceChunk.query.filter_by(source_id=doc.id).delete()
    db.session.delete(doc)


def purge_expired_sources(limit=200):
    """Delete every PDF older than RETENTION_DAYS. Returns (deleted, failed)."""
    cutoff = utcnow() - timedelta(days=RETENTION_DAYS)
    deleted = failed = 0
    for doc in SourceDocument.query.filter(SourceDocument.created_at < cutoff).limit(limit).all():
        try:
            purge_source(doc)
            db.session.commit()
            deleted += 1
        except Exception:
            db.session.rollback()
            failed += 1
    return deleted, failed


UNVERIFIED_COLLEGE_HOURS = 24


def purge_unverified_colleges():
    """Delete college registrations whose admin never confirmed the email within 24 hours."""
    from .models import Organization, User
    from .college_extras import discard_unverified
    cutoff = utcnow() - timedelta(hours=UNVERIFIED_COLLEGE_HOURS)
    removed = 0
    for org in Organization.query.filter(Organization.created_at < cutoff).all():
        users = User.query.filter_by(organization_id=org.id).all()
        if users and all(u.role == 'admin' and not u.email_verified for u in users):
            discard_unverified(org)
            removed += 1
    return removed