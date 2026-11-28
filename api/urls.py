from django.urls import path
from . import views

urlpatterns = [
    # Auth & Profile
    path('auth/login/', views.api_login, name='api_login'),
    path('auth/refresh/', views.api_refresh, name='api_refresh'),
    path('auth/logout/', views.api_logout, name='api_logout'),
    path('auth/profile/', views.api_profile, name='api_profile'),
    path('auth/change-password/', views.api_change_password, name='api_change_password'),

    # Dashboards
    path('student/dashboard/', views.api_student_dashboard, name='api_student_dashboard'),
    path('teacher/dashboard/', views.api_teacher_dashboard, name='api_teacher_dashboard'),
    path('principal/dashboard/', views.api_principal_dashboard, name='api_principal_dashboard'),

    # Courses & Topics
    path('courses/', views.api_courses_list, name='api_courses_list'),
    path('courses/available/', views.api_available_courses, name='api_available_courses'),
    path('courses/<int:course_id>/', views.api_course_detail, name='api_course_detail'),
    path('courses/<int:course_id>/enroll/', views.api_course_enroll, name='api_course_enroll'),
    path('courses/<int:course_id>/enrollments/', views.api_course_enrollments, name='api_course_enrollments'),
    path('topics/<int:topic_id>/toggle/', views.api_toggle_topic, name='api_toggle_topic'),

    # Lecture Logs & Materials
    path('lecture-logs/', views.api_lecture_logs, name='api_lecture_logs'),
    path('materials/', views.api_materials_list, name='api_materials'),

    # Messaging
    path('chat/contacts/', views.api_chat_contacts, name='api_chat_contacts'),
    path('chat/<int:user_id>/', views.api_chat_messages, name='api_chat_messages'),

    # Complaints
    path('complaints/', views.api_complaints, name='api_complaints'),
    path('complaints/<int:complaint_id>/resolve/', views.api_resolve_complaint, name='api_resolve_complaint'),
    path('complaints/<int:complaint_id>/', views.api_delete_complaint, name='api_delete_complaint'),

    # Principal User Management
    path('principal/users/', views.api_principal_users, name='api_principal_users'),
    path('principal/users/<int:user_id>/', views.api_principal_user_detail, name='api_principal_user_detail'),

    # Reports
    path('reports/summary/', views.api_report_summary, name='api_report_summary'),
    path('reports/download/pdf/', views.api_report_download_pdf, name='api_report_download_pdf'),
    path('reports/download/csv/', views.api_report_download_csv, name='api_report_download_csv'),

    # AI Academic Assistant
    path('ai/conversations/', views.api_ai_conversations, name='api_ai_conversations'),
    path('ai/conversations/<int:conv_id>/', views.api_ai_conversation_detail, name='api_ai_conversation_detail'),
    path('ai/ask/', views.api_ai_ask, name='api_ai_ask'),
]

