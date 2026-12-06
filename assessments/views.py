from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Max, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts_app.models import User
from accounts_app.permissions import render_forbidden, teacher_required
from learning.models import Course

from .forms import QuestionForm, QuizForm
from .models import Choice, Question, Quiz, QuizAttempt, StudentAnswer


def _can_manage_quiz(user, quiz):
    """التحقق من صلاحية المستخدم لإدارة اختبار معين."""
    if not user or not user.is_authenticated:
        return False
    if user.is_platform_admin:
        return True
    if not user.is_teacher:
        return False
    owner_id = quiz.get_owner_instructor_id()
    return owner_id == user.id or quiz.created_by_id == user.id


def _get_quiz_for_manager(request, quiz_pk):
    quiz = get_object_or_404(Quiz.objects.select_related('course', 'lesson', 'created_by'), pk=quiz_pk)
    if not _can_manage_quiz(request.user, quiz):
        return None, render_forbidden(request, (User.Role.TEACHER, User.Role.ADMIN))
    return quiz, None


def _finalize_expired_attempts_for_user(quiz, user):
    """تسليم أي محاولات مفتوحة انتهى وقتها فعلياً على الخادم."""
    if not user or not user.is_authenticated:
        return
    in_progress = quiz.attempts.filter(student=user, status=QuizAttempt.Status.IN_PROGRESS)
    for attempt in in_progress:
        if attempt.is_time_expired():
            attempt.finalize_submission(auto_expired=True)


# ==============================================================================
# واجهة الطالب والزائر (Quiz List, Detail, Take Quiz, Results)
# ==============================================================================

def quiz_list(request):
    """عرض جميع الاختبارات المتاحة للطلاب مع التصفية وحالة المحاولات."""
    query = request.GET.get('q', '').strip()
    course_filter = request.GET.get('course', '').strip()

    quizzes_qs = (
        Quiz.objects.filter(is_active=True)
        .select_related('course', 'lesson', 'created_by')
        .annotate(
            questions_count=Count('questions', distinct=True),
            questions_points=Sum('questions__points'),
        )
    )

    if query:
        quizzes_qs = quizzes_qs.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(course__title__icontains=query)
        )

    if course_filter.isdigit():
        quizzes_qs = quizzes_qs.filter(course_id=int(course_filter))

    quizzes = list(quizzes_qs)

    user_attempts_map = {}
    if request.user.is_authenticated and quizzes:
        for attempt in (
            QuizAttempt.objects.filter(student=request.user, quiz__in=quizzes)
            .select_related('quiz')
            .order_by('-started_at')
        ):
            user_attempts_map.setdefault(attempt.quiz_id, []).append(attempt)

    for quiz in quizzes:
        quiz.actual_total_points = quiz.questions_points or 0
        attempts = user_attempts_map.get(quiz.pk, [])
        quiz.user_attempts_count = len(attempts)
        quiz.latest_attempt = attempts[0] if attempts else None
        quiz.active_attempt = next((a for a in attempts if not a.is_submitted), None)

    courses_for_filter = Course.objects.filter(is_published=True, quizzes__is_active=True).distinct()
    can_manage = request.user.is_authenticated and (
        request.user.is_teacher or request.user.is_platform_admin
    )

    context = {
        'quizzes': quizzes,
        'query': query,
        'course_filter': course_filter,
        'courses_for_filter': courses_for_filter,
        'can_manage_quizzes': can_manage,
    }
    return render(request, 'assessments/quiz_list.html', context)


def quiz_detail(request, pk):
    """عرض تفاصيل الاختبار وإعداداته ومحاولات الطالب السابقة."""
    quiz = get_object_or_404(
        Quiz.objects.select_related('course', 'lesson', 'created_by'),
        pk=pk,
    )
    is_manager = _can_manage_quiz(request.user, quiz)

    if not quiz.is_active and not is_manager:
        raise Http404('هذا الاختبار غير متاح حالياً.')

    if request.user.is_authenticated:
        _finalize_expired_attempts_for_user(quiz, request.user)

    questions_count = quiz.questions.count()
    actual_total_points = quiz.get_questions_total_points()

    student_attempts = []
    active_attempt = None
    remaining_attempts = None
    can_start_new = False

    if request.user.is_authenticated:
        student_attempts = list(
            quiz.attempts.filter(student=request.user).order_by('-attempt_number', '-started_at')
        )
        active_attempt = next((a for a in student_attempts if not a.is_submitted), None)
        remaining_attempts = quiz.get_remaining_attempts(request.user)
        can_start_new = quiz.can_user_start_new_attempt(request.user) and active_attempt is None

    context = {
        'quiz': quiz,
        'questions_count': questions_count,
        'actual_total_points': actual_total_points,
        'student_attempts': student_attempts,
        'active_attempt': active_attempt,
        'remaining_attempts': remaining_attempts,
        'effective_max_attempts': quiz.get_effective_max_attempts(),
        'can_start_new': can_start_new,
        'is_manager': is_manager,
    }
    return render(request, 'assessments/quiz_detail.html', context)


@login_required
@require_POST
def start_quiz(request, pk):
    """بدء محاولة جديدة للاختبار أو استئناف المحاولة المفتوحة الحالية."""
    quiz = get_object_or_404(Quiz, pk=pk)
    if not quiz.is_active and not _can_manage_quiz(request.user, quiz):
        raise Http404('هذا الاختبار غير متاح حالياً.')

    if not quiz.questions.exists():
        messages.warning(request, 'لا يحتوي هذا الاختبار على أسئلة بعد.')
        return redirect('assessments:quiz_detail', pk=quiz.pk)

    _finalize_expired_attempts_for_user(quiz, request.user)

    active_attempt = quiz.attempts.filter(
        student=request.user,
        status=QuizAttempt.Status.IN_PROGRESS,
    ).first()
    if active_attempt:
        return redirect('assessments:take_quiz', attempt_pk=active_attempt.pk)

    if not quiz.can_user_start_new_attempt(request.user):
        messages.error(request, 'لقد استنفدت الحد الأقصى للمحاولات المسموح بها لهذا الاختبار.')
        return redirect('assessments:quiz_detail', pk=quiz.pk)

    next_number = (quiz.attempts.filter(student=request.user).aggregate(m=Max('attempt_number'))['m'] or 0) + 1
    attempt = QuizAttempt.objects.create(
        quiz=quiz,
        student=request.user,
        attempt_number=next_number,
    )
    return redirect('assessments:take_quiz', attempt_pk=attempt.pk)


@login_required
def take_quiz(request, attempt_pk):
    """
    صفحة حل الاختبار للطالب:
    - تحسب الوقت المتبقي من الخادم وتنهي المحاولة تلقائياً عند انتهاء الوقت.
    - لا ترسل أي إجابات صحيحة للقالب قبل التسليم.
    - تمنع تعديل الإجابات بعد التسليم أو انتهاء الوقت.
    """
    attempt = get_object_or_404(
        QuizAttempt.objects.select_related('quiz', 'quiz__course', 'student'),
        pk=attempt_pk,
    )
    if attempt.student_id != request.user.id:
        return render_forbidden(request, ())

    if attempt.is_submitted:
        messages.info(request, 'تم تسليم هذه المحاولة بالفعل ولا يمكن تعديل إجاباتها.')
        return redirect('assessments:quiz_result', attempt_pk=attempt.pk)

    if attempt.is_time_expired():
        attempt.finalize_submission(auto_expired=True)
        messages.warning(request, 'انتهى الوقت المحدد للاختبار وتم تسليم إجاباتك المحفوظة تلقائياً.')
        return redirect('assessments:quiz_result', attempt_pk=attempt.pk)

    questions = list(attempt.quiz.questions.prefetch_related('choices').order_by('order', 'id'))
    if not questions:
        messages.warning(request, 'لا توجد أسئلة في هذا الاختبار حالياً.')
        return redirect('assessments:quiz_detail', pk=attempt.quiz_id)

    total_questions = len(questions)
    try:
        current_index = int(request.POST.get('current_index') or request.GET.get('q') or 1)
    except ValueError:
        current_index = 1
    current_index = max(1, min(current_index, total_questions))
    current_question = questions[current_index - 1]

    if request.method == 'POST':
        # التحقق المجدد من الوقت وعدم التسليم قبل حفظ أي إجابة
        attempt.refresh_from_db()
        if attempt.is_submitted:
            messages.error(request, 'تم تسليم المحاولة مسبقاً ولا يمكن تعديل الإجابات.')
            return redirect('assessments:quiz_result', attempt_pk=attempt.pk)
        if attempt.is_time_expired():
            attempt.finalize_submission(auto_expired=True)
            messages.warning(request, 'انتهى الوقت المحدد للاختبار وتم تسليم إجاباتك تلقائياً.')
            return redirect('assessments:quiz_result', attempt_pk=attempt.pk)

        posted_qid = request.POST.get('question_id')
        target_question = current_question
        if posted_qid and posted_qid.isdigit():
            q_match = next((q for q in questions if q.pk == int(posted_qid)), None)
            if q_match is None:
                messages.error(request, 'السؤال المحدد لا ينتمي إلى هذا الاختبار.')
                return redirect('assessments:take_quiz', attempt_pk=attempt.pk)
            target_question = q_match

        answer_obj, _ = StudentAnswer.objects.get_or_create(
            attempt=attempt,
            question=target_question,
        )

        validation_error = None
        if target_question.question_type == Question.QuestionType.MULTIPLE_CHOICE:
            choice_id = request.POST.get('selected_choice', '').strip()
            if choice_id:
                if not choice_id.isdigit():
                    validation_error = 'الخيار المحدد غير صالح.'
                else:
                    choice = Choice.objects.filter(pk=int(choice_id), question=target_question).first()
                    if choice is None:
                        validation_error = 'الخيار المحدد لا ينتمي إلى هذا السؤال.'
                    else:
                        answer_obj.selected_choice = choice
                        answer_obj.boolean_answer = None
                        answer_obj.text_answer = ''
            else:
                answer_obj.selected_choice = None

        elif target_question.question_type == Question.QuestionType.TRUE_FALSE:
            tf_val = request.POST.get('boolean_answer', '').strip()
            if tf_val == 'true':
                answer_obj.boolean_answer = True
            elif tf_val == 'false':
                answer_obj.boolean_answer = False
            elif tf_val == '':
                answer_obj.boolean_answer = None
            else:
                validation_error = 'قيمة إجابة صح/خطأ غير صالحة.'
            answer_obj.selected_choice = None
            answer_obj.text_answer = ''

        else:
            answer_obj.text_answer = request.POST.get('text_answer', '').strip()
            answer_obj.selected_choice = None
            answer_obj.boolean_answer = None

        if validation_error:
            messages.error(request, validation_error)
            return redirect(f"{reverse('assessments:take_quiz', args=[attempt.pk])}?q={current_index}")

        answer_obj.save()

        action = request.POST.get('action', 'save')
        if action == 'submit':
            attempt.finalize_submission(auto_expired=False)
            if attempt.status == QuizAttempt.Status.PENDING_REVIEW:
                messages.info(
                    request,
                    'تم تسليم إجاباتك بنجاح وتصحيح الأسئلة الموضوعية تلقائياً. '
                    'الأسئلة المقالية بانتظار مراجعة المعلم.',
                )
            else:
                messages.success(request, 'تم تسليم الاختبار وتصحيحه تلقائياً بنجاح!')
            return redirect('assessments:quiz_result', attempt_pk=attempt.pk)

        if action == 'next' and current_index < total_questions:
            next_idx = current_index + 1
        elif action == 'prev' and current_index > 1:
            next_idx = current_index - 1
        elif action.startswith('jump_'):
            try:
                next_idx = max(1, min(int(action.split('_', 1)[1]), total_questions))
            except ValueError:
                next_idx = current_index
        else:
            next_idx = current_index
            messages.success(request, 'تم حفظ إجابتك.')

        return redirect(f"{reverse('assessments:take_quiz', args=[attempt.pk])}?q={next_idx}")

    answers_map = {
        ans.question_id: ans
        for ans in attempt.answers.select_related('selected_choice').all()
    }
    current_answer = answers_map.get(current_question.pk)

    question_nav = []
    answered_count = 0
    for idx, q in enumerate(questions, start=1):
        ans = answers_map.get(q.pk)
        is_answered = False
        if ans:
            if q.question_type == Question.QuestionType.MULTIPLE_CHOICE and ans.selected_choice_id:
                is_answered = True
            elif q.question_type == Question.QuestionType.TRUE_FALSE and ans.boolean_answer is not None:
                is_answered = True
            elif q.is_manual_graded and ans.text_answer.strip():
                is_answered = True
        if is_answered:
            answered_count += 1
        question_nav.append({
            'index': idx,
            'question': q,
            'is_current': idx == current_index,
            'is_answered': is_answered,
        })

    # تجهيز الخيارات بدون إرسال حقل is_correct للقالب مطلقاً أثناء الحل
    safe_choices = [
        {'id': ch.pk, 'text': ch.choice_text}
        for ch in current_question.choices.all()
    ]

    progress_percentage = round((answered_count / total_questions) * 100) if total_questions else 0

    context = {
        'attempt': attempt,
        'quiz': attempt.quiz,
        'current_question': current_question,
        'safe_choices': safe_choices,
        'current_answer': current_answer,
        'current_index': current_index,
        'total_questions': total_questions,
        'answered_count': answered_count,
        'progress_percentage': progress_percentage,
        'question_nav': question_nav,
        'remaining_seconds': attempt.get_remaining_seconds(),
    }
    return render(request, 'assessments/take_quiz.html', context)


@login_required
def quiz_result(request, attempt_pk):
    """عرض نتيجة المحاولة بعد التسليم (ومنعه قبل التسليم)."""
    attempt = get_object_or_404(
        QuizAttempt.objects.select_related('quiz', 'quiz__course', 'quiz__lesson', 'student', 'graded_by'),
        pk=attempt_pk,
    )
    is_manager = _can_manage_quiz(request.user, attempt.quiz)
    if attempt.student_id != request.user.id and not is_manager:
        return render_forbidden(request, ())

    if not attempt.is_submitted:
        if attempt.is_time_expired():
            attempt.finalize_submission(auto_expired=True)
        else:
            messages.warning(request, 'يجب تسليم الاختبار أولاً قبل عرض النتيجة والإجابات.')
            return redirect('assessments:take_quiz', attempt_pk=attempt.pk)

    answers = list(
        attempt.answers.select_related('question', 'selected_choice')
        .prefetch_related('question__choices')
        .order_by('question__order', 'question_id')
    )

    answer_rows = []
    for ans in answers:
        q = ans.question
        correct_choice_text = None
        if q.question_type == Question.QuestionType.MULTIPLE_CHOICE:
            correct_choice = next((c for c in q.choices.all() if c.is_correct), None)
            if correct_choice:
                correct_choice_text = correct_choice.choice_text
        answer_rows.append({
            'answer': ans,
            'question': q,
            'correct_choice_text': correct_choice_text,
        })

    remaining_attempts = attempt.quiz.get_remaining_attempts(attempt.student)
    can_retake = (
        attempt.student_id == request.user.id
        and attempt.quiz.can_user_start_new_attempt(request.user)
    )

    context = {
        'attempt': attempt,
        'quiz': attempt.quiz,
        'answer_rows': answer_rows,
        'is_manager': is_manager,
        'remaining_attempts': remaining_attempts,
        'can_retake': can_retake,
    }
    return render(request, 'assessments/quiz_result.html', context)


# ==============================================================================
# واجهة المعلم (إنشاء/تعديل/حذف/نشر الاختبارات، الأسئلة، والتصحيح)
# ==============================================================================

@teacher_required
def manage_quizzes(request):
    """لوحة إدارة الاختبارات للمعلم والإدارة."""
    if request.user.is_platform_admin:
        quizzes_qs = Quiz.objects.select_related('course', 'lesson', 'created_by').all()
    else:
        quizzes_qs = Quiz.objects.select_related('course', 'lesson', 'created_by').filter(
            Q(course__instructor=request.user) | Q(course__isnull=True, created_by=request.user)
        )

    quizzes = list(
        quizzes_qs.annotate(
            questions_count=Count('questions', distinct=True),
            questions_points=Sum('questions__points'),
            attempts_count=Count('attempts', distinct=True),
            pending_count=Count(
                'attempts',
                filter=Q(attempts__status=QuizAttempt.Status.PENDING_REVIEW),
                distinct=True,
            ),
        )
    )
    for q in quizzes:
        q.actual_total_points = q.questions_points or 0

    stats = {
        'total': len(quizzes),
        'published': sum(1 for q in quizzes if q.is_active),
        'drafts': sum(1 for q in quizzes if not q.is_active),
        'pending_reviews': sum(q.pending_count for q in quizzes),
    }
    return render(request, 'assessments/manage_quizzes.html', {'quizzes': quizzes, 'stats': stats})


@teacher_required
def quiz_create(request):
    """إنشاء اختبار جديد."""
    if request.method == 'POST':
        form = QuizForm(request.POST, user=request.user)
        if form.is_valid():
            quiz = form.save(commit=False)
            quiz.created_by = request.user
            quiz.save()
            messages.success(request, f'تم إنشاء الاختبار "{quiz.title}" بنجاح! يمكنك الآن إضافة الأسئلة.')
            return redirect('assessments:manage_questions', quiz_pk=quiz.pk)
        messages.error(request, 'يرجى تصحيح الأخطاء الموجودة في بيانات الاختبار.')
    else:
        form = QuizForm(user=request.user)

    return render(request, 'assessments/quiz_form.html', {'form': form, 'is_edit': False})


@teacher_required
def quiz_edit(request, pk):
    """تعديل بيانات وإعدادات اختبار قائم."""
    quiz, forbidden = _get_quiz_for_manager(request, pk)
    if forbidden:
        return forbidden

    if request.method == 'POST':
        form = QuizForm(request.POST, instance=quiz, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f'تم تحديث إعدادات اختبار "{quiz.title}" بنجاح.')
            return redirect('assessments:manage_quizzes')
        messages.error(request, 'يرجى مراجعة البيانات المدخلة وتصحيح الأخطاء.')
    else:
        form = QuizForm(instance=quiz, user=request.user)

    return render(
        request,
        'assessments/quiz_form.html',
        {'form': form, 'quiz': quiz, 'is_edit': True},
    )


@teacher_required
def quiz_delete(request, pk):
    """حذف اختبار مع صفحة تأكيد."""
    quiz, forbidden = _get_quiz_for_manager(request, pk)
    if forbidden:
        return forbidden

    if request.method == 'POST':
        title = quiz.title
        quiz.delete()
        messages.success(request, f'تم حذف اختبار "{title}" وجميع أسئلته بنجاح.')
        return redirect('assessments:manage_quizzes')

    return render(request, 'assessments/quiz_confirm_delete.html', {'quiz': quiz})


@teacher_required
@require_POST
def quiz_toggle_publish(request, pk):
    """نشر أو إلغاء نشر الاختبار."""
    quiz, forbidden = _get_quiz_for_manager(request, pk)
    if forbidden:
        return forbidden

    quiz.is_active = not quiz.is_active
    quiz.save(update_fields=['is_active', 'updated_at'])
    if quiz.is_active:
        messages.success(request, f'تم نشر اختبار "{quiz.title}" وإتاحته للطلاب.')
    else:
        messages.info(request, f'تم إلغاء نشر اختبار "{quiz.title}" (أصبح غير متاح للطلاب).')

    return redirect('assessments:manage_quizzes')


@teacher_required
def manage_questions(request, quiz_pk):
    """إدارة أسئلة الاختبار ومتابعة توازن الدرجات."""
    quiz, forbidden = _get_quiz_for_manager(request, quiz_pk)
    if forbidden:
        return forbidden

    questions = list(quiz.questions.prefetch_related('choices').order_by('order', 'id'))
    actual_total_points = sum(q.points for q in questions)

    context = {
        'quiz': quiz,
        'questions': questions,
        'actual_total_points': actual_total_points,
        'remaining_marks': max(0, quiz.total_marks - actual_total_points),
        'is_balanced': actual_total_points == quiz.total_marks,
    }
    return render(request, 'assessments/manage_questions.html', context)


@teacher_required
def question_create(request, quiz_pk):
    """إضافة سؤال جديد للاختبار."""
    quiz, forbidden = _get_quiz_for_manager(request, quiz_pk)
    if forbidden:
        return forbidden

    if request.method == 'POST':
        form = QuestionForm(request.POST, quiz=quiz)
        if form.is_valid():
            question = form.save()
            messages.success(request, f'تم إضافة السؤال رقم {question.order} بنجاح.')
            return redirect('assessments:manage_questions', quiz_pk=quiz.pk)
        messages.error(request, 'يرجى تصحيح الأخطاء في بيانات السؤال.')
    else:
        max_order = quiz.questions.aggregate(m=Max('order'))['m'] or 0
        form = QuestionForm(quiz=quiz, initial={'order': max_order + 1, 'points': 1})

    return render(
        request,
        'assessments/question_form.html',
        {
            'form': form,
            'quiz': quiz,
            'is_edit': False,
            'actual_total_points': quiz.get_questions_total_points(),
        },
    )


@teacher_required
def question_edit(request, quiz_pk, question_pk):
    """تعديل سؤال قائم وخياراته."""
    quiz, forbidden = _get_quiz_for_manager(request, quiz_pk)
    if forbidden:
        return forbidden

    question = get_object_or_404(Question, pk=question_pk, quiz=quiz)

    if request.method == 'POST':
        form = QuestionForm(request.POST, instance=question, quiz=quiz)
        if form.is_valid():
            form.save()
            messages.success(request, 'تم تحديث السؤال بنجاح.')
            return redirect('assessments:manage_questions', quiz_pk=quiz.pk)
        messages.error(request, 'يرجى تصحيح الأخطاء في بيانات السؤال.')
    else:
        form = QuestionForm(instance=question, quiz=quiz)

    return render(
        request,
        'assessments/question_form.html',
        {
            'form': form,
            'quiz': quiz,
            'question': question,
            'is_edit': True,
            'actual_total_points': quiz.get_questions_total_points(),
        },
    )


@teacher_required
def question_delete(request, quiz_pk, question_pk):
    """حذف سؤال مع صفحة تأكيد."""
    quiz, forbidden = _get_quiz_for_manager(request, quiz_pk)
    if forbidden:
        return forbidden

    question = get_object_or_404(Question, pk=question_pk, quiz=quiz)

    if request.method == 'POST':
        question.delete()
        messages.success(request, 'تم حذف السؤال بنجاح.')
        return redirect('assessments:manage_questions', quiz_pk=quiz.pk)

    return render(
        request,
        'assessments/question_confirm_delete.html',
        {'quiz': quiz, 'question': question},
    )


@teacher_required
def quiz_attempts_list(request, quiz_pk):
    """عرض محاولات الطلاب على اختبار معين وحالات التصحيح."""
    quiz, forbidden = _get_quiz_for_manager(request, quiz_pk)
    if forbidden:
        return forbidden

    attempts = list(
        quiz.attempts.select_related('student', 'graded_by').order_by('-started_at')
    )
    for attempt in attempts:
        if not attempt.is_submitted and attempt.is_time_expired():
            attempt.finalize_submission(auto_expired=True)

    return render(
        request,
        'assessments/quiz_attempts_list.html',
        {'quiz': quiz, 'attempts': attempts},
    )


@teacher_required
def grade_attempt(request, quiz_pk, attempt_pk):
    """تصحيح الأسئلة المقالية وإضافة التغذية الراجعة لمحاولة طالب."""
    quiz, forbidden = _get_quiz_for_manager(request, quiz_pk)
    if forbidden:
        return forbidden

    attempt = get_object_or_404(
        QuizAttempt.objects.select_related('quiz', 'student'),
        pk=attempt_pk,
        quiz=quiz,
    )
    if not attempt.is_submitted:
        if attempt.is_time_expired():
            attempt.finalize_submission(auto_expired=True)
        else:
            messages.warning(request, 'لا يمكن تصحيح محاولة لم يقم الطالب بتسليمها بعد.')
            return redirect('assessments:quiz_attempts_list', quiz_pk=quiz.pk)

    answers = list(
        attempt.answers.select_related('question', 'selected_choice')
        .prefetch_related('question__choices')
        .order_by('question__order', 'question_id')
    )
    manual_answers = [ans for ans in answers if ans.question.is_manual_graded]

    if request.method == 'POST':
        errors = []
        updates = []
        for ans in manual_answers:
            raw_points = request.POST.get(f'points_{ans.pk}', '').strip()
            comment = request.POST.get(f'comment_{ans.pk}', '').strip()
            try:
                pts = Decimal(raw_points)
            except (InvalidOperation, ValueError):
                errors.append(f'الدرجة المدخلة للسؤال "{ans.question.question_text[:40]}" غير صالحة.')
                continue

            max_q_pts = Decimal(ans.question.points)
            if pts < Decimal('0.00') or pts > max_q_pts:
                errors.append(
                    f'درجة السؤال "{ans.question.question_text[:40]}" يجب أن تكون بين 0 و {ans.question.points}.'
                )
                continue

            updates.append((ans, pts, comment))

        if errors:
            for err in errors:
                messages.error(request, err)
        else:
            teacher_feedback = request.POST.get('teacher_feedback', '').strip()
            with transaction.atomic():
                for ans, pts, comment in updates:
                    ans.points_earned = pts
                    ans.is_correct = pts > Decimal('0.00')
                    ans.teacher_comment = comment
                    ans.save()
                attempt.complete_manual_grading(grader=request.user, teacher_feedback=teacher_feedback)

            messages.success(request, 'تم حفظ التصحيح والتغذية الراجعة واعتماد النتيجة النهائية بنجاح.')
            return redirect('assessments:quiz_attempts_list', quiz_pk=quiz.pk)

    return render(
        request,
        'assessments/grade_attempt.html',
        {
            'quiz': quiz,
            'attempt': attempt,
            'answers': answers,
            'manual_answers': manual_answers,
        },
    )
