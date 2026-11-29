import json
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from courses.models import Course, Enrollment, Topic, Unit
from progress.models import ChatMessage, Complaint, DailyProgress

User = get_user_model()


class ApiEndpointsTest(TestCase):
    def setUp(self):
        self.principal = User.objects.create_user(
            username='principal1', password='Password@123', role='Principal', email='principal@edu.test'
        )
        self.teacher = User.objects.create_user(
            username='teacher1', password='Password@123', role='Teacher', email='teacher@edu.test'
        )
        self.student = User.objects.create_user(
            username='student1', password='Password@123', role='Student', email='student@edu.test'
        )
        self.course = Course.objects.create(
            course_name='Data Structures',
            teacher=self.teacher,
            class_name='MCA Sem 2',
            total_planned_lectures=20,
        )
        self.unit = Unit.objects.create(course=self.course, unit_name='Trees & Graphs', planned_lectures=8)
        self.topic1 = Topic.objects.create(
            unit=self.unit,
            topic_name='Binary Search Trees',
            planned_lectures=2,
            planned_start_date=date.today(),
            planned_end_date=date.today() + timedelta(days=2),
            is_completed=False,
        )
        self.topic2 = Topic.objects.create(
            unit=self.unit,
            topic_name='AVL Trees',
            planned_lectures=2,
            planned_start_date=date.today() - timedelta(days=5),
            planned_end_date=date.today() - timedelta(days=2),
            is_completed=True,
        )
        Enrollment.objects.create(student=self.student, course=self.course)

    def _login(self, username, password='Password@123'):
        res = self.client.post(
            '/api/v1/auth/login/',
            data=json.dumps({'username': username, 'password': password}),
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)
        return res.json()['data']['access_token']

    def _auth_headers(self, token):
        return {'HTTP_AUTHORIZATION': f'Bearer {token}'}

    def test_login_and_profile(self):
        token = self._login('student@edu.test')
        res = self.client.get('/api/v1/auth/profile/', **self._auth_headers(token))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['data']['user']['username'], 'student1')

        # Invalid login
        bad = self.client.post(
            '/api/v1/auth/login/',
            data=json.dumps({'username': 'student1', 'password': 'wrong'}),
            content_type='application/json',
        )
        self.assertEqual(bad.status_code, 401)

    def test_student_dashboard_and_permissions(self):
        token = self._login('student1')
        res = self.client.get('/api/v1/student/dashboard/', **self._auth_headers(token))
        self.assertEqual(res.status_code, 200)
        data = res.json()['data']
        self.assertEqual(data['overall_progress'], 50.0)
        self.assertEqual(len(data['courses']), 1)

        # Student cannot toggle topic
        toggle = self.client.post(f'/api/v1/topics/{self.topic1.id}/toggle/', **self._auth_headers(token))
        self.assertEqual(toggle.status_code, 403)

    def test_teacher_toggle_and_lecture_log_upload(self):
        token = self._login('teacher1')
        toggle = self.client.post(f'/api/v1/topics/{self.topic1.id}/toggle/', **self._auth_headers(token))
        self.assertEqual(toggle.status_code, 200)
        self.assertEqual(toggle.json()['data']['course_completion_percentage'], 100)

        upload = SimpleUploadedFile('notes.pdf', b'%PDF-1.4 test content', content_type='application/pdf')
        log_res = self.client.post(
            '/api/v1/lecture-logs/',
            data={
                'topic_id': self.topic1.id,
                'date': date.today().isoformat(),
                'lectures_covered': '2',
                'notes': 'Covered BST insertion and deletion.',
                'attachment': upload,
            },
            **self._auth_headers(token),
        )
        self.assertEqual(log_res.status_code, 201)
        self.assertEqual(DailyProgress.objects.count(), 1)

        # Student sees material
        s_token = self._login('student1')
        mat_res = self.client.get('/api/v1/materials/', **self._auth_headers(s_token))
        self.assertEqual(mat_res.status_code, 200)
        self.assertEqual(len(mat_res.json()['data']['materials']), 1)

    def test_messaging_and_complaints(self):
        s_token = self._login('student1')
        t_token = self._login('teacher1')
        p_token = self._login('principal1')

        # Chat
        send = self.client.post(
            f'/api/v1/chat/{self.teacher.id}/',
            data=json.dumps({'message': 'Hello professor!'}),
            content_type='application/json',
            **self._auth_headers(s_token),
        )
        self.assertEqual(send.status_code, 201)

        fetch = self.client.get(f'/api/v1/chat/{self.student.id}/', **self._auth_headers(t_token))
        self.assertEqual(fetch.status_code, 200)
        self.assertEqual(len(fetch.json()['data']['messages']), 1)
        self.assertEqual(ChatMessage.objects.count(), 1)

        # Complaint
        comp_res = self.client.post(
            '/api/v1/complaints/',
            data=json.dumps({'title': 'Projector Issue', 'message': 'Lab 2 projector is blurry.'}),
            content_type='application/json',
            **self._auth_headers(s_token),
        )
        self.assertEqual(comp_res.status_code, 201)
        comp_id = comp_res.json()['data']['complaint']['id']

        resolve = self.client.post(f'/api/v1/complaints/{comp_id}/resolve/', **self._auth_headers(p_token))
        self.assertEqual(resolve.status_code, 200)
        self.assertEqual(Complaint.objects.get(id=comp_id).status, 'Resolved')

    def test_principal_user_management_and_reports(self):
        p_token = self._login('principal1')
        dash = self.client.get('/api/v1/principal/dashboard/', **self._auth_headers(p_token))
        self.assertEqual(dash.status_code, 200)
        self.assertEqual(dash.json()['data']['metrics']['total_students'], 1)

        create_user = self.client.post(
            '/api/v1/principal/users/',
            data=json.dumps({'username': 'student2', 'password': 'Password@123', 'role': 'Student'}),
            content_type='application/json',
            **self._auth_headers(p_token),
        )
        self.assertEqual(create_user.status_code, 201)
        new_id = create_user.json()['data']['user']['id']

        del_res = self.client.delete(f'/api/v1/principal/users/{new_id}/', **self._auth_headers(p_token))
        self.assertEqual(del_res.status_code, 200)

        pdf = self.client.get('/api/v1/reports/download/pdf/', **self._auth_headers(p_token))
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf['Content-Type'], 'application/pdf')

        csv_res = self.client.get('/api/v1/reports/download/csv/', **self._auth_headers(p_token))
        self.assertEqual(csv_res.status_code, 200)
        self.assertEqual(csv_res['Content-Type'], 'text/csv')

    def test_superuser_role_and_principal_messaging_permissions(self):
        su = User.objects.create_superuser(
            username='admin_su', password='Password@123', email='admin@edu.test'
        )
        self.assertEqual(su.role, 'Principal')
        self.assertEqual(su.effective_role, 'Principal')
        self.assertTrue(su.is_principal_role)
        self.assertFalse(su.is_student_role)
        self.assertFalse(su.is_teacher_role)

        su_token = self._login('admin_su')
        t_token = self._login('teacher1')
        s_token = self._login('student1')

        # Principal messages Teacher -> sender_role must be Principal, receiver_role Teacher
        send = self.client.post(
            f'/api/v1/chat/{self.teacher.id}/',
            data=json.dumps({'message': 'Please update syllabus progress.'}),
            content_type='application/json',
            **self._auth_headers(su_token),
        )
        self.assertEqual(send.status_code, 201)
        msg_data = send.json()['data']['message']
        self.assertEqual(msg_data['sender_role'], 'Principal')
        self.assertEqual(msg_data['receiver_role'], 'Teacher')
        self.assertFalse(msg_data['is_read'])

        # Teacher sees 1 unread message from Principal
        contacts = self.client.get('/api/v1/chat/contacts/', **self._auth_headers(t_token))
        self.assertEqual(contacts.status_code, 200)
        su_contact = next(
            c for c in contacts.json()['data']['contacts'] if c['username'] == 'admin_su'
        )
        self.assertEqual(su_contact['role'], 'Principal')
        self.assertEqual(su_contact['unread_count'], 1)

        # Teacher opens chat -> marks message as read
        fetch = self.client.get(f'/api/v1/chat/{su.id}/', **self._auth_headers(t_token))
        self.assertEqual(fetch.status_code, 200)
        self.assertTrue(ChatMessage.objects.get(id=msg_data['id']).is_read)

        # Student-to-Student chat is forbidden
        other_student = User.objects.create_user(
            username='student_other', password='Password@123', role='Student'
        )
        forbidden = self.client.get(
            f'/api/v1/chat/{other_student.id}/', **self._auth_headers(s_token)
        )
        self.assertEqual(forbidden.status_code, 403)

    def test_ai_assistant_jwt_endpoints_and_isolation(self):
        from django.core.cache import cache

        cache.clear()
        Enrollment.objects.get_or_create(student=self.student, course=self.course)
        s_token = self._login('student1')
        t_token = self._login('teacher1')

        # Unauthenticated request rejected
        unauth = self.client.get('/api/v1/ai/conversations/')
        self.assertEqual(unauth.status_code, 401)

        # Student asks AI assistant via JWT API
        ask_res = self.client.post(
            '/api/v1/ai/ask/',
            data=json.dumps({
                'question': 'Explain Binary Search Trees',
                'mode': 'learn',
                'course_id': self.course.id,
            }),
            content_type='application/json',
            **self._auth_headers(s_token),
        )
        self.assertEqual(ask_res.status_code, 200)
        body = ask_res.json()
        self.assertTrue(body['success'])
        conv_id = body['conversation']['id']

        # Quiz mode via JWT API
        quiz_res = self.client.post(
            '/api/v1/ai/ask/',
            data=json.dumps({
                'question': 'Binary Search Trees',
                'mode': 'quiz',
                'difficulty': 'easy',
                'conversation_id': conv_id,
            }),
            content_type='application/json',
            **self._auth_headers(s_token),
        )
        self.assertEqual(quiz_res.status_code, 200)
        self.assertIsNotNone(quiz_res.json()['message'].get('metadata', {}).get('quiz_data'))

        # Student lists conversations
        list_res = self.client.get('/api/v1/ai/conversations/', **self._auth_headers(s_token))
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(len(list_res.json()['conversations']), 1)

        # Teacher cannot access student's conversation
        iso_res = self.client.get(
            f'/api/v1/ai/conversations/{conv_id}/', **self._auth_headers(t_token)
        )
        self.assertEqual(iso_res.status_code, 404)

        # Student can delete their own conversation
        del_res = self.client.delete(
            f'/api/v1/ai/conversations/{conv_id}/', **self._auth_headers(s_token)
        )
        self.assertEqual(del_res.status_code, 200)

    def test_healthz_and_principal_weak_password_rejected(self):
        hz = self.client.get('/healthz/')
        self.assertEqual(hz.status_code, 200)
        self.assertEqual(hz.json()['status'], 'ok')

        p_token = self._login('principal1')
        weak_res = self.client.post(
            '/api/v1/principal/users/',
            data=json.dumps({'username': 'weak_user', 'password': '123', 'role': 'Student'}),
            content_type='application/json',
            **self._auth_headers(p_token),
        )
        self.assertEqual(weak_res.status_code, 400)

    def test_api_login_error_handling(self):
        from unittest.mock import patch
        from django.db import OperationalError

        missing = self.client.post(
            '/api/v1/auth/login/',
            data=json.dumps({'username': 'no_such_user', 'password': 'Password@123'}),
            content_type='application/json',
        )
        self.assertEqual(missing.status_code, 401)
        self.assertIn('User does not exist', missing.json()['error'])

        wrong_pw = self.client.post(
            '/api/v1/auth/login/',
            data=json.dumps({'username': 'student1', 'password': 'WrongPassword!'}),
            content_type='application/json',
        )
        self.assertEqual(wrong_pw.status_code, 401)
        self.assertIn('Incorrect password', wrong_pw.json()['error'])

        with patch('api.views.User.objects.filter', side_effect=OperationalError('db down')):
            db_err = self.client.post(
                '/api/v1/auth/login/',
                data=json.dumps({'username': 'student1', 'password': 'Password@123'}),
                content_type='application/json',
            )
        self.assertEqual(db_err.status_code, 503)
        self.assertIn('Unable to process your login right now', db_err.json()['error'])

    def test_course_resources_quizzes_and_doubts_endpoints(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        Enrollment.objects.get_or_create(student=self.student, course=self.course)
        t_token = self._login('teacher1')
        s_token = self._login('student1')
        other_student = User.objects.create_user(
            username='student_unenrolled', password='Password@123', role='Student'
        )
        other_token = self._login('student_unenrolled')

        # 1. Student cannot upload course resource (403)
        pdf_file = SimpleUploadedFile('notes.pdf', b'%PDF-1.4\n%Sample', content_type='application/pdf')
        denied_upload = self.client.post(
            f'/api/v1/courses/{self.course.id}/resources/',
            {'title': 'Unit 1 PDF', 'file': pdf_file},
            **self._auth_headers(s_token),
        )
        self.assertEqual(denied_upload.status_code, 403)

        # 2. Invalid file type rejected (400)
        exe_file = SimpleUploadedFile('bad.exe', b'MZ', content_type='application/octet-stream')
        bad_upload = self.client.post(
            f'/api/v1/courses/{self.course.id}/resources/',
            {'title': 'Bad File', 'file': exe_file},
            **self._auth_headers(t_token),
        )
        self.assertEqual(bad_upload.status_code, 400)

        # 3. Teacher uploads PDF resource (201)
        pdf_file2 = SimpleUploadedFile('unit1.pdf', b'%PDF-1.4\n%Unit1', content_type='application/pdf')
        ok_upload = self.client.post(
            f'/api/v1/courses/{self.course.id}/resources/',
            {'title': 'Unit 1 Notes', 'description': 'Core PDF', 'file': pdf_file2},
            **self._auth_headers(t_token),
        )
        self.assertEqual(ok_upload.status_code, 201)
        res_id = ok_upload.json()['data']['resource']['id']

        # 4. Enrolled student sees resource in /materials/ and can download it; unenrolled cannot (403)
        mat_list = self.client.get('/api/v1/materials/', **self._auth_headers(s_token))
        self.assertEqual(mat_list.status_code, 200)
        self.assertEqual(len(mat_list.json()['data']['resources']), 1)

        dl_ok = self.client.get(f'/api/v1/resources/{res_id}/download/', **self._auth_headers(s_token))
        self.assertEqual(dl_ok.status_code, 200)
        dl_ok.close()

        dl_denied = self.client.get(f'/api/v1/resources/{res_id}/download/', **self._auth_headers(other_token))
        self.assertEqual(dl_denied.status_code, 403)

        # 5. Teacher edits and deletes resource
        edit_res = self.client.patch(
            f'/api/v1/resources/{res_id}/',
            data=json.dumps({'title': 'Unit 1 Updated'}),
            content_type='application/json',
            **self._auth_headers(t_token),
        )
        self.assertEqual(edit_res.status_code, 200)
        self.assertEqual(edit_res.json()['data']['resource']['title'], 'Unit 1 Updated')

        del_res = self.client.delete(f'/api/v1/resources/{res_id}/', **self._auth_headers(t_token))
        self.assertEqual(del_res.status_code, 200)

        # 6. Quizzes: Teacher creates quiz & adds question; Student attempts & scores 100%
        q_create = self.client.post(
            f'/api/v1/courses/{self.course.id}/quizzes/',
            data=json.dumps({'title': 'Midterm Quiz', 'max_marks': 10}),
            content_type='application/json',
            **self._auth_headers(t_token),
        )
        self.assertEqual(q_create.status_code, 201)
        quiz_id = q_create.json()['data']['quiz']['id']

        q_add = self.client.post(
            f'/api/v1/quizzes/{quiz_id}/questions/',
            data=json.dumps({
                'question_text': 'What is FIFO?',
                'option_a': 'Queue',
                'option_b': 'Stack',
                'option_c': 'Tree',
                'option_d': 'Graph',
                'correct_option': 'A',
                'marks': 2,
            }),
            content_type='application/json',
            **self._auth_headers(t_token),
        )
        self.assertEqual(q_add.status_code, 201)
        question_id = q_add.json()['data']['question']['id']

        s_quiz = self.client.get(f'/api/v1/quizzes/{quiz_id}/', **self._auth_headers(s_token))
        self.assertEqual(s_quiz.status_code, 200)
        self.assertNotIn('correct_option', s_quiz.json()['data']['questions'][0])

        s_submit = self.client.post(
            f'/api/v1/quizzes/{quiz_id}/submit/',
            data=json.dumps({'answers': {str(question_id): 'A'}}),
            content_type='application/json',
            **self._auth_headers(s_token),
        )
        self.assertEqual(s_submit.status_code, 200)
        self.assertEqual(s_submit.json()['data']['result']['marks_obtained'], 10.0)

        # 7. Ask Faculty: Student submits doubt, Teacher answers
        d_create = self.client.post(
            '/api/v1/doubts/',
            data=json.dumps({
                'course_id': self.course.id,
                'subject': 'Paging',
                'question': 'How does a TLB speed up address translation?',
            }),
            content_type='application/json',
            **self._auth_headers(s_token),
        )
        self.assertEqual(d_create.status_code, 201)
        doubt_id = d_create.json()['data']['doubt']['id']

        d_ans = self.client.post(
            f'/api/v1/doubts/{doubt_id}/answer/',
            data=json.dumps({'answer': 'TLB caches recent page-table translations in fast hardware.'}),
            content_type='application/json',
            **self._auth_headers(t_token),
        )
        self.assertEqual(d_ans.status_code, 200)
        self.assertEqual(d_ans.json()['data']['doubt']['status'], 'Answered')

