from django.urls import path
from . import views

app_name = 'learning'

urlpatterns = [
    # مسارات عرض الكورسات والدروس للطلاب والزوار
    path('', views.course_list, name='course_list'),
    path('manage/', views.manage_courses, name='manage_courses'),
    path('manage/create/', views.course_create, name='course_create'),
    path('manage/<int:pk>/edit/', views.course_edit, name='course_edit'),
    path('manage/<int:pk>/delete/', views.course_delete, name='course_delete'),
    path('manage/<int:pk>/toggle-publish/', views.course_toggle_publish, name='course_toggle_publish'),
    path('manage/<int:course_pk>/lessons/', views.manage_lessons, name='manage_lessons'),
    path('manage/<int:course_pk>/lessons/create/', views.lesson_create, name='lesson_create'),
    path('manage/<int:course_pk>/lessons/<int:lesson_pk>/edit/', views.lesson_edit, name='lesson_edit'),
    path('manage/<int:course_pk>/lessons/<int:lesson_pk>/delete/', views.lesson_delete, name='lesson_delete'),
    path(
        'manage/<int:course_pk>/lessons/<int:lesson_pk>/toggle-publish/',
        views.lesson_toggle_publish,
        name='lesson_toggle_publish',
    ),
    path('<int:pk>/', views.course_detail, name='course_detail'),
    path('<int:course_pk>/lessons/<int:lesson_pk>/', views.lesson_detail, name='lesson_detail'),
    path(
        '<int:course_pk>/lessons/<int:lesson_pk>/complete/',
        views.toggle_lesson_complete,
        name='toggle_lesson_complete',
    ),
]
