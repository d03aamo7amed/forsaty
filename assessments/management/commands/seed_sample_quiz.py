from django.core.management.base import BaseCommand
from django.db import transaction

from assessments.models import Choice, Question, Quiz
from learning.models import Course


QUIZ_TITLE = 'اختبار ريادة الأعمال التجريبي'
COURSE_TITLE = 'ريادة الأعمال من الفكرة إلى المشروع'

QUIZ_DEFAULTS = {
    'description': (
        'اختبار تجريبي شامل مرتبط بكورس ريادة الأعمال من الفكرة إلى المشروع، '
        'يغطي مفاهيم ريادة الأعمال، اختيار الفكرة، دراسة الجمهور، التكاليف والأرباح، والتسويق الإلكتروني.'
    ),
    'total_marks': 10,
    'pass_mark': 60,
    'time_limit_minutes': 15,
    'allow_retake': True,
    'max_attempts': 3,
    'is_active': True,
}

QUESTIONS_DATA = [
    {
        'order': 1,
        'question_type': Question.QuestionType.MULTIPLE_CHOICE,
        'points': 2,
        'question_text': 'ما المقصود بريادة الأعمال في عالم المشروعات؟',
        'choices': [
            ('الابتكار وتأسيس مشروع يقدم قيمة حقيقية للسوق مع تحمّل مدروس للمخاطر', True),
            ('الانتظار للحصول على وظيفة حكومية تقليدية دون مبادرة', False),
            ('تقليد أي مشروع قائم دون دراسة احتياجات العملاء', False),
            ('التركيز على زيادة المصروفات التشغيلية قبل تحقيق المبيعات', False),
        ],
    },
    {
        'order': 2,
        'question_type': Question.QuestionType.MULTIPLE_CHOICE,
        'points': 2,
        'question_text': 'ما الخطوة الأهم للتحقق من جدوى فكرة المشروع قبل إنفاق كامل رأس المال؟',
        'choices': [
            ('عرض الفكرة الأولية على عينة من العملاء المستهدفين وجمع ملاحظاتهم', True),
            ('استئجار أكبر مقر إداري ممكن قبل دراسة السوق', False),
            ('تجاهل المنافسين وعدم مقارنة الأسعار', False),
            ('إطلاق حملة إعلانية ضخمة قبل تجهيز المنتج أو الخدمة', False),
        ],
    },
    {
        'order': 3,
        'question_type': Question.QuestionType.TRUE_FALSE,
        'points': 1,
        'question_text': 'تساعد نقطة التعادل (Break-even Point) رائد الأعمال على معرفة حجم المبيعات الذي تتساوى عنده الإيرادات مع إجمالي التكاليف.',
        'correct_boolean': True,
    },
    {
        'order': 4,
        'question_type': Question.QuestionType.TRUE_FALSE,
        'points': 1,
        'question_text': 'لا يحتاج التسويق الإلكتروني للمشروعات الصغيرة إلى تحديد الجمهور المستهدف طالما أن الإعلان منشور للجميع.',
        'correct_boolean': False,
    },
    {
        'order': 5,
        'question_type': Question.QuestionType.ESSAY,
        'points': 4,
        'question_text': (
            'اختر فكرة مشروع صغير مقترحة، ثم وضّح باختصار: '
            '(1) المشكلة التي يحلها المشروع، (2) الفئة المستهدفة، '
            'و(3) قناة التسويق الإلكتروني الأنسب للوصول إليهم.'
        ),
    },
]


class Command(BaseCommand):
    help = 'إنشاء اختبار ريادة الأعمال التجريبي المرتبط بكورس ريادة الأعمال من الفكرة إلى المشروع بشكل آمن دون حذف البيانات.'

    def handle(self, *args, **options):
        course = Course.objects.filter(title=COURSE_TITLE).first()
        if course is None:
            self.stderr.write(self.style.ERROR(f'لم يتم العثور على الكورس "{COURSE_TITLE}".'))
            return

        with transaction.atomic():
            quiz = Quiz.objects.filter(title=QUIZ_TITLE, course=course).first()
            if quiz is None:
                quiz = Quiz(
                    course=course,
                    lesson=None,
                    created_by=course.instructor,
                    title=QUIZ_TITLE,
                    **QUIZ_DEFAULTS,
                )
                quiz.full_clean()
                quiz.save()
                quiz_action = 'تم إنشاء الاختبار'
            else:
                quiz_action = 'الاختبار موجود مسبقاً'

            added_questions = 0
            for q_info in QUESTIONS_DATA:
                question = Question.objects.filter(quiz=quiz, order=q_info['order']).first()
                if question is not None:
                    continue

                question = Question(
                    quiz=quiz,
                    question_text=q_info['question_text'],
                    question_type=q_info['question_type'],
                    order=q_info['order'],
                    points=q_info['points'],
                    correct_boolean=q_info.get('correct_boolean'),
                )
                question.full_clean()
                question.save()

                if q_info['question_type'] == Question.QuestionType.MULTIPLE_CHOICE:
                    for idx, (choice_text, is_correct) in enumerate(q_info['choices'], start=1):
                        Choice.objects.create(
                            question=question,
                            choice_text=choice_text,
                            is_correct=is_correct,
                            order=idx,
                        )
                added_questions += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'{quiz_action}: "{quiz.title}" (ID={quiz.pk}) | '
                f'الأسئلة المضافة: {added_questions} | إجمالي الأسئلة: {quiz.questions.count()} | '
                f'مجموع الدرجات: {quiz.get_questions_total_points()}/{quiz.total_marks}'
            )
        )
