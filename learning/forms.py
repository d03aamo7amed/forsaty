import os

from django import forms
from django.core.exceptions import ValidationError

from .models import Course, Lesson


class CourseForm(forms.ModelForm):
    """نموذج إضافة وتعديل الكورس التعليمي للمعلم."""

    class Meta:
        model = Course
        fields = [
            'title',
            'short_description',
            'description',
            'learning_objectives',
            'level',
            'thumbnail',
            'is_published',
        ]
        labels = {
            'title': 'اسم الكورس',
            'short_description': 'وصف مختصر',
            'description': 'الوصف التفصيلي للكورس',
            'learning_objectives': 'أهداف التعلم',
            'level': 'مستوى الكورس',
            'thumbnail': 'صورة غلاف الكورس',
            'is_published': 'نشر الكورس وإتاحته للطلاب',
        }
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'مثال: ريادة الأعمال من الفكرة إلى المشروع',
            }),
            'short_description': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'وصف موجز يظهر في بطاقة الكورس (اختياري)',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'اشرح محتوى الكورس والفئة المستهدفة وما سيتعلمه الطالب...',
            }),
            'learning_objectives': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'اكتب كل هدف تعليمي في سطر منفصل، مثال:\nفهم أساسيات ريادة الأعمال\nبناء نموذج عمل متكامل',
            }),
            'level': forms.Select(attrs={
                'class': 'form-select',
            }),
            'thumbnail': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': 'image/*',
            }),
            'is_published': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),
        }

    def clean_title(self):
        title = ' '.join(self.cleaned_data.get('title', '').split())
        if len(title) < 3:
            raise ValidationError('يرجى إدخال اسم كورس لا يقل عن 3 أحرف.')
        return title

    def clean_thumbnail(self):
        thumbnail = self.cleaned_data.get('thumbnail')
        if thumbnail and hasattr(thumbnail, 'size') and thumbnail.size > 4 * 1024 * 1024:
            raise ValidationError('حجم صورة الغلاف يجب ألا يتجاوز 4 ميجابايت.')
        return thumbnail


class LessonForm(forms.ModelForm):
    """نموذج إضافة وتعديل الدرس التعليمي للمعلم."""

    ALLOWED_VIDEO_EXTENSIONS = {'.mp4', '.webm', '.ogg', '.mov'}

    class Meta:
        model = Lesson
        fields = [
            'title',
            'order',
            'content',
            'learning_objectives',
            'prior_knowledge',
            'practical_activity',
            'reflection_question',
            'estimated_minutes',
            'image',
            'video_url',
            'video_file',
            'resources',
            'is_preview',
            'is_published',
        ]
        labels = {
            'title': 'عنوان الدرس',
            'order': 'ترتيب الدرس',
            'content': 'النص التعليمي للدرس',
            'learning_objectives': 'الأهداف السلوكية للدرس',
            'prior_knowledge': 'الربط بالخبرات السابقة',
            'practical_activity': 'نشاط تطبيقي',
            'reflection_question': 'سؤال للتفكير والتأمل',
            'estimated_minutes': 'الزمن المتوقع بالدقائق',
            'image': 'صورة توضيحية للدرس',
            'video_url': 'رابط الفيديو التعليمي (YouTube / Vimeo أو رابط مباشر)',
            'video_file': 'أو رفع ملف فيديو مباشر',
            'resources': 'الروابط والمصادر الإضافية',
            'is_preview': 'معاينة مجانية متاحة للزوار',
            'is_published': 'نشر الدرس للطلاب',
        }
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'مثال: مفهوم ريادة الأعمال',
            }),
            'order': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 1,
            }),
            'content': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 7,
                'placeholder': 'اكتب الشرح التعليمي والنقاط الأساسية والأمثلة العملية...',
            }),
            'learning_objectives': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'أن يشرح الطالب...\nأن يطبق الطالب...'}),
            'prior_knowledge': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'ما الخبرة أو المفهوم السابق الذي يرتبط بهذا الدرس؟'}),
            'practical_activity': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'صف مهمة عملية قصيرة ينفذها المتعلم.'}),
            'reflection_question': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'سؤال مفتوح يدفع المتعلم للتحليل والتفكير.'}),
            'estimated_minutes': forms.NumberInput(attrs={'class': 'form-control', 'min': 5, 'max': 180}),
            'image': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': 'image/*',
            }),
            'video_url': forms.URLInput(attrs={
                'class': 'form-control',
                'dir': 'ltr',
                'placeholder': 'https://www.youtube.com/watch?v=...',
            }),
            'video_file': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': 'video/*',
            }),
            'resources': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'اكتب كل مصدر في سطر بصيغة: العنوان | الرابط\nمثال: دليل دراسة الجدوى | https://example.com/guide',
            }),
            'is_preview': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),
            'is_published': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),
        }

    def clean_title(self):
        title = ' '.join(self.cleaned_data.get('title', '').split())
        if len(title) < 2:
            raise ValidationError('يرجى إدخال عنوان درس صحيح.')
        return title

    def clean_order(self):
        order = self.cleaned_data.get('order')
        if order is None or order < 1:
            raise ValidationError('ترتيب الدرس يجب أن يكون رقماً موجباً (1 فأكثر).')
        return order

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if image and hasattr(image, 'size') and image.size > 4 * 1024 * 1024:
            raise ValidationError('حجم صورة الدرس يجب ألا يتجاوز 4 ميجابايت.')
        return image

    def clean_video_file(self):
        video_file = self.cleaned_data.get('video_file')
        if video_file and hasattr(video_file, 'name'):
            ext = os.path.splitext(video_file.name)[1].lower()
            if ext and ext not in self.ALLOWED_VIDEO_EXTENSIONS:
                raise ValidationError('صيغة الفيديو غير مدعومة. الصيغ المسموحة: MP4, WEBM, OGG, MOV.')
            if hasattr(video_file, 'size') and video_file.size > 100 * 1024 * 1024:
                raise ValidationError('حجم ملف الفيديو يجب ألا يتجاوز 100 ميجابايت.')
        return video_file
