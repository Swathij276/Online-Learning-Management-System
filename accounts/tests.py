from django.test import TestCase, Client
from django.urls import reverse
from accounts.models import CustomUser


class AccountsModelAndAuthTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.teacher = CustomUser.objects.create_user(
            username='teacher_test',
            password='Password123!',
            role='Teacher'
        )
        self.student = CustomUser.objects.create_user(
            username='student_test',
            password='Password123!',
            role='Student'
        )
        self.principal = CustomUser.objects.create_user(
            username='principal_test',
            password='Password123!',
            role='Principal'
        )

    def test_user_role_synchronization(self):
        self.assertTrue(self.teacher.is_teacher)
        self.assertFalse(self.teacher.is_student)
        self.assertEqual(self.teacher.user_type, 'teacher')
        self.assertTrue(self.teacher.is_teacher_role)

        self.assertTrue(self.student.is_student)
        self.assertFalse(self.student.is_teacher)
        self.assertEqual(self.student.user_type, 'student')
        self.assertTrue(self.student.is_student_role)

        self.assertTrue(self.principal.is_principal_role)

    def test_teacher_login_success(self):
        response = self.client.post(reverse('teacher_login'), {
            'username': 'teacher_test',
            'password': 'Password123!'
        })
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('teacher_dashboard'))

    def test_student_login_success(self):
        response = self.client.post(reverse('student_login'), {
            'username': 'student_test',
            'password': 'Password123!'
        })
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('student_dashboard'))

    def test_admin_login_success(self):
        response = self.client.post(reverse('admin_login'), {
            'username': 'principal_test',
            'password': 'Password123!'
        })
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('principal_dashboard'))

    def test_invalid_login_credentials(self):
        # Nonexistent username
        response = self.client.post(reverse('login'), {
            'username': 'non_existent_user',
            'password': 'WrongPassword'
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'User does not exist. Please contact your administrator.')

        # Existing username with incorrect password
        wrong_pw = self.client.post(reverse('login'), {
            'username': 'student_test',
            'password': 'WrongPassword!'
        })
        self.assertEqual(wrong_pw.status_code, 200)
        self.assertContains(wrong_pw, 'Incorrect password. Please try again.')

        # Role-specific portal with wrong role does not leak privileged status
        role_mismatch = self.client.post(reverse('admin_login'), {
            'username': 'student_test',
            'password': 'Password123!'
        })
        self.assertEqual(role_mismatch.status_code, 200)
        self.assertContains(role_mismatch, 'Invalid Principal / Admin credentials.')

    def test_login_database_error_handled_gracefully(self):
        from unittest.mock import patch
        from django.db import OperationalError

        with patch('accounts.views.CustomUser.objects.filter', side_effect=OperationalError('db down')):
            res = self.client.post(reverse('login'), {
                'username': 'student_test',
                'password': 'Password123!',
            })
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Unable to process your login right now. Please try again later.')

    def test_principal_add_teacher(self):
        self.client.login(username='principal_test', password='Password123!')
        response = self.client.post(reverse('add_teacher'), {
            'username': 'new_teacher',
            'password': 'TeacherPass123!'
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(CustomUser.objects.filter(username='new_teacher', role='Teacher').exists())

    def test_student_cannot_access_principal_dashboard(self):
        self.client.login(username='student_test', password='Password123!')
        response = self.client.get(reverse('principal_dashboard'), follow=True)
        # Should redirect to home and then student dashboard
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Student Dashboard')

    def test_logout_post_clears_session_and_blocks_protected_pages(self):
        self.client.post(reverse('login'), {
            'username': 'principal_test',
            'password': 'Password123!',
        })
        dash = self.client.get(reverse('principal_dashboard'))
        self.assertEqual(dash.status_code, 200)
        self.assertIn('no-store', dash['Cache-Control'])

        # GET /logout/ is 405 Method Not Allowed
        get_logout = self.client.get(reverse('logout'))
        self.assertEqual(get_logout.status_code, 405)

        # POST /logout/ clears session and redirects to login
        post_logout = self.client.post(reverse('logout'))
        self.assertEqual(post_logout.status_code, 302)
        self.assertRedirects(post_logout, reverse('login'))

        # Protected dashboards now redirect to login
        for route in ('principal_dashboard', 'teacher_dashboard', 'student_dashboard'):
            res = self.client.get(reverse(route))
            self.assertEqual(res.status_code, 302)

    def test_account_switching_principal_student_teacher_same_session(self):
        # 1. Principal logs in
        res_p = self.client.post(reverse('login'), {
            'username': 'principal_test',
            'password': 'Password123!',
        }, follow=True)
        self.assertContains(res_p, 'Welcome, Principal')

        # Teacher & Student dashboards denied/redirected for Student, Principal denied for Teacher
        self.client.post(reverse('logout'))

        # 2. Student logs in on the same client
        res_s = self.client.post(reverse('login'), {
            'username': 'student_test',
            'password': 'Password123!',
        }, follow=True)
        self.assertContains(res_s, 'Student Dashboard')
        self.assertNotContains(res_s, 'Welcome, Principal')

        # Student cannot access Teacher or Principal dashboard
        t_denied = self.client.get(reverse('teacher_dashboard'), follow=True)
        self.assertContains(t_denied, 'Student Dashboard')
        p_denied = self.client.get(reverse('principal_dashboard'), follow=True)
        self.assertContains(p_denied, 'Student Dashboard')

        self.client.post(reverse('logout'))

        # 3. Teacher logs in on the same client
        res_t = self.client.post(reverse('login'), {
            'username': 'teacher_test',
            'password': 'Password123!',
        }, follow=True)
        self.assertContains(res_t, 'Teacher Dashboard')
        self.assertNotContains(res_t, 'Welcome, Principal')

        # Teacher cannot access Principal dashboard
        p_denied_teacher = self.client.get(reverse('principal_dashboard'), follow=True)
        self.assertContains(p_denied_teacher, 'Teacher Dashboard')

    def test_root_url_routing_scenarios_a_through_h(self):
        # A. Clear session -> open / -> must redirect to login
        self.client.logout()
        res_a = self.client.get('/')
        self.assertEqual(res_a.status_code, 302)
        self.assertRedirects(res_a, reverse('login'))

        # B. Login as Student -> must open Student Dashboard
        res_b = self.client.post(reverse('login'), {
            'username': 'student_test',
            'password': 'Password123!',
        }, follow=True)
        self.assertContains(res_b, 'Student Dashboard')
        self.assertNotContains(res_b, 'Welcome, Principal')

        # C. Open / while logged in as Student -> must open Student Dashboard
        res_c = self.client.get('/', follow=True)
        self.assertContains(res_c, 'Student Dashboard')

        # F. Student accessing Principal Dashboard -> denied/redirected to Student Dashboard
        res_f = self.client.get(reverse('principal_dashboard'), follow=True)
        self.assertContains(res_f, 'Student Dashboard')
        self.assertNotContains(res_f, 'Welcome, Principal')

        # G. Logout -> session cleared, / goes to login
        res_g = self.client.post(reverse('logout'))
        self.assertRedirects(res_g, reverse('login'))
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertRedirects(self.client.get('/'), reverse('login'))

        # D. Login as Teacher -> opens Teacher Dashboard
        res_d = self.client.post(reverse('login'), {
            'username': 'teacher_test',
            'password': 'Password123!',
        }, follow=True)
        self.assertContains(res_d, 'Teacher Dashboard')
        self.client.post(reverse('logout'))

        # E. Login as Principal -> opens Principal Dashboard
        res_e = self.client.post(reverse('login'), {
            'username': 'principal_test',
            'password': 'Password123!',
        }, follow=True)
        self.assertContains(res_e, 'Welcome, Principal')

        # G + H. Logout Principal -> Login as Student -> Student Dashboard opens
        self.client.post(reverse('logout'))
        self.assertNotIn('_auth_user_id', self.client.session)
        res_h = self.client.post(reverse('login'), {
            'username': 'student_test',
            'password': 'Password123!',
        }, follow=True)
        self.assertContains(res_h, 'Student Dashboard')
        self.assertNotContains(res_h, 'Welcome, Principal')
