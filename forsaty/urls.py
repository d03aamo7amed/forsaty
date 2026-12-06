"""
URL configuration for forsaty project.
"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.staticfiles.urls import staticfiles_urlpatterns

# تخصيص واجهة لوحة تحكم Django Admin باللغة العربية
admin.site.site_header = "لوحة إدارة منصة فرصتي"
admin.site.site_title = "فرصتي | Forsaty Admin"
admin.site.index_title = "إدارة النظام والمحتوى التعليمي"

urlpatterns = [
    # لوحة الإدارة
    path('admin/', admin.site.urls),

    # التطبيقات الأساسية للمنصة
    path('', include('core.urls')),
    path('accounts/', include('accounts_app.urls')),
    path('courses/', include('learning.urls')),
    path('assessments/', include('assessments.urls')),
    path('assignments/', include('assignments.urls')),
    path('forum/', include('forum.urls')),
    path('dashboard/', include('dashboard.urls')),
]

# خدمة ملفات الميديا والملفات الثابتة أثناء بيئة التطوير
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += staticfiles_urlpatterns()
