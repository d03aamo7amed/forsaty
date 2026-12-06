from django.test import TestCase, Client
from django.urls import reverse
from accounts_app.models import User


class ForsatyRoutingSmokeTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='teststudent',
            email='student@forsaty.com',
            password='password123',
            role=User.Role.STUDENT
        )

    def test_home_page_status(self):
        response = self.client.get(reverse('core:home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'فرصتي')

    def test_user_guide_page_status_and_content(self):
        response = self.client.get(reverse('core:user_guide'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'دليل استخدام منصة فرصتي')
        self.assertNotContains(response, 'ملاحظة قبل التسليم')

    def test_about_page_status(self):
        response = self.client.get(reverse('core:about'))
        self.assertEqual(response.status_code, 200)

    def test_accounts_urls_status(self):
        self.assertEqual(self.client.get(reverse('accounts_app:login')).status_code, 200)
        self.assertEqual(self.client.get(reverse('accounts_app:register')).status_code, 200)
        self.assertEqual(self.client.get(reverse('accounts_app:profile')).status_code, 302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('accounts_app:profile')).status_code, 200)

    def test_learning_urls_status(self):
        self.assertEqual(self.client.get(reverse('learning:course_list')).status_code, 200)

    def test_assessments_urls_status(self):
        self.assertEqual(self.client.get(reverse('assessments:quiz_list')).status_code, 200)

    def test_assignments_urls_status(self):
        self.assertEqual(self.client.get(reverse('assignments:assignment_list')).status_code, 200)

    def test_forum_urls_status(self):
        self.assertEqual(self.client.get(reverse('forum:topic_list')).status_code, 200)

    def test_dashboard_urls_status(self):
        self.assertEqual(self.client.get(reverse('dashboard:index')).status_code, 200)

    def test_admin_page_status(self):
        response = self.client.get('/admin/login/')
        self.assertEqual(response.status_code, 200)
