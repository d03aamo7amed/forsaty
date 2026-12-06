from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import render

from .models import User

ROLE_LABELS = {
    User.Role.STUDENT: 'طالب',
    User.Role.TEACHER: 'معلم / مدرب',
    User.Role.ADMIN: 'مسؤول النظام',
}


def user_has_role(user, allowed_roles):
    """التحقق من امتلاك المستخدم أحد الأدوار المسموح بها."""
    if not user or not user.is_authenticated:
        return False
    if User.Role.ADMIN in allowed_roles and user.is_platform_admin:
        return True
    return user.role in allowed_roles


def render_forbidden(request, allowed_roles):
    """عرض صفحة رفض الوصول (403 Forbidden) بتصميم المنصة العربي."""
    required_labels = [ROLE_LABELS.get(r, str(r)) for r in allowed_roles]
    context = {
        'required_roles': required_labels,
        'current_role': request.user.get_role_display() if request.user.is_authenticated else 'زائر',
    }
    return render(request, 'accounts_app/403.html', context, status=403)


def role_required(*allowed_roles):
    """
    مُزخرف (Decorator) لحماية صفحات Function-Based Views حسب دور المستخدم.
    - إذا لم يكن المستخدم مسجلاً للدخول: يتم توجيهه لصفحة تسجيل الدخول.
    - إذا كان مسجلاً ولكن دوره غير مصرح له: يتم إرجاع HTTP 403 Forbidden.
    """
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not user_has_role(request.user, allowed_roles):
                return render_forbidden(request, allowed_roles)
            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator


student_required = role_required(User.Role.STUDENT, User.Role.ADMIN)
teacher_required = role_required(User.Role.TEACHER, User.Role.ADMIN)
admin_required = role_required(User.Role.ADMIN)


class RoleRequiredMixin(LoginRequiredMixin):
    """Mixin لحماية Class-Based Views حسب الدور المسموح به."""
    allowed_roles = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if self.allowed_roles and not user_has_role(request.user, self.allowed_roles):
            return render_forbidden(request, self.allowed_roles)
        return super().dispatch(request, *args, **kwargs)


class StudentRequiredMixin(RoleRequiredMixin):
    allowed_roles = (User.Role.STUDENT, User.Role.ADMIN)


class TeacherRequiredMixin(RoleRequiredMixin):
    allowed_roles = (User.Role.TEACHER, User.Role.ADMIN)


class AdminRequiredMixin(RoleRequiredMixin):
    allowed_roles = (User.Role.ADMIN,)
