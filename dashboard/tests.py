from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts_app.models import User
from assessments.models import Question, Quiz, QuizAttempt
from assignments.models import Assignment, Submission
from forum.models import ForumReply, ForumTopic
from learning.models import Course, Lesson, LessonProgress


class DashboardSystemTests(TestCase):
    """اختبارات شاملة للوحات التحكم (الطالب، المعلم، الإدارة) والصلاحيات والبيانات الحقيقية."""

    def setUp(self):
        self.password = 'ForsatyDash2026!'
        self.student = User.objects.create_user(
            username='dash_student',
            email='dash_student@forsaty.com',
            password=self.password,
            first_name='مريم',
            last_name='فؤاد',
            role=User.Role.STUDENT,
        )
        self.teacher = User.objects.create_user(
            username='dash_teacher',
            email='dash_teacher@forsaty.com',
            password=self.password,
            first_name='أ. حسام',
            last_name='شريف',
            role=User.Role.TEACHER,
        )
        self.other_teacher = User.objects.create_user(
            username='dash_other_teacher',
            email='dash_other_teacher@forsaty.com',
            password=self.password,
            first_name='أ. لمياء',
            last_name='سعيد',
            role=User.Role.TEACHER,
        )
        self.admin = User.objects.create_user(
            username='dash_admin',
            email='dash_admin@forsaty.com',
            password=self.password,
            first_name='إدارة',
            last_name='المنصة',
            role=User.Role.ADMIN,
        )

        self.index_url = reverse('dashboard:index')
        self.student_dash_url = reverse('dashboard:student_dashboard')
        self.teacher_dash_url = reverse('dashboard:teacher_dashboard')
        self.admin_dash_url = reverse('dashboard:admin_dashboard')

        # Real courses & lessons
        self.course = Course.objects.create(
            title='إدارة المشروعات الصغيرة',
            description='كورس عملي.',
            instructor=self.teacher,
            is_published=True,
        )
        self.other_course = Course.objects.create(
            title='كورس خاص لمعلم آخر',
            description='كورس مسودة.',
            instructor=self.other_teacher,
            is_published=False,
        )
        self.lesson1 = Lesson.objects.create(
            course=self.course, title='الدرس الأول', order=1, is_published=True
        )
        self.lesson2 = Lesson.objects.create(
            course=self.course, title='الدرس الثاني', order=2, is_published=True
        )
        LessonProgress.objects.create(
            user=self.student,
            lesson=self.lesson1,
            is_completed=True,
            completed_at=timezone.now(),
        )

        # Real quiz & graded attempt
        self.quiz = Quiz.objects.create(
            course=self.course,
            created_by=self.teacher,
            title='اختبار التخطيط المالي',
            total_marks=10,
            pass_mark=60,
            is_active=True,
        )
        Question.objects.create(
            quiz=self.quiz,
            question_text='هل التخطيط المالي مهم للمشروع؟',
            question_type=Question.QuestionType.TRUE_FALSE,
            correct_boolean=True,
            points=10,
        )
        QuizAttempt.objects.create(
            quiz=self.quiz,
            student=self.student,
            attempt_number=1,
            submitted_at=timezone.now(),
            status=QuizAttempt.Status.GRADED,
            score=10,
            max_score=10,
            percentage=100,
            passed=True,
        )

        # Real assignment & ungraded submission
        self.assignment = Assignment.objects.create(
            course=self.course,
            created_by=self.teacher,
            title='تكليف نموذج العمل التجاري',
            description='أعد نموذج العمل لمشروعك.',
            max_score=20,
            is_published=True,
        )
        self.submission = Submission.objects.create(
            assignment=self.assignment,
            student=self.student,
            text_response='تم إعداد نموذج العمل المبدئي.',
        )

        # Real forum topic & reply
        self.topic = ForumTopic.objects.create(
            creator=self.student,
            course=self.course,
            title='استفسار عن مصادر التمويل الأولي',
            content='ما هي أفضل خطوات التمويل المبدئي؟',
        )
        ForumReply.objects.create(
            topic=self.topic,
            author=self.teacher,
            content='ابدأ بتقليل التكاليف الثابتة في البداية.',
        )

    def test_dashboard_index_redirects_and_role_permissions(self):
        # Anonymous gets public overview page on index, and protected routes redirect to login
        anon_index = self.client.get(self.index_url)
        self.assertEqual(anon_index.status_code, 200)
        self.assertContains(anon_index, reverse('accounts_app:login'))

        for protected_url in (self.student_dash_url, self.teacher_dash_url, self.admin_dash_url):
            self.assertRedirects(
                self.client.get(protected_url),
                f"{reverse('accounts_app:login')}?next={protected_url}",
            )

        # Student redirects & permissions
        self.client.force_login(self.student)
        self.assertRedirects(self.client.get(self.index_url), self.student_dash_url)
        self.assertEqual(self.client.get(self.student_dash_url).status_code, 200)
        self.assertEqual(self.client.get(self.teacher_dash_url).status_code, 403)
        self.assertEqual(self.client.get(self.admin_dash_url).status_code, 403)

        # Teacher redirects & permissions
        self.client.force_login(self.teacher)
        self.assertRedirects(self.client.get(self.index_url), self.teacher_dash_url)
        self.assertEqual(self.client.get(self.teacher_dash_url).status_code, 200)
        self.assertEqual(self.client.get(self.student_dash_url).status_code, 403)
        self.assertEqual(self.client.get(self.admin_dash_url).status_code, 403)

        # Admin redirects & permissions
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(self.index_url), self.admin_dash_url)
        self.assertEqual(self.client.get(self.admin_dash_url).status_code, 200)
        self.assertEqual(self.client.get(self.teacher_dash_url).status_code, 200)
        self.assertEqual(self.client.get(self.student_dash_url).status_code, 200)

    def test_student_dashboard_displays_real_data_and_portal_links(self):
        self.client.force_login(self.student)
        resp = self.client.get(self.student_dash_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, self.course.title)
        self.assertContains(resp, '50%')  # 1 of 2 lessons completed
        self.assertContains(resp, self.quiz.title)
        self.assertContains(resp, self.assignment.title)
        self.assertContains(resp, self.topic.title)
        self.assertContains(resp, 'أكملت درس: الدرس الأول')

        # Portal links
        portal_resp = self.client.get(reverse('accounts_app:student_area'))
        self.assertContains(portal_resp, self.student_dash_url)
        self.assertContains(portal_resp, reverse('forum:topic_list'))

    def test_teacher_dashboard_displays_teacher_scope_and_pending_grading(self):
        self.client.force_login(self.teacher)
        resp = self.client.get(self.teacher_dash_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, self.course.title)
        self.assertNotContains(resp, self.other_course.title)
        self.assertContains(resp, self.assignment.title)
        self.assertContains(resp, self.student.get_full_name())
        self.assertContains(resp, self.topic.title)
        self.assertContains(resp, reverse('assignments:grade_submission', args=[self.assignment.pk, self.submission.pk]))

        # Portal links
        portal_resp = self.client.get(reverse('accounts_app:teacher_area'))
        self.assertContains(portal_resp, self.teacher_dash_url)
        self.assertContains(portal_resp, reverse('forum:topic_list'))
        self.assertContains(portal_resp, reverse('assessments:manage_quizzes'))

    def test_admin_dashboard_displays_platform_stats_and_empty_safety(self):
        self.client.force_login(self.admin)
        resp = self.client.get(self.admin_dash_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['user_stats']['total'], 4)
        self.assertEqual(resp.context['learning_stats']['total_courses'], 2)
        self.assertEqual(resp.context['learning_stats']['total_lessons'], 2)
        self.assertEqual(resp.context['assessment_stats']['total_quizzes'], 1)
        self.assertEqual(resp.context['assignment_stats']['total_assignments'], 1)
        self.assertEqual(resp.context['assignment_stats']['total_submissions'], 1)
        self.assertEqual(resp.context['forum_stats']['total_topics'], 1)
        self.assertEqual(resp.context['forum_stats']['total_replies'], 1)

        # Admin panel links to admin_dashboard
        panel_resp = self.client.get(reverse('accounts_app:admin_panel'))
        self.assertContains(panel_resp, self.admin_dash_url)

    def test_student_dashboard_handles_empty_data_cleanly(self):
        # Empty user with zero progress/attempts/submissions
        fresh_student = User.objects.create_user(
            username='fresh_stu',
            email='fresh_stu@forsaty.com',
            password=self.password,
            role=User.Role.STUDENT,
        )
        self.client.force_login(fresh_student)
        resp = self.client.get(self.student_dash_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'لا توجد نتائج بعد')
        self.assertContains(resp, 'لم تقم بإجراء أي اختبار بعد')

    def test_all_public_navigation_routes_no_500_or_404(self):
        """التحقق من سلامة كافة الروابط العامة في القائمة والتنقل وخلوها من أخطاء 500 أو 404."""
        public_urls = [
            reverse('core:home'),
            reverse('core:about'),
            reverse('learning:course_list'),
            reverse('assignments:assignment_list'),
            reverse('assessments:quiz_list'),
            reverse('forum:topic_list'),
            reverse('dashboard:index'),
            reverse('accounts_app:login'),
            reverse('accounts_app:register'),
        ]
        for url in public_urls:
            with self.subTest(url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)

    def test_authenticated_management_and_portal_routes_no_500(self):
        """التحقق من سلامة بوابات المعلم والمسؤول وإدارات الكورسات والاختبارات والتكليفات."""
        # Teacher routes
        self.client.force_login(self.teacher)
        teacher_urls = [
            reverse('dashboard:teacher_dashboard'),
            reverse('accounts_app:teacher_area'),
            reverse('learning:manage_courses'),
            reverse('assessments:manage_quizzes'),
            reverse('assignments:manage_assignments'),
        ]
        for url in teacher_urls:
            with self.subTest(url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)

        # Admin routes
        self.client.force_login(self.admin)
        admin_urls = [
            reverse('dashboard:admin_dashboard'),
            reverse('accounts_app:admin_panel'),
        ]
        for url in admin_urls:
            with self.subTest(url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)
