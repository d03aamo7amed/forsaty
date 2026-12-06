from django.contrib import admin

from .models import Choice, Question, Quiz, QuizAttempt, StudentAnswer


class QuestionInline(admin.StackedInline):
    model = Question
    extra = 1
    fields = ('order', 'question_text', 'explanation', 'question_type', 'points', 'correct_boolean')


class ChoiceInline(admin.TabularInline):
    model = Choice
    extra = 2
    fields = ('order', 'choice_text', 'is_correct')


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'course',
        'lesson',
        'total_marks',
        'pass_mark',
        'time_limit_minutes',
        'allow_retake',
        'max_attempts',
        'is_active',
        'created_at',
    )
    list_filter = ('is_active', 'allow_retake', 'course')
    search_fields = ('title', 'description')
    inlines = [QuestionInline]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ('question_text', 'quiz', 'question_type', 'order', 'points', 'created_at')
    list_filter = ('question_type', 'quiz')
    search_fields = ('question_text', 'explanation',)
    inlines = [ChoiceInline]


@admin.register(QuizAttempt)
class QuizAttemptAdmin(admin.ModelAdmin):
    list_display = ('quiz', 'student', 'attempt_number', 'status', 'score', 'max_score', 'percentage', 'passed', 'started_at')
    list_filter = ('status', 'passed', 'quiz')
    search_fields = ('student__username', 'student__email', 'quiz__title')


@admin.register(StudentAnswer)
class StudentAnswerAdmin(admin.ModelAdmin):
    list_display = ('attempt', 'question', 'is_correct', 'points_earned', 'answered_at')
    list_filter = ('is_correct',)
