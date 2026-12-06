from django.contrib import admin
from .models import ForumTopic, ForumReply


class ForumReplyInline(admin.StackedInline):
    model = ForumReply
    extra = 0
    fields = ('author', 'content', 'created_at')
    readonly_fields = ('created_at',)


@admin.register(ForumTopic)
class ForumTopicAdmin(admin.ModelAdmin):
    list_display = ('title', 'creator', 'course', 'is_pinned', 'is_closed', 'created_at')
    list_filter = ('is_pinned', 'is_closed', 'created_at', 'course')
    search_fields = ('title', 'content', 'creator__username')
    inlines = [ForumReplyInline]


@admin.register(ForumReply)
class ForumReplyAdmin(admin.ModelAdmin):
    list_display = ('topic', 'author', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('content', 'author__username', 'topic__title')
