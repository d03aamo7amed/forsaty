import os

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts_app.models import User
from accounts_app.permissions import render_forbidden, teacher_required
from learning.models import Course

from .forms import AssignmentForm, GradeSubmissionForm, SubmissionForm
from .models import Assignment, Submission, SubmissionAttachment


def _can_manage_assignment(user, assignment):
    """التحقق من صلاحية المستخدم لإدارة واجب معين."""
    if not user or not user.is_authenticated:
        return False
    if user.is_platform_admin:
        return True
    if not user.is_teacher:
        return False
    return assignment.course.instructor_id == user.id or assignment.created_by_id == user.id


def _get_assignment_for_manager(request, pk):
    assignment = get_object_or_404(
        Assignment.objects.select_related('course', 'lesson', 'created_by'),
        pk=pk,
    )
    if not _can_manage_assignment(request.user, assignment):
        return None, render_forbidden(request, (User.Role.TEACHER, User.Role.ADMIN))
    return assignment, None


def _file_exists_safely(field_file):
    """التحقق من وجود الملف فعلياً دون إثارة أخطاء إذا كان مفقوداً."""
    if not field_file or not getattr(field_file, 'name', ''):
        return False
    try:
        return field_file.storage.exists(field_file.name)
    except Exception:
        return False


# ==============================================================================
# واجهة الطالب والزائر (Assignment List, Detail, Submit, Result)
# ==============================================================================

def assignment_list(request):
    """عرض الواجبات المنشورة مع حالة كل واجب للطالب والتصفية."""
    query = request.GET.get('q', '').strip()
    course_filter = request.GET.get('course', '').strip()
    status_filter = request.GET.get('status', '').strip()

    assignments_qs = (
        Assignment.objects.filter(is_published=True, course__is_published=True)
        .select_related('course', 'lesson', 'course__instructor')
        .order_by('-created_at')
    )

    if query:
        assignments_qs = assignments_qs.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(course__title__icontains=query)
        )

    if course_filter.isdigit():
        assignments_qs = assignments_qs.filter(course_id=int(course_filter))

    assignments = list(assignments_qs)

    submissions_map = {}
    if request.user.is_authenticated and assignments:
        for sub in Submission.objects.filter(
            student=request.user,
            assignment__in=assignments,
        ).select_related('assignment'):
            submissions_map[sub.assignment_id] = sub

    summary = {'not_submitted': 0, 'overdue': 0, 'submitted': 0, 'graded': 0}
    filtered_assignments = []

    for item in assignments:
        sub = submissions_map.get(item.pk)
        item.user_submission = sub
        item.server_overdue = item.is_overdue()

        if sub is not None:
            if sub.is_graded:
                item.student_status_code = 'graded'
                item.student_status_label = 'تم التصحيح'
                summary['graded'] += 1
            elif sub.is_late:
                item.student_status_code = 'late'
                item.student_status_label = 'تم التسليم (متأخر)'
                summary['overdue'] += 1
            else:
                item.student_status_code = 'submitted'
                item.student_status_label = 'تم التسليم'
                summary['submitted'] += 1
        elif item.server_overdue:
            item.student_status_code = 'overdue'
            item.student_status_label = 'متأخر (لم يسلّم)'
            summary['overdue'] += 1
        else:
            item.student_status_code = 'not_submitted'
            item.student_status_label = 'لم يسلّم'
            summary['not_submitted'] += 1

        if status_filter:
            if status_filter == 'overdue' and item.student_status_code in {'overdue', 'late'}:
                filtered_assignments.append(item)
            elif status_filter == item.student_status_code:
                filtered_assignments.append(item)
        else:
            filtered_assignments.append(item)

    courses_for_filter = Course.objects.filter(
        is_published=True,
        assignments__is_published=True,
    ).distinct()
    can_manage = request.user.is_authenticated and (
        request.user.is_teacher or request.user.is_platform_admin
    )

    context = {
        'assignments': filtered_assignments,
        'summary': summary,
        'query': query,
        'course_filter': course_filter,
        'status_filter': status_filter,
        'courses_for_filter': courses_for_filter,
        'can_manage_assignments': can_manage,
    }
    return render(request, 'assignments/assignment_list.html', context)


def assignment_detail(request, pk):
    """عرض تفاصيل الواجب وتعليماته وحالة تسليم الطالب الحالي فقط."""
    assignment = get_object_or_404(
        Assignment.objects.select_related('course', 'lesson', 'course__instructor'),
        pk=pk,
    )
    is_manager = _can_manage_assignment(request.user, assignment)
    if (not assignment.is_published or not assignment.course.is_published) and not is_manager:
        raise Http404('هذا التكليف غير متاح حالياً.')

    submission = None
    attachments = []
    can_submit = False
    submit_block_reason = ''
    has_main_submission_file = False

    if request.user.is_authenticated:
        submission = (
            Submission.objects.filter(assignment=assignment, student=request.user)
            .prefetch_related('attachments')
            .first()
        )
        can_submit, submit_block_reason = assignment.can_student_submit_or_edit(submission)
        if submission:
            attachments = [
                {
                    'obj': att,
                    'name': att.original_name or os.path.basename(att.file.name),
                    'exists': _file_exists_safely(att.file),
                }
                for att in submission.attachments.all()
            ]
            has_main_submission_file = _file_exists_safely(submission.submission_file)

    context = {
        'assignment': assignment,
        'has_assignment_attachment': _file_exists_safely(assignment.attachment),
        'assignment_attachment_name': (
            os.path.basename(assignment.attachment.name) if assignment.attachment else ''
        ),
        'is_overdue': assignment.is_overdue(),
        'submission': submission,
        'has_main_submission_file': has_main_submission_file,
        'attachments': attachments,
        'can_submit': can_submit,
        'submit_block_reason': submit_block_reason,
        'is_manager': is_manager,
    }
    return render(request, 'assignments/assignment_detail.html', context)


@login_required
def submit_assignment(request, pk):
    """صفحة تسليم أو تعديل تسليم الطالب للواجب."""
    assignment = get_object_or_404(
        Assignment.objects.select_related('course', 'lesson'),
        pk=pk,
    )
    is_manager = _can_manage_assignment(request.user, assignment)
    if (not assignment.is_published or not assignment.course.is_published) and not is_manager:
        raise Http404('هذا التكليف غير متاح حالياً.')

    existing_submission = (
        Submission.objects.filter(assignment=assignment, student=request.user)
        .prefetch_related('attachments')
        .first()
    )
    can_submit, block_reason = assignment.can_student_submit_or_edit(existing_submission)
    if not can_submit:
        messages.warning(request, block_reason)
        return redirect('assignments:assignment_detail', pk=assignment.pk)

    if request.method == 'POST':
        extra_files = request.FILES.getlist('extra_files')
        form = SubmissionForm(
            request.POST,
            request.FILES,
            instance=existing_submission,
            uploaded_extra_files=extra_files,
        )
        if form.is_valid():
            now = timezone.now()
            is_late_now = bool(assignment.due_date and now > assignment.due_date)
            with transaction.atomic():
                sub = form.save(commit=False)
                sub.assignment = assignment
                sub.student = request.user
                sub.is_late = is_late_now
                sub.student_updated_at = now
                sub.save()

                for f in extra_files:
                    SubmissionAttachment.objects.create(
                        submission=sub,
                        file=f,
                        original_name=os.path.basename(f.name),
                    )

            if is_late_now:
                messages.warning(request, 'تم تسليم الواجب بنجاح (مسجل كـ تسليم متأخر عن الموعد النهائي).')
            elif existing_submission:
                messages.success(request, 'تم تحديث تسليمك للواجب بنجاح.')
            else:
                messages.success(request, 'تم تسليم الواجب بنجاح!')
            return redirect('assignments:assignment_detail', pk=assignment.pk)
        messages.error(request, 'تعذر حفظ التسليم. يرجى مراجعة الأخطاء أدناه.')
    else:
        form = SubmissionForm(instance=existing_submission)

    attachments = []
    if existing_submission:
        attachments = [
            {
                'obj': att,
                'name': att.original_name or os.path.basename(att.file.name),
                'exists': _file_exists_safely(att.file),
            }
            for att in existing_submission.attachments.all()
        ]

    context = {
        'assignment': assignment,
        'form': form,
        'existing_submission': existing_submission,
        'attachments': attachments,
        'is_overdue': assignment.is_overdue(),
    }
    return render(request, 'assignments/submit_assignment.html', context)


@login_required
@require_POST
def delete_submission_attachment(request, attachment_pk):
    """حذف ملف مرفق إضافي قبل انتهاء الموعد وقبل اعتماد التصحيح."""
    attachment = get_object_or_404(
        SubmissionAttachment.objects.select_related('submission', 'submission__assignment'),
        pk=attachment_pk,
    )
    submission = attachment.submission
    if submission.student_id != request.user.id:
        return render_forbidden(request, ())

    can_edit, reason = submission.assignment.can_student_submit_or_edit(submission)
    if not can_edit:
        messages.error(request, reason)
        return redirect('assignments:assignment_detail', pk=submission.assignment_id)

    if attachment.file:
        attachment.file.delete(save=False)
    attachment.delete()
    messages.info(request, 'تم حذف الملف المرفق بنجاح.')
    return redirect('assignments:submit_assignment', pk=submission.assignment_id)


@login_required
def submission_result(request, submission_pk):
    """عرض نتيجة وتقييم تسليم الطالب بعد اعتماده (مع منع كشفه قبل الاعتماد)."""
    submission = get_object_or_404(
        Submission.objects.select_related('assignment', 'assignment__course', 'student', 'graded_by')
        .prefetch_related('attachments'),
        pk=submission_pk,
    )
    is_manager = _can_manage_assignment(request.user, submission.assignment)
    if submission.student_id != request.user.id and not is_manager:
        return render_forbidden(request, ())

    # لا تُعرض الدرجة أو ملاحظات التصحيح للطالب قبل اعتماد المعلم (is_graded=True)
    show_grade = bool(submission.is_graded)
    attachments = [
        {
            'obj': att,
            'name': att.original_name or os.path.basename(att.file.name),
            'exists': _file_exists_safely(att.file),
        }
        for att in submission.attachments.all()
    ]

    context = {
        'submission': submission,
        'assignment': submission.assignment,
        'show_grade': show_grade,
        'has_main_file': _file_exists_safely(submission.submission_file),
        'attachments': attachments,
        'is_manager': is_manager,
    }
    return render(request, 'assignments/submission_result.html', context)


# ==============================================================================
# واجهة المعلم (إنشاء/تعديل/حذف/نشر الواجبات، عرض التسليمات، والتصحيح)
# ==============================================================================

@teacher_required
def manage_assignments(request):
    """لوحة المعلم لإدارة الواجبات والتكليفات."""
    if request.user.is_platform_admin:
        qs = Assignment.objects.select_related('course', 'lesson', 'course__instructor').all()
    else:
        qs = Assignment.objects.select_related('course', 'lesson', 'course__instructor').filter(
            Q(course__instructor=request.user) | Q(created_by=request.user)
        )

    assignments = list(
        qs.annotate(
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
    )
    stats = {
        'total': len(assignments),
        'published': sum(1 for a in assignments if a.is_published),
        'drafts': sum(1 for a in assignments if not a.is_published),
        'pending_grading': sum(a.ungraded_count for a in assignments),
    }
    return render(request, 'assignments/manage_assignments.html', {'assignments': assignments, 'stats': stats})


@teacher_required
def assignment_create(request):
    """إنشاء واجب جديد وربطه بكورس أو درس."""
    if request.method == 'POST':
        form = AssignmentForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            assignment = form.save(commit=False)
            assignment.created_by = request.user
            assignment.save()
            messages.success(request, f'تم إنشاء الواجب "{assignment.title}" بنجاح.')
            return redirect('assignments:manage_assignments')
        messages.error(request, 'يرجى تصحيح الأخطاء في بيانات الواجب.')
    else:
        form = AssignmentForm(user=request.user)

    return render(request, 'assignments/assignment_form.html', {'form': form, 'is_edit': False})


@teacher_required
def assignment_edit(request, pk):
    """تعديل واجب قائم."""
    assignment, forbidden = _get_assignment_for_manager(request, pk)
    if forbidden:
        return forbidden

    if request.method == 'POST':
        form = AssignmentForm(request.POST, request.FILES, instance=assignment, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f'تم تحديث الواجب "{assignment.title}" بنجاح.')
            return redirect('assignments:manage_assignments')
        messages.error(request, 'يرجى مراجعة البيانات المدخلة وتصحيح الأخطاء.')
    else:
        form = AssignmentForm(instance=assignment, user=request.user)

    return render(
        request,
        'assignments/assignment_form.html',
        {
            'form': form,
            'assignment': assignment,
            'is_edit': True,
            'has_attachment': _file_exists_safely(assignment.attachment),
        },
    )


@teacher_required
def assignment_delete(request, pk):
    """حذف واجب مع صفحة تأكيد."""
    assignment, forbidden = _get_assignment_for_manager(request, pk)
    if forbidden:
        return forbidden

    if request.method == 'POST':
        title = assignment.title
        assignment.delete()
        messages.success(request, f'تم حذف الواجب "{title}" وجميع تسليماته بنجاح.')
        return redirect('assignments:manage_assignments')

    return render(request, 'assignments/assignment_confirm_delete.html', {'assignment': assignment})


@teacher_required
@require_POST
def assignment_toggle_publish(request, pk):
    """نشر أو إلغاء نشر الواجب."""
    assignment, forbidden = _get_assignment_for_manager(request, pk)
    if forbidden:
        return forbidden

    assignment.is_published = not assignment.is_published
    assignment.save(update_fields=['is_published', 'updated_at'])
    if assignment.is_published:
        messages.success(request, f'تم نشر الواجب "{assignment.title}" وإتاحته للطلاب.')
    else:
        messages.info(request, f'تم تحويل الواجب "{assignment.title}" إلى مسودة.')
    return redirect('assignments:manage_assignments')


@teacher_required
def assignment_submissions(request, pk):
    """عرض جميع تسليمات الطلاب وحالاتهم (تم التسليم، متأخر، تم التصحيح، لم يسلّم)."""
    assignment, forbidden = _get_assignment_for_manager(request, pk)
    if forbidden:
        return forbidden

    status_filter = request.GET.get('status', '').strip()
    submissions = list(
        assignment.submissions.select_related('student', 'graded_by')
        .prefetch_related('attachments')
        .order_by('-submitted_at')
    )

    submitted_student_ids = {s.student_id for s in submissions}
    unsubmitted_students = list(
        User.objects.filter(role=User.Role.STUDENT, is_active=True)
        .exclude(id__in=submitted_student_ids)
        .order_by('first_name', 'username')
    )

    stats = {
        'total_submitted': len(submissions),
        'graded': sum(1 for s in submissions if s.is_graded),
        'late': sum(1 for s in submissions if s.is_late and not s.is_graded),
        'submitted': sum(1 for s in submissions if not s.is_late and not s.is_graded),
        'not_submitted': len(unsubmitted_students),
    }

    if status_filter == 'graded':
        filtered_submissions = [s for s in submissions if s.is_graded]
    elif status_filter == 'late':
        filtered_submissions = [s for s in submissions if s.is_late and not s.is_graded]
    elif status_filter == 'submitted':
        filtered_submissions = [s for s in submissions if not s.is_late and not s.is_graded]
    else:
        filtered_submissions = submissions

    context = {
        'assignment': assignment,
        'submissions': filtered_submissions,
        'unsubmitted_students': unsubmitted_students,
        'status_filter': status_filter,
        'stats': stats,
    }
    return render(request, 'assignments/assignment_submissions.html', context)


@teacher_required
def grade_submission(request, pk, submission_pk):
    """تصحيح تسليم طالب معين أو إعادة مراجعته وإضافة التغذية الراجعة."""
    assignment, forbidden = _get_assignment_for_manager(request, pk)
    if forbidden:
        return forbidden

    submission = get_object_or_404(
        Submission.objects.select_related('assignment', 'student', 'graded_by')
        .prefetch_related('attachments'),
        pk=submission_pk,
        assignment=assignment,
    )

    if request.method == 'POST':
        form = GradeSubmissionForm(request.POST, instance=submission, assignment=assignment)
        if form.is_valid():
            graded_sub = form.save(commit=False)
            if graded_sub.is_graded:
                graded_sub.graded_by = request.user
                graded_sub.graded_at = timezone.now()
            graded_sub.save()

            if graded_sub.is_graded:
                messages.success(request, 'تم اعتماد التصحيح وإرسال الدرجة والتغذية الراجعة للطالب بنجاح.')
            else:
                messages.info(request, 'تم حفظ مسودة التقييم دون إظهارها للطالب بعد.')
            return redirect('assignments:assignment_submissions', pk=assignment.pk)
        messages.error(request, 'يرجى تصحيح الأخطاء في بيانات التقييم.')
    else:
        initial = {}
        if not submission.is_graded:
            initial['is_graded'] = True
        form = GradeSubmissionForm(instance=submission, assignment=assignment, initial=initial)

    attachments = [
        {
            'obj': att,
            'name': att.original_name or os.path.basename(att.file.name),
            'exists': _file_exists_safely(att.file),
        }
        for att in submission.attachments.all()
    ]

    context = {
        'assignment': assignment,
        'submission': submission,
        'form': form,
        'has_main_file': _file_exists_safely(submission.submission_file),
        'main_file_name': (
            os.path.basename(submission.submission_file.name) if submission.submission_file else ''
        ),
        'attachments': attachments,
    }
    return render(request, 'assignments/grade_submission.html', context)
