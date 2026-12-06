from django.contrib import admin

from .models import Assignment, Submission, SubmissionAttachment


class SubmissionInline(admin.TabularInline):
    model = Submission
    extra = 0
    readonly_fields = ('submitted_at',)
    fields = ('student', 'submission_file', 'is_late', 'is_graded', 'grade', 'submitted_at')


class SubmissionAttachmentInline(admin.TabularInline):
    model = SubmissionAttachment
    extra = 0


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'lesson', 'due_date', 'max_score', 'is_published', 'created_at')
    list_filter = ('is_published', 'allow_late_submission', 'course', 'due_date')
    search_fields = ('title', 'description', 'instructions')
    inlines = [SubmissionInline]


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = ('assignment', 'student', 'is_late', 'is_graded', 'grade', 'submitted_at')
    list_filter = ('is_graded', 'is_late', 'assignment__course', 'submitted_at')
    search_fields = ('student__username', 'student__email', 'assignment__title')
    inlines = [SubmissionAttachmentInline]
