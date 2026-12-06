import re

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Q

from .models import User


class RegisterForm(forms.Form):
    """نموذج إنشاء حساب جديد في منصة فرصتي."""

    PUBLIC_ROLE_CHOICES = [
        (User.Role.STUDENT, 'طالب'),
        (User.Role.TEACHER, 'معلم / مدرب'),
    ]

    full_name = forms.CharField(
        label='الاسم الكامل',
        max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'أدخل اسمك الكامل (مثال: أحمد محمد)',
            'autocomplete': 'name',
        }),
        error_messages={
            'required': 'يرجى إدخال الاسم الكامل.',
            'max_length': 'الاسم الكامل طويل جداً (الحد الأقصى 150 حرفاً).',
        },
    )
    email = forms.EmailField(
        label='البريد الإلكتروني',
        max_length=254,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'name@example.com',
            'dir': 'ltr',
            'autocomplete': 'email',
        }),
        error_messages={
            'required': 'يرجى إدخال البريد الإلكتروني.',
            'invalid': 'يرجى إدخال بريد إلكتروني صحيح.',
        },
    )
    role = forms.ChoiceField(
        label='نوع الحساب',
        choices=PUBLIC_ROLE_CHOICES,
        initial=User.Role.STUDENT,
        required=False,
        widget=forms.Select(attrs={
            'class': 'form-select',
        }),
        error_messages={
            'invalid_choice': 'نوع الحساب المختار غير صالح.',
        },
    )
    password1 = forms.CharField(
        label='كلمة المرور',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'أدخل كلمة مرور قوية',
            'autocomplete': 'new-password',
        }),
        error_messages={
            'required': 'يرجى إدخال كلمة المرور.',
        },
    )
    password2 = forms.CharField(
        label='تأكيد كلمة المرور',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'أعد إدخال كلمة المرور',
            'autocomplete': 'new-password',
        }),
        error_messages={
            'required': 'يرجى تأكيد كلمة المرور.',
        },
    )

    def clean_full_name(self):
        full_name = ' '.join(self.cleaned_data.get('full_name', '').split())
        if len(full_name) < 2:
            raise ValidationError('يرجى إدخال اسم كامل صحيح لا يقل عن حرفين.')
        return full_name

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('هذا البريد الإلكتروني مسجل بالفعل. يرجى استخدام بريد آخر أو تسجيل الدخول.')
        return email

    def clean_role(self):
        role = self.cleaned_data.get('role') or User.Role.STUDENT
        allowed = {User.Role.STUDENT, User.Role.TEACHER}
        if role not in allowed:
            raise ValidationError('لا يمكن التسجيل بهذا الدور مباشرة.')
        return role

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')

        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'كلمتا المرور غير متطابقتين.')
            return cleaned_data

        if password1:
            full_name = cleaned_data.get('full_name', '')
            first_name, last_name = self._split_full_name(full_name)
            email = cleaned_data.get('email', '')
            temp_user = User(
                username=email.split('@')[0] if '@' in email else 'user',
                email=email,
                first_name=first_name,
                last_name=last_name,
            )
            try:
                validate_password(password1, user=temp_user)
            except ValidationError as exc:
                self.add_error('password1', exc)

        return cleaned_data

    @staticmethod
    def _split_full_name(full_name):
        parts = full_name.strip().split(None, 1)
        if not parts:
            return '', ''
        first_name = parts[0][:150]
        last_name = parts[1][:150] if len(parts) > 1 else ''
        return first_name, last_name

    @staticmethod
    def _generate_unique_username(email):
        local_part = email.split('@')[0] if '@' in email else 'user'
        base = re.sub(r'[^A-Za-z0-9_.+-]', '', local_part) or 'user'
        base = base[:130]
        candidate = base
        counter = 1
        while User.objects.filter(username__iexact=candidate).exists():
            suffix = f'_{counter}'
            candidate = f'{base[:150 - len(suffix)]}{suffix}'
            counter += 1
        return candidate

    def save(self):
        full_name = self.cleaned_data['full_name']
        first_name, last_name = self._split_full_name(full_name)
        email = self.cleaned_data['email']
        role = self.cleaned_data.get('role') or User.Role.STUDENT
        password = self.cleaned_data['password1']
        username = self._generate_unique_username(email)

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            role=role,
        )
        return user


class LoginForm(forms.Form):
    """نموذج تسجيل الدخول بالبريد الإلكتروني أو اسم المستخدم."""

    identifier = forms.CharField(
        label='البريد الإلكتروني أو اسم المستخدم',
        max_length=254,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'أدخل البريد الإلكتروني أو اسم المستخدم',
            'autocomplete': 'username',
            'autofocus': True,
        }),
        error_messages={
            'required': 'يرجى إدخال البريد الإلكتروني أو اسم المستخدم.',
        },
    )
    password = forms.CharField(
        label='كلمة المرور',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'أدخل كلمة المرور',
            'autocomplete': 'current-password',
        }),
        error_messages={
            'required': 'يرجى إدخال كلمة المرور.',
        },
    )
    remember_me = forms.BooleanField(
        label='تذكرني على هذا الجهاز',
        required=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input',
        }),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        identifier = cleaned_data.get('identifier', '').strip()
        password = cleaned_data.get('password')

        if identifier and password:
            matched_user = User.objects.filter(
                Q(username__iexact=identifier) | Q(email__iexact=identifier)
            ).first()

            if matched_user is not None:
                if not matched_user.is_active and matched_user.check_password(password):
                    raise ValidationError('هذا الحساب غير نشط حالياً. يرجى التواصل مع إدارة المنصة.')
                self.user_cache = authenticate(
                    self.request,
                    username=matched_user.username,
                    password=password,
                )

            if self.user_cache is None:
                raise ValidationError('بيانات الدخول غير صحيحة. تأكد من البريد الإلكتروني/اسم المستخدم وكلمة المرور.')

        return cleaned_data

    def get_user(self):
        return self.user_cache


class ProfileUpdateForm(forms.ModelForm):
    """نموذج تعديل البيانات الأساسية المسموح بها في الملف الشخصي."""

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'phone_number', 'bio', 'avatar']
        labels = {
            'first_name': 'الاسم الأول',
            'last_name': 'الاسم الأخير',
            'email': 'البريد الإلكتروني',
            'phone_number': 'رقم الهاتف',
            'bio': 'نبذة تعريفية',
            'avatar': 'الصورة الشخصية',
        }
        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'الاسم الأول',
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'الاسم الأخير',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'dir': 'ltr',
                'placeholder': 'name@example.com',
            }),
            'phone_number': forms.TextInput(attrs={
                'class': 'form-control',
                'dir': 'ltr',
                'placeholder': '+201000000000',
            }),
            'bio': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'اكتب نبذة مختصرة عن اهتماماتك أو خبرتك في ريادة الأعمال...',
            }),
            'avatar': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': 'image/*',
            }),
        }
        error_messages = {
            'email': {
                'required': 'البريد الإلكتروني مطلوب.',
                'invalid': 'يرجى إدخال بريد إلكتروني صحيح.',
            },
        }

    def clean_first_name(self):
        first_name = self.cleaned_data.get('first_name', '').strip()
        if not first_name:
            raise ValidationError('يرجى إدخال الاسم الأول.')
        return first_name

    def clean_last_name(self):
        return self.cleaned_data.get('last_name', '').strip()

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError('هذا البريد الإلكتروني مستخدم من قِبل حساب آخر.')
        return email

    def clean_avatar(self):
        avatar = self.cleaned_data.get('avatar')
        if avatar and hasattr(avatar, 'size') and avatar.size > 2 * 1024 * 1024:
            raise ValidationError('حجم الصورة الشخصية يجب ألا يتجاوز 2 ميجابايت.')
        return avatar


class ForsatyPasswordChangeForm(PasswordChangeForm):
    """نموذج تغيير كلمة المرور بتنسيق Bootstrap RTL."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['old_password'].label = 'كلمة المرور الحالية'
        self.fields['new_password1'].label = 'كلمة المرور الجديدة'
        self.fields['new_password2'].label = 'تأكيد كلمة المرور الجديدة'
        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-control'})


class AdminUserRoleForm(forms.ModelForm):
    """نموذج إدارة دور المستخدم وحالته من لوحة الإدارة الخاصة."""

    class Meta:
        model = User
        fields = ['role', 'is_active']
        labels = {
            'role': 'نوع الحساب (الدور)',
            'is_active': 'الحساب نشط',
        }
        widgets = {
            'role': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
