from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts_app.models import User
from learning.models import Course, Lesson

from .models import Choice, Question, Quiz, QuizAttempt, StudentAnswer


class AssessmentsSystemTests(TestCase):
    """اختبارات شاملة لنظام الاختبارات والتقييم والتصحيح والصلاحيات."""

    def setUp(self):
        self.password = 'ForsatyQuiz2026!'
        self.student = User.objects.create_user(
            username='quiz_student',
            email='quiz_student@forsaty.com',
            password=self.password,
            first_name='نور',
            last_name='أحمد',
            role=User.Role.STUDENT,
        )
        self.teacher = User.objects.create_user(
            username='quiz_teacher',
            email='quiz_teacher@forsaty.com',
            password=self.password,
            first_name='أ. حسام',
            last_name='علي',
            role=User.Role.TEACHER,
        )
        self.other_teacher = User.objects.create_user(
            username='quiz_other_teacher',
            email='quiz_other@forsaty.com',
            password=self.password,
            first_name='أ. رامي',
            last_name='سالم',
            role=User.Role.TEACHER,
        )
        self.admin = User.objects.create_user(
            username='quiz_admin',
            email='quiz_admin@forsaty.com',
            password=self.password,
            first_name='مدير',
            last_name='النظام',
            role=User.Role.ADMIN,
        )

        self.course = Course.objects.create(
            title='ريادة الأعمال التطبيقية',
            description='كورس تطبيقي.',
            instructor=self.teacher,
            is_published=True,
        )
        self.lesson = Lesson.objects.create(
            course=self.course,
            title='مفهوم ريادة الأعمال',
            order=1,
            content='محتوى الدرس.',
            is_published=True,
        )

        self.quiz = Quiz.objects.create(
            course=self.course,
            lesson=self.lesson,
            created_by=self.teacher,
            title='اختبار الوحدة الأولى',
            description='اختبار تقييمي شامل.',
            total_marks=10,
            pass_mark=60,
            time_limit_minutes=15,
            allow_retake=False,
            max_attempts=1,
            is_active=True,
        )
        self.q_mcq = Question.objects.create(
            quiz=self.quiz,
            question_text='ما الهدف الأساسي لرائد الأعمال؟',
            explanation='ريادة الأعمال تبدأ بتقديم قيمة حقيقية وحل مشكلة لدى العملاء.',
            question_type=Question.QuestionType.MULTIPLE_CHOICE,
            order=1,
            points=3,
        )
        self.c1 = Choice.objects.create(question=self.q_mcq, choice_text='تقديم قيمة وحل مشكلة', is_correct=True, order=1)
        self.c2 = Choice.objects.create(question=self.q_mcq, choice_text='تجنب الابتكار', is_correct=False, order=2)

        self.q_tf = Question.objects.create(
            quiz=self.quiz,
            question_text='دراسة السوق ضرورية قبل إطلاق المشروع.',
            question_type=Question.QuestionType.TRUE_FALSE,
            order=2,
            points=2,
            correct_boolean=True,
        )
        self.q_essay = Question.objects.create(
            quiz=self.quiz,
            question_text='اشرح باختصار فكرة مشروعك المقترح.',
            question_type=Question.QuestionType.ESSAY,
            order=3,
            points=5,
        )

    # ------------------------------------------------------------------
    # 1. Teacher Permissions & Quiz / Question CRUD & Marks Validation
    # ------------------------------------------------------------------
    def test_teacher_permissions_and_cross_teacher_blocking(self):
        manage_url = reverse('assessments:manage_quizzes')
        self.assertRedirects(
            self.client.get(manage_url),
            f"{reverse('accounts_app:login')}?next={manage_url}",
        )

        self.client.force_login(self.student)
        self.assertEqual(self.client.get(manage_url).status_code, 403)
        self.assertEqual(self.client.get(reverse('assessments:quiz_create')).status_code, 403)

        self.client.force_login(self.other_teacher)
        self.assertEqual(
            self.client.get(reverse('assessments:quiz_edit', args=[self.quiz.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('assessments:manage_questions', args=[self.quiz.pk])).status_code,
            403,
        )

        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(reverse('assessments:manage_questions', args=[self.quiz.pk])).status_code,
            200,
        )

    def test_teacher_crud_quiz_questions_and_total_marks_consistency(self):
        self.client.force_login(self.teacher)

        # Create quiz
        resp = self.client.post(reverse('assessments:quiz_create'), {
            'title': 'اختبار خطة العمل',
            'course': self.course.pk,
            'lesson': self.lesson.pk,
            'description': 'وصف الاختبار.',
            'total_marks': 10,
            'pass_mark': 50,
            'time_limit_minutes': 20,
            'allow_retake': True,
            'max_attempts': 2,
            'is_active': True,
        })
        new_quiz = Quiz.objects.get(title='اختبار خطة العمل')
        self.assertRedirects(resp, reverse('assessments:manage_questions', args=[new_quiz.pk]))

        # Add MCQ question (4 points)
        self.client.post(reverse('assessments:question_create', args=[new_quiz.pk]), {
            'question_type': Question.QuestionType.MULTIPLE_CHOICE,
            'order': 1,
            'points': 4,
            'question_text': 'اختر الإجابة الصحيحة',
            'choice_1': 'خيار صحيح',
            'choice_2': 'خيار خاطئ',
            'choice_3': '',
            'choice_4': '',
            'correct_choice': '1',
        })
        self.assertEqual(new_quiz.get_questions_total_points(), 4)

        # Attempt to add question exceeding total_marks (7 + 4 = 11 > 10) -> rejected
        over_resp = self.client.post(reverse('assessments:question_create', args=[new_quiz.pk]), {
            'question_type': Question.QuestionType.TRUE_FALSE,
            'order': 2,
            'points': 7,
            'question_text': 'سؤال يتجاوز الدرجة النهائية',
            'true_false_answer': 'true',
        })
        self.assertEqual(over_resp.status_code, 200)
        self.assertContains(over_resp, 'يتجاوز الدرجة النهائية للاختبار')
        self.assertEqual(new_quiz.questions.count(), 1)

        # Add valid True/False (3 points) + Essay (3 points) -> total = 10
        self.client.post(reverse('assessments:question_create', args=[new_quiz.pk]), {
            'question_type': Question.QuestionType.TRUE_FALSE,
            'order': 2,
            'points': 3,
            'question_text': 'خطة العمل تحدد الموارد.',
            'true_false_answer': 'true',
        })
        self.client.post(reverse('assessments:question_create', args=[new_quiz.pk]), {
            'question_type': Question.QuestionType.ESSAY,
            'order': 3,
            'points': 3,
            'question_text': 'اذكر أهم عناصر خطة العمل.',
        })
        self.assertEqual(new_quiz.get_questions_total_points(), 10)
        self.assertTrue(new_quiz.is_marks_balanced())

        # Cannot reduce quiz total_marks below 10
        edit_bad = self.client.post(reverse('assessments:quiz_edit', args=[new_quiz.pk]), {
            'title': 'اختبار خطة العمل',
            'course': self.course.pk,
            'lesson': self.lesson.pk,
            'description': 'وصف.',
            'total_marks': 5,
            'pass_mark': 50,
            'time_limit_minutes': 20,
            'allow_retake': False,
            'max_attempts': 1,
            'is_active': True,
        })
        self.assertEqual(edit_bad.status_code, 200)
        new_quiz.refresh_from_db()
        self.assertEqual(new_quiz.total_marks, 10)

        # Toggle publish
        self.client.post(reverse('assessments:quiz_toggle_publish', args=[new_quiz.pk]))
        new_quiz.refresh_from_db()
        self.assertFalse(new_quiz.is_active)

        # Delete quiz
        self.client.post(reverse('assessments:quiz_delete', args=[new_quiz.pk]))
        self.assertFalse(Quiz.objects.filter(pk=new_quiz.pk).exists())

    # ------------------------------------------------------------------
    # 2. Validation Integrity & Legacy short_answer Compatibility
    # ------------------------------------------------------------------
    def test_student_answer_validates_choice_and_question_membership(self):
        other_quiz = Quiz.objects.create(
            course=self.course,
            created_by=self.teacher,
            title='اختبار آخر',
            total_marks=10,
        )
        other_question = Question.objects.create(
            quiz=other_quiz,
            question_text='سؤال من اختبار آخر',
            question_type=Question.QuestionType.MULTIPLE_CHOICE,
            points=2,
        )
        other_choice = Choice.objects.create(question=other_question, choice_text='خيار غريب', is_correct=True)

        attempt = QuizAttempt.objects.create(quiz=self.quiz, student=self.student, attempt_number=1)

        # Question from another quiz -> ValidationError
        with self.assertRaises(ValidationError):
            StudentAnswer.objects.create(attempt=attempt, question=other_question)

        # Choice from another question -> ValidationError
        with self.assertRaises(ValidationError):
            StudentAnswer.objects.create(
                attempt=attempt,
                question=self.q_mcq,
                selected_choice=other_choice,
            )

    def test_legacy_short_answer_and_essay_both_supported_for_manual_grading(self):
        legacy_quiz = Quiz.objects.create(
            course=self.course,
            created_by=self.teacher,
            title='اختبار متوافق مع short_answer',
            total_marks=5,
            pass_mark=60,
            is_active=True,
        )
        q_short = Question.objects.create(
            quiz=legacy_quiz,
            question_text='عرّف نقطة التعادل بإيجاز.',
            question_type=Question.QuestionType.SHORT_ANSWER,
            order=1,
            points=5,
        )
        self.assertTrue(q_short.is_manual_graded)

        self.client.force_login(self.student)
        self.client.post(reverse('assessments:start_quiz', args=[legacy_quiz.pk]))
        attempt = QuizAttempt.objects.get(quiz=legacy_quiz, student=self.student)
        self.client.post(reverse('assessments:take_quiz', args=[attempt.pk]), {
            'current_index': 1,
            'question_id': q_short.pk,
            'text_answer': 'النقطة التي تتساوى عندها الإيرادات مع التكاليف.',
            'action': 'submit',
        })
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, QuizAttempt.Status.PENDING_REVIEW)

        # Teacher grades short_answer
        ans = attempt.answers.get(question=q_short)
        self.client.force_login(self.teacher)
        self.client.post(reverse('assessments:grade_attempt', args=[legacy_quiz.pk, attempt.pk]), {
            f'points_{ans.pk}': '4',
            f'comment_{ans.pk}': 'تعريف دقيق.',
            'teacher_feedback': 'أحسنت!',
        })
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, QuizAttempt.Status.GRADED)
        self.assertEqual(attempt.score, Decimal('4.00'))
        self.assertEqual(attempt.percentage, Decimal('80.00'))
        self.assertTrue(attempt.passed)

    # ------------------------------------------------------------------
    # 3. Student Taking Flow, Security, Auto/Manual Grading & Timer
    # ------------------------------------------------------------------
    def test_student_taking_flow_auto_and_manual_grading_and_lock_after_submit(self):
        self.client.force_login(self.student)

        # Start quiz
        start_resp = self.client.post(reverse('assessments:start_quiz', args=[self.quiz.pk]))
        attempt = QuizAttempt.objects.get(quiz=self.quiz, student=self.student)
        take_url = reverse('assessments:take_quiz', args=[attempt.pk])
        result_url = reverse('assessments:quiz_result', args=[attempt.pk])
        self.assertRedirects(start_resp, take_url)

        # Before submission: result page redirects back & take_quiz does not leak correct answer flags
        self.assertRedirects(self.client.get(result_url), take_url)
        take_page = self.client.get(take_url)
        self.assertEqual(take_page.status_code, 200)
        self.assertNotContains(take_page, 'الإجابة الصحيحة:')

        # Answer Q1 (MCQ, correct) -> next
        self.client.post(take_url, {
            'current_index': 1,
            'question_id': self.q_mcq.pk,
            'selected_choice': self.c1.pk,
            'action': 'next',
        })
        # Answer Q2 (True/False, correct) -> next
        self.client.post(f'{take_url}?q=2', {
            'current_index': 2,
            'question_id': self.q_tf.pk,
            'boolean_answer': 'true',
            'action': 'next',
        })
        # Answer Q3 (Essay) -> submit
        submit_resp = self.client.post(f'{take_url}?q=3', {
            'current_index': 3,
            'question_id': self.q_essay.pk,
            'text_answer': 'مشروع متجر إلكتروني للمنتجات الحرفية.',
            'action': 'submit',
        })
        self.assertRedirects(submit_resp, result_url)

        attempt.refresh_from_db()
        self.assertTrue(attempt.is_submitted)
        self.assertEqual(attempt.status, QuizAttempt.Status.PENDING_REVIEW)
        self.assertEqual(attempt.max_score, Decimal('10.00'))
        # Auto-graded MCQ (3) + T/F (2) = 5.00 before manual grading
        self.assertEqual(attempt.score, Decimal('5.00'))

        # Cannot modify answers after submission via POST or Model
        self.client.post(take_url, {
            'current_index': 1,
            'question_id': self.q_mcq.pk,
            'selected_choice': self.c2.pk,
            'action': 'next',
        })
        ans_mcq = attempt.answers.get(question=self.q_mcq)
        self.assertEqual(ans_mcq.selected_choice_id, self.c1.pk)

        with self.assertRaises(ValidationError):
            ans_mcq.selected_choice = self.c2
            ans_mcq.save()

        # Cannot retake when allow_retake=False
        self.assertFalse(self.quiz.can_user_start_new_attempt(self.student))
        retake_resp = self.client.post(reverse('assessments:start_quiz', args=[self.quiz.pk]))
        self.assertRedirects(retake_resp, reverse('assessments:quiz_detail', args=[self.quiz.pk]))
        self.assertEqual(QuizAttempt.objects.filter(quiz=self.quiz, student=self.student).count(), 1)

        # Teacher grades essay (4/5 -> total 9/10 = 90%)
        ans_essay = attempt.answers.get(question=self.q_essay)
        self.client.force_login(self.teacher)
        grade_resp = self.client.post(
            reverse('assessments:grade_attempt', args=[self.quiz.pk, attempt.pk]),
            {
                f'points_{ans_essay.pk}': '4',
                f'comment_{ans_essay.pk}': 'فكرة ممتازة وواضحة.',
                'teacher_feedback': 'أداء رائع في الاختبار.',
            },
        )
        self.assertRedirects(grade_resp, reverse('assessments:quiz_attempts_list', args=[self.quiz.pk]))

        attempt.refresh_from_db()
        self.assertEqual(attempt.status, QuizAttempt.Status.GRADED)
        self.assertEqual(attempt.score, Decimal('9.00'))
        self.assertEqual(attempt.percentage, Decimal('90.00'))
        self.assertTrue(attempt.passed)

        # Student sees final graded result and teacher feedback
        self.client.force_login(self.student)
        final_page = self.client.get(result_url)
        self.assertContains(final_page, '90%')
        self.assertContains(final_page, 'أداء رائع في الاختبار.')
        self.assertContains(final_page, 'فكرة ممتازة وواضحة.')
        self.assertContains(final_page, 'تقديم قيمة حقيقية وحل مشكلة')

    def test_server_side_timer_expiration_auto_submits_and_blocks_edits(self):
        self.client.force_login(self.student)
        self.client.post(reverse('assessments:start_quiz', args=[self.quiz.pk]))
        attempt = QuizAttempt.objects.get(quiz=self.quiz, student=self.student)
        take_url = reverse('assessments:take_quiz', args=[attempt.pk])

        # Backdate started_at past time_limit_minutes (15 min)
        QuizAttempt.objects.filter(pk=attempt.pk).update(
            started_at=timezone.now() - timedelta(minutes=20)
        )
        attempt.refresh_from_db()
        self.assertTrue(attempt.is_time_expired())
        self.assertEqual(attempt.get_remaining_seconds(), 0)

        # Attempting to submit a new answer after expiration auto-submits WITHOUT saving the late answer
        post_resp = self.client.post(take_url, {
            'current_index': 1,
            'question_id': self.q_mcq.pk,
            'selected_choice': self.c1.pk,
            'action': 'next',
        })
        self.assertRedirects(post_resp, reverse('assessments:quiz_result', args=[attempt.pk]))

        attempt.refresh_from_db()
        self.assertTrue(attempt.is_submitted)
        self.assertTrue(attempt.auto_submitted)
        ans_mcq = attempt.answers.get(question=self.q_mcq)
        self.assertIsNone(ans_mcq.selected_choice)
        self.assertEqual(attempt.score, Decimal('0.00'))

    def test_max_attempts_enforcement_when_allow_retake_enabled(self):
        retake_quiz = Quiz.objects.create(
            course=self.course,
            created_by=self.teacher,
            title='اختبار بمحاولتين',
            total_marks=2,
            pass_mark=50,
            allow_retake=True,
            max_attempts=2,
            is_active=True,
        )
        q = Question.objects.create(
            quiz=retake_quiz,
            question_text='سؤال صح أم خطأ',
            question_type=Question.QuestionType.TRUE_FALSE,
            points=2,
            correct_boolean=True,
        )

        self.client.force_login(self.student)
        for attempt_num in (1, 2):
            self.client.post(reverse('assessments:start_quiz', args=[retake_quiz.pk]))
            att = QuizAttempt.objects.get(quiz=retake_quiz, student=self.student, attempt_number=attempt_num)
            self.client.post(reverse('assessments:take_quiz', args=[att.pk]), {
                'current_index': 1,
                'question_id': q.pk,
                'boolean_answer': 'true',
                'action': 'submit',
            })

        # 3rd attempt blocked
        self.assertFalse(retake_quiz.can_user_start_new_attempt(self.student))
        self.client.post(reverse('assessments:start_quiz', args=[retake_quiz.pk]))
        self.assertEqual(QuizAttempt.objects.filter(quiz=retake_quiz, student=self.student).count(), 2)

    def test_trial_entrepreneurship_quiz_full_end_to_end_flow(self):
        """
        اختبار عملي متكامل يطابق اختبار ريادة الأعمال التجريبي:
        2 اختيار من متعدد (4 درجات) + 2 صح وخطأ (2 درجة) + 1 مقالي (4 درجات) = 10 درجات،
        نسبة النجاح 60%، المدة 15 دقيقة، إعادة المحاولة بحد أقصى 3 محاولات.
        """
        Course.objects.create(
            title='ريادة الأعمال من الفكرة إلى المشروع',
            description='الكورس الأساسي.',
            instructor=self.teacher,
            is_published=True,
        )
        call_command('seed_sample_quiz', stdout=StringIO())
        call_command('seed_sample_quiz', stdout=StringIO())  # تأكيد عدم التكرار

        trial_quiz = Quiz.objects.get(title='اختبار ريادة الأعمال التجريبي')
        self.assertEqual(trial_quiz.total_marks, 10)
        self.assertEqual(trial_quiz.pass_mark, 60)
        self.assertEqual(trial_quiz.time_limit_minutes, 15)
        self.assertTrue(trial_quiz.allow_retake)
        self.assertEqual(trial_quiz.max_attempts, 3)
        self.assertTrue(trial_quiz.is_active)
        self.assertTrue(trial_quiz.is_marks_balanced())
        self.assertEqual(trial_quiz.questions.count(), 5)

        questions = list(trial_quiz.questions.prefetch_related('choices').order_by('order'))
        q1, q2, q3, q4, q5 = questions

        # Student sees quiz in quiz_list and quiz_detail
        self.client.force_login(self.student)
        list_resp = self.client.get(reverse('assessments:quiz_list'))
        self.assertContains(list_resp, trial_quiz.title)
        detail_resp = self.client.get(reverse('assessments:quiz_detail', args=[trial_quiz.pk]))
        self.assertContains(detail_resp, 'حتى 3 محاولات')

        # Attempt 1: Start, check 15-min timer (~900s), answer & navigate (next/prev/jump), submit
        self.client.post(reverse('assessments:start_quiz', args=[trial_quiz.pk]))
        att1 = QuizAttempt.objects.get(quiz=trial_quiz, student=self.student, attempt_number=1)
        remaining = att1.get_remaining_seconds()
        self.assertIsNotNone(remaining)
        self.assertTrue(850 <= remaining <= 900)

        take_url = reverse('assessments:take_quiz', args=[att1.pk])
        # Q1 correct (2 pts) -> next
        self.client.post(take_url, {
            'current_index': 1,
            'question_id': q1.pk,
            'selected_choice': q1.choices.get(is_correct=True).pk,
            'action': 'next',
        })
        # Q2 wrong (0 pts) -> next
        self.client.post(f'{take_url}?q=2', {
            'current_index': 2,
            'question_id': q2.pk,
            'selected_choice': q2.choices.filter(is_correct=False).first().pk,
            'action': 'next',
        })
        # Q3 correct (1 pt) -> jump_5
        self.client.post(f'{take_url}?q=3', {
            'current_index': 3,
            'question_id': q3.pk,
            'boolean_answer': 'true',
            'action': 'jump_5',
        })
        # Jump back to Q4 via prev -> answer Q4 correct (1 pt) -> next to Q5
        self.client.post(f'{take_url}?q=5', {
            'current_index': 5,
            'question_id': q5.pk,
            'text_answer': 'مسودة أولية.',
            'action': 'prev',
        })
        self.client.post(f'{take_url}?q=4', {
            'current_index': 4,
            'question_id': q4.pk,
            'boolean_answer': 'false',
            'action': 'next',
        })
        # Q5 Essay -> final submit
        self.client.post(f'{take_url}?q=5', {
            'current_index': 5,
            'question_id': q5.pk,
            'text_answer': 'متجر منتجات رقمية لطلاب الجامعات عبر تسويق المحتوى.',
            'action': 'submit',
        })

        att1.refresh_from_db()
        self.assertEqual(att1.status, QuizAttempt.Status.PENDING_REVIEW)
        self.assertEqual(att1.score, Decimal('4.00'))  # 2 + 0 + 1 + 1 = 4 auto-graded
        self.assertEqual(att1.max_score, Decimal('10.00'))

        # Teacher grades Q5 with 3/4 -> total 7/10 = 70% (>= 60% pass)
        ans_q5 = att1.answers.get(question=q5)
        self.client.force_login(self.teacher)
        self.client.post(reverse('assessments:grade_attempt', args=[trial_quiz.pk, att1.pk]), {
            f'points_{ans_q5.pk}': '3',
            f'comment_{ans_q5.pk}': 'إجابة منظمة وواضحة.',
            'teacher_feedback': 'أحسنت، نتيجة ممتازة.',
        })
        att1.refresh_from_db()
        self.assertEqual(att1.status, QuizAttempt.Status.GRADED)
        self.assertEqual(att1.score, Decimal('7.00'))
        self.assertEqual(att1.percentage, Decimal('70.00'))
        self.assertTrue(att1.passed)

        # Attempts 2 & 3 allowed, Attempt 4 blocked
        self.client.force_login(self.student)
        for num in (2, 3):
            self.client.post(reverse('assessments:start_quiz', args=[trial_quiz.pk]))
            att = QuizAttempt.objects.get(quiz=trial_quiz, student=self.student, attempt_number=num)
            self.client.post(reverse('assessments:take_quiz', args=[att.pk]), {
                'current_index': 1,
                'question_id': q1.pk,
                'selected_choice': q1.choices.get(is_correct=True).pk,
                'action': 'submit',
            })

        self.assertEqual(trial_quiz.get_remaining_attempts(self.student), 0)
        self.assertFalse(trial_quiz.can_user_start_new_attempt(self.student))
        self.client.post(reverse('assessments:start_quiz', args=[trial_quiz.pk]))
        self.assertEqual(QuizAttempt.objects.filter(quiz=trial_quiz, student=self.student).count(), 3)
