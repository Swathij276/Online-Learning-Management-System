import json
import os
import pytz
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.views.decorators.http import require_POST

from .models import AIConversation, AIMessage, DailyProgress, ChatMessage, Complaint, StudentDoubt
from courses.models import Course, CourseResource, Enrollment, Topic
from accounts.decorators import teacher_required, student_required
from .ai_service import (
    VALID_MODES,
    check_rate_limit,
    extract_document_text_from_bytes,
    generate_ai_reply,
    get_accessible_courses,
)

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


# ==============================
# STUDENT DOUBT PORTAL (ASK FACULTY)
# ==============================
@login_required
def doubts_portal(request):
    user = request.user

    if request.method == 'POST':
        if not user.is_student_role:
            messages.error(request, "Only students can submit doubts.")
            return redirect('doubts_portal')

        course_id = request.POST.get('course_id', '').strip()
        subject = request.POST.get('subject', '').strip()
        question = request.POST.get('question', '').strip()

        if not course_id.isdigit() or not subject or not question:
            messages.error(request, "Please select a course and enter both a subject and your question.")
            return redirect('doubts_portal')

        enrollment = Enrollment.objects.filter(student=user, course_id=int(course_id)).select_related('course__teacher').first()
        if enrollment is None:
            messages.error(request, "You can only ask doubts for courses you are enrolled in.")
            return redirect('doubts_portal')

        course = enrollment.course
        StudentDoubt.objects.create(
            student=user,
            course=course,
            faculty=course.teacher,
            subject=subject,
            question=question,
        )
        messages.success(request, f"Your doubt has been sent to {course.teacher.username}.")
        return redirect('doubts_portal')

    status_filter = request.GET.get('status', '').strip()
    if user.is_principal_role or user.is_superuser:
        doubts_qs = StudentDoubt.objects.all()
        courses = Course.objects.all().order_by('course_name')
    elif user.is_teacher_role:
        doubts_qs = StudentDoubt.objects.filter(Q(faculty=user) | Q(course__teacher=user)).distinct()
        courses = Course.objects.filter(teacher=user).order_by('course_name')
    else:
        doubts_qs = StudentDoubt.objects.filter(student=user)
        enrolled_ids = Enrollment.objects.filter(student=user).values_list('course_id', flat=True)
        courses = Course.objects.filter(id__in=enrolled_ids).select_related('teacher').order_by('course_name')

    doubts_qs = doubts_qs.select_related('student', 'faculty', 'course')
    if status_filter in ('Open', 'Answered'):
        doubts_qs = doubts_qs.filter(status=status_filter)

    return render(request, 'courses/doubts.html', {
        'doubts': doubts_qs,
        'courses': courses,
        'status_filter': status_filter,
        'is_student': user.is_student_role,
        'can_answer': user.is_teacher_role or user.is_principal_role or user.is_superuser,
    })


@login_required
@require_POST
def answer_doubt(request, doubt_id):
    doubt = get_object_or_404(StudentDoubt.objects.select_related('course'), id=doubt_id)
    user = request.user
    if not (user.is_principal_role or user.is_superuser or doubt.faculty_id == user.id or doubt.course.teacher_id == user.id):
        messages.error(request, "Permission denied to answer this doubt.")
        return redirect('doubts_portal')

    answer = request.POST.get('answer', '').strip()
    if not answer:
        messages.error(request, "Answer cannot be empty.")
        return redirect('doubts_portal')

    doubt.answer = answer
    doubt.status = 'Answered'
    doubt.answered_at = timezone.now()
    doubt.save(update_fields=['answer', 'status', 'answered_at'])
    messages.success(request, f"Reply sent to {doubt.student.username}.")
    return redirect('doubts_portal')


# ==============================
# AI ACADEMIC ASSISTANT
# ==============================
def serialize_ai_conversation(conv):
    return {
        'id': conv.id,
        'title': conv.title,
        'mode': conv.mode,
        'course_id': conv.course_id,
        'course_name': conv.course.course_name if conv.course else None,
        'current_topic': conv.current_topic,
        'updated_at': conv.updated_at.isoformat(),
    }


def serialize_ai_message(msg):
    meta = msg.metadata or {}
    return {
        'id': msg.id,
        'role': msg.role,
        'mode': msg.mode,
        'content': msg.content,
        'metadata': meta,
        'quiz_data': meta.get('quiz_data'),
        'created_at': msg.created_at.isoformat(),
    }


def handle_ai_conversations(request):
    convs = AIConversation.objects.filter(user=request.user).select_related('course').order_by('-updated_at')[:30]
    return JsonResponse({
        'success': True,
        'conversations': [serialize_ai_conversation(c) for c in convs],
    })


def handle_ai_conversation_detail(request, conv_id):
    conv = get_object_or_404(AIConversation.objects.select_related('course'), id=conv_id, user=request.user)
    if request.method == 'DELETE':
        conv.delete()
        return JsonResponse({'success': True, 'message': 'Conversation deleted.'})

    msgs = conv.messages.all().order_by('created_at', 'id')
    return JsonResponse({
        'success': True,
        'conversation': serialize_ai_conversation(conv),
        'messages': [serialize_ai_message(m) for m in msgs],
    })


def handle_ai_ask(request):
    if not check_rate_limit(request.user.id):
        return JsonResponse(
            {'success': False, 'error': 'Too many AI requests. Please wait a moment and try again.'},
            status=429,
        )

    if request.content_type and 'multipart/form-data' in request.content_type:
        question = (request.POST.get('question') or '').strip()
        mode = (request.POST.get('mode') or 'learn').strip()
        course_id = request.POST.get('course_id')
        conv_id = request.POST.get('conversation_id')
        difficulty = (request.POST.get('difficulty') or 'medium').strip().lower()
        regenerate = str(request.POST.get('regenerate', '')).lower() in ('true', '1')
        uploaded_doc = request.FILES.get('document')
    else:
        try:
            body = json.loads(request.body.decode('utf-8')) if request.body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JsonResponse({'success': False, 'error': 'Invalid JSON payload.'}, status=400)
        question = (body.get('question') or '').strip()
        mode = (body.get('mode') or 'learn').strip()
        course_id = body.get('course_id')
        conv_id = body.get('conversation_id')
        difficulty = (body.get('difficulty') or 'medium').strip().lower()
        regenerate = bool(body.get('regenerate'))
        uploaded_doc = None

    if mode not in VALID_MODES:
        mode = 'learn'

    doc_title = ''
    doc_text = ''
    if uploaded_doc:
        if uploaded_doc.size > MAX_UPLOAD_SIZE:
            return JsonResponse({'success': False, 'error': 'Document size exceeds 10 MB limit.'}, status=400)
        doc_title = uploaded_doc.name
        doc_text, ok, err = extract_document_text_from_bytes(uploaded_doc.name, uploaded_doc.read())
        if not ok:
            return JsonResponse({'success': False, 'error': err or 'Unable to read document.'}, status=400)

    courses = list(get_accessible_courses(request.user))
    selected_course = None
    if course_id and str(course_id).isdigit():
        selected_course = next((c for c in courses if c.id == int(course_id)), None)
        if selected_course:
            courses = [selected_course]

    conversation = None
    if conv_id and str(conv_id).isdigit():
        conversation = AIConversation.objects.filter(id=int(conv_id), user=request.user).first()
        if conversation is None:
            return JsonResponse({'success': False, 'error': 'Conversation not found.'}, status=404)

    if regenerate and conversation is not None:
        last_user_msg = conversation.messages.filter(role='user').order_by('-created_at', '-id').first()
        if last_user_msg is None:
            return JsonResponse({'success': False, 'error': 'Nothing to regenerate.'}, status=400)
        question = last_user_msg.content
        conversation.messages.filter(role='assistant', id__gt=last_user_msg.id).delete()
    else:
        if not question:
            return JsonResponse({'success': False, 'error': 'Please enter your academic question or doubt.'}, status=400)
        if conversation is None:
            title = question[:55] + ('…' if len(question) > 55 else '')
            conversation = AIConversation.objects.create(
                user=request.user,
                course=selected_course,
                title=title,
                mode=mode,
            )
        AIMessage.objects.create(
            conversation=conversation,
            role='user',
            mode=mode,
            content=question,
            metadata={'document': doc_title} if doc_title else {},
        )

    content, metadata, provider = generate_ai_reply(
        user=request.user,
        conversation=conversation,
        question=question,
        mode=mode,
        courses=courses,
        doc_title=doc_title,
        doc_text=doc_text,
        difficulty=difficulty,
    )

    ai_msg = AIMessage.objects.create(
        conversation=conversation,
        role='assistant',
        mode=mode,
        content=content,
        metadata=metadata,
    )

    return JsonResponse({
        'success': True,
        'answer': content,
        'mode': mode,
        'provider': provider,
        'conversation': serialize_ai_conversation(conversation),
        'message': serialize_ai_message(ai_msg),
    })


@login_required
def ai_assistant(request):
    courses = get_accessible_courses(request.user).order_by('course_name')
    conversations = AIConversation.objects.filter(user=request.user).select_related('course').order_by('-updated_at')[:30]
    return render(request, 'courses/ai_assistant.html', {
        'courses': courses,
        'conversations': conversations,
        'modes': AIConversation.MODE_CHOICES,
    })


@login_required
def ai_conversations(request):
    if request.method != 'GET':
        return JsonResponse({'success': False, 'error': 'Method not allowed.'}, status=405)
    return handle_ai_conversations(request)


@login_required
def ai_conversation_detail(request, conv_id):
    if request.method not in ('GET', 'DELETE'):
        return JsonResponse({'success': False, 'error': 'Method not allowed.'}, status=405)
    return handle_ai_conversation_detail(request, conv_id)


@login_required
@require_POST
def ai_assistant_ask(request):
    return handle_ai_ask(request)
