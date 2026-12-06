import shutil
import tempfile
from io import BytesIO, StringIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts_app.models import User

from .models import Course, Lesson, LessonProgress


TEMP_MEDIA_ROOT = tempfile.mkdtemp(prefix='forsaty_learning_test_media_')


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class LearningModuleTests(TestCase):
    """اختبارات شاملة لنظام الكورسات والدروس وصلاحيات الطالب والمعلم."""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEMP_MEDIA_ROOT, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.password = 'ForsatyLearn2026!'
        self.student = User.objects.create_user(
            username='learn_student',
            email='learn_student@forsaty.com',
            password=self.password,
            first_name='يوسف',
            last_name='طارق',
            role=User.Role.STUDENT,
        )
        self.teacher = User.objects.create_user(
            username='learn_teacher',
            email='learn_teacher@forsaty.com',
            password=self.password,
            first_name='د. منى',
            last_name='سعيد',
            role=User.Role.TEACHER,
        )
        self.other_teacher = User.objects.create_user(
            username='other_teacher',
            email='other_teacher@forsaty.com',
            password=self.password,
            first_name='كريم',
            last_name='نبيل',
            role=User.Role.TEACHER,
        )
        self.admin = User.objects.create_user(
            username='learn_admin',
            email='learn_admin@forsaty.com',
            password=self.password,
            first_name='مسؤول',
            last_name='المنصة',
            role=User.Role.ADMIN,
        )

        self.published_course = Course.objects.create(
            title='ريادة الأعمال من الفكرة إلى المشروع',
            short_description='كورس تأسيسي في بناء المشروعات الصغيرة',
            description='شرح عملي كامل لمراحل بناء المشروع الريادي.',
            learning_objectives='فهم ريادة الأعمال\nبناء خطة العمل',
            level=Course.Level.BEGINNER,
            instructor=self.teacher,
            is_published=True,
        )
        self.draft_course = Course.objects.create(
            title='كورس مسودة غير منشور',
            description='محتوى قيد الإعداد.',
            level=Course.Level.ADVANCED,
            instructor=self.teacher,
            is_published=False,
        )

        self.lesson_preview = Lesson.objects.create(
            course=self.published_course,
            title='مفهوم ريادة الأعمال',
            order=1,
            content='شرح تمهيدي لريادة الأعمال.',
            video_url='https://www.youtube.com/watch?v=dQw4w9WgXcQ',
            resources='دليل العمل | https://example.com/guide\nملخص نصي',
            is_preview=True,
            is_published=True,
        )
        self.lesson_locked = Lesson.objects.create(
            course=self.published_course,
            title='اختيار فكرة المشروع',
            order=2,
            content='كيف تختار فكرة قابلة للتطبيق.',
            video_url='https://vimeo.com/123456789',
            is_preview=False,
            is_published=True,
        )
        self.lesson_draft = Lesson.objects.create(
            course=self.published_course,
            title='درس مسودة',
            order=3,
            content='محتوى غير منشور.',
            is_preview=False,
            is_published=False,
        )

    # ------------------------------------------------------------------
    # 1. Student & Visitor Views
    # ------------------------------------------------------------------
    def test_course_list_shows_only_published_courses_and_filters(self):
        url = reverse('learning:course_list')
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, self.published_course.title)
        self.assertNotContains(resp, self.draft_course.title)

        # Search & level filter
        resp_match = self.client.get(url, {'q': 'ريادة', 'level': Course.Level.BEGINNER})
        self.assertContains(resp_match, self.published_course.title)

        resp_miss = self.client.get(url, {'level': Course.Level.ADVANCED})
        self.assertNotContains(resp_miss, self.published_course.title)

    def test_course_detail_displays_metadata_objectives_and_published_lessons(self):
        url = reverse('learning:course_detail', args=[self.published_course.pk])
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, self.published_course.title)
        self.assertContains(resp, self.teacher.get_full_name())
        self.assertContains(resp, 'فهم ريادة الأعمال')
        self.assertContains(resp, self.lesson_preview.title)
        self.assertContains(resp, self.lesson_locked.title)
        self.assertNotContains(resp, self.lesson_draft.title)

        # Draft course returns 404 for students/visitors
        draft_url = reverse('learning:course_detail', args=[self.draft_course.pk])
        self.assertEqual(self.client.get(draft_url).status_code, 404)

    def test_lesson_detail_displays_learning_objectives_activity_and_reflection(self):
        self.lesson_preview.learning_objectives = 'أن يشرح المفهوم\nأن يطبقه على حالة'
        self.lesson_preview.prior_knowledge = 'استرجع خبرتك السابقة.'
        self.lesson_preview.practical_activity = 'حلل حالة مشروع صغير.'
        self.lesson_preview.reflection_question = 'ما القرار الأفضل ولماذا؟'
        self.lesson_preview.estimated_minutes = 20
        self.lesson_preview.save()
        response = self.client.get(reverse('learning:lesson_detail', args=[self.published_course.pk, self.lesson_preview.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'بنهاية الدرس يُتوقع أن يكون المتعلم قادرًا على')
        self.assertContains(response, 'حلل حالة مشروع صغير')
        self.assertContains(response, 'ما القرار الأفضل ولماذا؟')
        self.assertContains(response, '20 دقيقة')

    def test_lesson_detail_preview_and_auth_and_media_rendering(self):
        preview_url = reverse(
            'learning:lesson_detail',
            args=[self.published_course.pk, self.lesson_preview.pk],
        )
        locked_url = reverse(
            'learning:lesson_detail',
            args=[self.published_course.pk, self.lesson_locked.pk],
        )

        # Visitor can access preview lesson (with YouTube embed and resources)
        resp_preview = self.client.get(preview_url)
        self.assertEqual(resp_preview.status_code, 200)
        self.assertContains(resp_preview, 'https://www.youtube.com/embed/dQw4w9WgXcQ')
        self.assertContains(resp_preview, 'دليل العمل')
        self.assertContains(resp_preview, 'https://example.com/guide')

        # Visitor is redirected to login for non-preview lesson
        resp_locked = self.client.get(locked_url)
        self.assertRedirects(resp_locked, f"{reverse('accounts_app:login')}?next={locked_url}")

        # Logged-in student can view locked lesson (Vimeo embed)
        self.client.force_login(self.student)
        resp_student = self.client.get(locked_url)
        self.assertEqual(resp_student.status_code, 200)
        self.assertContains(resp_student, 'https://player.vimeo.com/video/123456789')

    def test_student_progress_tracking_toggle(self):
        self.client.force_login(self.student)
        toggle_url = reverse(
            'learning:toggle_lesson_complete',
            args=[self.published_course.pk, self.lesson_preview.pk],
        )
        lesson_url = reverse(
            'learning:lesson_detail',
            args=[self.published_course.pk, self.lesson_preview.pk],
        )

        # Mark complete
        resp = self.client.post(toggle_url)
        self.assertRedirects(resp, lesson_url)
        self.assertTrue(
            LessonProgress.objects.filter(
                user=self.student, lesson=self.lesson_preview, is_completed=True
            ).exists()
        )
        progress = self.published_course.get_progress_for_user(self.student)
        self.assertEqual(progress, {'total': 2, 'completed': 1, 'percentage': 50})

        # Course detail displays 50% progress
        detail_resp = self.client.get(
            reverse('learning:course_detail', args=[self.published_course.pk])
        )
        self.assertContains(detail_resp, '50%')

        # Toggle again -> incomplete
        self.client.post(toggle_url)
        self.assertFalse(
            LessonProgress.objects.get(user=self.student, lesson=self.lesson_preview).is_completed
        )

    # ------------------------------------------------------------------
    # 2. Teacher Permissions & Management CRUD
    # ------------------------------------------------------------------
    def test_teacher_management_permissions_and_cross_teacher_protection(self):
        manage_url = reverse('learning:manage_courses')

        # Anonymous redirected to login
        self.assertRedirects(
            self.client.get(manage_url),
            f"{reverse('accounts_app:login')}?next={manage_url}",
        )

        # Student forbidden (403)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(manage_url).status_code, 403)
        self.assertEqual(self.client.get(reverse('learning:course_create')).status_code, 403)

        # Owner teacher sees own courses
        self.client.force_login(self.teacher)
        resp_teacher = self.client.get(manage_url)
        self.assertEqual(resp_teacher.status_code, 200)
        self.assertContains(resp_teacher, self.published_course.title)
        self.assertContains(resp_teacher, self.draft_course.title)

        # Another teacher cannot edit/delete/toggle owner's course (403)
        self.client.force_login(self.other_teacher)
        self.assertEqual(
            self.client.get(reverse('learning:course_edit', args=[self.published_course.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(reverse('learning:course_toggle_publish', args=[self.published_course.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('learning:manage_lessons', args=[self.published_course.pk])).status_code,
            403,
        )

        # Admin can access any course management
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(reverse('learning:course_edit', args=[self.published_course.pk])).status_code,
            200,
        )

    @staticmethod
    def _make_test_image(name='test.png'):
        buf = BytesIO()
        Image.new('RGB', (10, 10), color=(30, 58, 138)).save(buf, format='PNG')
        return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')

    def test_teacher_course_and_lesson_crud_and_publish_toggle(self):
        self.client.force_login(self.teacher)

        # Create course with thumbnail
        thumb = self._make_test_image('cover.png')
        create_resp = self.client.post(reverse('learning:course_create'), {
            'title': 'إدارة التدفقات النقدية',
            'short_description': 'كورس عملي للإدارة المالية',
            'description': 'تفاصيل إدارة السيولة والأرباح.',
            'learning_objectives': 'فهم التدفق النقدي\nحساب نقطة التعادل',
            'level': Course.Level.INTERMEDIATE,
            'thumbnail': thumb,
            'is_published': True,
        })
        self.assertEqual(create_resp.status_code, 302)
        created_course = Course.objects.get(title='إدارة التدفقات النقدية')
        self.assertEqual(created_course.instructor, self.teacher)
        self.assertRedirects(
            create_resp,
            reverse('learning:manage_lessons', args=[created_course.pk]),
        )

        # Toggle publish off and back on
        toggle_course_url = reverse('learning:course_toggle_publish', args=[created_course.pk])
        self.client.post(toggle_course_url)
        created_course.refresh_from_db()
        self.assertFalse(created_course.is_published)
        self.client.post(toggle_course_url)
        created_course.refresh_from_db()
        self.assertTrue(created_course.is_published)

        # Edit course
        edit_resp = self.client.post(reverse('learning:course_edit', args=[created_course.pk]), {
            'title': 'إدارة التدفقات النقدية المحدّثة',
            'short_description': 'وصف محدث',
            'description': 'وصف تفصيلي محدث.',
            'learning_objectives': 'هدف محدث',
            'level': Course.Level.ADVANCED,
            'is_published': True,
        })
        self.assertRedirects(edit_resp, reverse('learning:manage_courses'))
        created_course.refresh_from_db()
        self.assertEqual(created_course.title, 'إدارة التدفقات النقدية المحدّثة')

        # Create lesson with image, video_url, and resources
        lesson_img = self._make_test_image('lesson.png')
        lesson_create_resp = self.client.post(
            reverse('learning:lesson_create', args=[created_course.pk]),
            {
                'title': 'حساب نقطة التعادل',
                'order': 1,
                'estimated_minutes': 20,
                'content': 'محتوى الدرس المالي.',
                'image': lesson_img,
                'video_url': 'https://youtu.be/dQw4w9WgXcQ',
                'resources': 'ورقة حسابات | https://example.com/sheet',
                'is_preview': True,
                'is_published': True,
            },
        )
        self.assertRedirects(
            lesson_create_resp,
            reverse('learning:manage_lessons', args=[created_course.pk]),
        )
        created_lesson = Lesson.objects.get(course=created_course, title='حساب نقطة التعادل')
        self.assertTrue(bool(created_lesson.image))

        # Edit & toggle publish & delete lesson
        self.client.post(
            reverse('learning:lesson_edit', args=[created_course.pk, created_lesson.pk]),
            {
                'title': 'حساب نقطة التعادل المحدّث',
                'order': 2,
                'estimated_minutes': 25,
                'content': 'محتوى محدث.',
                'video_url': 'https://youtu.be/dQw4w9WgXcQ',
                'resources': '',
                'is_preview': False,
                'is_published': True,
            },
        )
        created_lesson.refresh_from_db()
        self.assertEqual(created_lesson.title, 'حساب نقطة التعادل المحدّث')
        self.assertEqual(created_lesson.order, 2)

        self.client.post(
            reverse('learning:lesson_toggle_publish', args=[created_course.pk, created_lesson.pk])
        )
        created_lesson.refresh_from_db()
        self.assertFalse(created_lesson.is_published)

        self.client.post(
            reverse('learning:lesson_delete', args=[created_course.pk, created_lesson.pk])
        )
        self.assertFalse(Lesson.objects.filter(pk=created_lesson.pk).exists())

        # Delete course
        self.client.post(reverse('learning:course_delete', args=[created_course.pk]))
        self.assertFalse(Course.objects.filter(pk=created_course.pk).exists())

    # ------------------------------------------------------------------
    # 3. Portal Integration & Seed Command
    # ------------------------------------------------------------------
    def test_teacher_area_links_to_manage_courses(self):
        self.client.force_login(self.teacher)
        resp = self.client.get(reverse('accounts_app:teacher_area'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, reverse('learning:manage_courses'))

    def test_seed_courses_command_is_idempotent_and_creates_seven_lessons(self):
        Course.objects.all().delete()
        out1 = StringIO()
        call_command('seed_courses', stdout=out1)
        out2 = StringIO()
        call_command('seed_courses', stdout=out2)

        course = Course.objects.get(title='ريادة الأعمال من الفكرة إلى المشروع')
        lessons = list(course.lessons.order_by('order').values_list('order', 'title'))
        self.assertEqual(
            lessons,
            [
                (1, 'مفهوم ريادة الأعمال'),
                (2, 'اختيار فكرة المشروع'),
                (3, 'دراسة الجمهور المستهدف'),
                (4, 'التخطيط للمشروع'),
                (5, 'التكاليف والأرباح'),
                (6, 'التسويق الإلكتروني'),
                (7, 'تنفيذ المشروع وتقييمه'),
            ],
        )
        self.assertEqual(Course.objects.filter(title='ريادة الأعمال من الفكرة إلى المشروع').count(), 1)
