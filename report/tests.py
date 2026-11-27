from datetime import date
from django.test import TestCase, Client
from django.urls import reverse
from accounts.models import CustomUser
from courses.models import Course, Unit, Topic, Enrollment


class ReportAppTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.teacher = CustomUser.objects.create_user(
            username='teacher_report_user',
            password='Password123!',
            role='Teacher'
        )
        self.student = CustomUser.objects.create_user(
            username='student_report_user',
            password='Password123!',
            role='Student'
        )
        self.course = Course.objects.create(
            course_name='Database Systems',
            teacher=self.teacher,
            class_name='MCA Sem 1',
            total_planned_lectures=45
        )
        self.unit = Unit.objects.create(
            course=self.course,
            unit_name='SQL Queries',
            planned_lectures=10
        )
        self.topic = Topic.objects.create(
            unit=self.unit,
            topic_name='Joins and Subqueries',
            planned_lectures=3.0,
            planned_start_date=date.today(),
            planned_end_date=date.today(),
            is_completed=True
        )
        Enrollment.objects.create(
            student=self.student,
            course=self.course
        )

    def test_teacher_report_view(self):
        self.client.login(username='teacher_report_user', password='Password123!')
        response = self.client.get(reverse('teacher_report'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Database Systems')

    def test_student_report_view(self):
        self.client.login(username='student_report_user', password='Password123!')
        response = self.client.get(reverse('student_report'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Database Systems')

    def test_download_pdf_report(self):
        self.client.login(username='teacher_report_user', password='Password123!')
        response = self.client.get(reverse('download_pdf'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('attachment; filename="syllabus_report.pdf"', response['Content-Disposition'])
        self.assertTrue(len(response.content) > 0)

    def test_download_csv_report(self):
        self.client.login(username='teacher_report_user', password='Password123!')
        response = self.client.get(reverse('download_csv'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment; filename="syllabus_report.csv"', response['Content-Disposition'])
        content = response.content.decode('utf-8')
        self.assertIn('Database Systems', content)
        self.assertIn('Course Name', content)
