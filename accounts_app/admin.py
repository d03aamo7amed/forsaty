from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    """
    تخصيص لوحة إدارة المستخدمين لدعم نوع المستخدم (Role) والحقول الإضافية.
    """
    fieldsets = UserAdmin.fieldsets + (
        ('معلومات منصة فرصتي الإضافية', {
            'fields': ('role', 'phone_number', 'bio', 'avatar')
        }),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('معلومات منصة فرصتي الإضافية', {
            'fields': ('email', 'role', 'phone_number')
        }),
    )
    list_display = ('username', 'email', 'get_full_name', 'role', 'is_staff', 'is_active')
    list_filter = ('role', 'is_staff', 'is_active', 'date_joined')
    search_fields = ('username', 'first_name', 'last_name', 'email', 'phone_number')
