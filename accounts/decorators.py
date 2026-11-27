from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages


def teacher_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.warning(request, "Please log in to access the teacher portal.")
            return redirect('teacher_login')
        if request.user.is_teacher_role or request.user.is_superuser:
            return view_func(request, *args, **kwargs)
        messages.error(request, "Access denied: Teacher privileges required.")
        return redirect('home')
    return wrapper


def student_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.warning(request, "Please log in to access the student portal.")
            return redirect('student_login')
        if request.user.is_student_role:
            return view_func(request, *args, **kwargs)
        messages.error(request, "Access denied: Student privileges required.")
        return redirect('home')
    return wrapper


def principal_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.warning(request, "Please log in to access the admin portal.")
            return redirect('admin_login')
        if request.user.is_principal_role:
            return view_func(request, *args, **kwargs)
        messages.error(request, "Access denied: Administrator privileges required.")
        return redirect('home')
    return wrapper