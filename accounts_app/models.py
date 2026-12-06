from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    """
    نموذج المستخدم المخصص لمنصة فرصتي (Custom User Model).
    يدعم الأدوار المختلفة (طالب، معلم/مدرب، مسؤول) وقابل للتوسعة مستقبلاً.
    """
    class Role(models.TextChoices):
        STUDENT = 'student', _('طالب')
        TEACHER = 'teacher', _('معلم / مدرب')
        ADMIN = 'admin', _('مسؤول')

    email = models.EmailField(_('البريد الإلكتروني'), unique=True)
    role = models.CharField(
        _('نوع الحساب'),
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
        help_text=_('تحديد صلاحية ونوع المستخدم داخل المنصة')
    )
    phone_number = models.CharField(
        _('رقم الهاتف'),
        max_length=20,
        blank=True,
        null=True
    )
    bio = models.TextField(
        _('نبذة تعريفية'),
        blank=True,
        help_text=_('نبذة مختصرة عن خلفية المستخدم أو خبراته في ريادة الأعمال')
    )
    avatar = models.ImageField(
        _('الصورة الشخصية'),
        upload_to='avatars/',
        blank=True,
        null=True
    )
    created_at = models.DateTimeField(_('تاريخ التسجيل'), auto_now_add=True)
    updated_at = models.DateTimeField(_('آخر تحديث'), auto_now=True)

    class Meta:
        verbose_name = _('مستخدم')
        verbose_name_plural = _('المستخدمين')
        ordering = ['-date_joined']

    def __str__(self):
        full_name = self.get_full_name()
        if full_name:
            return f"{full_name} ({self.get_role_display()})"
        return f"{self.username} ({self.get_role_display()})"

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    @property
    def is_teacher(self):
        return self.role == self.Role.TEACHER

    @property
    def is_platform_admin(self):
        return self.role == self.Role.ADMIN or self.is_superuser
