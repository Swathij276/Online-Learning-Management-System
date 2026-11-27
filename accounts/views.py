from django.contrib.auth import authenticate, login, logout
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import IntegrityError
from django.views.decorators.http import require_POST

from .forms import TeacherLoginForm, StudentLoginForm
from .models import CustomUser
from .decorators import principal_required, teacher_required, student_required

from courses.models import Course, Topic
from progress.models import Complaint, DailyProgress


def _redirect_for_user(user):
    if user.is_principal_role:
        return redirect('principal_dashboard')
    if user.is_teacher_role:
        return redirect('teacher_dashboard')
    return redirect('student_dashboard')


@require_POST
def user_logout(request):
    logout(request)
    request.session.flush()
    messages.success(request, "You have been logged out successfully.")
    return redirect('login')


# ==============================
# Unified Common Login
# ==============================
def user_login(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        if not username or not password:
            return render(request, 'login.html', {'error': 'Please enter both username and password.'})

        user = authenticate(request, username=username, password=password)

        if user is not None:
            if request.user.is_authenticated:
                logout(request)
            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")
            return _redirect_for_user(user)
        else:
            return render(request, 'login.html', {'error': 'Invalid username or password.'})

    if request.user.is_authenticated:
        return _redirect_for_user(request.user)

    return render(request, 'login.html')


# ==============================
# Principal / Admin Login
# ==============================
def admin_login(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        user = authenticate(request, username=username, password=password)

        if user is not None and user.is_principal_role:
            if request.user.is_authenticated:
                logout(request)
            login(request, user)
            messages.success(request, "Admin logged in successfully.")
            return redirect('principal_dashboard')
        else:
            return render(request, 'admin_login.html', {'error': 'Invalid Principal / Admin credentials.'})

    if request.user.is_authenticated:
        return _redirect_for_user(request.user)

    return render(request, 'admin_login.html')


# ==============================
# Teacher Login
# ==============================
def teacher_login(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        user = authenticate(request, username=username, password=password)

        if user is not None and user.is_teacher_role:
            if request.user.is_authenticated:
                logout(request)
            login(request, user)
            messages.success(request, f"Welcome, Teacher {user.username}!")
            return redirect('teacher_dashboard')
        else:
            return render(request, 'teacher_login.html', {'error': 'Invalid Teacher credentials.'})

    if request.user.is_authenticated:
        return _redirect_for_user(request.user)

    return render(request, 'teacher_login.html')


# ==============================
# Student Login
# ==============================
def student_login(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        user = authenticate(request, username=username, password=password)

        if user is not None and user.is_student_role:
            if request.user.is_authenticated:
                logout(request)
            login(request, user)
            messages.success(request, f"Welcome, {user.username}!")
            return redirect('student_dashboard')
        else:
            return render(request, 'student_login.html', {'error': 'Invalid Student credentials.'})

    if request.user.is_authenticated:
        return _redirect_for_user(request.user)

    return render(request, 'student_login.html')


# ==============================
# Principal Dashboard
# ==============================
@principal_required
def principal_dashboard(request):
    teachers = CustomUser.objects.filter(role='Teacher', is_superuser=False).order_by('username')
    students = CustomUser.objects.filter(role='Student', is_superuser=False).order_by('username')
    courses = Course.objects.all().select_related('teacher').prefetch_related('units__topics')
    complaints = Complaint.objects.all().select_related('student').order_by('-created_at')

    total_complaints = complaints.count()
    pending_complaints = complaints.filter(status='Pending').count()
    resolved_complaints = complaints.filter(status='Resolved').count()

    dashboard_data = []

    for course in courses:
        total_topics = 0
        completed_topics = 0
        pending_topics = []

        for unit in course.units.all():
            unit_topics = unit.topics.all()
            total_topics += unit_topics.count()
            completed_topics += unit_topics.filter(is_completed=True).count()
            for topic in unit_topics.filter(is_completed=False):
                pending_topics.append(topic.topic_name)

        progress = int((completed_topics / total_topics) * 100) if total_topics > 0 else 0
        pending_percentage = 100 - progress

        dashboard_data.append({
            'course': course,
            'progress': progress,
            'pending_percentage': pending_percentage,
            'pending_topics': pending_topics,
            'completed_topics': completed_topics,
            'total_topics': total_topics,
        })

    context = {
        'teachers': teachers,
        'students': students,
        'courses': courses,
        'dashboard_data': dashboard_data,
        'complaints': complaints,
        'total_complaints': total_complaints,
        'pending_complaints': pending_complaints,
        'resolved_complaints': resolved_complaints,
    }

    return render(request, 'principal_dashboard.html', context)


# ==============================
# Add Teacher
# ==============================
@principal_required
def add_teacher(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()

        if not username or not password:
            messages.error(request, "Username and password are required.")
            return redirect('principal_dashboard')

        if CustomUser.objects.filter(username=username).exists():
            messages.error(request, f"User '{username}' already exists.")
            return redirect('principal_dashboard')

        try:
            CustomUser.objects.create_user(
                username=username,
                password=password,
                role='Teacher'
            )
            messages.success(request, f"Teacher '{username}' added successfully.")
        except Exception as e:
            messages.error(request, f"Failed to create teacher: {str(e)}")

    return redirect('principal_dashboard')


# ==============================
# Delete Teacher
# ==============================
@principal_required
def delete_teacher(request, id):
    teacher = get_object_or_404(CustomUser, id=id, role='Teacher')
    username = teacher.username
    teacher.delete()
    messages.success(request, f"Teacher '{username}' deleted successfully.")
    return redirect('principal_dashboard')


# ==============================
# Add Student
# ==============================
@principal_required
def add_student(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()

        if not username or not password:
            messages.error(request, "Username and password are required.")
            return redirect('principal_dashboard')

        if CustomUser.objects.filter(username=username).exists():
            messages.error(request, f"User '{username}' already exists.")
            return redirect('principal_dashboard')

        try:
            CustomUser.objects.create_user(
                username=username,
                password=password,
                role='Student'
            )
            messages.success(request, f"Student '{username}' added successfully.")
        except Exception as e:
            messages.error(request, f"Failed to create student: {str(e)}")

    return redirect('principal_dashboard')


# ==============================
# Delete Student
# ==============================
@principal_required
def delete_student(request, id):
    student = get_object_or_404(CustomUser, id=id, role='Student')
    username = student.username
    student.delete()
    messages.success(request, f"Student '{username}' deleted successfully.")
    return redirect('principal_dashboard')


# ==============================
# Resolve Complaint
# ==============================
@principal_required
def resolve_complaint(request, id):
    complaint = get_object_or_404(Complaint, id=id)
    complaint.status = 'Resolved'
    complaint.save()
    messages.success(request, "Complaint marked as Resolved.")
    return redirect('principal_dashboard')


# ==============================
# Delete Complaint
# ==============================
@principal_required
def delete_complaint(request, id):
    complaint = get_object_or_404(Complaint, id=id)
    complaint.delete()
    messages.success(request, "Complaint deleted.")
    return redirect('principal_dashboard')


# ==============================
# View User
# ==============================
@principal_required
def view_user(request, id):
    user = get_object_or_404(CustomUser, id=id)
    return render(request, 'view_user.html', {'user_data': user})


# ==============================
# Edit User
# ==============================
@principal_required
def edit_user(request, id):
    user = get_object_or_404(CustomUser, id=id)

    if request.method == 'POST':
        new_username = request.POST.get('username', '').strip()
        new_role = request.POST.get('role', '').strip()

        if not new_username:
            messages.error(request, "Username cannot be empty.")
            return render(request, 'edit_user.html', {'user_data': user})

        # Check if username changed and is already taken
        if new_username != user.username and CustomUser.objects.filter(username=new_username).exists():
            messages.error(request, f"Username '{new_username}' is already taken.")
            return render(request, 'edit_user.html', {'user_data': user})

        user.username = new_username
        if new_role in ('Teacher', 'Student', 'Principal', 'Admin'):
            user.role = new_role
        user.save()

        messages.success(request, f"User '{user.username}' updated successfully.")
        return redirect('principal_dashboard')

    return render(request, 'edit_user.html', {'user_data': user})