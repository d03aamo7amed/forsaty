from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("assessments", "0002_alter_question_options_question_correct_boolean_and_more")]
    operations = [migrations.AddField(model_name="question", name="explanation", field=models.TextField(blank=True, help_text="تظهر للمتعلم بعد تسليم الاختبار لتوضيح سبب صحة الإجابة أو المفهوم المرتبط بها.", verbose_name="التغذية الراجعة والتفسير التعليمي"))]
