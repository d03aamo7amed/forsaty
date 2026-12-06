from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from accounts_app.models import User
from accounts_app.permissions import admin_required, student_required, teacher_required
from assessments.models import Question, Quiz, QuizAttempt
from assignments.models import Assignment, Submission
from forum.models import ForumReply, ForumTopic
from learning.models import Course, Lesson, LessonProgress


def index(request):
    """توجيه المستخدم المسجل إلى لوحة التحكم المناسبة لدوره، أو عرض بوابة تعريفية للزائر."""
    if request.user.is_authenticated:
        if request.user.is_platform_admin:
            return redirect('dashboard:admin_dashboard')
        if request.user.is_teacher:
            return redirect('dashboard:teacher_dashboard')
        return redirect('dashboard:student_dashboard')

    context = {
        'public_stats': {
            'published_courses': Course.objects.filter(is_published=True).count(),
            'active_quizzes': Quiz.objects.filter(is_active=True).count(),
            'published_assignments': Assignment.objects.filter(is_published=True).count(),
            'forum_topics': ForumTopic.objects.count(),
        }
    }
    return render(request, 'dashboard/index.html', context)


@student_required
def student_dashboard(request):
    """لوحة تحكم الطالب المرتبطة ببيانات الكورسات والاختبارات والواجبات والمنتدى."""
    user = request.user
    now = timezone.now()

    # 1. الكورسات والتقدم
    published_courses = list(
        Course.objects.filter(is_published=True)
        .select_related('instructor')
        .order_by('-created_at')
    )
    published_lessons_by_course = dict(
        Lesson.objects.filter(is_published=True, course__is_published=True)
        .values_list('course_id')
        .annotate(cnt=Count('id'))
    )
    completed_by_course = dict(
        LessonProgress.objects.filter(
            user=user,
            is_completed=True,
            lesson__is_published=True,
            lesson__course__is_published=True,
        )
        .values_list('lesson__course_id')
        .annotate(cnt=Count('id'))
    )

    course_progress_list = []
    total_lessons_all = 0
    total_completed_all = 0
    started_courses_count = 0
    completed_courses_count = 0

    for course in published_courses:
        total_lessons = published_lessons_by_course.get(course.pk, 0)
        completed_lessons = completed_by_course.get(course.pk, 0)
        pct = round((completed_lessons / total_lessons) * 100) if total_lessons > 0 else 0
        total_lessons_all += total_lessons
        total_completed_all += completed_lessons
        if completed_lessons > 0:
            started_courses_count += 1
        if total_lessons > 0 and completed_lessons >= total_lessons:
            completed_courses_count += 1

        course_progress_list.append({
            'course': course,
            'total_lessons': total_lessons,
            'completed_lessons': completed_lessons,
            'percentage': pct,
        })

    overall_course_pct = round((total_completed_all / total_lessons_all) * 100) if total_lessons_all > 0 else 0

    # 2. نتائج الاختبارات
    attempts_qs = (
        QuizAttempt.objects.filter(student=user)
        .select_related('quiz', 'quiz__course')
        .order_by('-started_at')
    )
    all_attempts = list(attempts_qs)
    submitted_attempts = [a for a in all_attempts if a.is_submitted]
    graded_attempts = [a for a in all_attempts if a.status == QuizAttempt.Status.GRADED]
    passed_attempts_count = sum(1 for a in graded_attempts if a.passed)
    avg_quiz_pct = (
        round(sum(float(a.percentage) for a in graded_attempts) / len(graded_attempts), 1)
        if graded_attempts
        else None
    )
    active_quizzes_count = Quiz.objects.filter(is_active=True).filter(
        Q(course__isnull=True) | Q(course__is_published=True)
    ).count()

    # 3. الواجبات والتسليمات
    published_assignments = list(
        Assignment.objects.filter(is_published=True, course__is_published=True)
        .select_related('course', 'lesson')
        .order_by('-created_at')
    )
    submissions_by_assignment = {
        s.assignment_id: s
        for s in Submission.objects.filter(student=user, assignment__in=published_assignments)
        .select_related('assignment')
    }

    assignment_items = []
    assign_stats = {
        'total': len(published_assignments),
        'not_submitted': 0,
        'overdue': 0,
        'submitted': 0,
        'graded': 0,
    }
    graded_submission_pcts = []

    for item in published_assignments:
        sub = submissions_by_assignment.get(item.pk)
        is_overdue = bool(item.due_date and now > item.due_date)
        if sub is not None:
            if sub.is_graded:
                status_code = 'graded'
                status_label = 'تم التصحيح'
                assign_stats['graded'] += 1
                pct = sub.get_percentage()
                if pct is not None:
                    graded_submission_pcts.append(pct)
            elif sub.is_late:
                status_code = 'late'
                status_label = 'تم التسليم (متأخر)'
                assign_stats['overdue'] += 1
            else:
                status_code = 'submitted'
                status_label = 'تم التسليم'
                assign_stats['submitted'] += 1
        elif is_overdue:
            status_code = 'overdue'
            status_label = 'متأخر (لم يسلّم)'
            assign_stats['overdue'] += 1
        else:
            status_code = 'not_submitted'
            status_label = 'لم يسلّم'
            assign_stats['not_submitted'] += 1

        assignment_items.append({
            'assignment': item,
            'submission': sub,
            'status_code': status_code,
            'status_label': status_label,
            'is_overdue': is_overdue,
        })

    avg_assignment_pct = (
        round(sum(graded_submission_pcts) / len(graded_submission_pcts), 1)
        if graded_submission_pcts
        else None
    )

    # 4. آخر النشاطات الحقيقية للمستخدم
    activities = []
    for lp in (
        LessonProgress.objects.filter(user=user, is_completed=True, completed_at__isnull=False)
        .select_related('lesson', 'lesson__course')
        .order_by('-completed_at')[:5]
    ):
        activities.append({
            'timestamp': lp.completed_at,
            'icon': 'fa-circle-check',
            'badge_class': 'bg-success-subtle text-success',
            'title': f'أكملت درس: {lp.lesson.title}',
            'subtitle': lp.lesson.course.title,
            'url': reverse('learning:lesson_detail', args=[lp.lesson.course_id, lp.lesson_id]),
        })

    for att in submitted_attempts[:5]:
        ts = att.submitted_at or att.started_at
        activities.append({
            'timestamp': ts,
            'icon': 'fa-clipboard-check',
            'badge_class': 'bg-primary-subtle text-primary',
            'title': f'محاولة اختبار: {att.quiz.title}',
            'subtitle': f'{att.get_status_display()} ({att.percentage}%)',
            'url': reverse('assessments:quiz_result', args=[att.pk]),
        })

    for sub in (
        Submission.objects.filter(student=user)
        .select_related('assignment', 'assignment__course')
        .order_by('-submitted_at')[:5]
    ):
        activities.append({
            'timestamp': sub.submitted_at,
            'icon': 'fa-file-arrow-up',
            'badge_class': 'bg-warning-subtle text-dark',
            'title': f'تسليم تكليف: {sub.assignment.title}',
            'subtitle': sub.get_status_label(),
            'url': reverse('assignments:submission_result', args=[sub.pk]),
        })

    for top in ForumTopic.objects.filter(creator=user).order_by('-created_at')[:3]:
        activities.append({
            'timestamp': top.created_at,
            'icon': 'fa-comments',
            'badge_class': 'bg-info-subtle text-info',
            'title': f'موضوع منتدى: {top.title}',
            'subtitle': 'مناقشة أنشأتها',
            'url': reverse('forum:topic_detail', args=[top.pk]),
        })

    for rep in ForumReply.objects.filter(author=user).select_related('topic').order_by('-created_at')[:3]:
        activities.append({
            'timestamp': rep.created_at,
            'icon': 'fa-reply',
            'badge_class': 'bg-secondary-subtle text-secondary',
            'title': f'رد على: {rep.topic.title}',
            'subtitle': 'مشاركة في المنتدى',
            'url': reverse('forum:topic_detail', args=[rep.topic_id]),
        })

    activities.sort(key=lambda x: x['timestamp'], reverse=True)
    recent_activities = activities[:8]

    # 5. أحدث النقاشات
    latest_topics = list(
        ForumTopic.objects.select_related('creator', 'course')
        .annotate(replies_count=Count('replies', distinct=True))
        .order_by('-is_pinned', '-created_at')[:5]
    )

    context = {
        'course_progress_list': course_progress_list,
        'course_stats': {
            'total_courses': len(published_courses),
            'started_courses': started_courses_count,
            'completed_courses': completed_courses_count,
            'total_lessons': total_lessons_all,
            'completed_lessons': total_completed_all,
            'overall_pct': overall_course_pct,
        },
        'recent_attempts': all_attempts[:6],
        'quiz_stats': {
            'active_quizzes': active_quizzes_count,
            'submitted_attempts': len(submitted_attempts),
            'graded_attempts': len(graded_attempts),
            'passed_attempts': passed_attempts_count,
            'avg_pct': avg_quiz_pct,
        },
        'assignment_items': assignment_items[:6],
        'assign_stats': assign_stats,
        'avg_assignment_pct': avg_assignment_pct,
        'recent_activities': recent_activities,
        'latest_topics': latest_topics,
    }
    return render(request, 'dashboard/student_dashboard.html', context)


@teacher_required
def teacher_dashboard(request):
    """لوحة تحكم المعلم / المدرب المرتبطة بالكورسات والاختبارات والواجبات والتصحيح والمنتدى."""
    user = request.user

    if user.is_platform_admin:
        courses_qs = Course.objects.all()
        quizzes_qs = Quiz.objects.all()
        assignments_qs = Assignment.objects.all()
    else:
        courses_qs = Course.objects.filter(instructor=user)
        quizzes_qs = Quiz.objects.filter(Q(course__instructor=user) | Q(created_by=user))
        assignments_qs = Assignment.objects.filter(Q(course__instructor=user) | Q(created_by=user))

    courses_list = list(
        courses_qs.annotate(
            lessons_count=Count('lessons', distinct=True),
            quizzes_count=Count('quizzes', distinct=True),
            assignments_count=Count('assignments', distinct=True),
            completions_count=Count(
                'lessons__progress_records',
                filter=Q(lessons__progress_records__is_completed=True),
                distinct=True,
            ),
        ).order_by('-created_at')
    )

    quizzes_list = list(
        quizzes_qs.select_related('course')
        .annotate(
            attempts_count=Count('attempts', distinct=True),
            pending_review_count=Count(
                'attempts',
                filter=Q(attempts__status=QuizAttempt.Status.PENDING_REVIEW),
                distinct=True,
            ),
        )
        .order_by('-created_at')
    )

    assignments_list = list(
        assignments_qs.select_related('course', 'lesson')
        .annotate(
            submissions_count=Count('submissions', distinct=True),
            ungraded_count=Count(
                'submissions',
                filter=Q(submissions__is_graded=False),
                distinct=True,
            ),
            graded_count=Count(
                'submissions',
                filter=Q(submissions__is_graded=True),
                distinct=True,
            ),
        )
        .order_by('-created_at')
    )

    # التسليمات التي تحتاج إلى تصحيح
    pending_submissions = list(
        Submission.objects.filter(assignment__in=assignments_qs, is_graded=False)
        .select_related('assignment', 'assignment__course', 'student')
        .order_by('submitted_at')[:8]
    )
    pending_quiz_attempts = list(
        QuizAttempt.objects.filter(quiz__in=quizzes_qs, status=QuizAttempt.Status.PENDING_REVIEW)
        .select_related('quiz', 'quiz__course', 'student')
        .order_by('submitted_at')[:8]
    )

    # إحصائيات الطلاب وفق البيانات الحقيقية المتاحة
    course_student_ids = set(
        LessonProgress.objects.filter(lesson__course__in=courses_qs, is_completed=True)
        .values_list('user_id', flat=True)
    )
    quiz_student_ids = set(
        QuizAttempt.objects.filter(quiz__in=quizzes_qs).values_list('student_id', flat=True)
    )
    assignment_student_ids = set(
        Submission.objects.filter(assignment__in=assignments_qs).values_list('student_id', flat=True)
    )
    engaged_students_count = len(course_student_ids | quiz_student_ids | assignment_student_ids)
    total_active_students = User.objects.filter(role=User.Role.STUDENT, is_active=True).count()

    graded_attempts_qs = QuizAttempt.objects.filter(
        quiz__in=quizzes_qs,
        status=QuizAttempt.Status.GRADED,
    )
    graded_attempts_count = graded_attempts_qs.count()
    passed_attempts_count = graded_attempts_qs.filter(passed=True).count()
    quiz_pass_rate = (
        round((passed_attempts_count / graded_attempts_count) * 100)
        if graded_attempts_count > 0
        else None
    )

    total_submissions_count = Submission.objects.filter(assignment__in=assignments_qs).count()
    graded_submissions_count = Submission.objects.filter(
        assignment__in=assignments_qs,
        is_graded=True,
    ).count()
    pending_submissions_total = total_submissions_count - graded_submissions_count
    pending_attempts_total = QuizAttempt.objects.filter(
        quiz__in=quizzes_qs,
        status=QuizAttempt.Status.PENDING_REVIEW,
    ).count()

    # أحدث النقاشات (أولوية لنقاشات كورسات المعلم والنقاشات العامة)
    topics_qs = ForumTopic.objects.select_related('creator', 'course').annotate(
        replies_count=Count('replies', distinct=True)
    )
    if not user.is_platform_admin:
        topics_qs = topics_qs.filter(Q(course__in=courses_qs) | Q(course__isnull=True))
    latest_topics = list(topics_qs.order_by('-is_pinned', '-created_at')[:5])

    # رسم بياني حقيقي لنشاط الكورسات
    max_activity = max(
        (c.completions_count + c.quizzes_count + c.assignments_count for c in courses_list),
        default=1,
    ) or 1
    course_chart_rows = [
        {
            'course': c,
            'completions': c.completions_count,
            'lessons': c.lessons_count,
            'width_pct': round(((c.completions_count + c.quizzes_count + c.assignments_count) / max_activity) * 100),
        }
        for c in courses_list[:6]
    ]

    context = {
        'courses': courses_list,
        'quizzes': quizzes_list[:6],
        'assignments': assignments_list[:6],
        'pending_submissions': pending_submissions,
        'pending_quiz_attempts': pending_quiz_attempts,
        'latest_topics': latest_topics,
        'course_chart_rows': course_chart_rows,
        'stats': {
            'total_courses': len(courses_list),
            'published_courses': sum(1 for c in courses_list if c.is_published),
            'total_quizzes': len(quizzes_list),
            'total_assignments': len(assignments_list),
            'pending_submissions': pending_submissions_total,
            'pending_quiz_attempts': pending_attempts_total,
            'total_pending_grading': pending_submissions_total + pending_attempts_total,
            'engaged_students': engaged_students_count,
            'total_active_students': total_active_students,
            'total_submissions': total_submissions_count,
            'graded_submissions': graded_submissions_count,
            'quiz_pass_rate': quiz_pass_rate,
            'total_lesson_completions': sum(c.completions_count for c in courses_list),
        },
    }
    return render(request, 'dashboard/teacher_dashboard.html', context)


@admin_required
def admin_dashboard(request):
    """لوحة تحكم الإدارة العامة بإحصائيات المنصة الحقيقية الكاملة."""
    # 1. المستخدمون
    total_users = User.objects.count()
    students_count = User.objects.filter(role=User.Role.STUDENT).count()
    teachers_count = User.objects.filter(role=User.Role.TEACHER).count()
    admins_count = User.objects.filter(Q(role=User.Role.ADMIN) | Q(is_superuser=True)).distinct().count()
    active_users = User.objects.filter(is_active=True).count()
    recent_users = list(User.objects.order_by('-date_joined')[:6])

    # نسب توزيع المستخدمين
    denom_users = total_users or 1
    user_distribution = {
        'students_pct': round((students_count / denom_users) * 100),
        'teachers_pct': round((teachers_count / denom_users) * 100),
        'admins_pct': round((admins_count / denom_users) * 100),
    }

    # 2. الكورسات والدروس
    total_courses = Course.objects.count()
    published_courses = Course.objects.filter(is_published=True).count()
    draft_courses = total_courses - published_courses
    total_lessons = Lesson.objects.count()
    published_lessons = Lesson.objects.filter(is_published=True).count()
    total_lesson_completions = LessonProgress.objects.filter(is_completed=True).count()

    top_courses = list(
        Course.objects.select_related('instructor')
        .annotate(
            lessons_count=Count('lessons', distinct=True),
            assignments_count=Count('assignments', distinct=True),
            quizzes_count=Count('quizzes', distinct=True),
        )
        .order_by('-lessons_count', '-created_at')[:5]
    )

    # 3. الاختبارات والواجبات والتسليمات
    total_quizzes = Quiz.objects.count()
    active_quizzes = Quiz.objects.filter(is_active=True).count()
    total_questions = Question.objects.count()
    total_attempts = QuizAttempt.objects.count()
    graded_attempts = QuizAttempt.objects.filter(status=QuizAttempt.Status.GRADED).count()
    pending_attempts = QuizAttempt.objects.filter(status=QuizAttempt.Status.PENDING_REVIEW).count()
    passed_attempts = QuizAttempt.objects.filter(status=QuizAttempt.Status.GRADED, passed=True).count()
    quiz_pass_rate = round((passed_attempts / graded_attempts) * 100) if graded_attempts > 0 else None

    total_assignments = Assignment.objects.count()
    published_assignments = Assignment.objects.filter(is_published=True).count()
    total_submissions = Submission.objects.count()
    graded_submissions = Submission.objects.filter(is_graded=True).count()
    pending_submissions = total_submissions - graded_submissions
    late_submissions = Submission.objects.filter(is_late=True).count()

    # 4. المنتدى
    total_topics = ForumTopic.objects.count()
    open_topics = ForumTopic.objects.filter(is_closed=False).count()
    pinned_topics = ForumTopic.objects.filter(is_pinned=True).count()
    closed_topics = ForumTopic.objects.filter(is_closed=True).count()
    total_replies = ForumReply.objects.count()
    latest_topics = list(
        ForumTopic.objects.select_related('creator', 'course')
        .annotate(replies_count=Count('replies', distinct=True))
        .order_by('-created_at')[:5]
    )

    context = {
        'user_stats': {
            'total': total_users,
            'active': active_users,
            'inactive': total_users - active_users,
            'students': students_count,
            'teachers': teachers_count,
            'admins': admins_count,
        },
        'user_distribution': user_distribution,
        'recent_users': recent_users,
        'learning_stats': {
            'total_courses': total_courses,
            'published_courses': published_courses,
            'draft_courses': draft_courses,
            'total_lessons': total_lessons,
            'published_lessons': published_lessons,
            'lesson_completions': total_lesson_completions,
        },
        'top_courses': top_courses,
        'assessment_stats': {
            'total_quizzes': total_quizzes,
            'active_quizzes': active_quizzes,
            'total_questions': total_questions,
            'total_attempts': total_attempts,
            'graded_attempts': graded_attempts,
            'pending_attempts': pending_attempts,
            'passed_attempts': passed_attempts,
            'pass_rate': quiz_pass_rate,
        },
        'assignment_stats': {
            'total_assignments': total_assignments,
            'published_assignments': published_assignments,
            'total_submissions': total_submissions,
            'graded_submissions': graded_submissions,
            'pending_submissions': pending_submissions,
            'late_submissions': late_submissions,
            'graded_pct': round((graded_submissions / total_submissions) * 100) if total_submissions > 0 else 0,
        },
        'forum_stats': {
            'total_topics': total_topics,
            'open_topics': open_topics,
            'pinned_topics': pinned_topics,
            'closed_topics': closed_topics,
            'total_replies': total_replies,
        },
        'latest_topics': latest_topics,
    }
    return render(request, 'dashboard/admin_dashboard.html', context)
