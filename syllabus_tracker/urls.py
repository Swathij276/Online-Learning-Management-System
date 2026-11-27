"""
URL configuration for syllabus_tracker project.
"""
from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static


def healthz(request):
    connection.ensure_connection()
    return JsonResponse({'status': 'ok', 'database': 'connected'})


urlpatterns = [
    path('healthz/', healthz, name='healthz'),
    path('admin/', admin.site.urls),
    
    # Accounts app (Authentication & User Management)
    path('accounts/', include('accounts.urls')),
    path('', include('accounts.urls')),

    # Courses app (Home, Dashboards, Syllabus)
    path('', include('courses.urls')),

    # Progress app (Daily Progress, Chat, Complaints)
    path('progress/', include('progress.urls')),
    path('', include('progress.urls')),

    # Reports app (Student & Teacher reports, PDF/CSV downloads)
    path('report/', include('report.urls')),

    # Mobile REST API v1
    path('api/v1/', include('api.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)