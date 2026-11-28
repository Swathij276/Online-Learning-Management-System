from django.urls import path
from . import views

urlpatterns = [
    # Common Login & Registration
    path('login/', views.user_login, name='login'),
    path('register/', views.user_register, name='register'),

    # Role-specific Logins
    path('teacher/login/', views.teacher_login, name='teacher_login'),
    path('student/login/', views.student_login, name='student_login'),
    path('admin-login/', views.admin_login, name='admin_login'),

    # Principal Dashboard
    path('principal-dashboard/', views.principal_dashboard, name='principal_dashboard'),

    # User Management
    path('add-teacher/', views.add_teacher, name='add_teacher'),
    path('approve-teacher/<int:id>/', views.approve_teacher, name='approve_teacher'),
    path('reject-teacher/<int:id>/', views.reject_teacher, name='reject_teacher'),
    path('delete-teacher/<int:id>/', views.delete_teacher, name='delete_teacher'),
    path('add-student/', views.add_student, name='add_student'),
    path('delete-student/<int:id>/', views.delete_student, name='delete_student'),
    path('view-user/<int:id>/', views.view_user, name='view_user'),
    path('edit-user/<int:id>/', views.edit_user, name='edit_user'),

    # Complaint Management
    path('resolve-complaint/<int:id>/', views.resolve_complaint, name='resolve_complaint'),
    path('delete-complaint/<int:id>/', views.delete_complaint, name='delete_complaint'),

    # Logout
    path('logout/', views.user_logout, name='logout'),
]