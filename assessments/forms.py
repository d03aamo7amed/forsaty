from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Sum

from learning.models import Course, Lesson

from .models import Choice, Question, Quiz


class QuizForm(forms.ModelForm):
    """نموذج إنشاء وتعديل الاختبار التقييمي للمعلم."""

    class Meta:
        model = Quiz
        fields = [
            'title',
            'course',
            'lesson',
            'description',
            'total_marks',
            'pass_mark',
            'time_limit_minutes',
            'allow_retake',
            'max_attempts',
            'is_active',
        ]
        labels = {
            'title': 'عنوان الاختبار',
            'course': 'الكورس المرتبط',
            'lesson': 'الدرس المرتبط (اختياري)',
            'description': 'وصف الاختبار وتعليماته',
            'total_marks': 'الدرجة النهائية للاختبار',
            'pass_mark': 'نسبة النجاح المطلوبة (%)',
            'time_limit_minutes': 'مدة الاختبار (بالدقائق)',
            'allow_retake': 'السماح للطالب بإعادة المحاولة',
            'max_attempts': 'الحد الأقصى لعدد المحاولات',
            'is_active': 'نشر الاختبار وإتاحته للطلاب',
        }
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'مثال: اختبار تقييمي على أساسيات ريادة الأعمال',
            }),
            'course': forms.Select(attrs={'class': 'form-select'}),
            'lesson': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'اكتب تعليمات الاختبار وما يغطيه من دروس ومهارات...',
            }),
            'total_marks': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 1,
            }),
            'pass_mark': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 0,
                'max': 100,
            }),
            'time_limit_minutes': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 0,
                'placeholder': '15 (أو 0 / فارغ لاختبار بدون وقت محدد)',
            }),
            'allow_retake': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'max_attempts': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': 0,
            }),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user is not None and not user.is_platform_admin:
            self.fields['course'].queryset = Course.objects.filter(instructor=user)
            self.fields['lesson'].queryset = Lesson.objects.select_related('course').filter(
                course__instructor=user
            )
        else:
            self.fields['course'].queryset = Course.objects.all()
            self.fields['lesson'].queryset = Lesson.objects.select_related('course').all()

        self.fields['course'].empty_label = 'اختبار عام (أو اختر كورساً)'
        self.fields['lesson'].empty_label = 'بدون ربط بدرس محدد'

    def clean_title(self):
        title = ' '.join(self.cleaned_data.get('title', '').split())
        if len(title) < 3:
            raise ValidationError('يرجى إدخال عنوان اختبار لا يقل عن 3 أحرف.')
        return title

    def clean(self):
        cleaned_data = super().clean()
        course = cleaned_data.get('course')
        lesson = cleaned_data.get('lesson')
        total_marks = cleaned_data.get('total_marks')
        pass_mark = cleaned_data.get('pass_mark')
        allow_retake = cleaned_data.get('allow_retake')
        max_attempts = cleaned_data.get('max_attempts')

        if lesson:
            if course and lesson.course_id != course.pk:
                self.add_error('lesson', 'الدرس المختار لا ينتمي إلى الكورس المحدد.')
            elif not course:
                cleaned_data['course'] = lesson.course

        if pass_mark is not None and (pass_mark < 0 or pass_mark > 100):
            self.add_error('pass_mark', 'نسبة النجاح يجب أن تكون بين 0 و 100.')

        if total_marks is not None and total_marks < 1:
            self.add_error('total_marks', 'الدرجة النهائية يجب أن تكون 1 على الأقل.')

        if self.instance and self.instance.pk and total_marks is not None:
            current_points = self.instance.get_questions_total_points()
            if total_marks < current_points:
                self.add_error(
                    'total_marks',
                    f'لا يمكن أن تقل الدرجة النهائية ({total_marks}) عن مجموع درجات الأسئلة الحالية ({current_points}).',
                )

        if not allow_retake:
            cleaned_data['max_attempts'] = 1
        elif max_attempts == 1:
            self.add_error(
                'max_attempts',
                'عند تفعيل إعادة المحاولة، حدد الحد الأقصى 2 فأكثر، أو 0 لمحاولات غير محدودة.',
            )

        return cleaned_data


class QuestionForm(forms.ModelForm):
    """نموذج موحد لإضافة وتعديل أسئلة الاختيار من متعدد، الصح والخطأ، والأسئلة المقالية."""

    TRUE_FALSE_CHOICES = (
        ('true', 'صح'),
        ('false', 'خطأ'),
    )
    CORRECT_OPTION_CHOICES = (
        ('1', 'الخيار الأول'),
        ('2', 'الخيار الثاني'),
        ('3', 'الخيار الثالث'),
        ('4', 'الخيار الرابع'),
    )

    true_false_answer = forms.ChoiceField(
        label='الإجابة الصحيحة (صح / خطأ)',
        choices=TRUE_FALSE_CHOICES,
        required=False,
        widget=forms.RadioSelect(attrs={'class': 'form-check-input'}),
    )

    choice_1 = forms.CharField(
        label='الخيار الأول',
        required=False,
        max_length=500,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'اكتب نص الخيار الأول'}),
    )
    choice_2 = forms.CharField(
        label='الخيار الثاني',
        required=False,
        max_length=500,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'اكتب نص الخيار الثاني'}),
    )
    choice_3 = forms.CharField(
        label='الخيار الثالث (اختياري)',
        required=False,
        max_length=500,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'اكتب نص الخيار الثالث (اختياري)'}),
    )
    choice_4 = forms.CharField(
        label='الخيار الرابع (اختياري)',
        required=False,
        max_length=500,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'اكتب نص الخيار الرابع (اختياري)'}),
    )
    correct_choice = forms.ChoiceField(
        label='تحديد الإجابة الصحيحة',
        choices=CORRECT_OPTION_CHOICES,
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = Question
        fields = ['question_text', 'explanation', 'question_type', 'order', 'points']
        labels = {
            'question_text': 'نص السؤال',
            'explanation': 'التغذية الراجعة والتفسير التعليمي',
            'question_type': 'نوع السؤال',
            'order': 'ترتيب السؤال',
            'points': 'درجة السؤال',
        }
        widgets = {
            'question_text': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'اكتب نص السؤال بوضوح...',
            }),
            'explanation': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'اشرح الإجابة أو المفهوم الصحيح ليظهر للطالب بعد تسليم الاختبار.'}),
            'question_type': forms.Select(attrs={'class': 'form-select', 'id': 'id_question_type'}),
            'order': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'points': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
        }

    def __init__(self, *args, quiz=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.quiz = quiz or getattr(self.instance, 'quiz', None)

        if self.instance and self.instance.pk:
            if self.instance.question_type == Question.QuestionType.TRUE_FALSE:
                if self.instance.correct_boolean is True:
                    self.fields['true_false_answer'].initial = 'true'
                elif self.instance.correct_boolean is False:
                    self.fields['true_false_answer'].initial = 'false'
            elif self.instance.question_type == Question.QuestionType.MULTIPLE_CHOICE:
                existing_choices = list(self.instance.choices.order_by('order', 'id')[:4])
                for idx, choice in enumerate(existing_choices, start=1):
                    self.fields[f'choice_{idx}'].initial = choice.choice_text
                    if choice.is_correct:
                        self.fields['correct_choice'].initial = str(idx)

    def clean(self):
        cleaned_data = super().clean()
        question_type = cleaned_data.get('question_type')
        points = cleaned_data.get('points')

        if points is not None and points < 1:
            self.add_error('points', 'درجة السؤال يجب أن تكون 1 على الأقل.')

        if self.quiz and points is not None:
            exclude_pk = self.instance.pk if self.instance else None
            other_points = (
                self.quiz.questions.exclude(pk=exclude_pk).aggregate(total=Sum('points'))['total'] or 0
            )
            new_total = other_points + points
            if new_total > self.quiz.total_marks:
                self.add_error(
                    'points',
                    f'مجموع درجات الأسئلة ({new_total}) يتجاوز الدرجة النهائية للاختبار ({self.quiz.total_marks}).',
                )

        if question_type == Question.QuestionType.MULTIPLE_CHOICE:
            choices_texts = [
                (cleaned_data.get(f'choice_{i}') or '').strip()
                for i in range(1, 5)
            ]
            non_empty = [(i + 1, txt) for i, txt in enumerate(choices_texts) if txt]
            if len(non_empty) < 2:
                raise ValidationError('أسئلة الاختيار من متعدد تتطلب كتابة خيارين على الأقل.')

            correct_idx_str = cleaned_data.get('correct_choice')
            if not correct_idx_str:
                self.add_error('correct_choice', 'يرجى تحديد الخيار الصحيح.')
            else:
                correct_idx = int(correct_idx_str)
                if not choices_texts[correct_idx - 1]:
                    self.add_error('correct_choice', 'الخيار المحدد كإجابة صحيحة فارغ. يرجى كتابة نصه أولاً.')

        elif question_type == Question.QuestionType.TRUE_FALSE:
            tf_ans = cleaned_data.get('true_false_answer')
            if tf_ans not in {'true', 'false'}:
                self.add_error('true_false_answer', 'يرجى تحديد الإجابة الصحيحة (صح أم خطأ).')

        return cleaned_data

    def save(self, commit=True):
        question = super().save(commit=False)
        if self.quiz:
            question.quiz = self.quiz

        question_type = self.cleaned_data['question_type']
        if question_type == Question.QuestionType.TRUE_FALSE:
            question.correct_boolean = self.cleaned_data['true_false_answer'] == 'true'
        else:
            question.correct_boolean = None

        if commit:
            question.save()
            if question_type == Question.QuestionType.MULTIPLE_CHOICE:
                question.choices.all().delete()
                correct_idx = int(self.cleaned_data['correct_choice'])
                order_counter = 1
                for i in range(1, 5):
                    text = (self.cleaned_data.get(f'choice_{i}') or '').strip()
                    if text:
                        Choice.objects.create(
                            question=question,
                            choice_text=text,
                            is_correct=(i == correct_idx),
                            order=order_counter,
                        )
                        order_counter += 1
            else:
                question.choices.all().delete()

        return question
