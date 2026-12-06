from django.test import TestCase
from django.urls import reverse

from .models import User


class AccountsAuthAndPermissionsTests(TestCase):
    """اختبارات شاملة لنظام الحسابات وتسجيل الدخول والخروج والملف الشخصي والصلاحيات."""

    def setUp(self):
        self.register_url = reverse('accounts_app:register')
        self.login_url = reverse('accounts_app:login')
        self.logout_url = reverse('accounts_app:logout')
        self.profile_url = reverse('accounts_app:profile')
        self.password_change_url = reverse('accounts_app:password_change')
        self.student_url = reverse('accounts_app:student_area')
        self.teacher_url = reverse('accounts_app:teacher_area')
        self.admin_url = reverse('accounts_app:admin_panel')
        self.home_url = reverse('core:home')
        self.about_url = reverse('core:about')

        self.password = 'ForsatyStrongPass123!'
        self.student = User.objects.create_user(
            username='student_user',
            email='student@forsaty.com',
            password=self.password,
            first_name='سارة',
            last_name='علي',
            role=User.Role.STUDENT,
        )
        self.teacher = User.objects.create_user(
            username='teacher_user',
            email='teacher@forsaty.com',
            password=self.password,
            first_name='أحمد',
            last_name='محمود',
            role=User.Role.TEACHER,
        )
        self.admin = User.objects.create_user(
            username='platform_admin',
            email='platform_admin@forsaty.com',
            password=self.password,
            first_name='إدارة',
            last_name='الفرصة',
            role=User.Role.ADMIN,
        )

    # ------------------------------------------------------------------
    # 1. Registration Tests
    # ------------------------------------------------------------------
    def test_register_page_loads_with_rtl_fields(self):
        response = self.client.get(self.register_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'dir="rtl"')
        self.assertContains(response, 'الاسم الكامل')
        self.assertContains(response, 'البريد الإلكتروني')
        self.assertContains(response, 'كلمة المرور')
        self.assertContains(response, 'تأكيد كلمة المرور')

    def test_register_student_success_and_secure_password(self):
        response = self.client.post(self.register_url, {
            'full_name': 'محمد حسن إبراهيم',
            'email': 'NewStudent@Forsaty.com',
            'role': User.Role.STUDENT,
            'password1': 'StrongPass2026!',
            'password2': 'StrongPass2026!',
        })
        self.assertRedirects(response, self.login_url)

        created = User.objects.get(email='newstudent@forsaty.com')
        self.assertEqual(created.first_name, 'محمد')
        self.assertEqual(created.last_name, 'حسن إبراهيم')
        self.assertEqual(created.role, User.Role.STUDENT)
        self.assertNotEqual(created.password, 'StrongPass2026!')
        self.assertTrue(created.check_password('StrongPass2026!'))

    def test_register_teacher_success(self):
        response = self.client.post(self.register_url, {
            'full_name': 'خالد عبدالله',
            'email': 'newteacher@forsaty.com',
            'role': User.Role.TEACHER,
            'password1': 'TeacherPass2026!',
            'password2': 'TeacherPass2026!',
        })
        self.assertRedirects(response, self.login_url)
        created = User.objects.get(email='newteacher@forsaty.com')
        self.assertEqual(created.role, User.Role.TEACHER)

    def test_register_rejects_duplicate_email(self):
        response = self.client.post(self.register_url, {
            'full_name': 'مستخدم مكرر',
            'email': 'STUDENT@forsaty.com',
            'role': User.Role.STUDENT,
            'password1': 'StrongPass2026!',
            'password2': 'StrongPass2026!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.filter(email__iexact='student@forsaty.com').count(), 1)
        self.assertContains(response, 'هذا البريد الإلكتروني مسجل بالفعل')

    def test_register_rejects_invalid_email_and_mismatched_passwords(self):
        response = self.client.post(self.register_url, {
            'full_name': 'ياسمين طارق',
            'email': 'not-an-email',
            'role': User.Role.STUDENT,
            'password1': 'StrongPass2026!',
            'password2': 'DifferentPass2026!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(first_name='ياسمين').exists())
        self.assertContains(response, 'يرجى إدخال بريد إلكتروني صحيح')
        self.assertContains(response, 'كلمتا المرور غير متطابقتين')

    def test_register_prevents_public_admin_role_escalation(self):
        response = self.client.post(self.register_url, {
            'full_name': 'مستخدم غير مصرح',
            'email': 'hack@forsaty.com',
            'role': User.Role.ADMIN,
            'password1': 'StrongPass2026!',
            'password2': 'StrongPass2026!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email='hack@forsaty.com').exists())

    # ------------------------------------------------------------------
    # 2. Login & Logout Tests
    # ------------------------------------------------------------------
    def test_login_page_has_register_link(self):
        response = self.client.get(self.login_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.register_url)

    def test_login_with_email_success(self):
        response = self.client.post(self.login_url, {
            'identifier': 'STUDENT@forsaty.com',
            'password': self.password,
        })
        self.assertRedirects(response, self.home_url)
        self.assertIn('_auth_user_id', self.client.session)

    def test_login_with_username_success(self):
        response = self.client.post(self.login_url, {
            'identifier': 'teacher_user',
            'password': self.password,
        })
        self.assertRedirects(response, self.home_url)
        self.assertIn('_auth_user_id', self.client.session)

    def test_login_invalid_credentials_fails(self):
        response = self.client.post(self.login_url, {
            'identifier': 'student@forsaty.com',
            'password': 'WrongPassword123',
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(response, 'بيانات الدخول غير صحيحة')

    def test_login_blocks_external_next_redirect(self):
        response = self.client.post(
            f'{self.login_url}?next=https://evil.example.com',
            {'identifier': 'student_user', 'password': self.password},
        )
        self.assertRedirects(response, self.home_url)

    def test_logout_get_does_not_mutate_session_and_post_logs_out(self):
        self.client.force_login(self.student)

        get_resp = self.client.get(self.logout_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertIn('_auth_user_id', self.client.session)

        post_resp = self.client.post(self.logout_url)
        self.assertRedirects(post_resp, self.home_url)
        self.assertNotIn('_auth_user_id', self.client.session)

    # ------------------------------------------------------------------
    # 3. Profile & Password Change Tests
    # ------------------------------------------------------------------
    def test_profile_requires_login(self):
        response = self.client.get(self.profile_url)
        self.assertRedirects(response, f'{self.login_url}?next={self.profile_url}')

    def test_profile_displays_user_info_and_updates_allowed_fields(self):
        self.client.force_login(self.student)

        response = self.client.get(self.profile_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.student.username)
        self.assertContains(response, self.student.email)
        self.assertContains(response, 'طالب')

        post_resp = self.client.post(self.profile_url, {
            'first_name': 'سارة المحدثة',
            'last_name': 'علي',
            'email': 'student_new@forsaty.com',
            'phone_number': '01012345678',
            'bio': 'مهتمة بريادة الأعمال الاجتماعية.',
            # Attempted tampering should be ignored
            'role': User.Role.ADMIN,
            'is_staff': True,
        })
        self.assertRedirects(post_resp, self.profile_url)

        self.student.refresh_from_db()
        self.assertEqual(self.student.first_name, 'سارة المحدثة')
        self.assertEqual(self.student.email, 'student_new@forsaty.com')
        self.assertEqual(self.student.phone_number, '01012345678')
        self.assertEqual(self.student.role, User.Role.STUDENT)
        self.assertFalse(self.student.is_staff)

    def test_profile_rejects_other_users_email(self):
        self.client.force_login(self.student)
        response = self.client.post(self.profile_url, {
            'first_name': 'سارة',
            'last_name': 'علي',
            'email': self.teacher.email,
        })
        self.assertEqual(response.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.email, 'student@forsaty.com')

    def test_password_change_updates_hash_and_keeps_session(self):
        self.client.force_login(self.student)
        response = self.client.post(self.password_change_url, {
            'old_password': self.password,
            'new_password1': 'NewForsatyPass99!',
            'new_password2': 'NewForsatyPass99!',
        })
        self.assertRedirects(response, self.profile_url)
        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password('NewForsatyPass99!'))
        self.assertIn('_auth_user_id', self.client.session)

    # ------------------------------------------------------------------
    # 4. Permissions & Role-Based Access Control Tests
    # ------------------------------------------------------------------
    def test_protected_pages_require_login(self):
        for url in (self.student_url, self.teacher_url, self.admin_url):
            resp = self.client.get(url)
            self.assertRedirects(resp, f'{self.login_url}?next={url}')

    def test_student_permissions(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.student_url).status_code, 200)
        self.assertEqual(self.client.get(self.teacher_url).status_code, 403)
        self.assertEqual(self.client.get(self.admin_url).status_code, 403)
        edit_url = reverse('accounts_app:admin_user_edit', args=[self.teacher.pk])
        self.assertEqual(self.client.get(edit_url).status_code, 403)

    def test_teacher_permissions(self):
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(self.teacher_url).status_code, 200)
        self.assertEqual(self.client.get(self.student_url).status_code, 403)
        self.assertEqual(self.client.get(self.admin_url).status_code, 403)
        edit_url = reverse('accounts_app:admin_user_edit', args=[self.student.pk])
        self.assertEqual(self.client.get(edit_url).status_code, 403)

    def test_admin_permissions_and_role_management(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.admin_url).status_code, 200)
        self.assertEqual(self.client.get(self.teacher_url).status_code, 200)
        self.assertEqual(self.client.get(self.student_url).status_code, 200)

        edit_url = reverse('accounts_app:admin_user_edit', args=[self.student.pk])
        resp = self.client.post(edit_url, {
            'role': User.Role.TEACHER,
            'is_active': True,
        })
        self.assertRedirects(resp, self.admin_url)
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, User.Role.TEACHER)

    # ------------------------------------------------------------------
    # 5. Existing Homepage & Core Pages Compatibility Tests
    # ------------------------------------------------------------------
    def test_homepage_and_about_work_before_and_after_login(self):
        self.assertEqual(self.client.get(self.home_url).status_code, 200)
        self.assertEqual(self.client.get(self.about_url).status_code, 200)

        for user in (self.student, self.teacher, self.admin):
            self.client.force_login(user)
            resp = self.client.get(self.home_url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, user.get_full_name())
