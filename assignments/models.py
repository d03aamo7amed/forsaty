import os

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


ALLOWED_FILE_EXTENSIONS = {
    '.pdf', '.doc', '.docx', '.ppt', '.pptx', '.xls', '.xlsx',
    '.txt', '.csv', '.zip', '.rar',
    '.png', '.jpg', '.jpeg', '.webp',
}
MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


def validate_assignment_file(file_obj):
    """التحقق من امتداد وحجم الملفات المرفوعة للواجبات والتسليمات."""
    if not file_obj:
        return
    if hasattr(file_obj, 'name') and file_obj.name:
        ext = os.path.splitext(file_obj.name)[1].lower()
        if ext not in ALLOWED_FILE_EXTENSIONS:
            raise ValidationError(
                _('نوع الملف غير مدعوم. الصيغ المسموحة: PDF, Word, PowerPoint, Excel, TXT, CSV, ZIP, RAR, والصور.')
            )
    if hasattr(file_obj, 'size') and file_obj.size is not None and file_obj.size > MAX_UPLOAD_SIZE_BYTES:
        raise ValidationError(_('حجم الملف يجب ألا يتجاوز 10 ميجابايت.'))


class Assignment(models.Model):
    """
    نموذج الأنشطة والتكليفات العملية في ريادة الأعمال والمشاريع.
    """
    course = models.ForeignKey(
        'learning.Course',
        on_delete=models.CASCADE,
        related_name='assignments',
        verbose_name=_('الكورس المرتبط')
    )
    lesson = models.ForeignKey(
        'learning.Lesson',
        on_delete=models.SET_NULL,
        related_name='assignments',
        verbose_name=_('الدرس المرتبط (اختياري)'),
        null=True,
        blank=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='created_assignments',
        verbose_name=_('منشئ التكليف'),
        null=True,
        blank=True,
    )
    title = models.CharField(_('عنوان التكليف'), max_length=200)
    description = models.TextField(_('تفاصيل المطلوب وإرشادات العمل'))
    instructions = models.TextField(_('تعليمات وخطوات التنفيذ'), blank=True)
    attachment = models.FileField(
        _('ملف تعليمي مرفق'),
        upload_to='assignments/attachments/',
        null=True,
        blank=True,
        validators=[validate_assignment_file],
    )
    due_date = models.DateTimeField(_('آخر موعد للتسليم'), null=True, blank=True)
    max_score = models.PositiveIntegerField(
        _('الدرجة النهائية القصوى'),
        default=100,
        validators=[MinValueValidator(1)],
    )
    is_published = models.BooleanField(_('منشور ومتاح للطلاب'), default=True)
    allow_late_submission = models.BooleanField(
        _('السماح بالتسليم بعد الموعد النهائي'),
        default=True,
    )
    created_at = models.DateTimeField(_('تاريخ الإضافة'), auto_now_add=True)
    updated_at = models.DateTimeField(_('آخر تحديث'), auto_now=True)

    class Meta:
        verbose_name = _('تكليف / نشاط')
        verbose_name_plural = _('التكليفات والأنشطة')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.course.title} - {self.title}"

    def clean(self):
        super().clean()
        if self.lesson_id and self.course_id and self.lesson.course_id != self.course_id:
            raise ValidationError({'lesson': _('الدرس المختار لا ينتمي إلى الكورس المحدد.')})
        if self.max_score is not None and self.max_score < 1:
            raise ValidationError({'max_score': _('الدرجة النهائية يجب أن تكون 1 على الأقل.')})

    def is_overdue(self):
        """التحقق من انتهاء الموعد النهائي بناءً على توقيت الخادم."""
        if not self.due_date:
            return False
        return timezone.now() > self.due_date

    def get_owner_instructor_id(self):
        if self.course_id:
            return self.course.instructor_id
        return self.created_by_id

    def can_student_submit_or_edit(self, existing_submission=None):
        """
        قواعد تسليم أو تعديل الواجب من جهة الخادم:
        - لا يمكن التعديل بعد اعتماد التصحيح (is_graded).
        - قبل الموعد النهائي (أو بدون موعد): يُسمح بالتسليم والتعديل.
        - بعد الموعد النهائي: يُسمح بالتسليم الأول فقط إذا كان allow_late_submission=True، ويُمنع التعديل بعد الموعد.
        """
        if not self.is_published:
            return False, 'هذا التكليف غير متاح للطلاب حالياً.'

        if existing_submission is not None:
            if existing_submission.is_graded:
                return False, 'تم اعتماد تصحيح هذا التكليف ولا يمكن تعديل التسليم.'
            if self.is_overdue():
                return False, 'انتهى الموعد النهائي لتعديل التسليم.'
            return True, ''

        if self.is_overdue() and not self.allow_late_submission:
            return False, 'انتهى الموعد النهائي للتسليم ولا يسمح هذا التكليف بالتسليم المتأخر.'
        return True, ''


class Submission(models.Model):
    """
    نموذج تسليم الطالب للتكليف المطلوب.
    """
    assignment = models.ForeignKey(
        Assignment,
        on_delete=models.CASCADE,
        related_name='submissions',
        verbose_name=_('التكليف')
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='assignment_submissions',
        verbose_name=_('الطالب')
    )
    submission_file = models.FileField(
        _('الملف المرفق'),
        upload_to='assignments/submissions/',
        null=True,
        blank=True,
        validators=[validate_assignment_file],
    )
    submission_url = models.URLField(_('رابط خارجي للتسليم'), blank=True)
    text_response = models.TextField(_('ملاحظات أو إجابة الطالب'), blank=True)
    is_late = models.BooleanField(_('تسليم متأخر'), default=False)
    is_graded = models.BooleanField(_('تم اعتماد التصحيح'), default=False)
    grade = models.PositiveIntegerField(_('الدرجة المستحقة'), null=True, blank=True)
    feedback = models.TextField(_('تقييم وملاحظات المعلم'), blank=True)
    submitted_at = models.DateTimeField(_('تاريخ التسليم'), auto_now_add=True)
    student_updated_at = models.DateTimeField(_('آخر تعديل من الطالب'), null=True, blank=True)
    graded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='graded_submissions',
        verbose_name=_('تم التصحيح بواسطة'),
    )
    graded_at = models.DateTimeField(_('تاريخ اعتماد التصحيح'), null=True, blank=True)
    updated_at = models.DateTimeField(_('تاريخ آخر تعديل للتقييم'), auto_now=True)

    class Meta:
        verbose_name = _('تسليم تكليف')
        verbose_name_plural = _('تسليمات التكليفات')
        unique_together = ('assignment', 'student')
        ordering = ['-submitted_at']

    def __str__(self):
        return f"{self.student} -> {self.assignment.title}"

    def clean(self):
        super().clean()
        if self.grade is not None and self.assignment_id:
            if self.grade > self.assignment.max_score:
                raise ValidationError({
                    'grade': _(f'الدرجة لا يمكن أن تتجاوز الدرجة القصوى ({self.assignment.max_score}).')
                })

    def get_status_code(self):
        if self.is_graded:
            return 'graded'
        if self.is_late:
            return 'late'
        return 'submitted'

    def get_status_label(self):
        code = self.get_status_code()
        if code == 'graded':
            return 'تم التصحيح'
        if code == 'late':
            return 'متأخر'
        return 'تم التسليم'

    def get_percentage(self):
        if not self.is_graded or self.grade is None or not self.assignment.max_score:
            return None
        return round((self.grade / self.assignment.max_score) * 100)


class SubmissionAttachment(models.Model):
    """
    ملفات إضافية مرفوعة ضمن تسليم الطالب (لدعم رفع أكثر من ملف).
    """
    submission = models.ForeignKey(
        Submission,
        on_delete=models.CASCADE,
        related_name='attachments',
        verbose_name=_('التسليم'),
    )
    file = models.FileField(
        _('ملف مرفق'),
        upload_to='assignments/submissions/attachments/',
        validators=[validate_assignment_file],
    )
    original_name = models.CharField(_('اسم الملف'), max_length=255, blank=True)
    uploaded_at = models.DateTimeField(_('تاريخ الرفع'), auto_now_add=True)

    class Meta:
        verbose_name = _('مرفق تسليم')
        verbose_name_plural = _('مرفقات التسليمات')
        ordering = ['uploaded_at', 'id']

    def __str__(self):
        return self.original_name or os.path.basename(self.file.name)
