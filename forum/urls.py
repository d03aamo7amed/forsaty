from django.urls import path

from . import views

app_name = 'forum'

urlpatterns = [
    path('', views.topic_list, name='topic_list'),
    path('create/', views.topic_create, name='topic_create'),
    path('<int:pk>/', views.topic_detail, name='topic_detail'),
    path('<int:pk>/edit/', views.topic_edit, name='topic_edit'),
    path('<int:pk>/delete/', views.topic_delete, name='topic_delete'),
    path('<int:pk>/toggle-pin/', views.topic_toggle_pin, name='topic_toggle_pin'),
    path('<int:pk>/toggle-close/', views.topic_toggle_close, name='topic_toggle_close'),
    path('<int:pk>/replies/create/', views.reply_create, name='reply_create'),
    path('replies/<int:reply_pk>/edit/', views.reply_edit, name='reply_edit'),
    path('replies/<int:reply_pk>/delete/', views.reply_delete, name='reply_delete'),
]
