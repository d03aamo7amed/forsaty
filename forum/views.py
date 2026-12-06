from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts_app.models import User
from accounts_app.permissions import render_forbidden
from learning.models import Course

from .forms import ForumReplyForm, ForumTopicForm
from .models import ForumReply, ForumTopic


def _can_moderate_topic(user, topic):
    """التحقق من صلاحية التثبيت/الإغلاق/الإشراف على الموضوع."""
    if not user or not user.is_authenticated:
        return False
    if user.is_platform_admin:
        return True
    if user.is_teacher:
        return topic.course_id is None or topic.course.instructor_id == user.id
    return False


def _can_edit_topic(user, topic):
    """التحقق من صلاحية تعديل الموضوع (صاحب الموضوع أو المسؤول)."""
    if not user or not user.is_authenticated:
        return False
    return topic.creator_id == user.id or user.is_platform_admin


def _can_delete_topic(user, topic):
    """التحقق من صلاحية حذف الموضوع (صاحب الموضوع أو المشرف/المسؤول)."""
    if not user or not user.is_authenticated:
        return False
    return topic.creator_id == user.id or _can_moderate_topic(user, topic)


def _can_edit_reply(user, reply):
    """التحقق من صلاحية تعديل الرد (صاحب الرد أو المسؤول)."""
    if not user or not user.is_authenticated:
        return False
    return reply.author_id == user.id or user.is_platform_admin


def _can_delete_reply(user, reply):
    """التحقق من صلاحية حذف الرد (صاحب الرد أو المشرف/المسؤول)."""
    if not user or not user.is_authenticated:
        return False
    return reply.author_id == user.id or _can_moderate_topic(user, reply.topic)


def topic_list(request):
    """عرض مواضيع منتدى النقاش مع البحث والتصفية والإحصائيات."""
    query = request.GET.get('q', '').strip()
    course_filter = request.GET.get('course', '').strip()
    status_filter = request.GET.get('status', '').strip()

    topics_qs = (
        ForumTopic.objects.select_related('creator', 'course', 'course__instructor')
        .annotate(
            replies_count=Count('replies', distinct=True),
            last_reply_at=Max('replies__created_at'),
        )
        .order_by('-is_pinned', '-created_at')
    )

    if query:
        topics_qs = topics_qs.filter(
            Q(title__icontains=query)
            | Q(content__icontains=query)
            | Q(creator__first_name__icontains=query)
            | Q(creator__last_name__icontains=query)
            | Q(creator__username__icontains=query)
            | Q(course__title__icontains=query)
        )

    if course_filter == 'general':
        topics_qs = topics_qs.filter(course__isnull=True)
    elif course_filter.isdigit():
        topics_qs = topics_qs.filter(course_id=int(course_filter))

    if status_filter == 'open':
        topics_qs = topics_qs.filter(is_closed=False)
    elif status_filter == 'closed':
        topics_qs = topics_qs.filter(is_closed=True)
    elif status_filter == 'pinned':
        topics_qs = topics_qs.filter(is_pinned=True)
    elif status_filter == 'mine' and request.user.is_authenticated:
        topics_qs = topics_qs.filter(creator=request.user)

    paginator = Paginator(topics_qs, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    stats = {
        'total_topics': ForumTopic.objects.count(),
        'open_topics': ForumTopic.objects.filter(is_closed=False).count(),
        'pinned_topics': ForumTopic.objects.filter(is_pinned=True).count(),
        'total_replies': ForumReply.objects.count(),
    }
    courses_for_filter = Course.objects.filter(is_published=True).order_by('title')

    context = {
        'page_obj': page_obj,
        'topics': page_obj.object_list,
        'stats': stats,
        'query': query,
        'course_filter': course_filter,
        'status_filter': status_filter,
        'courses_for_filter': courses_for_filter,
    }
    return render(request, 'forum/topic_list.html', context)


def topic_detail(request, pk):
    """عرض تفاصيل موضوع النقاش والردود وإمكانية إضافة رد."""
    topic = get_object_or_404(
        ForumTopic.objects.select_related('creator', 'course', 'course__instructor'),
        pk=pk,
    )
    replies_qs = topic.replies.select_related('author').order_by('created_at', 'id')
    replies = []
    for rep in replies_qs:
        replies.append({
            'obj': rep,
            'can_edit': _can_edit_reply(request.user, rep) and (
                not topic.is_closed or request.user.is_platform_admin
            ),
            'can_delete': _can_delete_reply(request.user, rep),
        })

    reply_form = ForumReplyForm()
    can_moderate = _can_moderate_topic(request.user, topic)
    can_edit = _can_edit_topic(request.user, topic)
    can_delete = _can_delete_topic(request.user, topic)

    context = {
        'topic': topic,
        'replies': replies,
        'replies_count': len(replies),
        'reply_form': reply_form,
        'can_moderate': can_moderate,
        'can_edit': can_edit,
        'can_delete': can_delete,
    }
    return render(request, 'forum/topic_detail.html', context)


@login_required
def topic_create(request):
    """إنشاء موضوع نقاش جديد."""
    initial = {}
    course_param = request.GET.get('course', '').strip()
    if course_param.isdigit():
        initial['course'] = int(course_param)

    if request.method == 'POST':
        form = ForumTopicForm(request.POST, user=request.user)
        if form.is_valid():
            topic = form.save(commit=False)
            topic.creator = request.user
            topic.save()
            messages.success(request, f'تم نشر موضوع النقاش "{topic.title}" بنجاح.')
            return redirect('forum:topic_detail', pk=topic.pk)
        messages.error(request, 'تعذر نشر الموضوع. يرجى مراجعة الأخطاء أدناه.')
    else:
        form = ForumTopicForm(user=request.user, initial=initial)

    return render(request, 'forum/topic_form.html', {'form': form, 'is_edit': False})


@login_required
def topic_edit(request, pk):
    """تعديل موضوع نقاش قائم."""
    topic = get_object_or_404(ForumTopic.objects.select_related('course'), pk=pk)
    if not _can_edit_topic(request.user, topic):
        return render_forbidden(request, (User.Role.ADMIN,))

    if request.method == 'POST':
        form = ForumTopicForm(request.POST, instance=topic, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f'تم تحديث موضوع النقاش "{topic.title}" بنجاح.')
            return redirect('forum:topic_detail', pk=topic.pk)
        messages.error(request, 'تعذر تحديث الموضوع. يرجى تصحيح الأخطاء أدناه.')
    else:
        form = ForumTopicForm(instance=topic, user=request.user)

    return render(request, 'forum/topic_form.html', {'form': form, 'topic': topic, 'is_edit': True})


@login_required
def topic_delete(request, pk):
    """حذف موضوع نقاش مع صفحة تأكيد."""
    topic = get_object_or_404(ForumTopic.objects.select_related('course'), pk=pk)
    if not _can_delete_topic(request.user, topic):
        return render_forbidden(request, (User.Role.TEACHER, User.Role.ADMIN))

    if request.method == 'POST':
        title = topic.title
        topic.delete()
        messages.success(request, f'تم حذف موضوع النقاش "{title}" وجميع ردوده بنجاح.')
        return redirect('forum:topic_list')

    return render(request, 'forum/topic_confirm_delete.html', {'topic': topic})


@login_required
@require_POST
def topic_toggle_pin(request, pk):
    """تثبيت أو إلغاء تثبيت موضوع نقاش."""
    topic = get_object_or_404(ForumTopic.objects.select_related('course'), pk=pk)
    if not _can_moderate_topic(request.user, topic):
        return render_forbidden(request, (User.Role.TEACHER, User.Role.ADMIN))

    topic.is_pinned = not topic.is_pinned
    topic.save(update_fields=['is_pinned', 'updated_at'])
    if topic.is_pinned:
        messages.success(request, f'تم تثبيت الموضوع "{topic.title}" في أعلى المنتدى.')
    else:
        messages.info(request, f'تم إلغاء تثبيت الموضوع "{topic.title}".')
    return redirect('forum:topic_detail', pk=topic.pk)


@login_required
@require_POST
def topic_toggle_close(request, pk):
    """إغلاق أو إعادة فتح موضوع نقاش."""
    topic = get_object_or_404(ForumTopic.objects.select_related('course'), pk=pk)
    if not _can_moderate_topic(request.user, topic):
        return render_forbidden(request, (User.Role.TEACHER, User.Role.ADMIN))

    topic.is_closed = not topic.is_closed
    topic.save(update_fields=['is_closed', 'updated_at'])
    if topic.is_closed:
        messages.warning(request, f'تم إغلاق النقاش في الموضوع "{topic.title}".')
    else:
        messages.success(request, f'تمت إعادة فتح النقاش في الموضوع "{topic.title}".')
    return redirect('forum:topic_detail', pk=topic.pk)


@login_required
@require_POST
def reply_create(request, pk):
    """إضافة رد جديد على موضوع نقاش مفتوح."""
    topic = get_object_or_404(ForumTopic.objects.select_related('course'), pk=pk)
    if topic.is_closed:
        messages.error(request, 'هذا النقاش مغلق حالياً ولا يمكن إضافة ردود جديدة.')
        return redirect('forum:topic_detail', pk=topic.pk)

    form = ForumReplyForm(request.POST)
    if form.is_valid():
        reply = form.save(commit=False)
        reply.topic = topic
        reply.author = request.user
        reply.save()
        messages.success(request, 'تمت إضافة ردك بنجاح.')
        return redirect('forum:topic_detail', pk=topic.pk)

    messages.error(request, 'تعذر إرسال الرد. يرجى كتابة محتوى الرد بشكل صحيح.')
    replies_qs = topic.replies.select_related('author').order_by('created_at', 'id')
    replies = [
        {
            'obj': rep,
            'can_edit': _can_edit_reply(request.user, rep),
            'can_delete': _can_delete_reply(request.user, rep),
        }
        for rep in replies_qs
    ]
    return render(
        request,
        'forum/topic_detail.html',
        {
            'topic': topic,
            'replies': replies,
            'replies_count': len(replies),
            'reply_form': form,
            'can_moderate': _can_moderate_topic(request.user, topic),
            'can_edit': _can_edit_topic(request.user, topic),
            'can_delete': _can_delete_topic(request.user, topic),
        },
    )


@login_required
def reply_edit(request, reply_pk):
    """تعديل رد قائم وفق الصلاحيات."""
    reply = get_object_or_404(
        ForumReply.objects.select_related('topic', 'topic__course', 'author'),
        pk=reply_pk,
    )
    if not _can_edit_reply(request.user, reply):
        return render_forbidden(request, (User.Role.ADMIN,))

    if reply.topic.is_closed and not request.user.is_platform_admin:
        messages.error(request, 'لا يمكن تعديل الرد لأن النقاش مغلق.')
        return redirect('forum:topic_detail', pk=reply.topic_id)

    if request.method == 'POST':
        form = ForumReplyForm(request.POST, instance=reply)
        if form.is_valid():
            form.save()
            messages.success(request, 'تم تحديث الرد بنجاح.')
            return redirect('forum:topic_detail', pk=reply.topic_id)
        messages.error(request, 'تعذر تحديث الرد. يرجى مراجعة البيانات.')
    else:
        form = ForumReplyForm(instance=reply)

    return render(request, 'forum/reply_form.html', {'form': form, 'reply': reply, 'topic': reply.topic})


@login_required
def reply_delete(request, reply_pk):
    """حذف رد مع صفحة تأكيد."""
    reply = get_object_or_404(
        ForumReply.objects.select_related('topic', 'topic__course', 'author'),
        pk=reply_pk,
    )
    if not _can_delete_reply(request.user, reply):
        return render_forbidden(request, (User.Role.TEACHER, User.Role.ADMIN))

    topic_pk = reply.topic_id
    if request.method == 'POST':
        reply.delete()
        messages.success(request, 'تم حذف الرد بنجاح.')
        return redirect('forum:topic_detail', pk=topic_pk)

    return render(request, 'forum/reply_confirm_delete.html', {'reply': reply, 'topic': reply.topic})
