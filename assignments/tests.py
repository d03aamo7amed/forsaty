import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts_app.models import User
from assessments.models import Quiz
from learning.models import Course, Lesson

from .models import Assignment, MAX_UPLOAD_SIZE_BYTES, Submission, SubmissionAttachment


TEMP_MEDIA_ROOT = tempfile.mkdtemp(prefix='forsaty_assignments_test_media_')


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class AssignmentsSystemTests(TestCase):
    """اختبارات شاملة لنظام الواجبات والتسليمات والتصحيح والصلاحيات والأمان."""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEMP_MEDIA_ROOT, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.password = 'ForsatyAssign2026!'
        self.student = User.objects.create_user(
            username='assign_student',
            email='assign_student@forsaty.com',
            password=self.password,
            first_name='سلمى',
            last_name='عادل',
            role=User.Role.STUDENT,
        )
        self.other_student = User.objects.create_user(
            username='assign_student2',
            email='assign_student2@forsaty.com',
            password=self.password,
            first_name='ياسر',
            last_name='عمرو',
            role=User.Role.STUDENT,
        )
        self.teacher = User.objects.create_user(
            username='assign_teacher',
            email='assign_teacher@forsaty.com',
            password=self.password,
            first_name='أ. وليد',
            last_name='كامل',
            role=User.Role.TEACHER,
        )
        self.other_teacher = User.objects.create_user(
            username='assign_other_teacher',
            email='assign_other_teacher@forsaty.com',
            password=self.password,
            first_name='أ. هدى',
            last_name='سعيد',
            role=User.Role.TEACHER,
        )
        self.admin = User.objects.create_user(
            username='assign_admin',
            email='assign_admin@forsaty.com',
            password=self.password,
            first_name='مسؤول',
            last_name='النظام',
            role=User.Role.ADMIN,
        )

        self.course = Course.objects.create(
            title='تخطيط المشروعات الصغيرة',
            description='كورس عملي.',
            instructor=self.teacher,
            is_published=True,
        )
        self.lesson = Lesson.objects.create(
            course=self.course,
            title='إعداد خطة العمل',
            order=1,
            content='تفاصيل الدرس.',
            is_published=True,
        )

        self.future_due = timezone.now() + timedelta(days=3)
        self.past_due = timezone.now() - timedelta(days=2)

        self.assignment = Assignment.objects.create(
            course=self.course,
            lesson=self.lesson,
            created_by=self.teacher,
            title='تكليف دراسة الجدوى الأولية',
            description='اكتب دراسة جدوى مختصرة لمشروعك.',
            instructions='ارفق ملف PDF أو رابط المستند.',
            due_date=self.future_due,
            max_score=20,
            is_published=True,
            allow_late_submission=True,
        )

    # ------------------------------------------------------------------
    # 1. Teacher Permissions & Assignment CRUD / Publish
    # ------------------------------------------------------------------
    def test_teacher_permissions_and_cross_teacher_protection(self):
        manage_url = reverse('assignments:manage_assignments')

        # Anonymous redirected to login
        self.assertRedirects(
            self.client.get(manage_url),
            f"{reverse('accounts_app:login')}?next={manage_url}",
        )

        # Student receives 403 on teacher routes
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(manage_url).status_code, 403)
        self.assertEqual(self.client.get(reverse('assignments:assignment_create')).status_code, 403)

        # Another teacher cannot edit, delete, view submissions, or grade owner's assignment
        self.client.force_login(self.other_teacher)
        self.assertEqual(
            self.client.get(reverse('assignments:assignment_edit', args=[self.assignment.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('assignments:assignment_submissions', args=[self.assignment.pk])).status_code,
            403,
        )

        # Owner teacher & Admin allowed
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(manage_url).status_code, 200)
        self.assertEqual(
            self.client.get(reverse('assignments:assignment_submissions', args=[self.assignment.pk])).status_code,
            200,
        )

        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(reverse('assignments:assignment_edit', args=[self.assignment.pk])).status_code,
            200,
        )

    def test_teacher_create_edit_toggle_publish_and_delete_assignment(self):
        self.client.force_login(self.teacher)

        guide_file = SimpleUploadedFile('guide.pdf', b'%PDF-1.4 test content', content_type='application/pdf')
        due_str = (timezone.now() + timedelta(days=5)).strftime('%Y-%m-%dT%H:%M')
        create_resp = self.client.post(reverse('assignments:assignment_create'), {
            'title': 'تحليل المنافسين في السوق',
            'course': self.course.pk,
            'lesson': self.lesson.pk,
            'description': 'قارن بين 3 منافسين مباشرين.',
            'instructions': 'استخدم جدول مقارنة واضح.',
            'attachment': guide_file,
            'due_date': due_str,
            'max_score': 30,
            'allow_late_submission': True,
            'is_published': True,
        })
        self.assertRedirects(create_resp, reverse('assignments:manage_assignments'))
        created = Assignment.objects.get(title='تحليل المنافسين في السوق')
        self.assertEqual(created.max_score, 30)
        self.assertTrue(bool(created.attachment))

        # Edit assignment
        edit_resp = self.client.post(reverse('assignments:assignment_edit', args=[created.pk]), {
            'title': 'تحليل المنافسين المحدّث',
            'course': self.course.pk,
            'lesson': self.lesson.pk,
            'description': 'وصف محدّث.',
            'instructions': 'تعليمات محدثة.',
            'due_date': due_str,
            'max_score': 25,
            'allow_late_submission': False,
            'is_published': True,
        })
        self.assertRedirects(edit_resp, reverse('assignments:manage_assignments'))
        created.refresh_from_db()
        self.assertEqual(created.title, 'تحليل المنافسين المحدّث')
        self.assertEqual(created.max_score, 25)

        # Toggle publish off -> hidden from students (404)
        self.client.post(reverse('assignments:assignment_toggle_publish', args=[created.pk]))
        created.refresh_from_db()
        self.assertFalse(created.is_published)

        self.client.force_login(self.student)
        self.assertEqual(
            self.client.get(reverse('assignments:assignment_detail', args=[created.pk])).status_code,
            404,
        )

        # Delete assignment
        self.client.force_login(self.teacher)
        self.client.post(reverse('assignments:assignment_delete', args=[created.pk]))
        self.assertFalse(Assignment.objects.filter(pk=created.pk).exists())

    # ------------------------------------------------------------------
    # 2. File Validation & Student Submission Flows
    # ------------------------------------------------------------------
    def test_file_type_and_size_validation(self):
        self.client.force_login(self.student)
        submit_url = reverse('assignments:submit_assignment', args=[self.assignment.pk])

        # Disallowed file extension (.exe)
        bad_ext = SimpleUploadedFile('malware.exe', b'MZ...', content_type='application/octet-stream')
        resp_ext = self.client.post(submit_url, {
            'text_response': 'محاولة ملف غير مدعوم',
            'submission_file': bad_ext,
        })
        self.assertEqual(resp_ext.status_code, 200)
        self.assertContains(resp_ext, 'نوع الملف غير مدعوم')
        self.assertFalse(Submission.objects.filter(assignment=self.assignment, student=self.student).exists())

        # Oversized file (> 10 MB)
        big_file = SimpleUploadedFile(
            'huge.pdf',
            b'a' * (MAX_UPLOAD_SIZE_BYTES + 1024),
            content_type='application/pdf',
        )
        resp_size = self.client.post(submit_url, {
            'text_response': 'محاولة ملف كبير',
            'submission_file': big_file,
        })
        self.assertEqual(resp_size.status_code, 200)
        self.assertContains(resp_size, 'حجم الملف يجب ألا يتجاوز 10 ميجابايت')

    def test_student_submission_text_url_multiple_files_and_edit_before_deadline(self):
        self.client.force_login(self.student)
        submit_url = reverse('assignments:submit_assignment', args=[self.assignment.pk])

        main_file = SimpleUploadedFile('plan.pdf', b'%PDF-1.4 main plan', content_type='application/pdf')
        extra1 = SimpleUploadedFile('budget.xlsx', b'PK\x03\x04sheet', content_type='application/vnd.ms-excel')
        extra2 = SimpleUploadedFile('notes.txt', b'notes text', content_type='text/plain')

        # Attempt tampering grade via POST should be ignored
        resp = self.client.post(submit_url, {
            'text_response': 'إجابة مبدئية للتكليف.',
            'submission_url': 'https://example.com/my-project',
            'submission_file': main_file,
            'extra_files': [extra1, extra2],
            'grade': 20,
            'is_graded': True,
        })
        self.assertRedirects(resp, reverse('assignments:assignment_detail', args=[self.assignment.pk]))

        sub = Submission.objects.get(assignment=self.assignment, student=self.student)
        self.assertFalse(sub.is_late)
        self.assertFalse(sub.is_graded)
        self.assertIsNone(sub.grade)
        self.assertEqual(sub.submission_url, 'https://example.com/my-project')
        self.assertTrue(bool(sub.submission_file))
        self.assertEqual(sub.attachments.count(), 2)

        # Edit submission before deadline
        self.client.post(submit_url, {
            'text_response': 'إجابة معدلة قبل الموعد.',
            'submission_url': 'https://example.com/updated-project',
        })
        sub.refresh_from_db()
        self.assertEqual(sub.text_response, 'إجابة معدلة قبل الموعد.')
        self.assertEqual(sub.submission_url, 'https://example.com/updated-project')

        # Delete one extra attachment before deadline
        att_to_del = sub.attachments.first()
        self.client.post(reverse('assignments:delete_submission_attachment', args=[att_to_del.pk]))
        self.assertEqual(sub.attachments.count(), 1)

    def test_student_cannot_access_other_student_submission_or_attachments(self):
        sub = Submission.objects.create(
            assignment=self.assignment,
            student=self.student,
            text_response='حل سري للطالبة سلمى',
        )
        att = SubmissionAttachment.objects.create(
            submission=sub,
            file=SimpleUploadedFile('secret.txt', b'secret', content_type='text/plain'),
            original_name='secret.txt',
        )

        self.client.force_login(self.other_student)
        self.assertEqual(
            self.client.get(reverse('assignments:submission_result', args=[sub.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(reverse('assignments:delete_submission_attachment', args=[att.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('assignments:grade_submission', args=[self.assignment.pk, sub.pk])).status_code,
            403,
        )

    # ------------------------------------------------------------------
    # 3. Server-Side Deadlines, Late Submissions & Grading Approval
    # ------------------------------------------------------------------
    def test_server_side_due_date_late_flag_and_blocking_rules(self):
        # Overdue assignment allowing late submission
        late_allowed = Assignment.objects.create(
            course=self.course,
            created_by=self.teacher,
            title='واجب متأخر مسموح',
            description='تفاصيل.',
            due_date=self.past_due,
            max_score=10,
            is_published=True,
            allow_late_submission=True,
        )
        # Overdue assignment blocking late submission
        late_blocked = Assignment.objects.create(
            course=self.course,
            created_by=self.teacher,
            title='واجب مغلق بعد الموعد',
            description='تفاصيل.',
            due_date=self.past_due,
            max_score=10,
            is_published=True,
            allow_late_submission=False,
        )

        self.client.force_login(self.student)

        # Late submission accepted & marked is_late=True
        self.client.post(reverse('assignments:submit_assignment', args=[late_allowed.pk]), {
            'text_response': 'تسليم بعد الموعد',
        })
        sub_late = Submission.objects.get(assignment=late_allowed, student=self.student)
        self.assertTrue(sub_late.is_late)
        self.assertEqual(sub_late.get_status_label(), 'متأخر')

        # Editing after deadline is blocked
        edit_after_due = self.client.post(reverse('assignments:submit_assignment', args=[late_allowed.pk]), {
            'text_response': 'تعديل مرفوض بعد الموعد',
        })
        self.assertRedirects(edit_after_due, reverse('assignments:assignment_detail', args=[late_allowed.pk]))
        sub_late.refresh_from_db()
        self.assertEqual(sub_late.text_response, 'تسليم بعد الموعد')

        # Blocked late submission rejected
        self.client.post(reverse('assignments:submit_assignment', args=[late_blocked.pk]), {
            'text_response': 'محاولة تسليم مرفوضة',
        })
        self.assertFalse(Submission.objects.filter(assignment=late_blocked, student=self.student).exists())

    def test_grading_approval_hides_draft_grade_and_allows_teacher_re_review(self):
        sub = Submission.objects.create(
            assignment=self.assignment,
            student=self.student,
            text_response='حل الطالب الكامل.',
        )
        grade_url = reverse('assignments:grade_submission', args=[self.assignment.pk, sub.pk])
        result_url = reverse('assignments:submission_result', args=[sub.pk])

        # Teacher saves draft grade (is_graded=False) -> student MUST NOT see grade or feedback
        self.client.force_login(self.teacher)
        self.client.post(grade_url, {
            'grade': 15,
            'feedback': 'ملاحظة مسودة غير معتمدة بعد.',
            # is_graded omitted => False
        })
        sub.refresh_from_db()
        self.assertFalse(sub.is_graded)
        self.assertEqual(sub.grade, 15)

        self.client.force_login(self.student)
        res_before = self.client.get(result_url)
        self.assertEqual(res_before.status_code, 200)
        self.assertNotContains(res_before, 'ملاحظة مسودة غير معتمدة بعد.')
        self.assertContains(res_before, 'قيد المراجعة')

        # Teacher rejects out-of-range grade (> max_score=20)
        self.client.force_login(self.teacher)
        bad_grade = self.client.post(grade_url, {
            'grade': 25,
            'feedback': 'غير صالح',
            'is_graded': 'on',
        })
        self.assertEqual(bad_grade.status_code, 200)
        self.assertContains(bad_grade, 'الدرجة يجب أن تكون بين 0 و 20')

        # Teacher approves grading (18/20)
        self.client.post(grade_url, {
            'grade': 18,
            'feedback': 'عمل ممتاز ومنظم.',
            'is_graded': 'on',
        })
        sub.refresh_from_db()
        self.assertTrue(sub.is_graded)
        self.assertEqual(sub.grade, 18)
        self.assertEqual(sub.graded_by, self.teacher)

        # Student sees approved grade & feedback, and cannot edit submission anymore
        self.client.force_login(self.student)
        res_after = self.client.get(result_url)
        self.assertContains(res_after, '18')
        self.assertContains(res_after, 'عمل ممتاز ومنظم.')
        self.assertRedirects(
            self.client.get(reverse('assignments:submit_assignment', args=[self.assignment.pk])),
            reverse('assignments:assignment_detail', args=[self.assignment.pk]),
        )

        # Teacher re-reviews and updates grade (19/20)
        self.client.force_login(self.teacher)
        self.client.post(grade_url, {
            'grade': 19,
            'feedback': 'تمت إعادة المراجعة ورفع الدرجة.',
            'is_graded': 'on',
        })
        sub.refresh_from_db()
        self.assertEqual(sub.grade, 19)

    def test_teacher_submissions_list_shows_all_statuses_and_portal_links(self):
        Submission.objects.create(
            assignment=self.assignment,
            student=self.student,
            text_response='تسليم سلمى',
        )
        self.client.force_login(self.teacher)

        # Teacher portal links to manage_assignments
        portal_resp = self.client.get(reverse('accounts_app:teacher_area'))
        self.assertContains(portal_resp, reverse('assignments:manage_assignments'))

        # Teacher submissions page shows submitted student and unsubmitted student (other_student)
        subs_resp = self.client.get(reverse('assignments:assignment_submissions', args=[self.assignment.pk]))
        self.assertEqual(subs_resp.status_code, 200)
        self.assertContains(subs_resp, self.student.get_full_name())
        self.assertContains(subs_resp, self.other_student.get_full_name())

    def test_existing_courses_and_quizzes_models_remain_operational(self):
        # Quick sanity integration check
        self.assertTrue(Course.objects.filter(pk=self.course.pk).exists())
        quiz = Quiz.objects.create(course=self.course, created_by=self.teacher, title='اختبار سريع', total_marks=5)
        self.assertEqual(quiz.course, self.course)
