import json
from datetime import date
from django.test import TestCase, Client
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from accounts.models import CustomUser
from courses.models import Course, Unit, Topic
from progress.models import DailyProgress, ChatMessage, Complaint


class ProgressAppTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.teacher = CustomUser.objects.create_user(
            username='prof_progress',
            password='Password123!',
            role='Teacher'
        )
        self.student = CustomUser.objects.create_user(
            username='john_student',
            password='Password123!',
            role='Student'
        )
        self.course = Course.objects.create(
            course_name='Operating Systems',
            teacher=self.teacher,
            class_name='MCA Sem 2',
            total_planned_lectures=30
        )
        self.unit = Unit.objects.create(
            course=self.course,
            unit_name='Process Scheduling',
            planned_lectures=6
        )
        self.topic = Topic.objects.create(
            unit=self.unit,
            topic_name='Round Robin Algorithm',
            planned_lectures=2.0,
            planned_start_date=date.today(),
            planned_end_date=date.today(),
            is_completed=False
        )

    def test_add_daily_progress(self):
        self.client.login(username='prof_progress', password='Password123!')
        dummy_file = SimpleUploadedFile("notes.pdf", b"Dummy PDF content", content_type="application/pdf")
        response = self.client.post(reverse('add_progress'), {
            'topic': self.topic.id,
            'date': str(date.today()),
            'lectures': '2.0',
            'notes': 'Explained Round Robin with time quantum 2ms.',
            'is_completed': 'on',
            'attachment': dummy_file
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(DailyProgress.objects.count(), 1)
        self.topic.refresh_from_db()
        self.assertTrue(self.topic.is_completed)

    def test_chat_message_flow_and_ajax(self):
        self.client.login(username='john_student', password='Password123!')
        
        # Post message
        response = self.client.post(
            reverse('chat_room', args=[self.teacher.id]),
            {'message': 'Hello Professor, will there be a lab session tomorrow?'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(ChatMessage.objects.count(), 1)

        # Retrieve messages via AJAX
        get_res = self.client.get(
            reverse('get_messages', args=[self.teacher.id]),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(get_res.status_code, 200)
        json_data = get_res.json()
        self.assertEqual(len(json_data['messages']), 1)
        self.assertEqual(json_data['messages'][0]['sender'], 'john_student')

    def test_student_submit_complaint(self):
        self.client.login(username='john_student', password='Password123!')
        response = self.client.post(reverse('submit_complaint'), {
            'message': 'Projector in Lab 3 is malfunctioning.'
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Complaint.objects.count(), 1)
        complaint = Complaint.objects.first()
        self.assertEqual(complaint.status, 'Pending')
        self.assertEqual(complaint.student, self.student)
