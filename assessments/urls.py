from django.urls import path

from . import views

app_name = 'assessments'

urlpatterns = [
    # مسارات الطالب والزوار
    path('', views.quiz_list, name='quiz_list'),
    path('<int:pk>/', views.quiz_detail, name='quiz_detail'),
    path('<int:pk>/start/', views.start_quiz, name='start_quiz'),
    path('attempts/<int:attempt_pk>/', views.take_quiz, name='take_quiz'),
    path('attempts/<int:attempt_pk>/result/', views.quiz_result, name='quiz_result'),

    # مسارات المعلم لإدارة الاختبارات والأسئلة والتصحيح
    path('manage/', views.manage_quizzes, name='manage_quizzes'),
    path('manage/create/', views.quiz_create, name='quiz_create'),
    path('manage/<int:pk>/edit/', views.quiz_edit, name='quiz_edit'),
    path('manage/<int:pk>/delete/', views.quiz_delete, name='quiz_delete'),
    path('manage/<int:pk>/toggle-publish/', views.quiz_toggle_publish, name='quiz_toggle_publish'),
    path('manage/<int:quiz_pk>/questions/', views.manage_questions, name='manage_questions'),
    path('manage/<int:quiz_pk>/questions/create/', views.question_create, name='question_create'),
    path('manage/<int:quiz_pk>/questions/<int:question_pk>/edit/', views.question_edit, name='question_edit'),
    path('manage/<int:quiz_pk>/questions/<int:question_pk>/delete/', views.question_delete, name='question_delete'),
    path('manage/<int:quiz_pk>/attempts/', views.quiz_attempts_list, name='quiz_attempts_list'),
    path('manage/<int:quiz_pk>/attempts/<int:attempt_pk>/grade/', views.grade_attempt, name='grade_attempt'),
]
