import csv
import io
import os
from datetime import date, timedelta
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_date
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import principal_required, student_required, teacher_required
from progress.models import DailyProgress
from progress.views import ALLOWED_ATTACHMENT_EXTENSIONS, MAX_UPLOAD_SIZE
from .models import Course, CourseQuiz, CourseResource, CourseVideo, Enrollment, QuizQuestion, QuizResult, Topic, Unit

ALLOWED_VIDEO_EXTENSIONS = {'.mp4', '.webm', '.mov', '.mkv', '.avi'}
MAX_VIDEO_SIZE = 50 * 1024 * 1024  # 50 MB

User = get_user_model()


def _safe_redirect_target(request, next_url, fallback):
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect(fallback)


def _user_can_view_course(user, course):
    if user.is_principal_role or user.is_superuser:
        return True
    if user.is_teacher_role:
        return course.teacher_id == user.id
    return Enrollment.objects.filter(student=user, course=course).exists()


def _user_can_manage_course(user, course):
    return user.is_principal_role or user.is_superuser or course.teacher_id == user.id


def home(request):
    if not request.user.is_authenticated:
        return redirect('login')
    if request.user.is_principal_role:
        return redirect('principal_dashboard')
    if request.user.is_teacher_role:
        return redirect('teacher_dashboard')
    return redirect('student_dashboard')


@teacher_required
def teacher_dashboard(request):
    if request.user.is_principal_role or request.user.is_superuser:
        courses = Course.objects.all().select_related('teacher').prefetch_related('units__topics', 'enrollments')
    else:
        courses = Course.objects.filter(teacher=request.user).select_related('teacher').prefetch_related('units__topics', 'enrollments')

    total_progress_sum = 0
    course_data = []
    course_names = []
    completion_data = []
    total_topics_count = 0
    completed_topics_count = 0

    for course in courses:
        completion = course.get_completion_percentage()
        total_top = course.get_total_topics()
        comp_top = course.get_completed_topics_count()
        pend_top = course.get_pending_topics_count()

        total_topics_count += total_top
        completed_topics_count += comp_top
        total_progress_sum += completion

        course_data.append({
            'id': course.id,
            'course': course,
            'name': course.course_name,
            'class_name': course.class_name,
            'completion': completion,
            'behind': course.is_behind_schedule(),
            'total_topics': total_top,
            'completed_topics': comp_top,
            'pending_topics': pend_top,
            'enrolled_count': course.enrollments.count(),
            'units': course.units.all(),
        })

        course_names.append(course.course_name)
        completion_data.append(completion)

    course_count = len(course_data)
    overall_progress = round(total_progress_sum / course_count, 1) if course_count > 0 else 0
    pending_topics_count = total_topics_count - completed_topics_count

    today = date.today()
    next_week = today + timedelta(days=7)

    course_ids = [c.id for c in courses]

    upcoming_topics = Topic.objects.filter(
        unit__course__id__in=course_ids,
        planned_start_date__range=[today, next_week]
    ).select_related('unit__course').order_by('planned_start_date')

    missed_topics = Topic.objects.filter(
        unit__course__id__in=course_ids,
        planned_end_date__lt=today,
        is_completed=False
    ).select_related('unit__course').order_by('planned_end_date')

    recent_progress = DailyProgress.objects.filter(
        teacher=request.user
    ).select_related('topic__unit__course').order_by('-date')[:10]

    context = {
        'courses': course_data,
        'raw_courses': courses,
        'course_names': course_names,
        'completion_data': completion_data,
        'upcoming_topics': upcoming_topics,
        'missed_topics': missed_topics,
        'recent_progress': recent_progress,
        'overall_progress': overall_progress,
        'completed_topics': completed_topics_count,
        'pending_topics': pending_topics_count,
        'total_topics': total_topics_count,
    }

    return render(request, 'teacher_dashboard.html', context)


@student_required
def student_dashboard(request):
    enrollments = Enrollment.objects.filter(student=request.user).select_related('course__teacher').prefetch_related('course__units__topics')

    course_data = []
    course_names = []
    completion_data = []
    total_progress_sum = 0
    course_ids = []

    for enroll in enrollments:
        course = enroll.course
        course_ids.append(course.id)
        completion = course.get_completion_percentage()
        total_top = course.get_total_topics()
        comp_top = course.get_completed_topics_count()
        pend_top = course.get_pending_topics_count()

        total_progress_sum += completion

        course_data.append({
            'course': course,
            'name': course.course_name,
            'class_name': course.class_name,
            'teacher': course.teacher.username,
            'completion': completion,
            'behind': course.is_behind_schedule(),
            'total_topics': total_top,
            'completed_topics': comp_top,
            'pending_topics': pend_top,
            'units': course.units.all(),
        })

        course_names.append(course.course_name)
        completion_data.append(completion)

    count = len(course_data)
    overall_progress = round(total_progress_sum / count, 1) if count > 0 else 0

    today = date.today()
    next_week = today + timedelta(days=7)

    upcoming_topics = Topic.objects.filter(
        unit__course__id__in=course_ids,
        planned_start_date__range=[today, next_week]
    ).select_related('unit__course').order_by('planned_start_date')

    missed_topics = Topic.objects.filter(
        unit__course__id__in=course_ids,
        planned_end_date__lt=today,
        is_completed=False
    ).select_related('unit__course').order_by('planned_end_date')

    progress_data = DailyProgress.objects.filter(
        topic__unit__course__id__in=course_ids
    ).select_related('topic__unit__course', 'teacher').order_by('-date')[:15]

    total_topics = Topic.objects.filter(unit__course__id__in=course_ids).count()
    completed_topics = Topic.objects.filter(unit__course__id__in=course_ids, is_completed=True).count()
    pending_topics = total_topics - completed_topics

    context = {
        'courses': course_data,
        'course_names': course_names,
        'completion_data': completion_data,
        'upcoming_topics': upcoming_topics,
        'missed_topics': missed_topics,
        'progress_data': progress_data,
        'overall_progress': overall_progress,
        'completed_topics': completed_topics,
        'pending_topics': pending_topics,
        'total_topics': total_topics,
    }

    return render(request, 'student_dashboard.html', context)


# ==============================
# STUDENT — MY COURSES
# ==============================
@student_required
def student_courses(request):
    query = request.GET.get('q', '').strip()
    semester_filter = request.GET.get('semester', '').strip()

    enrolled_ids = list(
        Enrollment.objects.filter(student=request.user).values_list('course_id', flat=True)
    )

    enrolled_qs = Course.objects.filter(id__in=enrolled_ids).select_related('teacher').prefetch_related('units__topics')
    available_qs = Course.objects.filter(allow_self_enrollment=True).exclude(id__in=enrolled_ids).select_related('teacher').prefetch_related('units__topics')

    if query:
        enrolled_qs = enrolled_qs.filter(
            Q(course_name__icontains=query)
            | Q(course_code__icontains=query)
            | Q(class_name__icontains=query)
            | Q(teacher__username__icontains=query)
        )
        available_qs = available_qs.filter(
            Q(course_name__icontains=query)
            | Q(course_code__icontains=query)
            | Q(class_name__icontains=query)
            | Q(teacher__username__icontains=query)
        )

    if semester_filter:
        enrolled_qs = enrolled_qs.filter(semester__iexact=semester_filter)
        available_qs = available_qs.filter(semester__iexact=semester_filter)

    semesters = sorted(
        {s for s in Course.objects.exclude(semester='').values_list('semester', flat=True)}
    )

    return render(request, 'courses/student_courses.html', {
        'enrolled_courses': enrolled_qs.order_by('course_name'),
        'available_courses': available_qs.order_by('course_name'),
        'query': query,
        'semester_filter': semester_filter,
        'semesters': semesters,
    })


# ==============================
# TEACHER — MY ASSIGNED COURSES
# ==============================
@teacher_required
def teacher_courses(request):
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    if request.user.is_principal_role or request.user.is_superuser:
        courses_qs = Course.objects.all()
    else:
        courses_qs = Course.objects.filter(teacher=request.user)

    courses_qs = courses_qs.select_related('teacher').prefetch_related('units__topics', 'enrollments').order_by('course_name')

    if query:
        courses_qs = courses_qs.filter(
            Q(course_name__icontains=query)
            | Q(course_code__icontains=query)
            | Q(class_name__icontains=query)
            | Q(semester__icontains=query)
        )

    course_cards = []
    for c in courses_qs:
        behind = c.is_behind_schedule()
        if status_filter == 'behind' and not behind:
            continue
        if status_filter == 'ontrack' and behind:
            continue
        course_cards.append({
            'course': c,
            'completion': c.get_completion_percentage(),
            'total_topics': c.get_total_topics(),
            'completed_topics': c.get_completed_topics_count(),
            'pending_topics': c.get_pending_topics_count(),
            'enrolled_count': c.enrollments.count(),
            'behind': behind,
        })

    return render(request, 'courses/teacher_courses.html', {
        'course_cards': course_cards,
        'query': query,
        'status_filter': status_filter,
    })


# ==============================
# COURSE MATERIALS (STUDENT / TEACHER / PRINCIPAL)
# ==============================
@login_required
def course_materials(request):
    course_id = request.GET.get('course_id', '').strip()
    if request.user.is_principal_role or request.user.is_superuser:
        courses = Course.objects.all().order_by('course_name')
    elif request.user.is_teacher_role:
        courses = Course.objects.filter(teacher=request.user).order_by('course_name')
    else:
        enrolled_ids = Enrollment.objects.filter(student=request.user).values_list('course_id', flat=True)
        courses = Course.objects.filter(id__in=enrolled_ids).order_by('course_name')

    course_ids = list(courses.values_list('id', flat=True))
    materials_qs = (
        DailyProgress.objects.filter(topic__unit__course_id__in=course_ids)
        .exclude(attachment='')
        .exclude(attachment__isnull=True)
        .select_related('topic__unit__course', 'teacher')
        .order_by('-date', '-id')
    )
    resources_qs = (
        CourseResource.objects.filter(course_id__in=course_ids)
        .select_related('course', 'unit', 'uploaded_by')
        .order_by('-uploaded_at')
    )
    if course_id.isdigit():
        cid = int(course_id)
        materials_qs = materials_qs.filter(topic__unit__course_id=cid)
        resources_qs = resources_qs.filter(course_id=cid)

    return render(request, 'courses/materials.html', {
        'materials': materials_qs,
        'resources': resources_qs,
        'courses': courses,
        'selected_course_id': int(course_id) if course_id.isdigit() else None,
        'can_upload': request.user.is_teacher_role or request.user.is_principal_role or request.user.is_superuser,
    })


# ==============================
# COURSE DETAIL
# ==============================
@login_required
def course_detail(request, course_id):
    course = get_object_or_404(
        Course.objects.select_related('teacher').prefetch_related('units__topics', 'enrollments__student'),
        id=course_id,
    )
    if not _user_can_view_course(request.user, course):
        messages.error(request, "You do not have access to this course.")
        return redirect('home')

    can_manage = _user_can_manage_course(request.user, course)
    logs = DailyProgress.objects.filter(
        topic__unit__course=course
    ).select_related('topic__unit', 'teacher').order_by('-date', '-id')

    materials = logs.exclude(attachment='').exclude(attachment__isnull=True)
    resources = course.resources.select_related('unit', 'uploaded_by').all()
    videos = course.videos.select_related('unit', 'uploaded_by').all()
    quizzes = course.quizzes.prefetch_related('results__student').all()
    enrolled_students = [e.student for e in course.enrollments.all().order_by('student__username')]
    enrolled_ids = {s.id for s in enrolled_students}

    student_quiz_results = {}
    if request.user.is_student_role:
        for res in QuizResult.objects.filter(quiz__course=course, student=request.user):
            student_quiz_results[res.quiz_id] = res

    available_students = []
    if request.user.is_principal_role or request.user.is_superuser:
        available_students = User.objects.filter(
            role='Student', is_superuser=False, is_active=True
        ).exclude(id__in=enrolled_ids).order_by('username')

    return render(request, 'courses/course_detail.html', {
        'course': course,
        'units': course.units.all().order_by('id'),
        'completion': course.get_completion_percentage(),
        'total_topics': course.get_total_topics(),
        'completed_topics': course.get_completed_topics_count(),
        'pending_topics': course.get_pending_topics_count(),
        'logs': logs[:20],
        'materials': materials,
        'resources': resources,
        'videos': videos,
        'quizzes': quizzes,
        'student_quiz_results': student_quiz_results,
        'can_manage': can_manage,
        'enrolled_students': enrolled_students,
        'available_students': available_students,
    })


# ==============================
# PRINCIPAL — COURSE CRUD & ENROLLMENT
# ==============================
@principal_required
@require_POST
def create_course(request):
    course_name = request.POST.get('course_name', '').strip()
    course_code = request.POST.get('course_code', '').strip()
    class_name = request.POST.get('class_name', '').strip()
    semester = request.POST.get('semester', '').strip()
    academic_year = request.POST.get('academic_year', '').strip()
    description = request.POST.get('description', '').strip()
    teacher_id = request.POST.get('teacher_id', '').strip()
    planned_raw = request.POST.get('total_planned_lectures', '0').strip()
    allow_self = request.POST.get('allow_self_enrollment') == 'on'

    if not course_name or not class_name or not teacher_id:
        messages.error(request, "Course name, class name, and assigned teacher are required.")
        return redirect('principal_dashboard')

    teacher = get_object_or_404(User, id=teacher_id, role='Teacher', is_superuser=False)
    try:
        planned = int(planned_raw) if planned_raw else 0
    except ValueError:
        planned = 0

    Course.objects.create(
        course_name=course_name,
        course_code=course_code,
        class_name=class_name,
        semester=semester,
        academic_year=academic_year,
        description=description,
        teacher=teacher,
        total_planned_lectures=planned,
        allow_self_enrollment=allow_self,
    )
    messages.success(request, f"Course '{course_name}' created and assigned to {teacher.username}.")
    return redirect('principal_dashboard')


@principal_required
def edit_course(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    teachers = User.objects.filter(role='Teacher', is_superuser=False).order_by('username')

    if request.method == 'POST':
        course_name = request.POST.get('course_name', '').strip()
        class_name = request.POST.get('class_name', '').strip()
        teacher_id = request.POST.get('teacher_id', '').strip()

        if not course_name or not class_name or not teacher_id:
            messages.error(request, "Course name, class name, and teacher are required.")
            return render(request, 'courses/edit_course.html', {'course': course, 'teachers': teachers})

        teacher = get_object_or_404(User, id=teacher_id, role='Teacher', is_superuser=False)
        course.course_name = course_name
        course.course_code = request.POST.get('course_code', '').strip()
        course.class_name = class_name
        course.semester = request.POST.get('semester', '').strip()
        course.academic_year = request.POST.get('academic_year', '').strip()
        course.description = request.POST.get('description', '').strip()
        course.teacher = teacher
        course.allow_self_enrollment = request.POST.get('allow_self_enrollment') == 'on'
        try:
            course.total_planned_lectures = int(request.POST.get('total_planned_lectures', '0') or 0)
        except ValueError:
            pass
        course.save()
        messages.success(request, f"Course '{course.course_name}' updated successfully.")
        return redirect('principal_dashboard')

    return render(request, 'courses/edit_course.html', {'course': course, 'teachers': teachers})


@principal_required
@require_POST
def delete_course(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    name = course.course_name
    course.delete()
    messages.success(request, f"Course '{name}' deleted.")
    return redirect('principal_dashboard')


@login_required
@require_POST
def enroll_course(request, course_id):
    course = get_object_or_404(Course, id=course_id)

    if request.user.is_principal_role or request.user.is_superuser:
        student_id = request.POST.get('student_id')
        if not student_id:
            messages.error(request, "Please select a student to enroll.")
            return redirect('course_detail', course_id=course.id)
        student = get_object_or_404(User, id=student_id, role='Student', is_superuser=False)
        _, created = Enrollment.objects.get_or_create(student=student, course=course)
        if created:
            messages.success(request, f"Enrolled {student.username} in '{course.course_name}'.")
        else:
            messages.info(request, f"{student.username} is already enrolled in '{course.course_name}'.")
        return redirect('course_detail', course_id=course.id)

    if request.user.is_student_role:
        if not course.allow_self_enrollment:
            messages.error(request, "Self-enrollment is disabled for this course.")
            return redirect('student_courses')
        _, created = Enrollment.objects.get_or_create(student=request.user, course=course)
        if created:
            messages.success(request, f"You are now enrolled in '{course.course_name}'.")
        return redirect('course_detail', course_id=course.id)

    messages.error(request, "Permission denied.")
    return redirect('home')


@login_required
@require_POST
def unenroll_student(request, course_id, student_id):
    course = get_object_or_404(Course, id=course_id)
    if not (request.user.is_principal_role or request.user.is_superuser or (request.user.is_student_role and request.user.id == student_id)):
        messages.error(request, "Permission denied.")
        return redirect('home')

    Enrollment.objects.filter(course=course, student_id=student_id).delete()
    messages.success(request, "Enrollment removed.")
    if request.user.is_student_role:
        return redirect('student_courses')
    return redirect('course_detail', course_id=course.id)


# ==============================
# TEACHER / PRINCIPAL — ADD UNIT & TOPIC
# ==============================
@login_required
@require_POST
def add_unit(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    if not _user_can_manage_course(request.user, course):
        messages.error(request, "Permission denied.")
        return redirect('home')

    unit_name = request.POST.get('unit_name', '').strip()
    if not unit_name:
        messages.error(request, "Unit name cannot be empty.")
        return redirect('course_detail', course_id=course.id)

    try:
        planned = int(request.POST.get('planned_lectures', '0') or 0)
    except ValueError:
        planned = 0

    Unit.objects.create(course=course, unit_name=unit_name, planned_lectures=planned)
    messages.success(request, f"Unit '{unit_name}' added.")
    return redirect('course_detail', course_id=course.id)


@login_required
@require_POST
def add_topic(request, unit_id):
    unit = get_object_or_404(Unit.objects.select_related('course'), id=unit_id)
    if not _user_can_manage_course(request.user, unit.course):
        messages.error(request, "Permission denied.")
        return redirect('home')

    topic_name = request.POST.get('topic_name', '').strip()
    start_raw = request.POST.get('planned_start_date') or str(date.today())
    end_raw = request.POST.get('planned_end_date') or str(date.today() + timedelta(days=7))
    start_date = parse_date(start_raw) or date.today()
    end_date = parse_date(end_raw) or (date.today() + timedelta(days=7))

    if not topic_name:
        messages.error(request, "Topic name cannot be empty.")
        return redirect('course_detail', course_id=unit.course_id)

    try:
        planned = float(request.POST.get('planned_lectures', '1') or 1)
    except ValueError:
        planned = 1.0

    Topic.objects.create(
        unit=unit,
        topic_name=topic_name,
        planned_lectures=planned,
        planned_start_date=start_date,
        planned_end_date=end_date,
    )
    messages.success(request, f"Topic '{topic_name}' added to {unit.unit_name}.")
    return redirect('course_detail', course_id=unit.course_id)


@login_required
def toggle_topic_status(request, topic_id):
    topic = get_object_or_404(Topic, id=topic_id)

    # Check permissions
    if not (request.user.is_principal_role or request.user == topic.unit.course.teacher or request.user.is_superuser):
        messages.error(request, "Permission denied to modify topic status.")
        return redirect('home')

    topic.is_completed = not topic.is_completed
    topic.save()

    status_str = "Completed" if topic.is_completed else "Pending"
    messages.success(request, f"Topic '{topic.topic_name}' marked as {status_str}.")

    # Return JSON for AJAX calls or redirect for standard forms
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({
            'success': True,
            'topic_id': topic.id,
            'unit_id': topic.unit_id,
            'is_completed': topic.is_completed,
            'unit_completion_percentage': topic.unit.get_completion_percentage(),
            'completion_percentage': topic.unit.course.get_completion_percentage(),
            'completed_topics': topic.unit.course.get_completed_topics_count(),
            'total_topics': topic.unit.course.get_total_topics(),
        })

    next_url = request.META.get('HTTP_REFERER', 'teacher_dashboard')
    return redirect(next_url)


# ==============================
# COURSE RESOURCES (UPLOAD / DELETE / DOWNLOAD)
# ==============================
@login_required
@require_POST
def upload_resource(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    if not _user_can_manage_course(request.user, course):
        messages.error(request, "Permission denied to upload resources for this course.")
        return redirect('home')

    title = request.POST.get('title', '').strip()
    description = request.POST.get('description', '').strip()
    unit_id = request.POST.get('unit_id', '').strip()
    uploaded_file = request.FILES.get('file')

    if not title or not uploaded_file:
        messages.error(request, "Resource title and file are required.")
        return _safe_redirect_target(request, request.POST.get('next'), f'/courses/{course.id}/')

    if uploaded_file.size > MAX_UPLOAD_SIZE:
        messages.error(request, "File size exceeds the 10 MB limit.")
        return _safe_redirect_target(request, request.POST.get('next'), f'/courses/{course.id}/')

    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
        messages.error(request, f"File format '{ext}' is not supported.")
        return _safe_redirect_target(request, request.POST.get('next'), f'/courses/{course.id}/')

    unit = None
    if unit_id.isdigit():
        unit = Unit.objects.filter(id=int(unit_id), course=course).first()

    CourseResource.objects.create(
        course=course,
        unit=unit,
        uploaded_by=request.user,
        title=title,
        description=description,
        file=uploaded_file,
    )
    messages.success(request, f"Resource '{title}' uploaded successfully.")
    return _safe_redirect_target(request, request.POST.get('next'), f'/courses/{course.id}/')


@login_required
@require_POST
def delete_resource(request, resource_id):
    resource = get_object_or_404(CourseResource.objects.select_related('course'), id=resource_id)
    course = resource.course
    if not _user_can_manage_course(request.user, course):
        messages.error(request, "Permission denied to delete this resource.")
        return redirect('home')

    title = resource.title
    if resource.file:
        try:
            resource.file.delete(save=False)
        except OSError:
            pass
    resource.delete()
    messages.success(request, f"Resource '{title}' deleted.")
    return _safe_redirect_target(request, request.POST.get('next'), f'/courses/{course.id}/')


@login_required
def download_resource(request, resource_id):
    resource = get_object_or_404(CourseResource.objects.select_related('course'), id=resource_id)
    if not _user_can_view_course(request.user, resource.course):
        messages.error(request, "You do not have access to download this resource.")
        return redirect('home')

    if not resource.file or not resource.file.storage.exists(resource.file.name):
        raise Http404("File not found.")

    return FileResponse(
        resource.file.open('rb'),
        as_attachment=True,
        filename=resource.filename or 'resource',
    )


# ==============================
# COURSE VIDEOS (UPLOAD / DELETE)
# ==============================
@login_required
@require_POST
def upload_video(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    if not _user_can_manage_course(request.user, course):
        messages.error(request, "Permission denied to upload videos for this course.")
        return redirect('home')

    title = request.POST.get('title', '').strip()
    description = request.POST.get('description', '').strip()
    video_url = request.POST.get('video_url', '').strip()
    unit_id = request.POST.get('unit_id', '').strip()
    video_file = request.FILES.get('video_file')

    if not title or (not video_file and not video_url):
        messages.error(request, "Video title and either a video file or video URL are required.")
        return redirect('course_detail', course_id=course.id)

    if video_file:
        if video_file.size > MAX_VIDEO_SIZE:
            messages.error(request, "Video file size exceeds the 50 MB limit.")
            return redirect('course_detail', course_id=course.id)
        ext = os.path.splitext(video_file.name)[1].lower()
        if ext not in ALLOWED_VIDEO_EXTENSIONS:
            messages.error(request, f"Video format '{ext}' is not supported. Use MP4, WebM, MOV, MKV, or AVI.")
            return redirect('course_detail', course_id=course.id)

    unit = None
    if unit_id.isdigit():
        unit = Unit.objects.filter(id=int(unit_id), course=course).first()

    CourseVideo.objects.create(
        course=course,
        unit=unit,
        uploaded_by=request.user,
        title=title,
        description=description,
        video_file=video_file,
        video_url=video_url,
    )
    messages.success(request, f"Video '{title}' added to {course.course_name}.")
    return redirect('course_detail', course_id=course.id)


@login_required
@require_POST
def delete_video(request, video_id):
    video = get_object_or_404(CourseVideo.objects.select_related('course'), id=video_id)
    course = video.course
    if not _user_can_manage_course(request.user, course):
        messages.error(request, "Permission denied to delete this video.")
        return redirect('home')

    title = video.title
    if video.video_file:
        try:
            video.video_file.delete(save=False)
        except OSError:
            pass
    video.delete()
    messages.success(request, f"Video '{title}' deleted.")
    return redirect('course_detail', course_id=course.id)


# ==============================
# COURSE QUIZZES & RESULTS
# ==============================
@login_required
@require_POST
def create_quiz(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    if not _user_can_manage_course(request.user, course):
        messages.error(request, "Permission denied to create quizzes for this course.")
        return redirect('home')

    title = request.POST.get('title', '').strip()
    description = request.POST.get('description', '').strip()
    quiz_date = parse_date(request.POST.get('quiz_date', '') or str(date.today())) or date.today()
    quiz_link = request.POST.get('quiz_link', '').strip()
    attachment = request.FILES.get('attachment')
    try:
        max_marks = float(request.POST.get('max_marks', '100') or 100)
    except ValueError:
        max_marks = 100.0

    if not title:
        messages.error(request, "Quiz title is required.")
        return redirect('course_detail', course_id=course.id)

    if attachment:
        if attachment.size > MAX_UPLOAD_SIZE:
            messages.error(request, "Quiz attachment exceeds 10 MB limit.")
            return redirect('course_detail', course_id=course.id)
        ext = os.path.splitext(attachment.name)[1].lower()
        if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
            messages.error(request, f"File format '{ext}' is not supported.")
            return redirect('course_detail', course_id=course.id)

    quiz = CourseQuiz.objects.create(
        course=course,
        created_by=request.user,
        title=title,
        description=description,
        quiz_date=quiz_date,
        max_marks=max_marks,
        quiz_link=quiz_link,
        attachment=attachment,
    )
    messages.success(request, f"Quiz '{title}' created! Add your questions and answers below.")
    return redirect('quiz_builder', quiz_id=quiz.id)


@login_required
@require_POST
def delete_quiz(request, quiz_id):
    quiz = get_object_or_404(CourseQuiz.objects.select_related('course'), id=quiz_id)
    course = quiz.course
    if not _user_can_manage_course(request.user, course):
        messages.error(request, "Permission denied.")
        return redirect('home')
    title = quiz.title
    if quiz.attachment:
        try:
            quiz.attachment.delete(save=False)
        except OSError:
            pass
    quiz.delete()
    messages.success(request, f"Quiz '{title}' deleted.")
    return redirect('course_detail', course_id=course.id)


@login_required
@require_POST
def upload_quiz_result(request, quiz_id):
    quiz = get_object_or_404(CourseQuiz.objects.select_related('course'), id=quiz_id)
    course = quiz.course
    if not _user_can_manage_course(request.user, course):
        messages.error(request, "Permission denied to upload quiz results.")
        return redirect('home')

    results_csv = request.FILES.get('results_csv')
    if results_csv:
        try:
            decoded = results_csv.read().decode('utf-8-sig')
            reader = csv.DictReader(io.StringIO(decoded))
            updated = 0
            for row in reader:
                uname = (row.get('username') or row.get('student') or '').strip()
                marks_raw = (row.get('marks') or row.get('marks_obtained') or '').strip()
                remarks = (row.get('remarks') or '').strip()
                if not uname or not marks_raw:
                    continue
                student = User.objects.filter(username=uname, role='Student').first()
                if not student:
                    continue
                try:
                    marks = float(marks_raw)
                except ValueError:
                    continue
                QuizResult.objects.update_or_create(
                    quiz=quiz,
                    student=student,
                    defaults={'marks_obtained': marks, 'remarks': remarks},
                )
                updated += 1
            messages.success(request, f"Uploaded {updated} quiz result(s) from CSV.")
        except Exception as exc:
            messages.error(request, f"Failed to parse CSV: {exc}")
        return redirect('course_detail', course_id=course.id)

    student_id = request.POST.get('student_id', '').strip()
    marks_raw = request.POST.get('marks_obtained', '').strip()
    remarks = request.POST.get('remarks', '').strip()

    if not student_id.isdigit() or not marks_raw:
        messages.error(request, "Please select a student and enter valid marks.")
        return redirect('course_detail', course_id=course.id)

    student = get_object_or_404(User, id=int(student_id), role='Student')
    try:
        marks = float(marks_raw)
    except ValueError:
        messages.error(request, "Marks must be a valid number.")
        return redirect('course_detail', course_id=course.id)

    QuizResult.objects.update_or_create(
        quiz=quiz,
        student=student,
        defaults={'marks_obtained': marks, 'remarks': remarks},
    )
    messages.success(request, f"Saved result for {student.username} ({marks}/{quiz.max_marks}).")
    return redirect('course_detail', course_id=course.id)


@login_required
def quiz_builder(request, quiz_id):
    quiz = get_object_or_404(CourseQuiz.objects.select_related('course'), id=quiz_id)
    course = quiz.course
    if not _user_can_manage_course(request.user, course):
        messages.error(request, "Permission denied to edit quiz questions.")
        return redirect('home')

    if request.method == 'POST':
        question_text = request.POST.get('question_text', '').strip()
        option_a = request.POST.get('option_a', '').strip()
        option_b = request.POST.get('option_b', '').strip()
        option_c = request.POST.get('option_c', '').strip()
        option_d = request.POST.get('option_d', '').strip()
        correct_option = request.POST.get('correct_option', 'A').strip().upper()
        explanation = request.POST.get('explanation', '').strip()
        try:
            marks = float(request.POST.get('marks', '1') or 1)
        except ValueError:
            marks = 1.0

        if not question_text or not option_a or not option_b or not option_c or not option_d:
            messages.error(request, "Please fill in the question and all four options (A, B, C, D).")
            return redirect('quiz_builder', quiz_id=quiz.id)

        if correct_option not in ('A', 'B', 'C', 'D'):
            correct_option = 'A'

        QuizQuestion.objects.create(
            quiz=quiz,
            question_text=question_text,
            option_a=option_a,
            option_b=option_b,
            option_c=option_c,
            option_d=option_d,
            correct_option=correct_option,
            marks=marks,
            explanation=explanation,
        )
        messages.success(request, "Question added to quiz!")
        return redirect('quiz_builder', quiz_id=quiz.id)

    questions = quiz.questions.all()
    total_question_marks = sum(q.marks for q in questions)
    return render(request, 'courses/quiz_builder.html', {
        'quiz': quiz,
        'course': course,
        'questions': questions,
        'total_question_marks': total_question_marks,
    })


@login_required
@require_POST
def delete_quiz_question(request, question_id):
    question = get_object_or_404(QuizQuestion.objects.select_related('quiz__course'), id=question_id)
    quiz = question.quiz
    if not _user_can_manage_course(request.user, quiz.course):
        messages.error(request, "Permission denied.")
        return redirect('home')
    question.delete()
    messages.success(request, "Question removed.")
    return redirect('quiz_builder', quiz_id=quiz.id)


@login_required
def take_quiz(request, quiz_id):
    quiz = get_object_or_404(CourseQuiz.objects.select_related('course'), id=quiz_id)
    course = quiz.course
    if not _user_can_view_course(request.user, course):
        messages.error(request, "You must be enrolled in this course to take this quiz.")
        return redirect('home')

    questions = list(quiz.questions.all())
    existing_result = QuizResult.objects.filter(quiz=quiz, student=request.user).first()
    review_items = None

    if request.method == 'POST' and questions:
        total_possible = sum(q.marks for q in questions)
        earned = 0.0
        review_items = []
        for q in questions:
            selected = request.POST.get(f'q_{q.id}', '').strip().upper()
            is_correct = selected == q.correct_option
            if is_correct:
                earned += q.marks
            review_items.append({
                'question': q,
                'selected': selected,
                'is_correct': is_correct,
            })

        # Scale to quiz.max_marks if total_possible differs, or store raw if equal
        final_score = round((earned / total_possible) * quiz.max_marks, 1) if total_possible > 0 else 0.0
        existing_result, _ = QuizResult.objects.update_or_create(
            quiz=quiz,
            student=request.user,
            defaults={
                'marks_obtained': final_score,
                'remarks': f"Auto-graded: {earned:g}/{total_possible:g} pts",
            },
        )
        messages.success(request, f"Quiz submitted! Your score: {final_score} / {quiz.max_marks}")

    return render(request, 'courses/take_quiz.html', {
        'quiz': quiz,
        'course': course,
        'questions': questions,
        'existing_result': existing_result,
        'review_items': review_items,
    })
