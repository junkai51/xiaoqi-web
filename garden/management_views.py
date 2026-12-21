"""平台管理员按账号、班级和挑战处理停用申请。"""

from django.contrib.sessions.models import Session
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .accounts import done, screen
from .challenges import handle
from .community import roster, transfer
from .models import Audit, Challenge, Classroom, Member, RuleError, User, require
from .validation import title

TABS = {"people": "账号", "rooms": "班级", "events": "挑战", "logs": "操作记录"}


def revoke(user):
    for session in Session.objects.filter(expire_date__gt=timezone.now()).iterator(
        chunk_size=200
    ):
        if session.get_decoded().get("_auth_user_id") == str(user.pk):
            session.delete()


@transaction.atomic
def moderate(actor, data):
    require(actor.is_active and actor.is_staff, "仅管理员可以执行此操作。", 403)
    reason = title(data.get("reason"), 200)
    cmd = data.get("action")
    raw = data.get("target", "")
    require(
        raw.isascii() and raw.isdigit() and len(raw) <= 15, "请选择有效的记录。", 400
    )
    key = int(raw)
    if cmd == "disable":
        handle(
            actor,
            actor.member,
            f"POST admin/challenges/{key}/disable",
            dict(reason=reason),
            timezone.now(),
        )
        return "挑战已停用。"
    if cmd in ("block", "unblock"):
        m = Member.objects.select_for_update().filter(user_id=key).first()
        require(m and not m.user.is_staff, "不能在这里停用管理员。", 403)
        require(not m.leader or cmd == "unblock", "请先在班级管理中转让负责人。")
        active = cmd == "unblock"
        require(m.user.is_active != active, "账号状态已经改变，请刷新页面。")
        User.objects.filter(pk=key).update(is_active=active)
        if not active:
            revoke(m.user)
            m.user.enrollment_set.filter(left=None).update(visible=False)
        label = "恢复账号" if active else "停用账号"
        target = f"成员 #{key}"
    elif cmd in ("freeze", "thaw", "transfer"):
        if cmd == "transfer":
            members = list(
                Member.objects.select_related("user")
                .select_for_update(of=("self",))
                .filter(classroom_id=key)
                .order_by("user_id")
            )
        room = (
            Classroom.objects.select_for_update().filter(pk=key, archived=False).first()
        )
        require(room, "未找到有效班级。", 404)
        if cmd == "transfer":
            head = next((m for m in members if m.leader), None)
            other = next(
                (m for m in members if str(m.user_id) == data.get("member")), None
            )
            require(head, "未找到负责人，请重新选择班级。")
            return transfer(actor, room, head, other, reason)
        require(room.frozen != (cmd == "freeze"), "班级状态已经改变，请刷新页面。")
        room.frozen = cmd == "freeze"
        room.save(update_fields=["frozen"])
        label = "停用班级" if room.frozen else "恢复班级"
        target = f"班级 #{key}"
    else:
        raise RuleError("请选择管理操作。", 400)
    Audit.objects.create(actor=actor, action=label, target=target, reason=reason)
    return label + "成功。"


@require_http_methods(["GET", "POST"])
def manage(request):
    if not request.user.is_authenticated:
        return redirect("/")
    if not request.user.is_staff:
        response = screen(
            request, "denied.html", error="只有平台管理员可以进入管理后台。"
        )
        response.status_code = 403
        return response
    tab = request.GET.get("tab", "people")
    if tab not in TABS:
        tab = "people"
    error = ""
    if request.method == "POST":
        try:
            message = moderate(request.user, request.POST)
            return done(request, request.get_full_path(), message)
        except RuleError as exc:
            error = str(exc)
    q = request.GET.get("q", "").strip()[:50]
    if tab == "people":
        items = Member.objects.select_related("user", "classroom").filter(
            Q(user__username__icontains=q) | Q(user__first_name__icontains=q)
        )
    elif tab == "rooms":
        items = Classroom.objects.filter(name__icontains=q, archived=False).annotate(
            size=Count("member")
        )
    elif tab == "events":
        items = Challenge.objects.select_related("classroom").filter(
            Q(title__icontains=q) | Q(classroom__name__icontains=q)
        )
    else:
        items = Audit.objects.select_related("actor").filter(
            Q(action__icontains=q)
            | Q(actor__username__icontains=q)
            | Q(target__icontains=q)
            | Q(reason__icontains=q)
        )
    page = Paginator(items.order_by("-pk"), 12).get_page(request.GET.get("page"))
    if tab == "rooms":
        for room in page:
            room.people = list(roster(room))
    return screen(
        request, "manage.html", tabs=TABS, tab=tab, q=q, items=page, error=error
    )
