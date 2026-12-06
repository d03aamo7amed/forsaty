from django.contrib import admin
from .models import Course, Lesson, LessonProgress


class LessonInline(admin.TabularInline):
    model = Lesson
    extra = 1
    fields = ('order', 'title', 'is_published', 'is_preview', 'estimated_minutes', 'video_url')


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('title', 'level', 'instructor', 'is_published', 'created_at')
    list_filter = ('level', 'is_published', 'created_at', 'instructor')
    search_fields = ('title', 'short_description', 'description', 'learning_objectives')
    prepopulated_fields = {'slug': ('title',)}
    inlines = [LessonInline]


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'order', 'is_published', 'is_preview', 'created_at')
    list_filter = ('course', 'is_published', 'is_preview')
    search_fields = ('title', 'content', 'learning_objectives', 'practical_activity', 'resources')


@admin.register(LessonProgress)
class LessonProgressAdmin(admin.ModelAdmin):
    list_display = ('user', 'lesson', 'is_completed', 'completed_at')
    list_filter = ('is_completed', 'completed_at')
    search_fields = ('user__username', 'lesson__title')
