from datetime import timezone
from functools import wraps
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from flask import jsonify
from .models import User
from .extensions import db


def current_user():
    return db.session.get(User, int(get_jwt_identity()))


def roles_required(*allowed):
    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user or user.role not in allowed or not user.organization.is_active:
                return jsonify(error='Access denied'), 403
            changed = user.password_changed_at
            if changed and get_jwt().get('iat', 0) < int(changed.replace(tzinfo=timezone.utc).timestamp()):
                return jsonify(error='Your password was changed. Please sign in again.'), 401
            return fn(*args, **kwargs)
        return wrapper
    return decorator