from django.db.models import Count, Q
from django.shortcuts import render

from accounts_app.models import User
from assessments.models import Quiz
from assignments.models import Assignment
from forum.models import ForumTopic
from learning.models import Course, Lesson


def _get_platform_stats():
    """جلب الإحصائيات الفعلية الحقيقية من قاعدة البيانات دون أي أرقام وهمية."""
    return {
        'published_courses': Course.objects.filter(is_published=True).count(),
        'published_lessons': Lesson.objects.filter(
            is_published=True,
            course__is_published=True,
        ).count(),
        'active_quizzes': Quiz.objects.filter(is_active=True).count(),
        'published_assignments': Assignment.objects.filter(
            is_published=True,
            course__is_published=True,
        ).count(),
        'forum_topics': ForumTopic.objects.count(),
        'students_count': User.objects.filter(role=User.Role.STUDENT, is_active=True).count(),
        'teachers_count': User.objects.filter(role=User.Role.TEACHER, is_active=True).count(),
        'total_users': User.objects.filter(is_active=True).count(),
    }


def home(request):
    """
    الصفحة الرئيسية لمنصة فرصتي:
    تعرض الهوية البصرية للمنصة مع الكورسات المنشورة الفعلية والإحصائيات الحقيقية من قاعدة البيانات.
    """
    featured_courses = list(
        Course.objects.filter(is_published=True)
        .select_related('instructor')
        .annotate(
            published_lessons_count=Count(
                'lessons',
                filter=Q(lessons__is_published=True),
                distinct=True,
            )
        )
        .order_by('-created_at')[:6]
    )

    context = {
        'featured_courses': featured_courses,
        'platform_stats': _get_platform_stats(),
    }
    return render(request, 'core/index.html', context)


def about(request):
    """
    صفحة نبذة عن منصة فرصتي وأهدافها والفئات المستهدفة مع الإحصائيات الفعلية.
    """
    context = {
        'platform_stats': _get_platform_stats(),
    }
    return render(request, 'core/about.html', context)



def user_guide(request):
    """صفحة دليل استخدام منصة فرصتي داخل واجهة المنصة."""
    return render(request, 'core/user_guide.html')
