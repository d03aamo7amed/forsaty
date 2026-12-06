# منصة فرصتي | Forsaty Platform 🚀
### المنصة التعليمية الإلكترونية لريادة الأعمال وإدارة المشروعات الصغيرة

---

## 📌 نبذة عن المشروع
**فرصتي (Forsaty)** هي منصة تعليمية إلكترونية متكاملة باللغة العربية، تهدف إلى تأهيل وتدريب رواد الأعمال وأصحاب المشروعات الصغيرة والناشئة. توفر المنصة مسارات تدريبية تفاعلية، اختبارات تقييمية، أنشطة وتكليفات عملية تحاكي متطلبات السوق، ومنتدى تفاعلي لتبادل الخبرات والاستشارات الريادية.

تم بناء وتأسيس المشروع بالاعتماد على إطار العمل **Django** وفق أفضل الممارسات الهندسية والمعمارية (Modular Architecture)، بما يتيح لفريق العمل البرمجي العمل المشترك بشكل متوازي ومستقل دون حدوث أي تعارضات (Merge Conflicts).

---

## 🛠 التقنيات المستخدمة (Tech Stack)
* **Backend Framework:** Django 6.1 (Python 3.10+)
* **Database:** SQLite (بيئة التطوير الحالية، قابلة للتحويل إلى PostgreSQL مستقبلاً)
* **Frontend:** Django Templates, HTML5, Bootstrap 5 (RTL Edition), Font Awesome 6
* **Typography:** خطوط عربية احترافية (Cairo & Tajawal)
* **Media & Static Handling:** Django Staticfiles & Pillow

---

## 📁 هيكل المشروع العام (Project Architecture)

```text
forsaty/
├── accounts_app/       # تطبيق إدارة الحسابات ونموذج المستخدم المخصص (Custom User Model)
├── assessments/        # تطبيق الاختبارات والتقييمات (Quizzes & Questions)
├── assignments/        # تطبيق الأنشطة والتكليفات العملية (Assignments & Submissions)
├── core/               # الأساس المشترك والصفحة الرئيسية التمهيدية
├── dashboard/          # تطبيق لوحات تحكم الطلاب والمعلمين والإدارة
├── forum/              # تطبيق منتدى المناقشات ومجتمع رواد الأعمال (Topics & Replies)
├── learning/           # تطبيق الكورسات والدروس ومتابعة الإنجاز (Courses & Lessons)
├── forsaty/            # مجلد إعدادات المشروع الرئيسي (settings, urls, wsgi, asgi)
├── media/              # ملفات الميديا وصور الغلاف والمرفقات المرفوعة
├── static/             # الملفات الثابتة المشتركة (CSS, JS, Fonts, Images)
├── templates/          # القوالب المشتركة وقالب الأساس (base.html)
├── manage.py           # أداة التحكم والتشغيل الأساسية لدجانجو
├── requirements.txt    # قائمة الحزم والمكتبات المطلوبة
├── .gitignore          # استثناء الملفات المؤقتة وقاعدة البيانات من Git
├── README.md           # الدليل الترحيبي والتعريفي بالمشروع
└── TEAM_GUIDE.md       # دليل العمل الجماعي وتوزيع المهام بين أعضاء الفريق
```

---

## ⚙️ خطوات التثبيت والتشغيل المحلي (Setup & Run)

### 1. استنساخ المستودع (Clone Repository)
```bash
git clone <repository-url>
cd forsaty
```

### 2. إنشاء وتفعيل البيئة الافتراضية (Virtual Environment)
* **في نظام Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```
* **في أنظمة Linux / macOS:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. تثبيت المكتبات المطلوبة
```bash
pip install -r requirements.txt
```

### 4. تطبيق ترحيل قاعدة البيانات (Migrations)
```bash
python manage.py migrate
```

### 5. تشغيل السيرفر المحلي (Run Server)
```bash
python manage.py runserver
```

افتح المتصفح على الرابط:
👉 **http://127.0.0.1:8000/**

---

## 🔑 حسابات التجربة

يُنشئ الأمر `complete_forsaty_content` حسابين تجريبيين عند عدم وجودهما: `student_demo` و`admin_demo`. بياناتهما موضحة في `USER_GUIDE_AR.md`. هذه حسابات محلية للتقييم فقط، ويجب تغيير كلمات المرور قبل أي نشر عام.

## 👥 دليل الفريق وقواعد العمل المشترك
لجميع أعضاء فريق العمل، يُرجى قراءة ملف **[TEAM_GUIDE.md](TEAM_GUIDE.md)** قبل البدء في كتابة الأكواد، حيث يحتوي على:
* توزيع التطبيقات والملفات المحددة لكل مطور.
* طريقة إنشاء الفروع (`Branches`) والتسميات القياسية.
* خطوات رفع التعديلات وعمل Pull Requests بشكل احترافي.


## 📗 دليل استخدام المنصة

لشرح استخدام المنصة للطالب والمعلم والإدارة، راجع ملف [دليل استخدام فرصتي](USER_GUIDE_AR.md).


## مراجعة معايير التقييم

راجع الملف `EVALUATION_REVIEW_AR.md` لمعرفة الوظائف التي يدعمها المشروع والاختبارات اليدوية المطلوبة قبل النشر والتسليم.

## النشر على استضافة

راجع `DEPLOYMENT_GUIDE_AR.md` قبل إعداد خدمة الويب وقاعدة PostgreSQL وتخزين ملفات الوسائط.
