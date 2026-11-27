import os
import pytz
from django.utils import timezone


def normalized_role(user):
    if user.is_principal_role:
        return 'principal'
    if user.is_teacher_role:
        return 'teacher'
    return 'student'


def serialize_user(user):
    full_name = f"{user.first_name} {user.last_name}".strip()
    return {
        'id': user.id,
        'username': user.username,
        'email': user.email or '',
        'first_name': user.first_name or '',
        'last_name': user.last_name or '',
        'display_name': full_name or user.username,
        'role': user.effective_role,
        'user_type': normalized_role(user),
        'is_active': user.is_active,
        'last_seen': user.last_seen.isoformat() if user.last_seen else None,
        'date_joined': user.date_joined.isoformat() if user.date_joined else None,
    }


def serialize_topic(topic):
    return {
        'id': topic.id,
        'unit_id': topic.unit_id,
        'unit_name': topic.unit.unit_name,
        'course_id': topic.unit.course_id,
        'course_name': topic.unit.course.course_name,
        'topic_name': topic.topic_name,
        'planned_lectures': topic.planned_lectures,
        'planned_start_date': topic.planned_start_date.isoformat() if topic.planned_start_date else None,
        'planned_end_date': topic.planned_end_date.isoformat() if topic.planned_end_date else None,
        'is_completed': topic.is_completed,
    }


def serialize_unit(unit, include_topics=True):
    topics_qs = unit.topics.all().order_by('id')
    total = topics_qs.count()
    completed = topics_qs.filter(is_completed=True).count()
    pct = int((completed / total) * 100) if total > 0 else 0
    data = {
        'id': unit.id,
        'course_id': unit.course_id,
        'unit_name': unit.unit_name,
        'planned_lectures': unit.planned_lectures,
        'total_topics': total,
        'completed_topics': completed,
        'completion_percentage': pct,
    }
    if include_topics:
        data['topics'] = [serialize_topic(t) for t in topics_qs]
    return data


def serialize_course(course, include_units=False):
    total_topics = course.get_total_topics()
    completed_topics = course.get_completed_topics_count()
    pending_topics = total_topics - completed_topics
    completion = int((completed_topics / total_topics) * 100) if total_topics > 0 else 0
    teacher = course.teacher
    teacher_name = f"{teacher.first_name} {teacher.last_name}".strip() or teacher.username
    data = {
        'id': course.id,
        'course_name': course.course_name,
        'course_code': course.course_code or '',
        'description': course.description or '',
        'class_name': course.class_name,
        'semester': course.semester or '',
        'academic_year': course.academic_year or '',
        'allow_self_enrollment': course.allow_self_enrollment,
        'enrolled_students_count': course.enrollments.count(),
        'teacher_id': teacher.id,
        'teacher_username': teacher.username,
        'teacher_name': teacher_name,
        'total_planned_lectures': course.total_planned_lectures,
        'total_units': course.units.count(),
        'total_topics': total_topics,
        'completed_topics': completed_topics,
        'pending_topics': pending_topics,
        'completion_percentage': completion,
        'is_behind_schedule': completion < 50,
    }
    if include_units:
        data['units'] = [
            serialize_unit(u, include_topics=True)
            for u in course.units.all().prefetch_related('topics').order_by('id')
        ]
    return data


def serialize_daily_progress(log, request=None):
    attachment_url = None
    attachment_name = None
    attachment_ext = None
    if log.attachment:
        attachment_name = os.path.basename(log.attachment.name)
        attachment_ext = os.path.splitext(attachment_name)[1].lower().lstrip('.')
        if request is not None:
            attachment_url = request.build_absolute_uri(log.attachment.url)
        else:
            attachment_url = log.attachment.url

    teacher = log.teacher
    teacher_name = f"{teacher.first_name} {teacher.last_name}".strip() or teacher.username

    return {
        'id': log.id,
        'teacher_id': teacher.id,
        'teacher_name': teacher_name,
        'topic_id': log.topic_id,
        'topic_name': log.topic.topic_name,
        'unit_id': log.topic.unit_id,
        'unit_name': log.topic.unit.unit_name,
        'course_id': log.topic.unit.course_id,
        'course_name': log.topic.unit.course.course_name,
        'date': log.date.isoformat() if log.date else None,
        'lectures_covered': log.lectures_covered,
        'notes': log.notes or '',
        'attachment_url': attachment_url,
        'attachment_name': attachment_name,
        'attachment_ext': attachment_ext,
    }


def serialize_chat_message(msg, current_user):
    ist = pytz.timezone('Asia/Kolkata')
    local_time = timezone.localtime(msg.timestamp, ist)
    sender_name = f"{msg.sender.first_name} {msg.sender.last_name}".strip() or msg.sender.username
    receiver_name = f"{msg.receiver.first_name} {msg.receiver.last_name}".strip() or msg.receiver.username
    return {
        'id': msg.id,
        'sender_id': msg.sender_id,
        'receiver_id': msg.receiver_id,
        'sender_username': msg.sender.username,
        'sender_name': sender_name,
        'sender_role': msg.sender.effective_role,
        'receiver_username': msg.receiver.username,
        'receiver_name': receiver_name,
        'receiver_role': msg.receiver.effective_role,
        'message': msg.message,
        'is_read': msg.is_read,
        'is_me': msg.sender_id == current_user.id,
        'timestamp': msg.timestamp.isoformat(),
        'time': local_time.strftime('%I:%M %p'),
        'date': local_time.strftime('%d %b %Y'),
    }


def serialize_complaint(complaint):
    student = complaint.student
    student_name = f"{student.first_name} {student.last_name}".strip() or student.username
    return {
        'id': complaint.id,
        'student_id': student.id,
        'student_username': student.username,
        'student_name': student_name,
        'message': complaint.message,
        'status': complaint.status,
        'created_at': complaint.created_at.isoformat() if complaint.created_at else None,
    }

