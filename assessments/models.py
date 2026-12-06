from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Quiz(models.Model):
    """
    نموذج الاختبار التقييمي للكورس أو الدرس.
    """
    course = models.ForeignKey(
        'learning.Course',
        on_delete=models.CASCADE,
        related_name='quizzes',
        verbose_name=_('الكورس المرتبط'),
        null=True,
        blank=True
    )
    lesson = models.ForeignKey(
        'learning.Lesson',
        on_delete=models.SET_NULL,
        related_name='quizzes',
        verbose_name=_('الدرس المرتبط (اختياري)'),
        null=True,
        blank=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='created_quizzes',
        verbose_name=_('منشئ الاختبار'),
        null=True,
        blank=True,
    )
    title = models.CharField(_('عنوان الاختبار'), max_length=200)
    description = models.TextField(_('وصف الاختبار أو التعليمات'), blank=True)
    total_marks = models.PositiveIntegerField(
        _('الدرجة النهائية للاختبار'),
        default=100,
        validators=[MinValueValidator(1)],
        help_text=_('الدرجة الكلية المستهدفة للاختبار؛ يجب ألا يقل عن مجموع درجات الأسئلة')
    )
    pass_mark = models.PositiveIntegerField(
        _('نسبة النجاح المطلوبة (%)'),
        default=60,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text=_('النسبة المئوية المطلوبة لاجتياز الاختبار')
    )
    time_limit_minutes = models.PositiveIntegerField(
        _('المدة الزمنية بالدقائق'),
        default=15,
        blank=True,
        null=True,
        help_text=_('اتركه فارغاً أو 0 لاختبار بدون وقت محدد')
    )
    allow_retake = models.BooleanField(
        _('السماح بإعادة المحاولة'),
        default=False,
    )
    max_attempts = models.PositiveIntegerField(
        _('الحد الأقصى للمحاولات'),
        default=1,
        help_text=_('يُطبق عند السماح بإعادة المحاولة (0 = محاولات غير محدودة)')
    )
    is_active = models.BooleanField(_('نشط ومتاح للحل'), default=True)
    created_at = models.DateTimeField(_('تاريخ الإنشاء'), auto_now_add=True)
    updated_at = models.DateTimeField(_('آخر تحديث'), auto_now=True)

    class Meta:
        verbose_name = _('اختبار')
        verbose_name_plural = _('الاختبارات')
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.lesson_id:
            if self.course_id and self.lesson.course_id != self.course_id:
                raise ValidationError(_('الدرس المختار لا ينتمي إلى الكورس المحدد.'))
            if not self.course_id:
                self.course = self.lesson.course

        if self.pass_mark is not None and self.pass_mark > 100:
            raise ValidationError({'pass_mark': _('نسبة النجاح يجب أن تكون بين 0 و 100.')})

        if self.total_marks is not None and self.total_marks < 1:
            raise ValidationError({'total_marks': _('الدرجة النهائية يجب أن تكون 1 على الأقل.')})

        if self.pk:
            current_points = self.get_questions_total_points()
            if self.total_marks is not None and current_points > self.total_marks:
                raise ValidationError({
                    'total_marks': _(
                        f'لا يمكن أن تقل الدرجة النهائية ({self.total_marks}) '
                        f'عن مجموع درجات الأسئلة الحالية ({current_points}).'
                    )
                })

    def get_questions_total_points(self):
        """إرجاع مجموع درجات الأسئلة الفعلية داخل الاختبار."""
        if not self.pk:
            return 0
        return self.questions.aggregate(total=Sum('points'))['total'] or 0

    def is_marks_balanced(self):
        """التحقق من تطابق مجموع درجات الأسئلة مع الدرجة النهائية للاختبار."""
        return self.get_questions_total_points() == self.total_marks

    def has_manual_questions(self):
        """هل يحتوي الاختبار على أسئلة مقالية تتطلب تصحيح المعلم؟"""
        return self.questions.filter(
            question_type__in=[Question.QuestionType.ESSAY, Question.QuestionType.SHORT_ANSWER]
        ).exists()

    def get_effective_max_attempts(self):
        """
        الحد الفعلي المسموح به للمحاولات:
        - إذا كانت إعادة المحاولة غير مسموحة: محاولة واحدة فقط.
        - إذا كانت مسموحة و max_attempts == 0: غير محدود (None).
        - غير ذلك: max_attempts (بحد أدنى 1).
        """
        if not self.allow_retake:
            return 1
        if self.max_attempts == 0:
            return None
        return max(1, self.max_attempts)

    def get_attempts_count_for_user(self, user):
        if not user or not user.is_authenticated:
            return 0
        return self.attempts.filter(student=user).count()

    def get_remaining_attempts(self, user):
        limit = self.get_effective_max_attempts()
        if limit is None:
            return None
        used = self.get_attempts_count_for_user(user)
        return max(0, limit - used)

    def can_user_start_new_attempt(self, user):
        """التحقق من إمكانية بدء محاولة جديدة للطالب."""
        if not self.is_active or not user or not user.is_authenticated:
            return False
        if not self.questions.exists():
            return False
        remaining = self.get_remaining_attempts(user)
        return remaining is None or remaining > 0

    def get_owner_instructor_id(self):
        if self.course_id:
            return self.course.instructor_id
        return self.created_by_id


class Question(models.Model):
    """
    نموذج السؤال التابع للاختبار.
    """
    class QuestionType(models.TextChoices):
        MULTIPLE_CHOICE = 'multiple_choice', _('اختيار من متعدد')
        TRUE_FALSE = 'true_false', _('صح وخطأ')
        ESSAY = 'essay', _('سؤال مقالي')
        SHORT_ANSWER = 'short_answer', _('إجابة قصيرة (مقالي)')

    quiz = models.ForeignKey(
        Quiz,
        on_delete=models.CASCADE,
        related_name='questions',
        verbose_name=_('الاختبار')
    )
    question_text = models.TextField(_('نص السؤال'))
    explanation = models.TextField(_('التغذية الراجعة والتفسير التعليمي'), blank=True, help_text=_('تظهر للمتعلم بعد تسليم الاختبار لتوضيح سبب صحة الإجابة أو المفهوم المرتبط بها.'))
    question_type = models.CharField(
        _('نوع السؤال'),
        max_length=20,
        choices=QuestionType.choices,
        default=QuestionType.MULTIPLE_CHOICE
    )
    order = models.PositiveIntegerField(_('ترتيب السؤال'), default=1)
    points = models.PositiveIntegerField(
        _('درجة السؤال'),
        default=1,
        validators=[MinValueValidator(1)]
    )
    correct_boolean = models.BooleanField(
        _('الإجابة الصحيحة (لأسئلة صح وخطأ)'),
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(_('تاريخ الإضافة'), auto_now_add=True)

    class Meta:
        verbose_name = _('سؤال')
        verbose_name_plural = _('الأسئلة')
        ordering = ['order', 'id']

    def __str__(self):
        return f"{self.quiz.title} - {self.question_text[:40]}"

    @property
    def is_manual_graded(self):
        return self.question_type in {
            self.QuestionType.ESSAY,
            self.QuestionType.SHORT_ANSWER,
        }

    def clean(self):
        super().clean()
        if self.points is not None and self.points < 1:
            raise ValidationError({'points': _('درجة السؤال يجب أن تكون 1 على الأقل.')})

        if self.quiz_id and self.points is not None:
            other_points = (
                self.quiz.questions.exclude(pk=self.pk).aggregate(total=Sum('points'))['total'] or 0
            )
            new_total = other_points + self.points
            if new_total > self.quiz.total_marks:
                raise ValidationError({
                    'points': _(
                        f'مجموع درجات الأسئلة ({new_total}) يتجاوز الدرجة النهائية للاختبار '
                        f'({self.quiz.total_marks}). قم بتعديل الدرجة النهائية للاختبار أولاً أو تقليل درجة السؤال.'
                    )
                })


class Choice(models.Model):
    """
    نموذج خيارات أسئلة الاختيار من متعدد.
    """
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name='choices',
        verbose_name=_('السؤال')
    )
    choice_text = models.CharField(_('نص الخيار'), max_length=500)
    is_correct = models.BooleanField(_('إجابة صحيحة'), default=False)
    order = models.PositiveIntegerField(_('الترتيب'), default=1)

    class Meta:
        verbose_name = _('خيار سؤال')
        verbose_name_plural = _('خيارات الأسئلة')
        ordering = ['order', 'id']

    def __str__(self):
        return self.choice_text[:50]

    def clean(self):
        super().clean()
        if self.question_id and self.question.question_type != Question.QuestionType.MULTIPLE_CHOICE:
            raise ValidationError(_('لا يمكن إضافة خيارات إلا لأسئلة الاختيار من متعدد.'))


class QuizAttempt(models.Model):
    """
    نموذج محاولة الطالب في الاختبار وحساب الوقت والدرجة والتصحيح.
    """
    class Status(models.TextChoices):
        IN_PROGRESS = 'in_progress', _('قيد الحل')
        PENDING_REVIEW = 'pending_review', _('بانتظار تصحيح المعلم')
        GRADED = 'graded', _('مكتمل التصحيح')

    quiz = models.ForeignKey(
        Quiz,
        on_delete=models.CASCADE,
        related_name='attempts',
        verbose_name=_('الاختبار')
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='quiz_attempts',
        verbose_name=_('الطالب')
    )
    attempt_number = models.PositiveIntegerField(_('رقم المحاولة'), default=1)
    started_at = models.DateTimeField(_('وقت البدء'), auto_now_add=True)
    submitted_at = models.DateTimeField(_('وقت التسليم'), null=True, blank=True)
    status = models.CharField(
        _('حالة المحاولة'),
        max_length=20,
        choices=Status.choices,
        default=Status.IN_PROGRESS
    )
    score = models.DecimalField(
        _('الدرجة المستحقة'),
        max_digits=6,
        decimal_places=2,
        default=Decimal('0.00')
    )
    max_score = models.DecimalField(
        _('الدرجة الكلية للأسئلة'),
        max_digits=6,
        decimal_places=2,
        default=Decimal('0.00')
    )
    percentage = models.DecimalField(
        _('النسبة المئوية (%)'),
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00')
    )
    passed = models.BooleanField(_('ناجح'), default=False)
    auto_submitted = models.BooleanField(_('تم التسليم تلقائياً لانتهاء الوقت'), default=False)
    teacher_feedback = models.TextField(_('ملاحظات المعلم العامة'), blank=True)
    graded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='graded_quiz_attempts',
        verbose_name=_('تم التصحيح بواسطة')
    )
    graded_at = models.DateTimeField(_('تاريخ التصحيح'), null=True, blank=True)

    class Meta:
        verbose_name = _('محاولة اختبار')
        verbose_name_plural = _('محاولات الاختبارات')
        ordering = ['-started_at']

    def __str__(self):
        return f"{self.student} - {self.quiz.title} (محاولة {self.attempt_number})"

    @property
    def is_submitted(self):
        return self.submitted_at is not None or self.status != self.Status.IN_PROGRESS

    def get_deadline(self):
        if not self.quiz.time_limit_minutes or self.quiz.time_limit_minutes <= 0:
            return None
        return self.started_at + timedelta(minutes=self.quiz.time_limit_minutes)

    def get_remaining_seconds(self):
        """حساب الوقت المتبقي بالثواني من جهة الخادم."""
        deadline = self.get_deadline()
        if deadline is None:
            return None
        remaining = int((deadline - timezone.now()).total_seconds())
        return max(0, remaining)

    def is_time_expired(self):
        """التحقق من انتهاء وقت الاختبار من جهة الخادم."""
        deadline = self.get_deadline()
        if deadline is None:
            return False
        return timezone.now() >= deadline

    def can_edit_answers(self):
        return not self.is_submitted and not self.is_time_expired()

    def _compute_totals(self):
        questions = list(self.quiz.questions.all())
        max_score = sum((Decimal(q.points) for q in questions), Decimal('0.00'))
        total_earned = sum(
            (ans.points_earned for ans in self.answers.select_related('question').all()),
            Decimal('0.00'),
        )
        if max_score > Decimal('0.00'):
            pct = ((total_earned / max_score) * Decimal('100.00')).quantize(
                Decimal('0.01'), rounding=ROUND_HALF_UP
            )
        else:
            pct = Decimal('0.00')

        self.max_score = max_score
        self.score = total_earned.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self.percentage = pct
        self.passed = pct >= Decimal(self.quiz.pass_mark)

    def finalize_submission(self, auto_expired=False):
        """
        تسليم المحاولة وتصحيح الأسئلة الموضوعية تلقائياً وتحديد حالة المحاولة.
        """
        if self.is_submitted:
            return self

        with transaction.atomic():
            questions = list(self.quiz.questions.prefetch_related('choices').all())
            existing_answers = {
                ans.question_id: ans
                for ans in self.answers.select_related('selected_choice', 'question').all()
            }
            has_manual = False

            for question in questions:
                answer = existing_answers.get(question.pk)
                if answer is None:
                    answer = StudentAnswer(attempt=self, question=question)

                if question.question_type == Question.QuestionType.MULTIPLE_CHOICE:
                    is_correct = bool(
                        answer.selected_choice_id
                        and answer.selected_choice.question_id == question.pk
                        and answer.selected_choice.is_correct
                    )
                    answer.is_correct = is_correct
                    answer.points_earned = Decimal(question.points) if is_correct else Decimal('0.00')
                elif question.question_type == Question.QuestionType.TRUE_FALSE:
                    is_correct = bool(
                        answer.boolean_answer is not None
                        and question.correct_boolean is not None
                        and answer.boolean_answer == question.correct_boolean
                    )
                    answer.is_correct = is_correct
                    answer.points_earned = Decimal(question.points) if is_correct else Decimal('0.00')
                else:
                    has_manual = True
                    answer.is_correct = None
                    answer.points_earned = Decimal('0.00')

                answer.save()

            self._compute_totals()
            now = timezone.now()
            self.submitted_at = now
            self.auto_submitted = bool(auto_expired)
            if has_manual:
                self.status = self.Status.PENDING_REVIEW
            else:
                self.status = self.Status.GRADED
                self.graded_at = now
            self.save()

        return self

    def complete_manual_grading(self, grader, teacher_feedback=''):
        """إعادة احتساب الدرجة النهائية بعد تصحيح المعلم للأسئلة المقالية."""
        with transaction.atomic():
            self._compute_totals()
            self.status = self.Status.GRADED
            self.teacher_feedback = teacher_feedback
            self.graded_by = grader
            self.graded_at = timezone.now()
            self.save()


class StudentAnswer(models.Model):
    """
    نموذج إجابة الطالب عن سؤال محدد داخل محاولة اختبار.
    """
    attempt = models.ForeignKey(
        QuizAttempt,
        on_delete=models.CASCADE,
        related_name='answers',
        verbose_name=_('المحاولة')
    )
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name='student_answers',
        verbose_name=_('السؤال')
    )
    selected_choice = models.ForeignKey(
        Choice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='student_selections',
        verbose_name=_('الخيار المختار')
    )
    boolean_answer = models.BooleanField(
        _('إجابة صح أو خطأ'),
        null=True,
        blank=True
    )
    text_answer = models.TextField(_('الإجابة المقالية'), blank=True)
    is_correct = models.BooleanField(_('إجابة صحيحة'), null=True, blank=True)
    points_earned = models.DecimalField(
        _('الدرجة المكتسبة'),
        max_digits=6,
        decimal_places=2,
        default=Decimal('0.00')
    )
    teacher_comment = models.TextField(_('ملاحظات المعلم على السؤال'), blank=True)
    answered_at = models.DateTimeField(_('تاريخ الحفظ'), auto_now=True)

    class Meta:
        verbose_name = _('إجابة طالب')
        verbose_name_plural = _('إجابات الطلاب')
        unique_together = ('attempt', 'question')
        ordering = ['question__order', 'question_id']

    def __str__(self):
        return f"{self.attempt} - Q{self.question_id}"

    def clean(self):
        super().clean()
        if self.attempt_id and self.question_id:
            if self.question.quiz_id != self.attempt.quiz_id:
                raise ValidationError(_('السؤال لا ينتمي إلى الاختبار المرتبط بهذه المحاولة.'))

        if self.selected_choice_id is not None:
            if not self.question_id or self.selected_choice.question_id != self.question_id:
                raise ValidationError(_('الخيار المحدد لا ينتمي إلى هذا السؤال.'))
            if self.question.question_type != Question.QuestionType.MULTIPLE_CHOICE:
                raise ValidationError(_('لا يمكن اختيار خيار متعدد إلا لأسئلة الاختيار من متعدد.'))

        if self.question_id and self.points_earned is not None:
            if self.points_earned < Decimal('0.00') or self.points_earned > Decimal(self.question.points):
                raise ValidationError(
                    _(f'الدرجة المكتسبة يجب أن تكون بين 0 و {self.question.points}.')
                )

        # منع تعديل إجابة الطالب بعد التسليم أو انتهاء الوقت (مع السماح للمعلم بتحديث التصحيح فقط)
        if self.attempt_id and self.attempt.is_submitted:
            if not self.pk:
                raise ValidationError(_('لا يمكن إضافة إجابة جديدة لمحاولة تم تسليمها.'))
            prev = StudentAnswer.objects.get(pk=self.pk)
            if (
                prev.attempt_id != self.attempt_id
                or prev.question_id != self.question_id
                or prev.selected_choice_id != self.selected_choice_id
                or prev.boolean_answer != self.boolean_answer
                or prev.text_answer != self.text_answer
            ):
                raise ValidationError(_('لا يمكن تعديل إجابات الطالب بعد تسليم الاختبار.'))

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)
