from django.urls import path
from . import views

app_name = 'accounts_app'

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.profile_view, name='profile'),
    path('password-change/', views.password_change_view, name='password_change'),
    path('student/', views.student_area_view, name='student_area'),
    path('teacher/', views.teacher_area_view, name='teacher_area'),
    path('admin-panel/', views.admin_panel_view, name='admin_panel'),
    path('admin-panel/users/<int:user_id>/', views.admin_user_edit_view, name='admin_user_edit'),
]
