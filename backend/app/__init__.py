import os
from flask import Flask, jsonify
from sqlalchemy.exc import IntegrityError
from .extensions import db, jwt, migrate, cors
from config import Config

def create_app(config_override=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config_override:
        app.config.update(config_override)
    secret = app.config.get('JWT_SECRET_KEY')
    if not app.config.get('TESTING') and (not secret or secret.startswith('replace-with')):
        raise RuntimeError('Set a real JWT_SECRET_KEY in backend/.env '
                           '(e.g. python -c "import secrets; print(secrets.token_urlsafe(48))")')
    # Reject oversized request bodies before they are buffered (PDF limit + form overhead).
    app.config.setdefault('MAX_CONTENT_LENGTH', 21 * 1024 * 1024)
    dsn = os.environ.get('SENTRY_DSN')
    if dsn and not app.config.get('TESTING'):
        try:
            import sentry_sdk
            sentry_sdk.init(dsn=dsn, send_default_pii=False,
                            traces_sample_rate=float(os.environ.get('SENTRY_TRACES', '0')))
        except ImportError:
            app.logger.warning('SENTRY_DSN is set but sentry-sdk is not installed')
    # The SSL context from config.py only fits PostgreSQL; SQLite (tests) must not receive it.
    engine_options = dict(app.config.get('SQLALCHEMY_ENGINE_OPTIONS') or {})
    if not str(app.config.get('SQLALCHEMY_DATABASE_URI') or '').startswith('postgresql'):
        engine_options.pop('connect_args', None)
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = engine_options
    db.init_app(app)
    jwt.init_app(app)
    migrate.init_app(app, db)
    cors.init_app(app, resources={r'/api/*': {'origins': app.config['FRONTEND_ORIGIN']}})
    from . import models  # register models
    from .routes import api
    app.register_blueprint(api, url_prefix='/api')

    @app.errorhandler(IntegrityError)
    def integrity_error(exc):
        db.session.rollback()
        return jsonify(error='Record conflicts with an existing entry'), 409

    @app.after_request
    def security_headers(response):
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'DENY')
        response.headers.setdefault('Referrer-Policy', 'no-referrer')
        response.headers.setdefault('Cache-Control', 'no-store')
        return response

    @app.cli.command('purge-expired')
    def purge_expired_command():
        """Delete uploaded PDFs older than 30 days (storage + database). Run daily."""
        from .retention import purge_expired_sources, RETENTION_DAYS
        deleted, failed = purge_expired_sources(limit=100000)
        print(f'Deleted {deleted} PDF(s) older than {RETENTION_DAYS} days; {failed} failed.')
        from .retention import purge_unverified_colleges
        print(f'Removed {purge_unverified_colleges()} college registration(s) never verified within 24 hours.')

    @app.get('/api/health')
    def health():
        return jsonify(status='ok', application='examination')
    return app