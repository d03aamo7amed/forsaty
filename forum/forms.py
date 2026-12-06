from django import forms
from django.core.exceptions import ValidationError

from learning.models import Course

from .models import ForumReply, ForumTopic


class ForumTopicForm(forms.ModelForm):
    """نموذج إنشاء وتعديل موضوع نقاش في منتدى فرصتي."""

    class Meta:
        model = ForumTopic
        fields = ['title', 'course', 'content']
        labels = {
            'title': 'عنوان المناقشة',
            'course': 'الكورس المرتبط (اختياري)',
            'content': 'تفاصيل الموضوع أو الاستفسار',
        }
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'مثال: كيف أبدأ دراسة الجدوى لمشروع متجر إلكتروني؟',
            }),
            'course': forms.Select(attrs={'class': 'form-select'}),
            'content': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 6,
                'placeholder': 'اشرح فكرتك أو سؤالك بوضوح ليتمكن المدربون ورواد الأعمال من مساعدتك...',
            }),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None and (user.is_platform_admin or user.is_teacher):
            courses_qs = Course.objects.filter(is_published=True)
            if user.is_teacher and not user.is_platform_admin:
                courses_qs = Course.objects.filter(is_published=True) | Course.objects.filter(instructor=user)
            self.fields['course'].queryset = courses_qs.distinct().order_by('title')
        else:
            self.fields['course'].queryset = Course.objects.filter(is_published=True).order_by('title')

        self.fields['course'].required = False
        self.fields['course'].empty_label = 'مناقشة عامة (غير مرتبطة بكورس محدد)'

    def clean_title(self):
        title = ' '.join((self.cleaned_data.get('title') or '').split())
        if len(title) < 5:
            raise ValidationError('يرجى كتابة عنوان واضح لا يقل عن 5 أحرف.')
        return title

    def clean_content(self):
        content = (self.cleaned_data.get('content') or '').strip()
        if len(content) < 10:
            raise ValidationError('يرجى كتابة محتوى للموضوع لا يقل عن 10 أحرف.')
        return content


class ForumReplyForm(forms.ModelForm):
    """نموذج إضافة وتعديل رد على موضوع نقاش."""

    class Meta:
        model = ForumReply
        fields = ['content']
        labels = {
            'content': 'نص الرد والمشاركة',
        }
        widgets = {
            'content': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'أضف مشاركتك أو نصيحتك الريادية هنا...',
            }),
        }

    def clean_content(self):
        content = (self.cleaned_data.get('content') or '').strip()
        if len(content) < 2:
            raise ValidationError('يرجى كتابة نص الرد قبل الإرسال.')
        return content
