from django.urls import path

from . import views

app_name = 'assignments'

urlpatterns = [
    # مسارات الطالب والزوار
    path('', views.assignment_list, name='assignment_list'),
    path('<int:pk>/', views.assignment_detail, name='assignment_detail'),
    path('<int:pk>/submit/', views.submit_assignment, name='submit_assignment'),
    path('submissions/<int:submission_pk>/result/', views.submission_result, name='submission_result'),
    path('attachments/<int:attachment_pk>/delete/', views.delete_submission_attachment, name='delete_submission_attachment'),

    # مسارات المعلم لإدارة الواجبات والتصحيح
    path('manage/', views.manage_assignments, name='manage_assignments'),
    path('manage/create/', views.assignment_create, name='assignment_create'),
    path('manage/<int:pk>/edit/', views.assignment_edit, name='assignment_edit'),
    path('manage/<int:pk>/delete/', views.assignment_delete, name='assignment_delete'),
    path('manage/<int:pk>/toggle-publish/', views.assignment_toggle_publish, name='assignment_toggle_publish'),
    path('manage/<int:pk>/submissions/', views.assignment_submissions, name='assignment_submissions'),
    path('manage/<int:pk>/submissions/<int:submission_pk>/grade/', views.grade_submission, name='grade_submission'),
]
