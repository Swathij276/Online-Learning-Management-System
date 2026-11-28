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

    # Student Doubts (Ask Faculty) & AI Academic Assistant
    path('doubts/', views.doubts_portal, name='doubts_portal'),
    path('doubts/<int:doubt_id>/answer/', views.answer_doubt, name='answer_doubt'),
    path('ai-assistant/', views.ai_assistant, name='ai_assistant'),
    path('ai-assistant/ask/', views.ai_assistant_ask, name='ai_assistant_ask'),
    path('ai-assistant/conversations/', views.ai_conversations, name='ai_conversations'),
    path('ai-assistant/conversations/<int:conv_id>/', views.ai_conversation_detail, name='ai_conversation_detail'),
]