"""班级成员关系与管理操作。先按用户编号锁成员，再锁班级。"""

from django.db import transaction
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .accounts import done, screen
from .models import Audit, Classroom, Member, Notice, RuleError, invite_code, require
from .trials import ROSTER, trial
from .validation import title


def roster(room):
    return room.member_set.select_related("user").order_by("-leader", "-host", "pk")


def changed(actor, action, room, person=None, reason=""):
    ref = f"班级 #{room.pk}"
    if person:
        ref += f" · 成员 #{person.user_id}"
    audit = Audit.objects.create(actor=actor, action=action, target=ref, reason=reason)
    if person and person.user_id != actor.pk:
        Notice.objects.create(
            user=person.user,
            event=f"class-{audit.pk}",
            text=f"“{room.name}”的成员变动：{action}。",
        )
    return action + "。"


def lock_people(actor, data):
    n = data.get("member", "0")
    require(
        n.isascii() and n.isdigit() and len(n) <= 15,
        "成员编号有误，请刷新后再试。",
        400,
    )
    people = {
        m.user_id: m
        for m in Member.objects.filter(user_id__in=[actor.pk, int(n)])
        .select_related("user")
        .order_by("user_id")
        .select_for_update(of=("self",))
    }
    me = people[actor.pk]
    require(me.user.is_active, "账号已停用。", 403)
    return me, people.get(int(n))


def transfer(actor, room, head, other, reason=""):
    require(
        other
        and other.classroom_id == room.pk
        and not other.leader
        and other.user.is_active,
        "请选择本班其他在用的账号。",
        400,
    )
    head.leader = head.host = False
    head.save(update_fields=["leader", "host"])
    other.leader = other.host = True
    other.save(update_fields=["leader", "host"])
    return changed(actor, "已转让班级", room, other, reason)


@transaction.atomic
def change(actor, data):
    action = data.get("action")
    require(not trial(actor), "试用班级只供查看。", 403)
    me, other = lock_people(actor, data)
    if action in ("create", "join"):
        require(not me.classroom_id, "你已加入一个班级。换班前请先退出当前班级。")
        if action == "create":
            room = Classroom.objects.create(name=title(data.get("name"), 40))
            me.leader = me.host = True
        else:
            room = (
                Classroom.objects.select_for_update()
                .filter(
                    invite=data.get("invite", "").strip().upper(),
                    archived=False,
                    frozen=False,
                )
                .exclude(member__user__username__in=ROSTER)
                .first()
            )
            require(room, "邀请码无效，请向班级负责人索取最新的邀请码。", 400)
        me.classroom = room
        me.save()
        return changed(actor, "已创建班级" if me.leader else "已加入班级", room)
    require(me.classroom_id, "你还没有加入班级。")
    room = Classroom.objects.select_for_update().get(pk=me.classroom_id)
    require(str(room.pk) == data.get("class_id"), "班级已变更，请刷新后再试。")
    if action == "leave":
        me.depart(timezone.now())
        return changed(actor, "已退出班级", room)
    require(me.leader, "只有班级负责人可以执行此操作。", 403)
    if action == "transfer":
        return transfer(actor, room, me, other)
    if action == "archive":
        require(
            room.member_set.count() == 1, "请先移除其他成员，或将班级转让给其他人。"
        )
        me.leader = False
        me.save(update_fields=["leader"])
        me.depart(timezone.now())
        room.archived = True
        room.save(update_fields=["archived"])
        return changed(actor, "已解散班级", room)
    require(not room.frozen, "班级已停用，请联系管理员。", 403)
    if action == "rename":
        room.name = title(data.get("name"), 40)
        room.save(update_fields=["name"])
        return changed(actor, "已修改班名", room)
    if action == "rotate":
        room.invite = invite_code()
        room.save(update_fields=["invite"])
        return changed(actor, "已更新邀请码", room)
    require(
        other and other.classroom_id == room.pk and other.pk != me.pk,
        "请选择本班其他成员。",
        403,
    )
    if action == "remove":
        other.depart(timezone.now())
        room.invite = invite_code()
        room.save(update_fields=["invite"])
        return changed(actor, "已移出班级并更新邀请码", room, other)
    require(action in ("grant", "revoke"), "不支持此操作。", 400)
    require(other.user.is_active, "账号已停用。")
    other.host = action == "grant"
    other.save(update_fields=["host"])
    return changed(
        actor, "已授予挑战发布权" if other.host else "已收回挑战发布权", room, other
    )


@require_http_methods(["GET", "POST"])
def classroom(request):
    if not request.user.is_authenticated:
        return redirect("/")
    error = ""
    if request.method == "POST":
        try:
            return done(request, "/class", change(request.user, request.POST))
        except RuleError as exc:
            if exc.status == 403:
                response = screen(request, "denied.html", error=str(exc))
                response.status_code = 403
                return response
            error = str(exc)
    me = Member.objects.select_related("classroom").get(user=request.user)
    return screen(
        request,
        "class.html",
        error=error,
        me=me,
        trial=trial(request.user),
        room=me.classroom,
        people=roster(me.classroom) if me.classroom_id else [],
    )
