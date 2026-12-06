from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import (
    AdminUserRoleForm,
    ForsatyPasswordChangeForm,
    LoginForm,
    ProfileUpdateForm,
    RegisterForm,
)
from .models import User
from .permissions import admin_required, student_required, teacher_required


def register_view(request):
    """صفحة إنشاء حساب جديد."""
    if request.user.is_authenticated:
        messages.info(request, 'أنت مسجل الدخول بالفعل.')
        return redirect('accounts_app:profile')

    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(
                request,
                f'تم إنشاء حسابك بنجاح يا {user.get_full_name() or user.username}! يمكنك الآن تسجيل الدخول.',
            )
            return redirect('accounts_app:login')
        messages.error(request, 'تعذر إنشاء الحساب. يرجى مراجعة البيانات المدخلة وتصحيح الأخطاء.')
    else:
        form = RegisterForm()

    return render(request, 'accounts_app/register.html', {'form': form})


def login_view(request):
    """صفحة تسجيل الدخول بالبريد الإلكتروني أو اسم المستخدم."""
    next_url = request.POST.get('next') or request.GET.get('next', '')

    if request.user.is_authenticated:
        if next_url and url_has_allowed_host_and_scheme(
            url=next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(next_url)
        return redirect('accounts_app:profile')

    if request.method == 'POST':
        form = LoginForm(request=request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            if not form.cleaned_data.get('remember_me'):
                request.session.set_expiry(0)

            messages.success(request, f'مرحباً بعودتك، {user.get_full_name() or user.username}!')

            if next_url and url_has_allowed_host_and_scheme(
                url=next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return redirect(settings.LOGIN_REDIRECT_URL)
        messages.error(request, 'فشل تسجيل الدخول. يرجى التحقق من البيانات والمحاولة مرة أخرى.')
    else:
        form = LoginForm(request=request)

    return render(request, 'accounts_app/login.html', {'form': form, 'next': next_url})


def logout_view(request):
    """
    تسجيل الخروج الآمن:
    - طلبات POST تقوم بإنهاء الجلسة بأمان وإعادة التوجيه للصفحة الرئيسية.
    - طلبات GET تعرض صفحة تأكيد (للحماية من CSRF logout).
    """
    if request.method == 'POST':
        if request.user.is_authenticated:
            logout(request)
            messages.success(request, 'تم تسجيل الخروج بنجاح. نتمنى لك يوماً موفقاً!')
        return redirect(settings.LOGOUT_REDIRECT_URL)

    if not request.user.is_authenticated:
        return redirect(settings.LOGOUT_REDIRECT_URL)

    return render(request, 'accounts_app/logout_confirm.html')


@login_required
def profile_view(request):
    """صفحة الملف الشخصي للمستخدم المسجل وعرض وتعديل بياناته الأساسية المسموح بها."""
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'تم تحديث بيانات ملفك الشخصي بنجاح.')
            return redirect('accounts_app:profile')
        messages.error(request, 'يرجى تصحيح الأخطاء في بيانات الملف الشخصي.')
    else:
        form = ProfileUpdateForm(instance=request.user)

    return render(request, 'accounts_app/profile.html', {'form': form})


@login_required
def password_change_view(request):
    """تغيير كلمة المرور للمستخدم الحالي."""
    if request.method == 'POST':
        form = ForsatyPasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            messages.success(request, 'تم تغيير كلمة المرور بنجاح.')
            return redirect('accounts_app:profile')
        messages.error(request, 'تعذر تغيير كلمة المرور. يرجى التحقق من الحقول.')
    else:
        form = ForsatyPasswordChangeForm(user=request.user)

    return render(request, 'accounts_app/password_change.html', {'form': form})


@student_required
def student_area_view(request):
    """بوابة الطالب المحمية."""
    return render(request, 'accounts_app/student_area.html')


@teacher_required
def teacher_area_view(request):
    """بوابة المعلم / المدرب المحمية (الطالب لا يستطيع الوصول إليها)."""
    return render(request, 'accounts_app/teacher_area.html')


@admin_required
def admin_panel_view(request):
    """صفحة الإدارة الخاصة لإدارة الحسابات والصلاحيات (المعلم والطالب لا يستطيعان الوصول إليها)."""
    role_filter = request.GET.get('role', '').strip()
    search_query = request.GET.get('q', '').strip()

    users_qs = User.objects.all().order_by('-date_joined')
    if role_filter in {User.Role.STUDENT, User.Role.TEACHER, User.Role.ADMIN}:
        users_qs = users_qs.filter(role=role_filter)
    if search_query:
        users_qs = users_qs.filter(
            Q(username__icontains=search_query)
            | Q(email__icontains=search_query)
            | Q(first_name__icontains=search_query)
            | Q(last_name__icontains=search_query)
        )

    stats = {
        'total': User.objects.count(),
        'students': User.objects.filter(role=User.Role.STUDENT).count(),
        'teachers': User.objects.filter(role=User.Role.TEACHER).count(),
        'admins': User.objects.filter(Q(role=User.Role.ADMIN) | Q(is_superuser=True)).count(),
    }

    context = {
        'users_list': users_qs,
        'stats': stats,
        'role_filter': role_filter,
        'search_query': search_query,
        'role_choices': User.Role.choices,
    }
    return render(request, 'accounts_app/admin_panel.html', context)


@admin_required
def admin_user_edit_view(request, user_id):
    """تعديل نوع الحساب وحالة التفعيل لمستخدم من لوحة الإدارة الخاصة."""
    target_user = get_object_or_404(User, pk=user_id)

    if request.method == 'POST':
        form = AdminUserRoleForm(request.POST, instance=target_user)
        if form.is_valid():
            new_role = form.cleaned_data['role']
            new_active = form.cleaned_data['is_active']
            if target_user.pk == request.user.pk and (
                new_role != User.Role.ADMIN or not new_active
            ):
                messages.error(request, 'لا يمكنك تعطيل حسابك أو إزالة صلاحية الإدارة عن نفسك.')
            else:
                form.save()
                messages.success(
                    request,
                    f'تم تحديث صلاحيات الحساب ({target_user.username}) بنجاح.',
                )
                return redirect('accounts_app:admin_panel')
    else:
        form = AdminUserRoleForm(instance=target_user)

    return render(
        request,
        'accounts_app/admin_user_edit.html',
        {'form': form, 'target_user': target_user},
    )
