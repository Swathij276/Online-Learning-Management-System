import os
import pytz
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.contrib.auth import get_user_model

from .models import DailyProgress, ChatMessage, Complaint
from courses.models import Topic
from accounts.decorators import teacher_required, student_required

User = get_user_model()

ALLOWED_ATTACHMENT_EXTENSIONS = {
    '.pdf', '.doc', '.docx', '.txt', '.png', '.jpg', '.jpeg', '.ppt', '.pptx', '.zip'
}
MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10 MB


def can_chat(user_a, user_b):
    """Return True if user_a and user_b are permitted to message each other."""
    if not user_a or not user_b or user_a.id == user_b.id:
        return False
    if not user_b.is_active:
        return False
    if user_a.is_principal_role or user_b.is_principal_role:
        return True
    if user_a.is_teacher_role and user_b.is_student_role:
        return True
    if user_a.is_student_role and user_b.is_teacher_role:
        return True
    return False


def get_chat_contacts(current_user):
    """Return queryset of users that current_user is authorized to chat with."""
    base_qs = User.objects.filter(is_active=True).exclude(id=current_user.id)
    if current_user.is_principal_role:
        return base_qs.order_by('role', 'username')
    if current_user.is_teacher_role:
        return base_qs.filter(
            (Q(role='Student') & Q(is_superuser=False))
            | Q(role__in=['Principal', 'Admin'])
            | Q(is_superuser=True)
        ).order_by('role', 'username')
    if current_user.is_student_role:
        return base_qs.filter(
            (Q(role='Teacher') & Q(is_superuser=False))
            | Q(role__in=['Principal', 'Admin'])
            | Q(is_superuser=True)
        ).order_by('role', 'username')
    return User.objects.none()


# ==============================
# ADD DAILY PROGRESS
# ==============================
@teacher_required
def add_progress(request):
    if request.user.is_superuser or request.user.is_principal_role:
        topics = Topic.objects.all().select_related('unit__course')
    else:
        topics = Topic.objects.filter(unit__course__teacher=request.user).select_related('unit__course')

    if request.method == 'POST':
        topic_id = request.POST.get('topic')
        progress_date = request.POST.get('date')
        lectures = request.POST.get('lectures', '0')
        notes = request.POST.get('notes', '').strip()
        mark_completed = request.POST.get('is_completed') == 'on'
        attachment = request.FILES.get('attachment')

        if not topic_id or not progress_date:
            messages.error(request, "Please select a topic and enter a valid date.")
            return render(request, 'add_progress.html', {'topics': topics})

        topic = get_object_or_404(Topic.objects.select_related('unit__course'), id=topic_id)
        if not (request.user.is_principal_role or request.user.is_superuser or topic.unit.course.teacher_id == request.user.id):
            messages.error(request, "You can only log progress for your assigned courses.")
            return redirect('teacher_dashboard')

        # Validate file upload
        if attachment:
            if attachment.size > MAX_UPLOAD_SIZE:
                messages.error(request, "File size exceeds the 10 MB limit.")
                return render(request, 'add_progress.html', {'topics': topics})

            ext = os.path.splitext(attachment.name)[1].lower()
            if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
                messages.error(request, f"File format '{ext}' is not supported.")
                return render(request, 'add_progress.html', {'topics': topics})

        try:
            lectures_count = float(lectures) if lectures else 0.0
        except ValueError:
            lectures_count = 0.0

        # Save Progress Log
        DailyProgress.objects.create(
            teacher=request.user,
            topic=topic,
            date=progress_date,
            lectures_covered=lectures_count,
            notes=notes,
            attachment=attachment
        )

        if mark_completed:
            topic.is_completed = True
            topic.save()

        messages.success(request, f"Daily progress for '{topic.topic_name}' logged successfully!")
        return redirect('teacher_dashboard')

    return render(request, 'add_progress.html', {'topics': topics})


# ==============================
# CHAT SELECT PAGE
# ==============================
@login_required
def chat_select(request):
    current_user = request.user
    users = get_chat_contacts(current_user)

    contacts = []
    for u in users:
        unread_count = ChatMessage.objects.filter(
            sender=u, receiver=current_user, is_read=False
        ).count()
        last_msg = ChatMessage.objects.filter(
            Q(sender=current_user, receiver=u) | Q(sender=u, receiver=current_user)
        ).order_by('-timestamp').first()
        contacts.append({
            'user': u,
            'effective_role': u.effective_role,
            'unread_count': unread_count,
            'last_message': last_msg,
        })

    return render(request, 'chat_select.html', {
        'users': users,
        'contacts': contacts,
    })


# ==============================
# TEACHER CHAT SELECT
# ==============================
@teacher_required
def teacher_chat(request):
    students = User.objects.filter(role='Student', is_superuser=False, is_active=True).order_by('username')
    principals = User.objects.filter(
        Q(role__in=['Principal', 'Admin']) | Q(is_superuser=True),
        is_active=True,
    ).exclude(id=request.user.id).order_by('username')
    return render(request, 'teacher_chat.html', {
        'students': students,
        'principals': principals
    })


# ==============================
# CHAT ROOM
# ==============================
@login_required
def chat_room(request, user_id):
    receiver = get_object_or_404(User, id=user_id)
    if not can_chat(request.user, receiver):
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'status': 'error', 'error': 'Permission denied.'}, status=403)
        messages.error(request, "You are not authorized to message this user.")
        return redirect('chat_select')

    if request.method == 'POST':
        msg_text = request.POST.get('message', '').strip()
        if msg_text:
            msg_obj = ChatMessage.objects.create(
                sender=request.user,
                receiver=receiver,
                message=msg_text
            )
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                ist = pytz.timezone('Asia/Kolkata')
                local_time = timezone.localtime(msg_obj.timestamp, ist)
                return JsonResponse({
                    'status': 'ok',
                    'id': msg_obj.id,
                    'message': msg_obj.message,
                    'sender': request.user.username,
                    'sender_role': request.user.effective_role,
                    'receiver': receiver.username,
                    'receiver_role': receiver.effective_role,
                    'is_read': msg_obj.is_read,
                    'time': local_time.strftime("%I:%M %p"),
                    'date': local_time.strftime("%d %b %Y"),
                    'is_me': True
                })

        return redirect('chat_room', user_id=user_id)

    # Mark incoming messages as read when opening the conversation
    ChatMessage.objects.filter(
        sender=receiver, receiver=request.user, is_read=False
    ).update(is_read=True)

    chat_messages = ChatMessage.objects.filter(
        Q(sender=request.user, receiver=receiver) | Q(sender=receiver, receiver=request.user)
    ).select_related('sender', 'receiver').order_by('timestamp')

    return render(request, 'chat_room.html', {
        'messages': chat_messages,
        'receiver': receiver
    })


# ==============================
# AJAX FETCH MESSAGES
# ==============================
@login_required
def get_messages(request, user_id):
    receiver = get_object_or_404(User, id=user_id)
    if not can_chat(request.user, receiver):
        return JsonResponse({'error': 'Permission denied.'}, status=403)

    ChatMessage.objects.filter(
        sender=receiver, receiver=request.user, is_read=False
    ).update(is_read=True)

    chat_messages = ChatMessage.objects.filter(
        Q(sender=request.user, receiver=receiver) | Q(sender=receiver, receiver=request.user)
    ).select_related('sender', 'receiver').order_by('timestamp')

    ist = pytz.timezone('Asia/Kolkata')
    data = []

    for msg in chat_messages:
        local_time = timezone.localtime(msg.timestamp, ist)
        data.append({
            'id': msg.id,
            'message': msg.message,
            'sender': msg.sender.username,
            'sender_role': msg.sender.effective_role,
            'receiver': msg.receiver.username,
            'receiver_role': msg.receiver.effective_role,
            'is_read': msg.is_read,
            'is_me': (msg.sender_id == request.user.id),
            'time': local_time.strftime("%I:%M %p"),
            'date': local_time.strftime("%d %b %Y")
        })

    return JsonResponse({'messages': data})


# ==============================
# SUBMIT COMPLAINT
# ==============================
@student_required
def submit_complaint(request):
    if request.method == 'POST':
        msg = request.POST.get('message', '').strip()
        if not msg:
            messages.error(request, "Complaint message cannot be empty.")
            return redirect('submit_complaint')

        Complaint.objects.create(
            student=request.user,
            message=msg
        )
        messages.success(request, "Complaint submitted successfully! The administration will review it.")
        return redirect('submit_complaint')

    complaints = Complaint.objects.filter(student=request.user).order_by('-created_at')
    return render(request, 'submit_complaint.html', {'complaints': complaints})
