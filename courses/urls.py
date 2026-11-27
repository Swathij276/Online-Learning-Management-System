from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('student-dashboard/', views.student_dashboard, name='student_dashboard'),
    path('teacher-dashboard/', views.teacher_dashboard, name='teacher_dashboard'),
    path('dashboard/', views.home, name='dashboard'),

    # Role-specific Course Lists & Materials
    path('my-courses/', views.student_courses, name='student_courses'),
    path('assigned-courses/', views.teacher_courses, name='teacher_courses'),
    path('materials/', views.course_materials, name='course_materials'),

    # Course CRUD & Details
    path('courses/create/', views.create_course, name='create_course'),
    path('courses/<int:course_id>/', views.course_detail, name='course_detail'),
    path('courses/<int:course_id>/edit/', views.edit_course, name='edit_course'),
    path('courses/<int:course_id>/delete/', views.delete_course, name='delete_course'),

    # Enrollment & Syllabus Management
    path('courses/<int:course_id>/enroll/', views.enroll_course, name='enroll_course'),
    path('courses/<int:course_id>/unenroll/<int:student_id>/', views.unenroll_student, name='unenroll_student'),
    path('courses/<int:course_id>/units/add/', views.add_unit, name='add_unit'),
    path('units/<int:unit_id>/topics/add/', views.add_topic, name='add_topic'),
    path('topic/toggle/<int:topic_id>/', views.toggle_topic_status, name='toggle_topic_status'),
]
