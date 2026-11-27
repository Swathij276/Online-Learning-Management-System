from django.urls import path
from . import views

urlpatterns = [
    # Daily Progress
    path('add-progress/', views.add_progress, name='add_progress'),

    # Chat System
    path('chat-select/', views.chat_select, name='chat_select'),
    path('teacher-chat/', views.teacher_chat, name='teacher_chat'),
    path('chat/<int:user_id>/', views.chat_room, name='chat_room'),
    path('get-messages/<int:user_id>/', views.get_messages, name='get_messages'),

    # Complaint System
    path('complaint/', views.submit_complaint, name='submit_complaint'),
]