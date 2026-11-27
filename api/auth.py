import json
from datetime import datetime, timedelta, timezone as dt_timezone
from functools import wraps

import jwt
from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

User = get_user_model()

JWT_ALGORITHM = 'HS256'
ACCESS_TOKEN_LIFETIME = timedelta(hours=12)
REFRESH_TOKEN_LIFETIME = timedelta(days=14)


def _get_secret():
    return settings.SECRET_KEY


def create_access_token(user):
    now = datetime.now(dt_timezone.utc)
    payload = {
        'user_id': user.id,
        'username': user.username,
        'role': user.role,
        'type': 'access',
        'iat': now,
        'exp': now + ACCESS_TOKEN_LIFETIME,
    }
    return jwt.encode(payload, _get_secret(), algorithm=JWT_ALGORITHM)


def create_refresh_token(user):
    now = datetime.now(dt_timezone.utc)
    payload = {
        'user_id': user.id,
        'type': 'refresh',
        'iat': now,
        'exp': now + REFRESH_TOKEN_LIFETIME,
    }
    return jwt.encode(payload, _get_secret(), algorithm=JWT_ALGORITHM)


def decode_token(token, expected_type='access'):
    payload = jwt.decode(token, _get_secret(), algorithms=[JWT_ALGORITHM])
    if payload.get('type') != expected_type:
        raise jwt.InvalidTokenError('Invalid token type.')
    return payload


def json_error(message, status=400, code=None, details=None):
    body = {'success': False, 'error': message}
    if code:
        body['code'] = code
    if details is not None:
        body['details'] = details
    return JsonResponse(body, status=status)


def json_success(data=None, message=None, status=200):
    body = {'success': True}
    if message:
        body['message'] = message
    if data is not None:
        body['data'] = data
    return JsonResponse(body, status=status)


def parse_json_body(request):
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def _extract_token(request):
    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        return auth_header[7:].strip()
    return request.GET.get('token', '').strip() or None


def api_auth_required(view_func):
    @csrf_exempt
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        token = _extract_token(request)
        if not token:
            return json_error('Authentication credentials were not provided.', status=401, code='auth_required')

        try:
            payload = decode_token(token, expected_type='access')
        except jwt.ExpiredSignatureError:
            return json_error('Session expired. Please log in again.', status=401, code='token_expired')
        except jwt.InvalidTokenError:
            return json_error('Invalid authentication token.', status=401, code='invalid_token')

        user = User.objects.filter(id=payload.get('user_id')).first()
        if user is None or not user.is_active:
            return json_error('User account is inactive or does not exist.', status=401, code='user_not_found')

        user.last_seen = timezone.now()
        user.save(update_fields=['last_seen'])
        request.user = user
        return view_func(request, *args, **kwargs)

    return wrapper


def api_role_required(*roles):
    """Restrict an API endpoint to users matching any of the given roles ('student', 'teacher', 'principal')."""
    def decorator(view_func):
        @api_auth_required
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            user = request.user
            allowed = False
            if 'principal' in roles and user.is_principal_role:
                allowed = True
            if 'teacher' in roles and (user.is_teacher_role or user.is_superuser):
                allowed = True
            if 'student' in roles and (user.is_student_role or user.is_superuser):
                allowed = True
            if not allowed:
                return json_error('You do not have permission to perform this action.', status=403, code='forbidden')
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator

