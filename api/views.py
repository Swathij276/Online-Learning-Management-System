import os
from datetime import date, timedelta

import jwt
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.csrf import csrf_exempt

from courses.models import (
    Course,
    CourseQuiz,
    CourseResource,
    Enrollment,
    QuizQuestion,
    QuizResult,
    Topic,
    Unit,
)
from progress.models import ChatMessage, Complaint, DailyProgress, StudentDoubt
from progress.views import (
    ALLOWED_ATTACHMENT_EXTENSIONS,
    MAX_UPLOAD_SIZE,
    can_chat,
    get_chat_contacts,
    handle_ai_ask,
    handle_ai_conversation_detail,
    handle_ai_conversations,
)
from report.views import download_csv_report, download_pdf_report

from .auth import (
    api_auth_required,
    api_role_required,
    create_access_token,
    create_refresh_token,
    decode_token,
    json_error,
    json_success,
    parse_json_body,
)
from .serializers import (
    serialize_chat_message,
    serialize_complaint,
    serialize_course,
    serialize_course_resource,
    serialize_daily_progress,
    serialize_quiz,
    serialize_quiz_question,
    serialize_quiz_result,
    serialize_student_doubt,
    serialize_topic,
    serialize_user,
)

User = get_user_model()


# ==============================
# AUTHENTICATION & PROFILE
# ==============================
@csrf_exempt
def api_login(request):
    if request.method != 'POST':
        return json_error('Method not allowed.', status=405)

    body = parse_json_body(request)
    if body is None:
        return json_error('Invalid JSON request body.', status=400)

    identifier = (body.get('username') or body.get('email') or '').strip()
    password = body.get('password') or ''

    if not identifier or not password:
        return json_error('Please enter both username/email and password.', status=400)

    try:
        existing = None
        if '@' in identifier:
            existing = User.objects.filter(email__iexact=identifier).first()
        if existing is None:
            existing = User.objects.filter(username=identifier).first()

        if existing is None:
            return json_error(
                'User does not exist. Please contact your administrator.',
                status=401,
                code='user_not_found',
            )

        user = authenticate(request, username=existing.username, password=password)
        if user is None:
            if not existing.is_active:
                return json_error('This account is disabled.', status=403, code='account_disabled')
            return json_error(
                'Incorrect password. Please try again.',
                status=401,
                code='incorrect_password',
            )
    except DatabaseError:
        return json_error(
            'Unable to process your login right now. Please try again later.',
            status=503,
            code='service_unavailable',
        )

    return json_success(
        data={
            'access_token': create_access_token(user),
            'refresh_token': create_refresh_token(user),
            'user': serialize_user(user),
        },
        message=f'Welcome back, {user.username}!',
    )


@csrf_exempt
def api_refresh(request):
    if request.method != 'POST':
        return json_error('Method not allowed.', status=405)

    body = parse_json_body(request)
    if body is None:
        return json_error('Invalid JSON request body.', status=400)

    refresh_token = (body.get('refresh_token') or '').strip()
    if not refresh_token:
        return json_error('Refresh token is required.', status=400)

    try:
        payload = decode_token(refresh_token, expected_type='refresh')
    except jwt.ExpiredSignatureError:
        return json_error('Refresh token expired. Please log in again.', status=401, code='refresh_expired')
    except jwt.InvalidTokenError:
        return json_error('Invalid refresh token.', status=401, code='invalid_refresh')

    user = User.objects.filter(id=payload.get('user_id')).first()
    if user is None or not user.is_active:
        return json_error('User account not found or inactive.', status=401)

    return json_success(
        data={
            'access_token': create_access_token(user),
            'refresh_token': create_refresh_token(user),
            'user': serialize_user(user),
        }
    )


@api_auth_required
def api_logout(request):
    if request.method != 'POST':
        return json_error('Method not allowed.', status=405)
    return json_success(message='Logged out successfully.')


@api_auth_required
def api_profile(request):
    user = request.user
    if request.method == 'GET':
        return json_success(data={'user': serialize_user(user)})

    if request.method in ('PATCH', 'PUT'):
        body = parse_json_body(request)
        if body is None:
            return json_error('Invalid JSON request body.', status=400)

        if 'first_name' in body:
            user.first_name = str(body['first_name']).strip()
        if 'last_name' in body:
            user.last_name = str(body['last_name']).strip()
        if 'email' in body:
            email = str(body['email']).strip()
            if email and User.objects.filter(email__iexact=email).exclude(id=user.id).exists():
                return json_error('Email address is already in use.', status=400)
            user.email = email

        user.save()
        return json_success(data={'user': serialize_user(user)}, message='Profile updated successfully.')

    return json_error('Method not allowed.', status=405)


@api_auth_required
def api_change_password(request):
    if request.method != 'POST':
        return json_error('Method not allowed.', status=405)

    body = parse_json_body(request)
    if body is None:
        return json_error('Invalid JSON request body.', status=400)

    current_password = body.get('current_password') or ''
    new_password = body.get('new_password') or ''

    if not current_password or not new_password:
        return json_error('Current and new passwords are required.', status=400)

    if not request.user.check_password(current_password):
        return json_error('Current password is incorrect.', status=400)

    try:
        validate_password(new_password, user=request.user)
    except ValidationError as exc:
        return json_error(' '.join(exc.messages), status=400)

    request.user.set_password(new_password)
    request.user.save()
    return json_success(message='Password changed successfully.')


# ==============================
# DASHBOARDS
# ==============================
@api_role_required('student')
def api_student_dashboard(request):
    if request.method != 'GET':
        return json_error('Method not allowed.', status=405)

    enrollments = (
        Enrollment.objects.filter(student=request.user)
        .select_related('course__teacher')
        .prefetch_related('course__units__topics')
    )
    courses = [e.course for e in enrollments]
    course_ids = [c.id for c in courses]

    course_list = [serialize_course(c, include_units=False) for c in courses]
    overall_progress = (
        round(sum(c['completion_percentage'] for c in course_list) / len(course_list), 1)
        if course_list
        else 0.0
    )

    today = date.today()
    next_week = today + timedelta(days=7)

    upcoming_topics = Topic.objects.filter(
        unit__course__id__in=course_ids,
        planned_start_date__range=[today, next_week],
    ).select_related('unit__course').order_by('planned_start_date')

    missed_topics = Topic.objects.filter(
        unit__course__id__in=course_ids,
        planned_end_date__lt=today,
        is_completed=False,
    ).select_related('unit__course').order_by('planned_end_date')

    recent_completed = Topic.objects.filter(
        unit__course__id__in=course_ids,
        is_completed=True,
    ).select_related('unit__course').order_by('-id')[:5]

    recent_logs = DailyProgress.objects.filter(
        topic__unit__course__id__in=course_ids
    ).select_related('topic__unit__course', 'teacher').order_by('-date', '-id')[:10]

    total_topics = Topic.objects.filter(unit__course__id__in=course_ids).count()
    completed_topics = Topic.objects.filter(unit__course__id__in=course_ids, is_completed=True).count()
    pending_topics = total_topics - completed_topics

    return json_success(
        data={
            'overall_progress': overall_progress,
            'total_courses': len(course_list),
            'total_topics': total_topics,
            'completed_topics': completed_topics,
            'pending_topics': pending_topics,
            'courses': course_list,
            'upcoming_topics': [serialize_topic(t) for t in upcoming_topics],
            'missed_topics': [serialize_topic(t) for t in missed_topics],
            'recently_completed_topics': [serialize_topic(t) for t in recent_completed],
            'recent_lecture_logs': [serialize_daily_progress(log, request) for log in recent_logs],
        }
    )


@api_role_required('teacher')
def api_teacher_dashboard(request):
    if request.method != 'GET':
        return json_error('Method not allowed.', status=405)

    if request.user.is_superuser or request.user.is_principal_role:
        courses = Course.objects.all().select_related('teacher').prefetch_related('units__topics')
    else:
        courses = Course.objects.filter(teacher=request.user).select_related('teacher').prefetch_related('units__topics')

    course_list = [serialize_course(c, include_units=False) for c in courses]
    course_ids = [c.id for c in courses]

    overall_progress = (
        round(sum(c['completion_percentage'] for c in course_list) / len(course_list), 1)
        if course_list
        else 0.0
    )
    total_topics = sum(c['total_topics'] for c in course_list)
    completed_topics = sum(c['completed_topics'] for c in course_list)
    pending_topics = total_topics - completed_topics
    behind_schedule_count = sum(1 for c in course_list if c['is_behind_schedule'])

    today = date.today()
    next_week = today + timedelta(days=7)

    upcoming_topics = Topic.objects.filter(
        unit__course__id__in=course_ids,
        planned_start_date__range=[today, next_week],
    ).select_related('unit__course').order_by('planned_start_date')

    missed_topics = Topic.objects.filter(
        unit__course__id__in=course_ids,
        planned_end_date__lt=today,
        is_completed=False,
    ).select_related('unit__course').order_by('planned_end_date')

    recent_logs = DailyProgress.objects.filter(
        teacher=request.user
    ).select_related('topic__unit__course', 'teacher').order_by('-date', '-id')[:10]

    return json_success(
        data={
            'overall_progress': overall_progress,
            'total_courses': len(course_list),
            'behind_schedule_count': behind_schedule_count,
            'total_topics': total_topics,
            'completed_topics': completed_topics,
            'pending_topics': pending_topics,
            'courses': course_list,
            'upcoming_topics': [serialize_topic(t) for t in upcoming_topics],
            'missed_topics': [serialize_topic(t) for t in missed_topics],
            'recent_lecture_logs': [serialize_daily_progress(log, request) for log in recent_logs],
        }
    )


# ==============================
# COURSES, UNITS & TOPICS
# ==============================
def _get_accessible_courses(user):
    if user.is_principal_role or user.is_superuser:
        return Course.objects.all().select_related('teacher').prefetch_related('units__topics')
    if user.is_teacher_role:
        return Course.objects.filter(teacher=user).select_related('teacher').prefetch_related('units__topics')
    enrolled_ids = Enrollment.objects.filter(student=user).values_list('course_id', flat=True)
    return Course.objects.filter(id__in=enrolled_ids).select_related('teacher').prefetch_related('units__topics')


@api_auth_required
def api_courses_list(request):
    if request.method == 'GET':
        include_units = request.GET.get('include_units', 'false').lower() == 'true'
        query = request.GET.get('q', '').strip()
        courses = _get_accessible_courses(request.user).order_by('course_name')
        if query:
            courses = courses.filter(
                Q(course_name__icontains=query)
                | Q(course_code__icontains=query)
                | Q(class_name__icontains=query)
                | Q(semester__icontains=query)
            )
        return json_success(
            data={'courses': [serialize_course(c, include_units=include_units) for c in courses]}
        )

    if request.method == 'POST':
        if not (request.user.is_principal_role or request.user.is_superuser):
            return json_error('Only Principals can create courses.', status=403, code='forbidden')

        body = parse_json_body(request)
        if body is None:
            return json_error('Invalid JSON request body.', status=400)

        course_name = (body.get('course_name') or '').strip()
        class_name = (body.get('class_name') or '').strip()
        teacher_id = body.get('teacher_id')
        if not course_name or not class_name or not teacher_id:
            return json_error('course_name, class_name, and teacher_id are required.', status=400)

        teacher = get_object_or_404(User, id=teacher_id, role='Teacher', is_superuser=False)
        course = Course.objects.create(
            course_name=course_name,
            course_code=(body.get('course_code') or '').strip(),
            description=(body.get('description') or '').strip(),
            class_name=class_name,
            semester=(body.get('semester') or '').strip(),
            academic_year=(body.get('academic_year') or '').strip(),
            teacher=teacher,
            total_planned_lectures=int(body.get('total_planned_lectures') or 0),
            allow_self_enrollment=bool(body.get('allow_self_enrollment', True)),
        )
        return json_success(
            data={'course': serialize_course(course, include_units=True)},
            message=f"Course '{course.course_name}' created.",
            status=201,
        )

    return json_error('Method not allowed.', status=405)


@api_auth_required
def api_available_courses(request):
    if request.method != 'GET':
        return json_error('Method not allowed.', status=405)
    enrolled_ids = Enrollment.objects.filter(student=request.user).values_list('course_id', flat=True)
    courses = (
        Course.objects.filter(allow_self_enrollment=True)
        .exclude(id__in=enrolled_ids)
        .select_related('teacher')
        .prefetch_related('units__topics', 'enrollments')
        .order_by('course_name')
    )
    return json_success(data={'courses': [serialize_course(c) for c in courses]})


@api_auth_required
def api_course_enroll(request, course_id):
    if request.method != 'POST':
        return json_error('Method not allowed.', status=405)
    course = get_object_or_404(Course, id=course_id)
    user = request.user

    if user.is_principal_role or user.is_superuser:
        body = parse_json_body(request) or {}
        student_id = body.get('student_id')
        if not student_id:
            return json_error('student_id is required.', status=400)
        student = get_object_or_404(User, id=student_id, role='Student', is_superuser=False)
        Enrollment.objects.get_or_create(student=student, course=course)
        return json_success(message=f"Enrolled {student.username} in '{course.course_name}'.")

    if user.is_student_role:
        if not course.allow_self_enrollment:
            return json_error('Self-enrollment is disabled for this course.', status=403)
        Enrollment.objects.get_or_create(student=user, course=course)
        return json_success(
            data={'course': serialize_course(course)},
            message=f"Enrolled in '{course.course_name}'.",
        )

    return json_error('Permission denied.', status=403)


@api_auth_required
def api_course_enrollments(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    if not (request.user.is_principal_role or request.user.is_superuser or course.teacher_id == request.user.id):
        return json_error('Permission denied.', status=403)

    if request.method == 'GET':
        students = [
            serialize_user(e.student)
            for e in Enrollment.objects.filter(course=course).select_related('student').order_by('student__username')
        ]
        return json_success(data={'students': students})

    return json_error('Method not allowed.', status=405)


@api_auth_required
def api_course_detail(request, course_id):
    if request.method != 'GET':
        return json_error('Method not allowed.', status=405)

    course = get_object_or_404(_get_accessible_courses(request.user), id=course_id)
    logs = DailyProgress.objects.filter(
        topic__unit__course=course
    ).select_related('topic__unit__course', 'teacher').order_by('-date', '-id')[:20]

    data = serialize_course(course, include_units=True)
    data['lecture_logs'] = [serialize_daily_progress(log, request) for log in logs]
    return json_success(data={'course': data})


@api_auth_required
def api_toggle_topic(request, topic_id):
    if request.method != 'POST':
        return json_error('Method not allowed.', status=405)

    topic = get_object_or_404(Topic.objects.select_related('unit__course__teacher'), id=topic_id)
    user = request.user
    if not (user.is_principal_role or user.is_superuser or topic.unit.course.teacher_id == user.id):
        return json_error('Permission denied to modify topic status.', status=403, code='forbidden')

    topic.is_completed = not topic.is_completed
    topic.save(update_fields=['is_completed'])

    course = topic.unit.course
    return json_success(
        data={
            'topic': serialize_topic(topic),
            'course_id': course.id,
            'course_completion_percentage': course.get_completion_percentage(),
            'unit_completion_percentage': topic.unit.get_completion_percentage(),
        },
        message=f"Topic '{topic.topic_name}' marked as {'Completed' if topic.is_completed else 'Pending'}.",
    )


# ==============================
# LECTURE LOGS & MATERIALS
# ==============================
@api_auth_required
def api_lecture_logs(request):
    user = request.user
    if request.method == 'GET':
        courses = _get_accessible_courses(user)
        course_ids = list(courses.values_list('id', flat=True))
        logs_qs = DailyProgress.objects.filter(
            topic__unit__course_id__in=course_ids
        ).select_related('topic__unit__course', 'teacher').order_by('-date', '-id')

        course_id = request.GET.get('course_id')
        if course_id:
            logs_qs = logs_qs.filter(topic__unit__course_id=course_id)

        return json_success(
            data={'lecture_logs': [serialize_daily_progress(log, request) for log in logs_qs]}
        )

    if request.method == 'POST':
        if not (user.is_teacher_role or user.is_principal_role or user.is_superuser):
            return json_error('Only teachers or administrators can log lectures.', status=403, code='forbidden')

        if request.content_type and 'application/json' in request.content_type:
            body = parse_json_body(request)
            if body is None:
                return json_error('Invalid JSON request body.', status=400)
            topic_id = body.get('topic_id') or body.get('topic')
            progress_date_raw = body.get('date')
            lectures_raw = body.get('lectures_covered', body.get('lectures', 0))
            notes = str(body.get('notes') or '').strip()
            mark_completed = bool(body.get('mark_completed') or body.get('is_completed'))
            attachment = None
        else:
            topic_id = request.POST.get('topic_id') or request.POST.get('topic')
            progress_date_raw = request.POST.get('date')
            lectures_raw = request.POST.get('lectures_covered', request.POST.get('lectures', '0'))
            notes = request.POST.get('notes', '').strip()
            mark_completed = request.POST.get('mark_completed', request.POST.get('is_completed', '')).lower() in (
                'true', '1', 'on', 'yes'
            )
            attachment = request.FILES.get('attachment')

        if not topic_id or not progress_date_raw:
            return json_error('Please select a topic and enter a valid date.', status=400)

        parsed_date = parse_date(str(progress_date_raw))
        if parsed_date is None:
            return json_error('Invalid date format. Expected YYYY-MM-DD.', status=400)

        topic = get_object_or_404(Topic.objects.select_related('unit__course'), id=topic_id)
        if not (user.is_principal_role or user.is_superuser or topic.unit.course.teacher_id == user.id):
            return json_error('You can only log lectures for your assigned courses.', status=403)

        if attachment:
            if attachment.size > MAX_UPLOAD_SIZE:
                return json_error('File size exceeds the 10 MB limit.', status=400)
            ext = os.path.splitext(attachment.name)[1].lower()
            if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
                return json_error(f"File format '{ext}' is not supported.", status=400)

        try:
            lectures_count = float(lectures_raw) if lectures_raw not in (None, '') else 0.0
        except (ValueError, TypeError):
            lectures_count = 0.0

        log = DailyProgress.objects.create(
            teacher=user,
            topic=topic,
            date=parsed_date,
            lectures_covered=lectures_count,
            notes=notes,
            attachment=attachment,
        )

        if mark_completed and not topic.is_completed:
            topic.is_completed = True
            topic.save(update_fields=['is_completed'])

        return json_success(
            data={
                'lecture_log': serialize_daily_progress(log, request),
                'topic': serialize_topic(topic),
                'course_completion_percentage': topic.unit.course.get_completion_percentage(),
            },
            message=f"Daily progress for '{topic.topic_name}' logged successfully.",
            status=201,
        )

    return json_error('Method not allowed.', status=405)


@api_auth_required
def api_materials_list(request):
    if request.method != 'GET':
        return json_error('Method not allowed.', status=405)

    course_ids = list(_get_accessible_courses(request.user).values_list('id', flat=True))
    logs = (
        DailyProgress.objects.filter(topic__unit__course_id__in=course_ids)
        .exclude(attachment='')
        .exclude(attachment__isnull=True)
        .select_related('topic__unit__course', 'teacher')
        .order_by('-date', '-id')
    )
    resources = (
        CourseResource.objects.filter(course_id__in=course_ids)
        .select_related('course', 'unit', 'uploaded_by')
        .order_by('-uploaded_at', '-id')
    )

    course_id = request.GET.get('course_id')
    if course_id:
        logs = logs.filter(topic__unit__course_id=course_id)
        resources = resources.filter(course_id=course_id)

    return json_success(
        data={
            'materials': [serialize_daily_progress(log, request) for log in logs],
            'resources': [serialize_course_resource(r, request) for r in resources],
        }
    )


def _can_view_course(user, course):
    if user.is_principal_role or user.is_superuser:
        return True
    if user.is_teacher_role:
        return course.teacher_id == user.id
    return Enrollment.objects.filter(student=user, course=course).exists()


def _can_manage_course(user, course):
    if user.is_principal_role or user.is_superuser:
        return True
    return user.is_teacher_role and course.teacher_id == user.id


@api_auth_required
def api_course_resources(request, course_id):
    course = get_object_or_404(Course.objects.select_related('teacher'), id=course_id)
    if request.method == 'GET':
        if not _can_view_course(request.user, course):
            return json_error('You do not have access to this course.', status=403, code='forbidden')
        resources = course.resources.select_related('course', 'unit', 'uploaded_by').all()
        return json_success(
            data={'resources': [serialize_course_resource(r, request) for r in resources]}
        )

    if request.method == 'POST':
        if not _can_manage_course(request.user, course):
            return json_error('Permission denied to upload resources for this course.', status=403, code='forbidden')

        title = (request.POST.get('title') or '').strip()
        description = (request.POST.get('description') or '').strip()
        unit_id = (request.POST.get('unit_id') or '').strip()
        uploaded_file = request.FILES.get('file')

        if not title or not uploaded_file:
            return json_error('Resource title and file are required.', status=400)

        if uploaded_file.size > MAX_UPLOAD_SIZE:
            return json_error('File size exceeds the 10 MB limit.', status=400)

        ext = os.path.splitext(uploaded_file.name)[1].lower()
        if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
            return json_error(f"File format '{ext}' is not supported.", status=400)

        unit = Unit.objects.filter(id=int(unit_id), course=course).first() if unit_id.isdigit() else None
        resource = CourseResource.objects.create(
            course=course,
            unit=unit,
            uploaded_by=request.user,
            title=title,
            description=description,
            file=uploaded_file,
        )
        return json_success(
            data={'resource': serialize_course_resource(resource, request)},
            message=f"Resource '{title}' uploaded successfully.",
            status=201,
        )

    return json_error('Method not allowed.', status=405)


@api_auth_required
def api_resource_detail(request, resource_id):
    resource = get_object_or_404(CourseResource.objects.select_related('course', 'unit', 'uploaded_by'), id=resource_id)
    if not _can_manage_course(request.user, resource.course):
        return json_error('Permission denied to modify this resource.', status=403, code='forbidden')

    if request.method in ('PATCH', 'PUT'):
        body = parse_json_body(request)
        if body is None:
            return json_error('Invalid JSON request body.', status=400)
        if 'title' in body:
            new_title = str(body['title']).strip()
            if not new_title:
                return json_error('Title cannot be empty.', status=400)
            resource.title = new_title
        if 'description' in body:
            resource.description = str(body['description']).strip()
        resource.save()
        return json_success(
            data={'resource': serialize_course_resource(resource, request)},
            message='Resource updated successfully.',
        )

    if request.method == 'DELETE':
        title = resource.title
        if resource.file:
            try:
                resource.file.delete(save=False)
            except OSError:
                pass
        resource.delete()
        return json_success(message=f"Resource '{title}' deleted.")

    return json_error('Method not allowed.', status=405)


@api_auth_required
def api_resource_download(request, resource_id):
    if request.method != 'GET':
        return json_error('Method not allowed.', status=405)
    resource = get_object_or_404(CourseResource.objects.select_related('course'), id=resource_id)
    if not _can_view_course(request.user, resource.course):
        return json_error('You do not have access to download this resource.', status=403, code='forbidden')
    if not resource.file or not resource.file.storage.exists(resource.file.name):
        return json_error('File not found on server.', status=404, code='file_not_found')

    return FileResponse(
        resource.file.open('rb'),
        as_attachment=True,
        filename=resource.filename or 'resource',
    )


# ==============================
# QUIZZES & RESULTS
# ==============================
@api_auth_required
def api_course_quizzes(request, course_id):
    course = get_object_or_404(Course.objects.select_related('teacher'), id=course_id)
    if request.method == 'GET':
        if not _can_view_course(request.user, course):
            return json_error('You do not have access to this course.', status=403, code='forbidden')
        quizzes = course.quizzes.prefetch_related('questions', 'results__student').all()
        return json_success(
            data={'quizzes': [serialize_quiz(q, request.user) for q in quizzes]}
        )

    if request.method == 'POST':
        if not _can_manage_course(request.user, course):
            return json_error('Permission denied to create quizzes for this course.', status=403, code='forbidden')
        body = parse_json_body(request)
        if body is None:
            return json_error('Invalid JSON request body.', status=400)
        title = (body.get('title') or '').strip()
        if not title:
            return json_error('Quiz title is required.', status=400)
        description = (body.get('description') or '').strip()
        quiz_date = parse_date(str(body.get('quiz_date') or date.today())) or date.today()
        try:
            max_marks = float(body.get('max_marks') or 100.0)
        except (ValueError, TypeError):
            max_marks = 100.0
        quiz = CourseQuiz.objects.create(
            course=course,
            created_by=request.user,
            title=title,
            description=description,
            quiz_date=quiz_date,
            max_marks=max_marks,
        )
        return json_success(
            data={'quiz': serialize_quiz(quiz, request.user)},
            message=f"Quiz '{title}' created.",
            status=201,
        )

    return json_error('Method not allowed.', status=405)


@api_auth_required
def api_quiz_detail(request, quiz_id):
    quiz = get_object_or_404(CourseQuiz.objects.select_related('course'), id=quiz_id)
    if request.method == 'GET':
        if not _can_view_course(request.user, quiz.course):
            return json_error('You do not have access to this quiz.', status=403, code='forbidden')
        include_answer = _can_manage_course(request.user, quiz.course)
        return json_success(
            data={
                'quiz': serialize_quiz(quiz, request.user),
                'questions': [serialize_quiz_question(q, include_answer=include_answer) for q in quiz.questions.all()],
            }
        )

    if request.method == 'DELETE':
        if not _can_manage_course(request.user, quiz.course):
            return json_error('Permission denied.', status=403, code='forbidden')
        title = quiz.title
        quiz.delete()
        return json_success(message=f"Quiz '{title}' deleted.")

    return json_error('Method not allowed.', status=405)


@api_auth_required
def api_quiz_questions(request, quiz_id):
    if request.method != 'POST':
        return json_error('Method not allowed.', status=405)
    quiz = get_object_or_404(CourseQuiz.objects.select_related('course'), id=quiz_id)
    if not _can_manage_course(request.user, quiz.course):
        return json_error('Permission denied.', status=403, code='forbidden')
    body = parse_json_body(request)
    if body is None:
        return json_error('Invalid JSON request body.', status=400)

    question_text = (body.get('question_text') or '').strip()
    opt_a = (body.get('option_a') or '').strip()
    opt_b = (body.get('option_b') or '').strip()
    opt_c = (body.get('option_c') or '').strip()
    opt_d = (body.get('option_d') or '').strip()
    correct = (body.get('correct_option') or 'A').strip().upper()
    explanation = (body.get('explanation') or '').strip()
    if not question_text or not opt_a or not opt_b or not opt_c or not opt_d:
        return json_error('Question and all 4 options (A-D) are required.', status=400)
    if correct not in ('A', 'B', 'C', 'D'):
        correct = 'A'
    try:
        marks = float(body.get('marks') or 1.0)
    except (ValueError, TypeError):
        marks = 1.0

    q = QuizQuestion.objects.create(
        quiz=quiz,
        question_text=question_text,
        option_a=opt_a,
        option_b=opt_b,
        option_c=opt_c,
        option_d=opt_d,
        correct_option=correct,
        marks=marks,
        explanation=explanation,
    )
    return json_success(
        data={'question': serialize_quiz_question(q, include_answer=True)},
        message='Question added.',
        status=201,
    )


@api_auth_required
def api_quiz_submit(request, quiz_id):
    if request.method != 'POST':
        return json_error('Method not allowed.', status=405)
    quiz = get_object_or_404(CourseQuiz.objects.select_related('course'), id=quiz_id)
    if not _can_view_course(request.user, quiz.course):
        return json_error('You must be enrolled in this course to submit this quiz.', status=403, code='forbidden')

    questions = list(quiz.questions.all())
    if not questions:
        return json_error('This quiz has no questions yet.', status=400)

    body = parse_json_body(request)
    if body is None:
        return json_error('Invalid JSON request body.', status=400)
    answers = body.get('answers') or {}
    if not isinstance(answers, dict):
        return json_error('Answers must be an object mapping question IDs to options.', status=400)

    total_possible = sum(q.marks for q in questions)
    earned = 0.0
    review = []
    for q in questions:
        selected = str(answers.get(str(q.id)) or answers.get(q.id) or '').strip().upper()
        is_correct = selected == q.correct_option
        if is_correct:
            earned += q.marks
        review.append({
            'question_id': q.id,
            'selected': selected,
            'correct_option': q.correct_option,
            'is_correct': is_correct,
            'explanation': q.explanation or '',
        })

    final_score = round((earned / total_possible) * quiz.max_marks, 1) if total_possible > 0 else 0.0
    result, _ = QuizResult.objects.update_or_create(
        quiz=quiz,
        student=request.user,
        defaults={
            'marks_obtained': final_score,
            'remarks': f"Auto-graded: {earned:g}/{total_possible:g} pts",
        },
    )
    return json_success(
        data={
            'result': serialize_quiz_result(result),
            'review': review,
        },
        message=f"Quiz submitted! Score: {final_score} / {quiz.max_marks}",
    )


# ==============================
# ASK FACULTY (STUDENT DOUBTS)
# ==============================
@api_auth_required
def api_doubts(request):
    user = request.user
    if request.method == 'GET':
        if user.is_principal_role or user.is_superuser:
            qs = StudentDoubt.objects.all()
        elif user.is_teacher_role:
            qs = StudentDoubt.objects.filter(course__teacher=user)
        else:
            qs = StudentDoubt.objects.filter(student=user)
        qs = qs.select_related('course', 'student', 'faculty').order_by('-created_at')
        return json_success(data={'doubts': [serialize_student_doubt(d) for d in qs]})

    if request.method == 'POST':
        if not user.is_student_role:
            return json_error('Only students can submit doubts to faculty.', status=403, code='forbidden')
        body = parse_json_body(request)
        if body is None:
            return json_error('Invalid JSON request body.', status=400)
        course_id = body.get('course_id')
        subject = (body.get('subject') or '').strip()
        question = (body.get('question') or '').strip()
        if not course_id or not subject or not question:
            return json_error('Course, subject, and question are required.', status=400)

        course = get_object_or_404(Course.objects.select_related('teacher'), id=course_id)
        if not Enrollment.objects.filter(student=user, course=course).exists():
            return json_error('You must be enrolled in this course to ask faculty.', status=403, code='forbidden')

        doubt = StudentDoubt.objects.create(
            student=user,
            course=course,
            faculty=course.teacher,
            subject=subject,
            question=question,
        )
        return json_success(
            data={'doubt': serialize_student_doubt(doubt)},
            message='Your doubt has been sent to faculty.',
            status=201,
        )

    return json_error('Method not allowed.', status=405)


@api_auth_required
def api_answer_doubt(request, doubt_id):
    if request.method != 'POST':
        return json_error('Method not allowed.', status=405)
    doubt = get_object_or_404(StudentDoubt.objects.select_related('course', 'student', 'faculty'), id=doubt_id)
    if not _can_manage_course(request.user, doubt.course):
        return json_error('Permission denied to answer this doubt.', status=403, code='forbidden')
    body = parse_json_body(request)
    if body is None:
        return json_error('Invalid JSON request body.', status=400)
    answer = (body.get('answer') or '').strip()
    if not answer:
        return json_error('Answer cannot be empty.', status=400)

    doubt.answer = answer
    doubt.status = 'Answered'
    doubt.answered_at = timezone.now()
    doubt.save(update_fields=['answer', 'status', 'answered_at'])
    return json_success(
        data={'doubt': serialize_student_doubt(doubt)},
        message='Doubt answered successfully.',
    )


# ==============================
# MESSAGING
# ==============================
@api_auth_required
def api_chat_contacts(request):
    if request.method != 'GET':
        return json_error('Method not allowed.', status=405)

    current_user = request.user
    users = get_chat_contacts(current_user)

    contacts = []
    for u in users:
        last_msg = (
            ChatMessage.objects.filter(
                Q(sender=current_user, receiver=u) | Q(sender=u, receiver=current_user)
            )
            .order_by('-timestamp')
            .first()
        )
        unread_count = ChatMessage.objects.filter(
            sender=u, receiver=current_user, is_read=False
        ).count()
        entry = serialize_user(u)
        entry['last_message'] = last_msg.message if last_msg else None
        entry['last_message_at'] = last_msg.timestamp.isoformat() if last_msg else None
        entry['unread_count'] = unread_count
        contacts.append(entry)

    return json_success(data={'contacts': contacts})


@api_auth_required
def api_chat_messages(request, user_id):
    other_user = get_object_or_404(User, id=user_id)
    if not can_chat(request.user, other_user):
        return json_error('You are not authorized to access this conversation.', status=403, code='forbidden')

    if request.method == 'GET':
        ChatMessage.objects.filter(
            sender=other_user, receiver=request.user, is_read=False
        ).update(is_read=True)

        msgs = ChatMessage.objects.filter(
            Q(sender=request.user, receiver=other_user) | Q(sender=other_user, receiver=request.user)
        ).select_related('sender', 'receiver').order_by('timestamp')

        return json_success(
            data={
                'contact': serialize_user(other_user),
                'messages': [serialize_chat_message(m, request.user) for m in msgs],
            }
        )

    if request.method == 'POST':
        body = parse_json_body(request)
        if body is None:
            return json_error('Invalid JSON request body.', status=400)

        msg_text = (body.get('message') or '').strip()
        if not msg_text:
            return json_error('Message cannot be empty.', status=400)

        msg_obj = ChatMessage.objects.create(
            sender=request.user,
            receiver=other_user,
            message=msg_text,
        )
        return json_success(
            data={'message': serialize_chat_message(msg_obj, request.user)},
            status=201,
        )

    return json_error('Method not allowed.', status=405)


# ==============================
# COMPLAINTS
# ==============================
@api_auth_required
def api_complaints(request):
    user = request.user
    if request.method == 'GET':
        if user.is_principal_role or user.is_superuser:
            qs = Complaint.objects.all().select_related('student').order_by('-created_at')
        elif user.is_student_role:
            qs = Complaint.objects.filter(student=user).select_related('student').order_by('-created_at')
        else:
            return json_error('Permission denied.', status=403)

        status_filter = request.GET.get('status')
        if status_filter in ('Pending', 'Resolved'):
            qs = qs.filter(status=status_filter)

        return json_success(data={'complaints': [serialize_complaint(c) for c in qs]})

    if request.method == 'POST':
        if not (user.is_student_role or user.is_superuser):
            return json_error('Only students can submit complaints.', status=403)

        body = parse_json_body(request)
        if body is None:
            return json_error('Invalid JSON request body.', status=400)

        msg = (body.get('message') or '').strip()
        title = (body.get('title') or '').strip()
        if title and msg:
            full_msg = f"{title}: {msg}"
        else:
            full_msg = msg or title

        if not full_msg:
            return json_error('Complaint message cannot be empty.', status=400)

        complaint = Complaint.objects.create(student=user, message=full_msg)
        return json_success(
            data={'complaint': serialize_complaint(complaint)},
            message='Complaint submitted successfully.',
            status=201,
        )

    return json_error('Method not allowed.', status=405)


@api_role_required('principal')
def api_resolve_complaint(request, complaint_id):
    if request.method != 'POST':
        return json_error('Method not allowed.', status=405)
    complaint = get_object_or_404(Complaint, id=complaint_id)
    complaint.status = 'Resolved'
    complaint.save(update_fields=['status'])
    return json_success(
        data={'complaint': serialize_complaint(complaint)},
        message='Complaint marked as Resolved.',
    )


@api_role_required('principal')
def api_delete_complaint(request, complaint_id):
    if request.method != 'DELETE':
        return json_error('Method not allowed.', status=405)
    complaint = get_object_or_404(Complaint, id=complaint_id)
    complaint.delete()
    return json_success(message='Complaint deleted.')


# ==============================
# PRINCIPAL / ADMIN ENDPOINTS
# ==============================
@api_role_required('principal')
def api_principal_dashboard(request):
    if request.method != 'GET':
        return json_error('Method not allowed.', status=405)

    teachers = User.objects.filter(role='Teacher', is_superuser=False).order_by('username')
    students = User.objects.filter(role='Student', is_superuser=False).order_by('username')
    courses = Course.objects.all().select_related('teacher').prefetch_related('units__topics')
    complaints = Complaint.objects.all().select_related('student').order_by('-created_at')

    course_list = [serialize_course(c, include_units=False) for c in courses]
    overall_completion = (
        round(sum(c['completion_percentage'] for c in course_list) / len(course_list), 1)
        if course_list
        else 0.0
    )
    behind_schedule_count = sum(1 for c in course_list if c['is_behind_schedule'])

    return json_success(
        data={
            'metrics': {
                'total_students': students.count(),
                'total_teachers': teachers.count(),
                'total_subjects': courses.count(),
                'overall_completion': overall_completion,
                'behind_schedule_count': behind_schedule_count,
                'total_complaints': complaints.count(),
                'pending_complaints': complaints.filter(status='Pending').count(),
                'resolved_complaints': complaints.filter(status='Resolved').count(),
            },
            'courses': course_list,
            'teachers': [serialize_user(t) for t in teachers],
            'students': [serialize_user(s) for s in students],
            'recent_complaints': [serialize_complaint(c) for c in complaints[:10]],
        }
    )


@api_role_required('principal')
def api_principal_users(request):
    if request.method == 'GET':
        role_filter = request.GET.get('role')
        qs = User.objects.all().order_by('role', 'username')
        if role_filter in ('Teacher', 'Student', 'Principal', 'Admin'):
            qs = qs.filter(role=role_filter)
        return json_success(data={'users': [serialize_user(u) for u in qs]})

    if request.method == 'POST':
        body = parse_json_body(request)
        if body is None:
            return json_error('Invalid JSON request body.', status=400)

        username = (body.get('username') or '').strip()
        password = (body.get('password') or '').strip()
        role = (body.get('role') or 'Student').strip().capitalize()
        email = (body.get('email') or '').strip()
        first_name = (body.get('first_name') or '').strip()
        last_name = (body.get('last_name') or '').strip()

        if not username or not password:
            return json_error('Username and password are required.', status=400)

        if role not in ('Teacher', 'Student', 'Principal', 'Admin'):
            return json_error('Invalid role specified.', status=400)

        if User.objects.filter(username=username).exists():
            return json_error(f"User '{username}' already exists.", status=400)

        try:
            validate_password(password)
        except ValidationError as exc:
            return json_error(' '.join(exc.messages), status=400)

        user = User.objects.create_user(
            username=username,
            password=password,
            email=email,
            first_name=first_name,
            last_name=last_name,
            role=role,
        )
        return json_success(
            data={'user': serialize_user(user)},
            message=f"{user.role} '{user.username}' created successfully.",
            status=201,
        )

    return json_error('Method not allowed.', status=405)


@api_role_required('principal')
def api_principal_user_detail(request, user_id):
    target_user = get_object_or_404(User, id=user_id)

    if request.method == 'GET':
        return json_success(data={'user': serialize_user(target_user)})

    if request.method in ('PATCH', 'PUT'):
        body = parse_json_body(request)
        if body is None:
            return json_error('Invalid JSON request body.', status=400)

        if 'username' in body:
            new_username = str(body['username']).strip()
            if not new_username:
                return json_error('Username cannot be empty.', status=400)
            if new_username != target_user.username and User.objects.filter(username=new_username).exists():
                return json_error(f"Username '{new_username}' is already taken.", status=400)
            target_user.username = new_username

        if 'role' in body:
            new_role = str(body['role']).strip().capitalize()
            if new_role in ('Teacher', 'Student', 'Principal', 'Admin'):
                target_user.role = new_role

        if 'email' in body:
            target_user.email = str(body['email']).strip()
        if 'first_name' in body:
            target_user.first_name = str(body['first_name']).strip()
        if 'last_name' in body:
            target_user.last_name = str(body['last_name']).strip()

        target_user.save()
        return json_success(
            data={'user': serialize_user(target_user)},
            message=f"User '{target_user.username}' updated successfully.",
        )

    if request.method == 'DELETE':
        if target_user.id == request.user.id:
            return json_error('You cannot delete your own account.', status=400)
        username = target_user.username
        target_user.delete()
        return json_success(message=f"User '{username}' deleted successfully.")

    return json_error('Method not allowed.', status=405)


# ==============================
# REPORTS
# ==============================
@api_auth_required
def api_report_summary(request):
    if request.method != 'GET':
        return json_error('Method not allowed.', status=405)

    courses = _get_accessible_courses(request.user)
    course_list = [serialize_course(c, include_units=False) for c in courses]
    completed_topics = sum(c['completed_topics'] for c in course_list)
    pending_topics = sum(c['pending_topics'] for c in course_list)
    total_topics = completed_topics + pending_topics
    overall = round(sum(c['completion_percentage'] for c in course_list) / len(course_list), 1) if course_list else 0.0

    return json_success(
        data={
            'overall_completion': overall,
            'total_topics': total_topics,
            'completed_topics': completed_topics,
            'pending_topics': pending_topics,
            'courses': course_list,
        }
    )


@api_auth_required
def api_report_download_pdf(request):
    if request.method != 'GET':
        return json_error('Method not allowed.', status=405)
    return download_pdf_report(request)


@api_auth_required
def api_report_download_csv(request):
    if request.method != 'GET':
        return json_error('Method not allowed.', status=405)
    return download_csv_report(request)


# ==============================
# AI ACADEMIC ASSISTANT
# ==============================
@api_auth_required
def api_ai_conversations(request):
    if request.method != 'GET':
        return json_error('Method not allowed.', status=405)
    return handle_ai_conversations(request)


@api_auth_required
def api_ai_conversation_detail(request, conv_id):
    if request.method not in ('GET', 'DELETE'):
        return json_error('Method not allowed.', status=405)
    return handle_ai_conversation_detail(request, conv_id)


@api_auth_required
def api_ai_ask(request):
    if request.method != 'POST':
        return json_error('Method not allowed.', status=405)
    return handle_ai_ask(request)

