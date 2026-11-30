"""Tiny in-memory sliding-window rate limiter (per process; use Redis for multi-worker deploys)."""

import time
from collections import defaultdict, deque
from functools import wraps
from threading import Lock
from flask import current_app, jsonify, request

_hits = defaultdict(deque)
_lock = Lock()


def rate_limit(limit, seconds, per_user=False):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_app.config.get('RATELIMIT_ENABLED', not current_app.config.get('TESTING')):
                return fn(*args, **kwargs)
            who = request.remote_addr or 'unknown'
            if per_user:
                try:
                    from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity
                    verify_jwt_in_request()
                    who = 'u' + str(get_jwt_identity())
                except Exception:
                    pass
            key, now = (fn.__name__, who), time.monotonic()
            with _lock:
                window = _hits[key]
                while window and now - window[0] > seconds:
                    window.popleft()
                if len(window) >= limit:
                    retry = max(1, int(seconds - (now - window[0])))
                    response = jsonify(error='Too many requests. Try again shortly.')
                    response.status_code = 429
                    response.headers['Retry-After'] = str(retry)
                    return response
                window.append(now)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


# Failed sign-ins per account: slows password guessing that is spread over many IP addresses.
_fails = defaultdict(deque)
FAIL_LIMIT, FAIL_WINDOW = 8, 15 * 60


def locked_out(key):
    if current_app.config.get('TESTING') and not current_app.config.get('RATELIMIT_ENABLED'):
        return False
    now = time.monotonic()
    with _lock:
        window = _fails[key]
        while window and now - window[0] > FAIL_WINDOW:
            window.popleft()
        return len(window) >= FAIL_LIMIT


def record_failure(key):
    with _lock:
        _fails[key].append(time.monotonic())


def clear_failures(key):
    with _lock:
        _fails.pop(key, None)


def allow(key, limit, seconds):
    """True if `key` has made fewer than `limit` calls in the last `seconds`; records the call."""
    if current_app.config.get('TESTING') and not current_app.config.get('RATELIMIT_ENABLED'):
        return True
    now = time.monotonic()
    with _lock:
        window = _hits[('allow', key)]
        while window and now - window[0] > seconds:
            window.popleft()
        if len(window) >= limit:
            return False
        window.append(now)
        return True