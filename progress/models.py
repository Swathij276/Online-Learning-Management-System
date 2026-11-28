from django.db import models
from django.conf import settings
from courses.models import Topic


# ==============================
# DAILY PROGRESS
# ==============================
class DailyProgress(models.Model):
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='daily_progress_entries'
    )
    topic = models.ForeignKey(
        Topic,
        on_delete=models.CASCADE,
        related_name='daily_progress_logs'
    )
    date = models.DateField()
    lectures_covered = models.FloatField(default=0)
    notes = models.TextField(blank=True, null=True)
    attachment = models.FileField(
        upload_to='progress_files/',
        blank=True,
        null=True
    )

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f"{self.topic.topic_name} - {self.date}"


# ==============================
# CHAT MESSAGE
# ==============================
class ChatMessage(models.Model):
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='chat_sent_messages'
    )
    receiver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='chat_received_messages'
    )
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp']

    def __str__(self):
        return f"{self.sender.username} → {self.receiver.username}"


# ==============================
# COMPLAINTS
# ==============================
class Complaint(models.Model):
    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Resolved', 'Resolved')
    ]

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='complaints'
    )
    message = models.TextField()
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='Pending'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.student.username} - {self.status}"


# ==============================
# STUDENT DOUBTS (ASK FACULTY)
# ==============================
class StudentDoubt(models.Model):
    STATUS_CHOICES = [
        ('Open', 'Open'),
        ('Answered', 'Answered'),
    ]

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='asked_doubts'
    )
    course = models.ForeignKey(
        'courses.Course',
        on_delete=models.CASCADE,
        related_name='doubts'
    )
    faculty = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='received_doubts'
    )
    subject = models.CharField(max_length=200)
    question = models.TextField()
    answer = models.TextField(blank=True, default='')
    status = models.CharField(
        max_length=15,
        choices=STATUS_CHOICES,
        default='Open'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.student.username} -> {self.faculty.username}: {self.subject}"


# ==============================
# AI ACADEMIC ASSISTANT HISTORY
# ==============================
class AIConversation(models.Model):
    MODE_CHOICES = [
        ('learn', 'Learn Mode'),
        ('exam_prep', 'Exam Preparation'),
        ('quiz', 'Quiz Mode'),
        ('study_planner', 'Study Planner'),
        ('doubt_solver', 'Doubt Solver'),
        ('notes_summarizer', 'Notes Summarizer'),
        ('assignment', 'Assignment Assistant'),
        ('flashcards', 'Flashcards'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='ai_conversations'
    )
    course = models.ForeignKey(
        'courses.Course',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ai_conversations'
    )
    title = models.CharField(max_length=200, default='New Academic Chat')
    mode = models.CharField(max_length=30, choices=MODE_CHOICES, default='learn')
    current_topic = models.CharField(max_length=200, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f"{self.user.username} - {self.title} ({self.mode})"


class AIMessage(models.Model):
    ROLE_CHOICES = [
        ('user', 'User'),
        ('assistant', 'Assistant'),
    ]

    conversation = models.ForeignKey(
        AIConversation,
        on_delete=models.CASCADE,
        related_name='messages'
    )
    role = models.CharField(max_length=15, choices=ROLE_CHOICES)
    mode = models.CharField(max_length=30, default='learn')
    content = models.TextField()
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f"[{self.role}] {self.content[:50]}"