from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("learning", "0002_course_learning_objectives_course_level_and_more")]
    operations = [
        migrations.AddField(model_name="lesson", name="learning_objectives", field=models.TextField(blank=True, verbose_name="الأهداف السلوكية للدرس", help_text="اكتب أهدافًا قابلة للملاحظة والقياس، هدفًا في كل سطر")),
        migrations.AddField(model_name="lesson", name="prior_knowledge", field=models.TextField(blank=True, verbose_name="الربط بالخبرات السابقة")),
        migrations.AddField(model_name="lesson", name="practical_activity", field=models.TextField(blank=True, verbose_name="نشاط تطبيقي")),
        migrations.AddField(model_name="lesson", name="reflection_question", field=models.TextField(blank=True, verbose_name="سؤال للتفكير والتأمل")),
        migrations.AddField(model_name="lesson", name="estimated_minutes", field=models.PositiveSmallIntegerField(default=15, verbose_name="الزمن المتوقع بالدقائق")),
    ]
