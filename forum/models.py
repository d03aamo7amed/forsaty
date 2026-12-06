from django.db import models
from django.conf import settings
from django.utils.translation import gettext_lazy as _


class ForumTopic(models.Model):
    """
    نموذج مواضيع النقاش في منتدى المنصة.
    يدعم النقاش العام أو النقاشات المرتبطة بكورسات معينة.
    """
    course = models.ForeignKey(
        'learning.Course',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='forum_topics',
        verbose_name=_('الكورس المرتبط (اختياري)')
    )
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='forum_topics',
        verbose_name=_('كاتب الموضوع')
    )
    title = models.CharField(_('عنوان المناقشة'), max_length=200)
    content = models.TextField(_('نص الموضوع والمحتوى'))
    is_pinned = models.BooleanField(_('تثبيت الموضوع في الأعلى'), default=False)
    is_closed = models.BooleanField(_('إغلاق النقاش'), default=False)
    created_at = models.DateTimeField(_('تاريخ النشر'), auto_now_add=True)
    updated_at = models.DateTimeField(_('آخر تحديث'), auto_now=True)

    class Meta:
        verbose_name = _('موضوع نقاش')
        verbose_name_plural = _('مواضيع المنتدى')
        ordering = ['-is_pinned', '-created_at']

    def __str__(self):
        return self.title


class ForumReply(models.Model):
    """
    نموذج الردود والتعليقات على مواضيع النقاش.
    """
    topic = models.ForeignKey(
        ForumTopic,
        on_delete=models.CASCADE,
        related_name='replies',
        verbose_name=_('الموضوع')
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='forum_replies',
        verbose_name=_('صاحب الرد')
    )
    content = models.TextField(_('نص الرد'))
    created_at = models.DateTimeField(_('تاريخ الرد'), auto_now_add=True)
    updated_at = models.DateTimeField(_('آخر تحديث'), auto_now=True)

    class Meta:
        verbose_name = _('رد نقاش')
        verbose_name_plural = _('الردود والتعليقات')
        ordering = ['created_at']

    def __str__(self):
        return f"رد بواسطة {self.author} على: {self.topic.title[:30]}"
