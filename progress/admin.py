from django.contrib import admin
from .models import DailyProgress, ChatMessage, Complaint


@admin.register(DailyProgress)
class DailyProgressAdmin(admin.ModelAdmin):
    list_display = ('topic', 'teacher', 'date', 'lectures_covered', 'attachment')
    search_fields = ('topic__topic_name', 'teacher__username', 'notes')
    list_filter = ('date', 'teacher')


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ('sender', 'receiver', 'message', 'timestamp')
    search_fields = ('sender__username', 'receiver__username', 'message')
    list_filter = ('timestamp',)


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ('student', 'message', 'status', 'created_at')
    search_fields = ('student__username', 'message')
    list_filter = ('status', 'created_at')