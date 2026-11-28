from datetime import date, timedelta
from django.test import TestCase, Client
from django.urls import reverse
from accounts.models import CustomUser
from courses.models import Course, Unit, Topic, Enrollment


class CoursesAppTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.teacher = CustomUser.objects.create_user(
            username='prof_smith',
            password='Password123!',
            role='Teacher'
        )
        self.student = CustomUser.objects.create_user(
            username='alice_student',
            password='Password123!',
            role='Student'
        )

        self.course = Course.objects.create(
            course_name='Data Structures and Algorithms',
            teacher=self.teacher,
            class_name='MCA Sem 1',
            total_planned_lectures=40
        )

        self.unit1 = Unit.objects.create(
            course=self.course,
            unit_name='Unit 1: Arrays and Linked Lists',
            planned_lectures=10
        )
        self.unit2 = Unit.objects.create(
            course=self.course,
            unit_name='Unit 2: Stacks and Queues',
            planned_lectures=10
        )

        today = date.today()
        self.topic1 = Topic.objects.create(
            unit=self.unit1,
            topic_name='Array Operations',
            planned_lectures=2.0,
            planned_start_date=today - timedelta(days=2),
            planned_end_date=today + timedelta(days=2),
            is_completed=True
        )
        self.topic2 = Topic.objects.create(
            unit=self.unit1,
            topic_name='Linked List Insertion',
            planned_lectures=3.0,
            planned_start_date=today,
            planned_end_date=today + timedelta(days=3),
            is_completed=False
        )

        self.enrollment = Enrollment.objects.create(
            student=self.student,
            course=self.course
        )

    def test_course_completion_calculation(self):
        self.assertEqual(self.course.get_total_topics(), 2)
        self.assertEqual(self.course.get_completed_topics_count(), 1)
        self.assertEqual(self.course.get_pending_topics_count(), 1)
        self.assertEqual(self.course.get_completion_percentage(), 50)
        self.assertFalse(self.course.is_behind_schedule())

    def test_enrollment_completion_percentage(self):
        self.assertEqual(self.enrollment.get_completion_percentage(), 50)

    def test_toggle_topic_status(self):
        self.client.login(username='prof_smith', password='Password123!')
        response = self.client.get(reverse('toggle_topic_status', args=[self.topic2.id]))
        self.assertEqual(response.status_code, 302)
        self.topic2.refresh_from_db()
        self.assertTrue(self.topic2.is_completed)
        self.assertEqual(self.course.get_completion_percentage(), 100)

    def test_teacher_dashboard_access(self):
        self.client.login(username='prof_smith', password='Password123!')
        response = self.client.get(reverse('teacher_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Data Structures and Algorithms')

    def test_student_dashboard_access(self):
        self.client.login(username='alice_student', password='Password123!')
        response = self.client.get(reverse('student_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Data Structures and Algorithms')

    def test_full_course_management_and_visibility_workflow(self):
        principal = CustomUser.objects.create_user(
            username='principal_course', password='Password123!', role='Principal'
        )
        other_teacher = CustomUser.objects.create_user(
            username='prof_other', password='Password123!', role='Teacher'
        )
        new_student = CustomUser.objects.create_user(
            username='bob_student', password='Password123!', role='Student'
        )

        # 1. Principal creates a new course assigned to prof_smith
        self.client.login(username='principal_course', password='Password123!')
        create_res = self.client.post(reverse('create_course'), {
            'course_name': 'Cloud Computing',
            'course_code': 'MCA401',
            'class_name': 'MCA Sem 4',
            'semester': 'Sem 4',
            'academic_year': '2026-27',
            'teacher_id': self.teacher.id,
            'total_planned_lectures': '35',
            'allow_self_enrollment': 'on',
        })
        self.assertEqual(create_res.status_code, 302)
        new_course = Course.objects.get(course_code='MCA401')

        # 2. Principal enrolls bob_student
        enroll_res = self.client.post(reverse('enroll_course', args=[new_course.id]), {
            'student_id': new_student.id,
        })
        self.assertEqual(enroll_res.status_code, 302)
        self.assertTrue(Enrollment.objects.filter(student=new_student, course=new_course).exists())

        # 3. Assigned teacher sees Cloud Computing in My Assigned Courses; other_teacher does not
        self.client.login(username='prof_smith', password='Password123!')
        t_courses = self.client.get(reverse('teacher_courses'))
        self.assertContains(t_courses, 'Cloud Computing')

        self.client.login(username='prof_other', password='Password123!')
        other_courses = self.client.get(reverse('teacher_courses'))
        self.assertNotContains(other_courses, 'Cloud Computing')
        # Unauthorized course detail access redirects
        unauth_detail = self.client.get(reverse('course_detail', args=[new_course.id]))
        self.assertEqual(unauth_detail.status_code, 302)

        # 4. Assigned teacher adds unit & topic in course_detail
        self.client.login(username='prof_smith', password='Password123!')
        self.client.post(reverse('add_unit', args=[new_course.id]), {
            'unit_name': 'Unit 1: Virtualization',
            'planned_lectures': '6',
        })
        unit = Unit.objects.get(course=new_course, unit_name='Unit 1: Virtualization')
        self.client.post(reverse('add_topic', args=[unit.id]), {
            'topic_name': 'Hypervisors',
            'planned_lectures': '2',
        })
        self.assertEqual(new_course.get_total_topics(), 1)

        # 5. Enrolled student sees Cloud Computing in My Courses & Course Detail
        self.client.login(username='bob_student', password='Password123!')
        s_courses = self.client.get(reverse('student_courses'))
        self.assertContains(s_courses, 'Cloud Computing')
        detail = self.client.get(reverse('course_detail', args=[new_course.id]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, 'Hypervisors')

    def test_faculty_upload_delete_and_student_download_resource(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import CourseResource

        # Teacher uploads a PDF resource
        self.client.login(username='prof_smith', password='Password123!')
        pdf = SimpleUploadedFile('syllabus_notes.pdf', b'%PDF-1.4 sample content', content_type='application/pdf')
        up_res = self.client.post(reverse('upload_resource', args=[self.course.id]), {
            'title': 'Module 1 PDF',
            'description': 'Lecture slides',
            'unit_id': self.unit1.id,
            'file': pdf,
        })
        self.assertEqual(up_res.status_code, 302)
        resource = CourseResource.objects.get(title='Module 1 PDF')

        # Enrolled student can download PDF
        self.client.login(username='alice_student', password='Password123!')
        dl = self.client.get(reverse('download_resource', args=[resource.id]))
        self.assertEqual(dl.status_code, 200)
        self.assertIn('attachment;', dl['Content-Disposition'])
        dl.close()

        # Student cannot delete resource
        del_denied = self.client.post(reverse('delete_resource', args=[resource.id]))
        self.assertEqual(del_denied.status_code, 302)
        self.assertTrue(CourseResource.objects.filter(id=resource.id).exists())

        # Faculty can delete resource
        self.client.login(username='prof_smith', password='Password123!')
        del_ok = self.client.post(reverse('delete_resource', args=[resource.id]))
        self.assertEqual(del_ok.status_code, 302)
        self.assertFalse(CourseResource.objects.filter(id=resource.id).exists())

    def test_course_videos_and_quiz_results_workflow(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import CourseQuiz, CourseVideo, QuizResult

        self.client.login(username='prof_smith', password='Password123!')

        # 1. Faculty uploads video URL & deletes
        vid_res = self.client.post(reverse('upload_video', args=[self.course.id]), {
            'title': 'Intro to Linked Lists',
            'video_url': 'https://example.com/video-1',
        })
        self.assertEqual(vid_res.status_code, 302)
        video = CourseVideo.objects.get(title='Intro to Linked Lists')

        # 2. Faculty creates a quiz and uploads result (individual + CSV)
        quiz_res = self.client.post(reverse('create_quiz', args=[self.course.id]), {
            'title': 'Unit 1 Quiz',
            'quiz_date': str(date.today()),
            'max_marks': '50',
        })
        self.assertEqual(quiz_res.status_code, 302)
        quiz = CourseQuiz.objects.get(title='Unit 1 Quiz')

        csv_file = SimpleUploadedFile(
            'results.csv',
            b'username,marks,remarks\nalice_student,46,Great work\n',
            content_type='text/csv',
        )
        res_up = self.client.post(reverse('upload_quiz_result', args=[quiz.id]), {
            'results_csv': csv_file,
        })
        self.assertEqual(res_up.status_code, 302)
        qr = QuizResult.objects.get(quiz=quiz, student=self.student)
        self.assertEqual(qr.marks_obtained, 46.0)

        # 3. Student sees video in course_detail
        self.client.login(username='alice_student', password='Password123!')
        detail = self.client.get(reverse('course_detail', args=[self.course.id]))
        self.assertContains(detail, 'Intro to Linked Lists')

        # 4. Faculty deletes video & quiz
        self.client.login(username='prof_smith', password='Password123!')
        self.client.post(reverse('delete_video', args=[video.id]))
        self.client.post(reverse('delete_quiz', args=[quiz.id]))
        self.assertFalse(CourseVideo.objects.filter(id=video.id).exists())
        self.assertFalse(CourseQuiz.objects.filter(id=quiz.id).exists())

    def test_quiz_builder_and_student_auto_grading(self):
        from .models import CourseQuiz, QuizQuestion, QuizResult

        self.client.login(username='prof_smith', password='Password123!')
        res = self.client.post(reverse('create_quiz', args=[self.course.id]), {
            'title': 'Live MCQ Quiz',
            'quiz_date': str(date.today()),
            'max_marks': '20',
        })
        quiz = CourseQuiz.objects.get(title='Live MCQ Quiz')
        self.assertRedirects(res, reverse('quiz_builder', args=[quiz.id]))

        # Add 2 questions (each 1 pt)
        self.client.post(reverse('quiz_builder', args=[quiz.id]), {
            'question_text': 'What is O(1)?',
            'option_a': 'Constant time',
            'option_b': 'Linear time',
            'option_c': 'Quadratic time',
            'option_d': 'Exponential time',
            'correct_option': 'A',
            'marks': '1',
            'explanation': 'O(1) does not depend on input size.',
        })
        self.client.post(reverse('quiz_builder', args=[quiz.id]), {
            'question_text': 'Which structure is FIFO?',
            'option_a': 'Stack',
            'option_b': 'Queue',
            'option_c': 'Tree',
            'option_d': 'Graph',
            'correct_option': 'B',
            'marks': '1',
        })
        q1, q2 = list(QuizQuestion.objects.filter(quiz=quiz).order_by('id'))

        # Student takes quiz: 1 correct (q1=A), 1 wrong (q2=A) -> 10.0 / 20.0
        self.client.login(username='alice_student', password='Password123!')
        take_res = self.client.post(reverse('take_quiz', args=[quiz.id]), {
            f'q_{q1.id}': 'A',
            f'q_{q2.id}': 'A',
        })
        self.assertEqual(take_res.status_code, 200)
        result = QuizResult.objects.get(quiz=quiz, student=self.student)
        self.assertEqual(result.marks_obtained, 10.0)

        # Faculty deletes q2
        self.client.login(username='prof_smith', password='Password123!')
        self.client.post(reverse('delete_quiz_question', args=[q2.id]))
        self.assertEqual(quiz.questions.count(), 1)
