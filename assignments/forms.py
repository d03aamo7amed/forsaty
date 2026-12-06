import os

from django import forms
from django.core.exceptions import ValidationError

from learning.models import Course, Lesson

from .models import Assignment, Submission, validate_assignment_file


class MultipleFileInput(forms.FileInput):
    """عنصر إدخال يسمح برفع ملف واحد أو عدة ملفات معاً."""
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    """حقل يدعم رفع ملف واحد أو عدة ملفات والتحقق من كل ملف على حدة."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault(
            'widget',
            MultipleFileInput(attrs={
                'class': 'form-control',
                'multiple': True,
                'accept': '.pdf,.doc,.docx,.ppt,.pptx,.xls,.xlsx,.txt,.csv,.zip,.rar,.png,.jpg,.jpeg,.webp',
            }),
        )
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if isinstance(data, (list, tuple)):
            return [single_file_clean(d, initial) for d in data if d]
        if data:
            return [single_file_clean(data, initial)]
        return []


class AssignmentForm(forms.ModelForm):
    """نموذج إنشاء وتعديل التكليف/الواجب للمعلم."""

    class Meta:
        model = Assignment
        fields = [
            'title',
            'course',
            'lesson',
            'description',
            'instructions',
            'attachment',
            'due_date',
            'max_score',
            'allow_late_submission',
            'is_published',
        ]
        labels = {
            'title': 'عنوان الواجب / التكليف',
            'course': 'الكورس المرتبط',
            'lesson': 'الدرس المرتبط (اختياري)',
            'description': 'وصف الواجب والمطلوب',
            'instructions': 'تعليمات وخطوات التنفيذ',
            'attachment': 'ملف تعليمي مرفق للواجب (اختياري)',
            'due_date': 'تاريخ ووقت التسليم النهائي',
            'max_score': 'الدرجة النهائية القصوى',
            'allow_late_submission': 'السماح بالتسليم المتأخر بعد انتهاء الموعد',
            'is_published': 'نشر الواجب وإتاحته للطلاب',
        }
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'مثال: إعداد دراسة جدوى مبدئية لمشروع صغير',
            }),
            'course': forms.Select(attrs={'class': 'form-select'}),
            'lesson': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'اشرح فكرة التكليف والهدف العملي المطلوب من الطالب...',
            }),
            'instructions': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'اكتب خطوات التنفيذ أو تنسيق الملفات المطلوبة (اختياري)...',
            }),
            'attachment': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': '.pdf,.doc,.docx,.ppt,.pptx,.xls,.xlsx,.txt,.csv,.zip,.rar,.png,.jpg,.jpeg,.webp',
            }),
            'due_date': forms.DateTimeInput(
                attrs={'class': 'form-control', 'type': 'datetime-local'},
                format='%Y-%m-%dT%H:%M',
            ),
            'max_score': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 1,
            }),
            'allow_late_submission': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_published': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields['due_date'].input_formats = [
            '%Y-%m-%dT%H:%M',
            '%Y-%m-%d %H:%M:%S',
            '%Y-%m-%d %H:%M',
        ]
        if user is not None and not user.is_platform_admin:
            self.fields['course'].queryset = Course.objects.filter(instructor=user)
            self.fields['lesson'].queryset = Lesson.objects.select_related('course').filter(
                course__instructor=user
            )
        else:
            self.fields['course'].queryset = Course.objects.all()
            self.fields['lesson'].queryset = Lesson.objects.select_related('course').all()

        self.fields['course'].empty_label = 'اختر الكورس المرتبط'
        self.fields['lesson'].empty_label = 'بدون ربط بدرس محدد'

    def clean_title(self):
        title = ' '.join(self.cleaned_data.get('title', '').split())
        if len(title) < 3:
            raise ValidationError('يرجى إدخال عنوان واجب لا يقل عن 3 أحرف.')
        return title

    def clean(self):
        cleaned_data = super().clean()
        course = cleaned_data.get('course')
        lesson = cleaned_data.get('lesson')
        if lesson and course and lesson.course_id != course.pk:
            self.add_error('lesson', 'الدرس المختار لا ينتمي إلى الكورس المحدد.')
        return cleaned_data


class SubmissionForm(forms.ModelForm):
    """نموذج تسليم الطالب للواجب (نص، رابط، ملف رئيسي، وملفات إضافية)."""

    MAX_EXTRA_FILES = 5

    extra_files = MultipleFileField(
        label='ملفات إضافية (اختياري - حتى 5 ملفات)',
        required=False,
    )

    class Meta:
        model = Submission
        fields = ['text_response', 'submission_url', 'submission_file']
        labels = {
            'text_response': 'الإجابة النصية أو الملاحظات',
            'submission_url': 'رابط خارجي للتسليم (Google Drive / GitHub / رابط المشروع)',
            'submission_file': 'ملف التسليم الرئيسي',
        }
        widgets = {
            'text_response': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 5,
                'placeholder': 'اكتب حل التكليف أو ملخص تنفيذك وأي ملاحظات للمعلم...',
            }),
            'submission_url': forms.URLInput(attrs={
                'class': 'form-control',
                'dir': 'ltr',
                'placeholder': 'https://...',
            }),
            'submission_file': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': '.pdf,.doc,.docx,.ppt,.pptx,.xls,.xlsx,.txt,.csv,.zip,.rar,.png,.jpg,.jpeg,.webp',
            }),
        }

    def __init__(self, *args, uploaded_extra_files=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.uploaded_extra_files = uploaded_extra_files or []

    def clean_extra_files(self):
        files = self.cleaned_data.get('extra_files') or self.uploaded_extra_files
        existing_count = self.instance.attachments.count() if self.instance and self.instance.pk else 0
        if existing_count + len(files) > self.MAX_EXTRA_FILES:
            raise ValidationError(f'الحد الأقصى للمرفقات الإضافية هو {self.MAX_EXTRA_FILES} ملفات.')
        for f in files:
            validate_assignment_file(f)
        return files

    def clean(self):
        cleaned_data = super().clean()
        text = (cleaned_data.get('text_response') or '').strip()
        url = (cleaned_data.get('submission_url') or '').strip()
        main_file = cleaned_data.get('submission_file')
        extra_files = self.uploaded_extra_files

        has_existing_main = bool(
            self.instance
            and self.instance.pk
            and self.instance.submission_file
            and main_file is not False  # ClearableFileInput returns False when "clear" is checked
        )
        has_existing_extra = bool(
            self.instance and self.instance.pk and self.instance.attachments.exists()
        )

        if not (text or url or main_file or extra_files or has_existing_main or has_existing_extra):
            raise ValidationError(
                'يرجى تقديم إجابة نصية أو رابط خارجي أو رفع ملف واحد على الأقل لإتمام التسليم.'
            )
        return cleaned_data


class GradeSubmissionForm(forms.ModelForm):
    """نموذج تصحيح تسليم الطالب واعتماد النتيجة والتغذية الراجعة."""

    class Meta:
        model = Submission
        fields = ['grade', 'feedback', 'is_graded']
        labels = {
            'grade': 'الدرجة المستحقة',
            'feedback': 'التغذية الراجعة وملاحظات المعلم',
            'is_graded': 'اعتماد التصحيح وإظهار الدرجة للطالب',
        }
        widgets = {
            'grade': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'feedback': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'اكتب ملاحظاتك البناءة حول نقاط القوة وما يمكن تحسينه...',
            }),
            'is_graded': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, assignment=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.assignment = assignment or getattr(self.instance, 'assignment', None)
        if self.assignment:
            self.fields['grade'].widget.attrs['max'] = self.assignment.max_score

    def clean(self):
        cleaned_data = super().clean()
        grade = cleaned_data.get('grade')
        is_graded = cleaned_data.get('is_graded')

        if is_graded and grade is None:
            self.add_error('grade', 'يرجى إدخال الدرجة قبل اعتماد التصحيح.')

        if grade is not None and self.assignment:
            if grade < 0 or grade > self.assignment.max_score:
                self.add_error(
                    'grade',
                    f'الدرجة يجب أن تكون بين 0 و {self.assignment.max_score}.',
                )
        return cleaned_data
