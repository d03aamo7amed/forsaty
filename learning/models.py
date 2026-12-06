import re
from urllib.parse import parse_qs, urlparse

from django.conf import settings
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _


class Course(models.Model):
    """
    نموذج الكورس التعليمي لمجال ريادة الأعمال وإدارة المشروعات.
    """
    class Level(models.TextChoices):
        BEGINNER = 'beginner', _('مبتدئ')
        INTERMEDIATE = 'intermediate', _('متوسط')
        ADVANCED = 'advanced', _('متقدم')

    title = models.CharField(_('عنوان الكورس'), max_length=200)
    slug = models.SlugField(_('الرابط المختصر'), max_length=200, unique=True, blank=True, allow_unicode=True)
    short_description = models.CharField(
        _('وصف مختصر'),
        max_length=300,
        blank=True,
        help_text=_('نبذة سريعة تظهر في بطاقة الكورس')
    )
    description = models.TextField(_('وصف الكورس والأهداف التعليمية'))
    learning_objectives = models.TextField(
        _('أهداف التعلم'),
        blank=True,
        help_text=_('اكتب كل هدف تعليمي في سطر منفصل')
    )
    level = models.CharField(
        _('مستوى الكورس'),
        max_length=20,
        choices=Level.choices,
        default=Level.BEGINNER
    )
    instructor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='courses_teaching',
        verbose_name=_('المدرب / المعلم')
    )
    thumbnail = models.ImageField(
        _('صورة الغلاف'),
        upload_to='courses/thumbnails/',
        blank=True,
        null=True
    )
    is_published = models.BooleanField(_('منشور ومتاح للطلاب'), default=True)
    created_at = models.DateTimeField(_('تاريخ الإضافة'), auto_now_add=True)
    updated_at = models.DateTimeField(_('آخر تحديث'), auto_now=True)

    class Meta:
        verbose_name = _('كورس')
        verbose_name_plural = _('الكورسات')
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title, allow_unicode=True) or 'course'
            base_slug = base_slug[:180]
            candidate = base_slug
            counter = 1
            while Course.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                suffix = f'-{counter}'
                candidate = f'{base_slug[:200 - len(suffix)]}{suffix}'
                counter += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    def get_short_description(self):
        if self.short_description:
            return self.short_description
        if len(self.description) > 140:
            return f'{self.description[:137].rstrip()}...'
        return self.description

    def get_objectives_list(self):
        if not self.learning_objectives:
            return []
        return [
            line.strip().lstrip('-•* ')
            for line in self.learning_objectives.splitlines()
            if line.strip()
        ]

    def get_published_lessons(self):
        return self.lessons.filter(is_published=True).order_by('order', 'created_at', 'id')

    def get_progress_for_user(self, user):
        published_lessons = self.get_published_lessons()
        total = published_lessons.count()
        if total == 0 or not user or not user.is_authenticated:
            return {'total': total, 'completed': 0, 'percentage': 0}

        completed = LessonProgress.objects.filter(
            user=user,
            lesson__in=published_lessons,
            is_completed=True,
        ).count()
        percentage = round((completed / total) * 100)
        return {
            'total': total,
            'completed': completed,
            'percentage': percentage,
        }


class Lesson(models.Model):
    """
    نموذج الدرس التعليمي التابع لكورس معين.
    """
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='lessons',
        verbose_name=_('الكورس')
    )
    title = models.CharField(_('عنوان الدرس'), max_length=200)
    content = models.TextField(_('المحتوى النصي للدرس'), blank=True)
    learning_objectives = models.TextField(
        _('الأهداف السلوكية للدرس'), blank=True,
        help_text=_('اكتب أهدافًا قابلة للملاحظة والقياس، هدفًا في كل سطر')
    )
    prior_knowledge = models.TextField(_('الربط بالخبرات السابقة'), blank=True)
    practical_activity = models.TextField(_('نشاط تطبيقي'), blank=True)
    reflection_question = models.TextField(_('سؤال للتفكير والتأمل'), blank=True)
    estimated_minutes = models.PositiveSmallIntegerField(_('الزمن المتوقع بالدقائق'), default=15)
    image = models.ImageField(
        _('صورة توضيحية للدرس'),
        upload_to='lessons/images/',
        blank=True,
        null=True
    )
    video_url = models.URLField(_('رابط الفيديو التعليمي'), blank=True)
    video_file = models.FileField(
        _('ملف فيديو مرفوع'),
        upload_to='lessons/videos/',
        blank=True,
        null=True
    )
    resources = models.TextField(
        _('الروابط والمصادر'),
        blank=True,
        help_text=_('اكتب كل مصدر في سطر بصيغة: العنوان | الرابط، أو الرابط مباشرة')
    )
    order = models.PositiveIntegerField(_('ترتيب الدرس'), default=1)
    is_preview = models.BooleanField(_('معاينة مجانية متاحة للجميع'), default=False)
    is_published = models.BooleanField(_('منشور للطلاب'), default=True)
    created_at = models.DateTimeField(_('تاريخ الإضافة'), auto_now_add=True)
    updated_at = models.DateTimeField(_('آخر تحديث'), auto_now=True)

    class Meta:
        verbose_name = _('درس')
        verbose_name_plural = _('الدروس')
        ordering = ['course', 'order', 'created_at']

    def __str__(self):
        return f"{self.course.title} - {self.title}"

    def get_learning_objectives_list(self):
        return [line.strip().lstrip('-•* ') for line in self.learning_objectives.splitlines() if line.strip()]

    def get_embed_video_url(self):
        """تحويل روابط YouTube و Vimeo إلى روابط تضمين صالحة إن أمكن."""
        url = (self.video_url or '').strip()
        if not url:
            return None

        parsed = urlparse(url)
        host = parsed.netloc.lower()

        # YouTube & YouTube No-Cookie (watch?v=..., youtu.be/..., /embed/..., /shorts/..., /live/...)
        if 'youtube.com' in host or 'youtube-nocookie.com' in host:
            if '/embed/' in parsed.path:
                vid = parsed.path.split('/embed/')[-1].split('/')[0]
                if vid and re.match(r'^[\w-]+$', vid):
                    return f'https://www.youtube.com/embed/{vid}'
                return url
            video_id = parse_qs(parsed.query).get('v', [None])[0]
            if not video_id:
                for prefix in ('/shorts/', '/live/', '/v/'):
                    if parsed.path.startswith(prefix):
                        video_id = parsed.path[len(prefix):].split('/')[0]
                        break
            if video_id and re.match(r'^[\w-]+$', video_id):
                return f'https://www.youtube.com/embed/{video_id}'
        elif 'youtu.be' in host:
            video_id = parsed.path.lstrip('/').split('/')[0]
            if video_id and re.match(r'^[\w-]+$', video_id):
                return f'https://www.youtube.com/embed/{video_id}'
        elif 'vimeo.com' in host:
            if 'player.vimeo.com' in host:
                return url
            match = re.search(r'/(\d+)', parsed.path)
            if match:
                return f'https://player.vimeo.com/video/{match.group(1)}'

        return None

    def is_direct_video_url(self):
        """التحقق مما إذا كان رابط الفيديو ملف فيديو مباشر قابلًا للتشغيل داخل عنصر <video>."""
        url = (self.video_url or '').strip().lower()
        if not url:
            return False
        path = urlparse(url).path
        return path.endswith(('.mp4', '.webm', '.ogg', '.mov'))

    def get_resources_list(self):
        """تحليل حقل الروابط والمصادر إلى قائمة منظمة قابلة للعرض."""
        if not self.resources:
            return []
        items = []
        for raw_line in self.resources.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if '|' in line:
                label, url = [part.strip() for part in line.split('|', 1)]
                items.append({
                    'label': label or url,
                    'url': url if url.startswith(('http://', 'https://')) else '',
                    'raw': line,
                })
            elif line.startswith(('http://', 'https://')):
                items.append({'label': line, 'url': line, 'raw': line})
            else:
                items.append({'label': line, 'url': '', 'raw': line})
        return items


class LessonProgress(models.Model):
    """
    نموذج متابعة إنجاز الطالب في الدروس.
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='lesson_progress',
        verbose_name=_('المستخدم / الطالب')
    )
    lesson = models.ForeignKey(
        Lesson,
        on_delete=models.CASCADE,
        related_name='progress_records',
        verbose_name=_('الدرس')
    )
    is_completed = models.BooleanField(_('تم الإكمال بنجاح'), default=False)
    completed_at = models.DateTimeField(_('تاريخ الإكمال'), null=True, blank=True)

    class Meta:
        verbose_name = _('تقدم الدرس')
        verbose_name_plural = _('سجلات تقدم الدروس')
        unique_together = ('user', 'lesson')

    def __str__(self):
        status = "مكتمل" if self.is_completed else "غير مكتمل"
        return f"{self.user} - {self.lesson.title} ({status})"
