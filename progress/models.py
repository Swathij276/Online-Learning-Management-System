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