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

    def test_student_doubt_portal_and_ai_assistant(self):
        from courses.models import Enrollment
        from .models import StudentDoubt

        Enrollment.objects.create(student=self.student, course=self.course)

        # Student submits doubt to faculty
        self.client.login(username='john_student', password='Password123!')
        res = self.client.post(reverse('doubts_portal'), {
            'course_id': self.course.id,
            'subject': 'Round Robin Quantum',
            'question': 'How does time quantum affect turnaround time?',
        })
        self.assertEqual(res.status_code, 302)
        doubt = StudentDoubt.objects.get(subject='Round Robin Quantum')
        self.assertEqual(doubt.faculty, self.teacher)
        self.assertEqual(doubt.status, 'Open')

        # Student asks AI assistant
        ai_page = self.client.get(reverse('ai_assistant'))
        self.assertEqual(ai_page.status_code, 200)
        ai_res = self.client.post(
            reverse('ai_assistant_ask'),
            data=json.dumps({'question': 'Explain Round Robin', 'course_id': self.course.id}),
            content_type='application/json',
        )
        self.assertEqual(ai_res.status_code, 200)
        self.assertTrue(ai_res.json()['success'])
        self.assertIn('Round Robin Algorithm', ai_res.json()['answer'])

        # Faculty answers doubt
        self.client.login(username='prof_progress', password='Password123!')
        ans_res = self.client.post(reverse('answer_doubt', args=[doubt.id]), {
            'answer': 'Smaller quantum increases context switches; larger quantum approaches FCFS.',
        })
        self.assertEqual(ans_res.status_code, 302)
        doubt.refresh_from_db()
        self.assertEqual(doubt.status, 'Answered')
        self.assertIn('context switches', doubt.answer)

    def test_ai_academic_assistant_modes_context_upload_and_isolation(self):
        from django.core.cache import cache
        from courses.models import Enrollment
        from .models import AIConversation, AIMessage

        cache.clear()
        Enrollment.objects.create(student=self.student, course=self.course)
        self.client.login(username='john_student', password='Password123!')

        # 1. Empty query rejected (400)
        empty_res = self.client.post(
            reverse('ai_assistant_ask'),
            data=json.dumps({'question': '   ', 'mode': 'learn'}),
            content_type='application/json',
        )
        self.assertEqual(empty_res.status_code, 400)

        # 2. Learn mode creates conversation & preserves topic
        learn_res = self.client.post(
            reverse('ai_assistant_ask'),
            data=json.dumps({
                'question': 'Explain CPU scheduling and Round Robin',
                'mode': 'learn',
                'course_id': self.course.id,
            }),
            content_type='application/json',
        )
        self.assertEqual(learn_res.status_code, 200)
        learn_data = learn_res.json()
        self.assertTrue(learn_data['success'])
        conv_id = learn_data['conversation']['id']
        self.assertEqual(learn_data['conversation']['mode'], 'learn')
        self.assertTrue(learn_data['conversation']['current_topic'])

        # 3. Follow-up in Exam Prep mode switches mode & keeps conversation
        exam_res = self.client.post(
            reverse('ai_assistant_ask'),
            data=json.dumps({
                'question': 'Now explain it for 5 marks',
                'mode': 'exam_prep',
                'conversation_id': conv_id,
                'course_id': self.course.id,
            }),
            content_type='application/json',
        )
        self.assertEqual(exam_res.status_code, 200)
        exam_data = exam_res.json()
        self.assertEqual(exam_data['conversation']['id'], conv_id)
        self.assertEqual(exam_data['conversation']['mode'], 'exam_prep')
        self.assertIn('Exam-Oriented Answer', exam_data['answer'])

        # 4. Quiz mode returns structured quiz_data
        quiz_res = self.client.post(
            reverse('ai_assistant_ask'),
            data=json.dumps({
                'question': 'Generate MCQs on Round Robin',
                'mode': 'quiz',
                'difficulty': 'Medium',
                'conversation_id': conv_id,
                'course_id': self.course.id,
            }),
            content_type='application/json',
        )
        self.assertEqual(quiz_res.status_code, 200)
        quiz_data = quiz_res.json()['message'].get('quiz_data')
        self.assertIsNotNone(quiz_data)
        self.assertTrue(len(quiz_data['questions']) >= 1)
        self.assertIn('correct_answer', quiz_data['questions'][0])
        self.assertIn('explanation', quiz_data['questions'][0])

        # 5. Remaining modes work cleanly
        for mode_key in ('study_planner', 'doubt_solver', 'notes_summarizer', 'assignment', 'flashcards'):
            m_res = self.client.post(
                reverse('ai_assistant_ask'),
                data=json.dumps({
                    'question': f'Help me with {mode_key}',
                    'mode': mode_key,
                    'conversation_id': conv_id,
                }),
                content_type='application/json',
            )
            self.assertEqual(m_res.status_code, 200)
            self.assertTrue(m_res.json()['success'])

        # 6. Regenerate response
        regen_res = self.client.post(
            reverse('ai_assistant_ask'),
            data=json.dumps({
                'conversation_id': conv_id,
                'mode': 'assignment',
                'regenerate': True,
            }),
            content_type='application/json',
        )
        self.assertEqual(regen_res.status_code, 200)
        self.assertTrue(regen_res.json()['success'])

        # 7. Document (.txt) upload extraction
        txt_file = SimpleUploadedFile(
            'os_notes.txt',
            b'Deadlock requires mutual exclusion, hold and wait, no preemption, and circular wait.',
            content_type='text/plain',
        )
        doc_res = self.client.post(
            reverse('ai_assistant_ask'),
            {
                'question': 'Summarize the deadlock conditions from my notes',
                'mode': 'notes_summarizer',
                'document': txt_file,
            },
        )
        self.assertEqual(doc_res.status_code, 200)
        doc_data = doc_res.json()
        self.assertEqual(doc_data['message']['metadata']['source_document'], 'os_notes.txt')
        self.assertIn('Deadlock', doc_data['answer'])

        # 8. History listing & user isolation
        list_res = self.client.get(reverse('ai_conversations'))
        self.assertEqual(list_res.status_code, 200)
        self.assertGreaterEqual(len(list_res.json()['conversations']), 2)

        detail_res = self.client.get(reverse('ai_conversation_detail', args=[conv_id]))
        self.assertEqual(detail_res.status_code, 200)
        self.assertGreaterEqual(len(detail_res.json()['messages']), 6)

        # Other user cannot read or delete student's conversation
        self.client.login(username='prof_progress', password='Password123!')
        iso_get = self.client.get(reverse('ai_conversation_detail', args=[conv_id]))
        self.assertEqual(iso_get.status_code, 404)
        iso_del = self.client.delete(reverse('ai_conversation_detail', args=[conv_id]))
        self.assertEqual(iso_del.status_code, 404)

        # Owner can delete conversation
        self.client.login(username='john_student', password='Password123!')
        del_res = self.client.delete(reverse('ai_conversation_detail', args=[conv_id]))
        self.assertEqual(del_res.status_code, 200)
        self.assertFalse(AIConversation.objects.filter(id=conv_id).exists())
        self.assertEqual(AIMessage.objects.filter(conversation_id=conv_id).count(), 0)
