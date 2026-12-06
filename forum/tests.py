from django.test import TestCase
from django.urls import reverse

from accounts_app.models import User
from learning.models import Course

from .models import ForumReply, ForumTopic


class ForumSystemTests(TestCase):
    """اختبارات شاملة لتطبيق المنتدى والردود والصلاحيات والبحث والتصفية."""

    def setUp(self):
        self.password = 'ForsatyForum2026!'
        self.student = User.objects.create_user(
            username='forum_student',
            email='forum_student@forsaty.com',
            password=self.password,
            first_name='ندى',
            last_name='حسين',
            role=User.Role.STUDENT,
        )
        self.other_student = User.objects.create_user(
            username='forum_student2',
            email='forum_student2@forsaty.com',
            password=self.password,
            first_name='طارق',
            last_name='سالم',
            role=User.Role.STUDENT,
        )
        self.teacher = User.objects.create_user(
            username='forum_teacher',
            email='forum_teacher@forsaty.com',
            password=self.password,
            first_name='أ. كريم',
            last_name='ناصر',
            role=User.Role.TEACHER,
        )
        self.other_teacher = User.objects.create_user(
            username='forum_teacher2',
            email='forum_teacher2@forsaty.com',
            password=self.password,
            first_name='أ. منى',
            last_name='عادل',
            role=User.Role.TEACHER,
        )
        self.admin = User.objects.create_user(
            username='forum_admin',
            email='forum_admin@forsaty.com',
            password=self.password,
            first_name='مسؤول',
            last_name='المنتدى',
            role=User.Role.ADMIN,
        )

        self.course = Course.objects.create(
            title='ريادة الأعمال الرقمية',
            description='كورس تأسيسي في بناء المشروعات الرقمية.',
            instructor=self.teacher,
            is_published=True,
        )
        self.general_topic = ForumTopic.objects.create(
            creator=self.student,
            title='أفكار مشروعات صغيرة برأس مال محدود',
            content='أبحث عن أفكار عملية قابلة للتنفيذ السريع في السوق المحلي.',
        )
        self.course_topic = ForumTopic.objects.create(
            creator=self.student,
            course=self.course,
            title='سؤال حول التسويق الرقمي في الكورس',
            content='كيف نحدد الجمهور المستهدف بدقة للمشروع الناشئ؟',
            is_pinned=True,
        )

    def test_public_topic_list_search_and_filters(self):
        list_url = reverse('forum:topic_list')
        resp = self.client.get(list_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, self.general_topic.title)
        self.assertContains(resp, self.course_topic.title)

        # Search query
        resp_q = self.client.get(list_url, {'q': 'رأس مال'})
        self.assertContains(resp_q, self.general_topic.title)
        self.assertNotContains(resp_q, self.course_topic.title)

        # General filter
        resp_gen = self.client.get(list_url, {'course': 'general'})
        self.assertContains(resp_gen, self.general_topic.title)
        self.assertNotContains(resp_gen, self.course_topic.title)

        # Course filter
        resp_course = self.client.get(list_url, {'course': str(self.course.pk)})
        self.assertContains(resp_course, self.course_topic.title)
        self.assertNotContains(resp_course, self.general_topic.title)

        # Pinned filter
        resp_pin = self.client.get(list_url, {'status': 'pinned'})
        self.assertContains(resp_pin, self.course_topic.title)
        self.assertNotContains(resp_pin, self.general_topic.title)

    def test_topic_create_edit_and_delete_permissions(self):
        create_url = reverse('forum:topic_create')
        # Anonymous redirected to login
        self.assertRedirects(
            self.client.get(create_url),
            f"{reverse('accounts_app:login')}?next={create_url}",
        )

        # Authenticated student creates topic
        self.client.force_login(self.student)
        resp = self.client.post(create_url, {
            'title': 'تجربتي الأولى في دراسة السوق',
            'course': self.course.pk,
            'content': 'شاركت استبياناً مع 50 عميلاً محتملاً وكانت النتائج مشجعة جداً.',
        })
        created = ForumTopic.objects.get(title='تجربتي الأولى في دراسة السوق')
        self.assertRedirects(resp, reverse('forum:topic_detail', args=[created.pk]))

        # Other student cannot edit or delete
        self.client.force_login(self.other_student)
        self.assertEqual(
            self.client.get(reverse('forum:topic_edit', args=[created.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('forum:topic_delete', args=[created.pk])).status_code,
            403,
        )

        # Creator edits topic
        self.client.force_login(self.student)
        edit_resp = self.client.post(reverse('forum:topic_edit', args=[created.pk]), {
            'title': 'تجربتي الأولى في دراسة السوق المحدثة',
            'course': self.course.pk,
            'content': 'تم تحديث تفاصيل الاستبيان وإضافة خلاصة النتائج.',
        })
        self.assertRedirects(edit_resp, reverse('forum:topic_detail', args=[created.pk]))
        created.refresh_from_db()
        self.assertEqual(created.title, 'تجربتي الأولى في دراسة السوق المحدثة')

        # Creator deletes topic
        del_resp = self.client.post(reverse('forum:topic_delete', args=[created.pk]))
        self.assertRedirects(del_resp, reverse('forum:topic_list'))
        self.assertFalse(ForumTopic.objects.filter(pk=created.pk).exists())

    def test_pin_and_close_moderation_and_closed_reply_blocking(self):
        pin_url = reverse('forum:topic_toggle_pin', args=[self.course_topic.pk])
        close_url = reverse('forum:topic_toggle_close', args=[self.course_topic.pk])
        reply_url = reverse('forum:reply_create', args=[self.course_topic.pk])

        # Student & unrelated teacher get 403 on moderation actions
        self.client.force_login(self.student)
        self.assertEqual(self.client.post(pin_url).status_code, 403)
        self.assertEqual(self.client.post(close_url).status_code, 403)

        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.post(pin_url).status_code, 403)
        self.assertEqual(self.client.post(close_url).status_code, 403)

        # Course instructor can unpin, pin, close, and reopen
        self.client.force_login(self.teacher)
        self.client.post(pin_url)
        self.course_topic.refresh_from_db()
        self.assertFalse(self.course_topic.is_pinned)

        self.client.post(close_url)
        self.course_topic.refresh_from_db()
        self.assertTrue(self.course_topic.is_closed)

        # Replying to a closed topic is blocked
        self.client.force_login(self.student)
        self.client.post(reply_url, {'content': 'رد مرفوض لأن النقاش مغلق.'})
        self.assertFalse(ForumReply.objects.filter(topic=self.course_topic).exists())

        # Admin reopens topic
        self.client.force_login(self.admin)
        self.client.post(close_url)
        self.course_topic.refresh_from_db()
        self.assertFalse(self.course_topic.is_closed)

    def test_reply_crud_and_permissions(self):
        detail_url = reverse('forum:topic_detail', args=[self.general_topic.pk])
        reply_url = reverse('forum:reply_create', args=[self.general_topic.pk])

        self.client.force_login(self.other_student)
        resp = self.client.post(reply_url, {'content': 'أنصح بالبدء بمشروع خدمات رقمية.'})
        self.assertRedirects(resp, detail_url)
        reply = ForumReply.objects.get(topic=self.general_topic, author=self.other_student)

        # Original topic creator cannot edit someone else's reply
        self.client.force_login(self.student)
        self.assertEqual(
            self.client.get(reverse('forum:reply_edit', args=[reply.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('forum:reply_delete', args=[reply.pk])).status_code,
            403,
        )

        # Reply author edits reply
        self.client.force_login(self.other_student)
        edit_resp = self.client.post(reverse('forum:reply_edit', args=[reply.pk]), {
            'content': 'أنصح بالبدء بمشروع خدمات رقمية وتجربة الفكرة أولاً.',
        })
        self.assertRedirects(edit_resp, detail_url)
        reply.refresh_from_db()
        self.assertIn('وتجربة الفكرة أولاً', reply.content)

        # Teacher moderator can delete reply on general topic
        self.client.force_login(self.teacher)
        del_resp = self.client.post(reverse('forum:reply_delete', args=[reply.pk]))
        self.assertRedirects(del_resp, detail_url)
        self.assertFalse(ForumReply.objects.filter(pk=reply.pk).exists())
