from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Max, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts_app.models import User
from accounts_app.permissions import render_forbidden, teacher_required

from .forms import CourseForm, LessonForm
from .models import Course, Lesson, LessonProgress


def _can_manage_course(user, course):
    """التحقق من صلاحية المستخدم لإدارة كورس معين (معلم الكورس أو مسؤول المنصة)."""
    if not user or not user.is_authenticated:
        return False
    return user.is_platform_admin or (user.is_teacher and course.instructor_id == user.id)


def _get_course_for_manager(request, course_pk):
    """إرجاع الكورس أو صفحة 403 إذا حاول معلم آخر تعديل كورس لا يملكه."""
    course = get_object_or_404(Course, pk=course_pk)
    if not _can_manage_course(request.user, course):
        return None, render_forbidden(request, (User.Role.TEACHER, User.Role.ADMIN))
    return course, None


def course_list(request):
    """عرض جميع الكورسات المتاحة مع البحث والتصفية حسب المستوى."""
    query = request.GET.get('q', '').strip()
    level_filter = request.GET.get('level', '').strip()

    courses_qs = (
        Course.objects.filter(is_published=True)
        .select_related('instructor')
        .annotate(published_lessons_count=Count('lessons', filter=Q(lessons__is_published=True)))
    )

    if query:
        courses_qs = courses_qs.filter(
            Q(title__icontains=query)
            | Q(short_description__icontains=query)
            | Q(description__icontains=query)
        )

    valid_levels = {choice[0] for choice in Course.Level.choices}
    if level_filter in valid_levels:
        courses_qs = courses_qs.filter(level=level_filter)

    courses = list(courses_qs)

    # حساب نسبة تقدم المستخدم المسجل في كل كورس بشكل فعّال
    if request.user.is_authenticated and courses:
        completed_counts = dict(
            LessonProgress.objects.filter(
                user=request.user,
                lesson__course__in=courses,
                lesson__is_published=True,
                is_completed=True,
            )
            .values('lesson__course_id')
            .annotate(total=Count('id'))
            .values_list('lesson__course_id', 'total')
        )
        for course in courses:
            total = course.published_lessons_count
            completed = completed_counts.get(course.id, 0)
            percentage = round((completed / total) * 100) if total > 0 else 0
            course.user_progress = {
                'total': total,
                'completed': completed,
                'percentage': percentage,
            }
    else:
        for course in courses:
            course.user_progress = {'total': course.published_lessons_count, 'completed': 0, 'percentage': 0}

    can_manage = request.user.is_authenticated and (
        request.user.is_teacher or request.user.is_platform_admin
    )

    context = {
        'courses': courses,
        'query': query,
        'level_filter': level_filter,
        'level_choices': Course.Level.choices,
        'can_manage_courses': can_manage,
    }
    return render(request, 'learning/course_list.html', context)


def course_detail(request, pk):
    """عرض تفاصيل الكورس، أهداف التعلم، قائمة الدروس، ونسبة تقدم الطالب."""
    course = get_object_or_404(Course.objects.select_related('instructor'), pk=pk)
    is_manager = _can_manage_course(request.user, course)

    if not course.is_published and not is_manager:
        raise Http404('هذا الكورس غير متاح حالياً.')

    if is_manager:
        lessons = list(course.lessons.order_by('order', 'created_at', 'id'))
    else:
        lessons = list(course.get_published_lessons())

    progress = course.get_progress_for_user(request.user)
    completed_lesson_ids = set()
    if request.user.is_authenticated and lessons:
        completed_lesson_ids = set(
            LessonProgress.objects.filter(
                user=request.user,
                lesson__in=lessons,
                is_completed=True,
            ).values_list('lesson_id', flat=True)
        )

    published_lessons = [lesson for lesson in lessons if lesson.is_published]
    next_lesson_to_study = None
    for lesson in published_lessons:
        if lesson.id not in completed_lesson_ids:
            next_lesson_to_study = lesson
            break
    if next_lesson_to_study is None and published_lessons:
        next_lesson_to_study = published_lessons[0]

    # إظهار الاختبارات والتكليفات المرتبطة بالكورس في صفحة تفاصيله.
    from assessments.models import Quiz
    from assignments.models import Assignment

    course_quizzes = Quiz.objects.filter(course=course)
    course_assignments = Assignment.objects.filter(course=course)
    if not is_manager:
        course_quizzes = course_quizzes.filter(is_active=True)
        course_assignments = course_assignments.filter(is_published=True)

    context = {
        'course': course,
        'lessons': lessons,
        'objectives': course.get_objectives_list(),
        'progress': progress,
        'completed_lesson_ids': completed_lesson_ids,
        'next_lesson_to_study': next_lesson_to_study,
        'is_manager': is_manager,
        'course_quizzes': course_quizzes,
        'course_assignments': course_assignments,
    }
    return render(request, 'learning/course_detail.html', context)


def lesson_detail(request, course_pk, lesson_pk):
    """عرض صفحة الدرس مع النص والصور والفيديو والمصادر والانتقال وزر الإكمال."""
    course = get_object_or_404(Course.objects.select_related('instructor'), pk=course_pk)
    lesson = get_object_or_404(Lesson, pk=lesson_pk, course=course)
    is_manager = _can_manage_course(request.user, course)

    if (not course.is_published or not lesson.is_published) and not is_manager:
        raise Http404('هذا الدرس غير متاح حالياً.')

    if not lesson.is_preview and not request.user.is_authenticated:
        login_url = reverse(settings.LOGIN_URL)
        return redirect(f'{login_url}?next={request.get_full_path()}')

    if is_manager:
        sidebar_lessons = list(course.lessons.order_by('order', 'created_at', 'id'))
    else:
        sidebar_lessons = list(course.get_published_lessons())

    prev_lesson = None
    next_lesson = None
    for idx, item in enumerate(sidebar_lessons):
        if item.pk == lesson.pk:
            if idx > 0:
                prev_lesson = sidebar_lessons[idx - 1]
            if idx + 1 < len(sidebar_lessons):
                next_lesson = sidebar_lessons[idx + 1]
            break

    completed_lesson_ids = set()
    if request.user.is_authenticated and sidebar_lessons:
        completed_lesson_ids = set(
            LessonProgress.objects.filter(
                user=request.user,
                lesson__in=sidebar_lessons,
                is_completed=True,
            ).values_list('lesson_id', flat=True)
        )

    progress = course.get_progress_for_user(request.user)
    is_lesson_completed = lesson.pk in completed_lesson_ids

    from assignments.models import Assignment
    lesson_assignments_qs = Assignment.objects.filter(course=course).filter(
        Q(lesson=lesson) | Q(lesson__isnull=True)
    ).order_by('-lesson_id', 'id')
    if not is_manager:
        lesson_assignments_qs = lesson_assignments_qs.filter(is_published=True)
    lesson_assignments = list(lesson_assignments_qs)

    context = {
        'course': course,
        'lesson': lesson,
        'sidebar_lessons': sidebar_lessons,
        'prev_lesson': prev_lesson,
        'next_lesson': next_lesson,
        'completed_lesson_ids': completed_lesson_ids,
        'is_lesson_completed': is_lesson_completed,
        'progress': progress,
        'embed_video_url': lesson.get_embed_video_url(),
        'direct_video_url': lesson.video_url.strip() if (not lesson.video_file and lesson.is_direct_video_url()) else '',
        'resources_list': lesson.get_resources_list(),
        'lesson_assignments': lesson_assignments,
        'is_manager': is_manager,
    }
    return render(request, 'learning/lesson_detail.html', context)


@login_required
@require_POST
def toggle_lesson_complete(request, course_pk, lesson_pk):
    """تسجيل أو إلغاء تسجيل إكمال الدرس للطالب وحفظ التقدم في قاعدة البيانات."""
    course = get_object_or_404(Course, pk=course_pk)
    lesson = get_object_or_404(Lesson, pk=lesson_pk, course=course)
    is_manager = _can_manage_course(request.user, course)

    if (not course.is_published or not lesson.is_published) and not is_manager:
        raise Http404('هذا الدرس غير متاح حالياً.')

    progress_obj, _ = LessonProgress.objects.get_or_create(
        user=request.user,
        lesson=lesson,
    )
    if progress_obj.is_completed:
        progress_obj.is_completed = False
        progress_obj.completed_at = None
        progress_obj.save(update_fields=['is_completed', 'completed_at'])
        messages.info(request, f'تم إلغاء تحديد درس "{lesson.title}" كمكتمل.')
    else:
        progress_obj.is_completed = True
        progress_obj.completed_at = timezone.now()
        progress_obj.save(update_fields=['is_completed', 'completed_at'])
        messages.success(request, f'أحسنت! تم تحديد درس "{lesson.title}" كمكتمل.')

    next_url = request.POST.get('next', '')
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)

    return redirect('learning:lesson_detail', course_pk=course.pk, lesson_pk=lesson.pk)


# ==============================================================================
# إدارة المحتوى للمعلم (Teacher Course & Lesson Management)
# ==============================================================================

@teacher_required
def manage_courses(request):
    """لوحة إدارة الكورسات الخاصة بالمعلم (والإدارة)."""
    if request.user.is_platform_admin:
        courses_qs = Course.objects.select_related('instructor').all()
    else:
        courses_qs = Course.objects.select_related('instructor').filter(instructor=request.user)

    courses = list(courses_qs.annotate(total_lessons=Count('lessons')))
    stats = {
        'total': len(courses),
        'published': sum(1 for c in courses if c.is_published),
        'drafts': sum(1 for c in courses if not c.is_published),
        'lessons': sum(c.total_lessons for c in courses),
    }
    return render(request, 'learning/manage_courses.html', {'courses': courses, 'stats': stats})


@teacher_required
def course_create(request):
    """إضافة كورس جديد بواسطة المعلم."""
    if request.method == 'POST':
        form = CourseForm(request.POST, request.FILES)
        if form.is_valid():
            course = form.save(commit=False)
            course.instructor = request.user
            course.save()
            messages.success(request, f'تم إنشاء كورس "{course.title}" بنجاح! يمكنك الآن إضافة الدروس.')
            return redirect('learning:manage_lessons', course_pk=course.pk)
        messages.error(request, 'يرجى تصحيح الأخطاء الموجودة في بيانات الكورس.')
    else:
        form = CourseForm()

    return render(request, 'learning/course_form.html', {'form': form, 'is_edit': False})


@teacher_required
def course_edit(request, pk):
    """تعديل بيانات كورس قائم."""
    course, forbidden = _get_course_for_manager(request, pk)
    if forbidden:
        return forbidden

    if request.method == 'POST':
        form = CourseForm(request.POST, request.FILES, instance=course)
        if form.is_valid():
            form.save()
            messages.success(request, f'تم تحديث كورس "{course.title}" بنجاح.')
            return redirect('learning:manage_courses')
        messages.error(request, 'يرجى مراجعة البيانات المدخلة وتصحيح الأخطاء.')
    else:
        form = CourseForm(instance=course)

    return render(
        request,
        'learning/course_form.html',
        {'form': form, 'course': course, 'is_edit': True},
    )


@teacher_required
def course_delete(request, pk):
    """حذف كورس مع صفحة تأكيد."""
    course, forbidden = _get_course_for_manager(request, pk)
    if forbidden:
        return forbidden

    if request.method == 'POST':
        title = course.title
        course.delete()
        messages.success(request, f'تم حذف كورس "{title}" وجميع دروسه بنجاح.')
        return redirect('learning:manage_courses')

    return render(request, 'learning/course_confirm_delete.html', {'course': course})


@teacher_required
@require_POST
def course_toggle_publish(request, pk):
    """نشر أو إلغاء نشر الكورس."""
    course, forbidden = _get_course_for_manager(request, pk)
    if forbidden:
        return forbidden

    course.is_published = not course.is_published
    course.save(update_fields=['is_published', 'updated_at'])
    if course.is_published:
        messages.success(request, f'تم نشر كورس "{course.title}" وإتاحته للطلاب.')
    else:
        messages.info(request, f'تم إلغاء نشر كورس "{course.title}" (أصبح مسودة).')

    return redirect('learning:manage_courses')


@teacher_required
def manage_lessons(request, course_pk):
    """إدارة وترتيب دروس كورس معين."""
    course, forbidden = _get_course_for_manager(request, course_pk)
    if forbidden:
        return forbidden

    lessons = course.lessons.order_by('order', 'created_at', 'id')
    return render(
        request,
        'learning/manage_lessons.html',
        {'course': course, 'lessons': lessons},
    )


@teacher_required
def lesson_create(request, course_pk):
    """إضافة درس جديد داخل الكورس."""
    course, forbidden = _get_course_for_manager(request, course_pk)
    if forbidden:
        return forbidden

    if request.method == 'POST':
        form = LessonForm(request.POST, request.FILES)
        if form.is_valid():
            lesson = form.save(commit=False)
            lesson.course = course
            lesson.save()
            messages.success(request, f'تم إضافة درس "{lesson.title}" بنجاح.')
            return redirect('learning:manage_lessons', course_pk=course.pk)
        messages.error(request, 'يرجى تصحيح الأخطاء الموجودة في بيانات الدرس.')
    else:
        max_order = course.lessons.aggregate(Max('order'))['order__max'] or 0
        form = LessonForm(initial={'order': max_order + 1})

    return render(
        request,
        'learning/lesson_form.html',
        {'form': form, 'course': course, 'is_edit': False},
    )


@teacher_required
def lesson_edit(request, course_pk, lesson_pk):
    """تعديل درس قائم."""
    course, forbidden = _get_course_for_manager(request, course_pk)
    if forbidden:
        return forbidden

    lesson = get_object_or_404(Lesson, pk=lesson_pk, course=course)

    if request.method == 'POST':
        form = LessonForm(request.POST, request.FILES, instance=lesson)
        if form.is_valid():
            form.save()
            messages.success(request, f'تم تحديث درس "{lesson.title}" بنجاح.')
            return redirect('learning:manage_lessons', course_pk=course.pk)
        messages.error(request, 'يرجى مراجعة البيانات المدخلة وتصحيح الأخطاء.')
    else:
        form = LessonForm(instance=lesson)

    return render(
        request,
        'learning/lesson_form.html',
        {'form': form, 'course': course, 'lesson': lesson, 'is_edit': True},
    )


@teacher_required
def lesson_delete(request, course_pk, lesson_pk):
    """حذف درس مع صفحة تأكيد."""
    course, forbidden = _get_course_for_manager(request, course_pk)
    if forbidden:
        return forbidden

    lesson = get_object_or_404(Lesson, pk=lesson_pk, course=course)

    if request.method == 'POST':
        title = lesson.title
        lesson.delete()
        messages.success(request, f'تم حذف درس "{title}" بنجاح.')
        return redirect('learning:manage_lessons', course_pk=course.pk)

    return render(
        request,
        'learning/lesson_confirm_delete.html',
        {'course': course, 'lesson': lesson},
    )


@teacher_required
@require_POST
def lesson_toggle_publish(request, course_pk, lesson_pk):
    """نشر أو إلغاء نشر الدرس."""
    course, forbidden = _get_course_for_manager(request, course_pk)
    if forbidden:
        return forbidden

    lesson = get_object_or_404(Lesson, pk=lesson_pk, course=course)
    lesson.is_published = not lesson.is_published
    lesson.save(update_fields=['is_published', 'updated_at'])
    if lesson.is_published:
        messages.success(request, f'تم نشر درس "{lesson.title}" للطلاب.')
    else:
        messages.info(request, f'تم إلغاء نشر درس "{lesson.title}" (أصبح مسودة).')

    return redirect('learning:manage_lessons', course_pk=course.pk)
