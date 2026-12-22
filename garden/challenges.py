import re
from datetime import datetime

from .models import Audit, Challenge, Classroom, Enrollment, Notice, require
from .validation import number, owned, title


def rows(u, m, now):
    qs = (
        Challenge.objects.select_related("classroom")
        .filter(classroom__archived=False)
        .order_by("-id")
    )
    if not u.is_staff:
        qs = qs.filter(classroom=m.classroom, classroom__frozen=False)
    result = []
    for c in qs:
        e = c.enrollment_set.filter(user=u, left=None).first()
        if c.disabled and not e and not u.is_staff:
            continue
        result.append(
            dict(
                id=c.id,
                title=c.title,
                teamGoal=c.team_goal,
                room=c.classroom.name,
                ownClass=m.classroom_id == c.classroom_id,
                frozen=c.classroom.frozen,
                creator=c.classroom_id == m.classroom_id
                and (m.leader or (m.host and c.creator_id == u.id)),
                begin=c.begin,
                finish=c.finish,
                closed=c.closed,
                disabled=c.disabled,
                open=c.open_at(now) and not c.classroom.frozen,
                ended=now >= c.finish,
                joined=bool(e and not c.classroom.frozen),
                score=e.score() if e else None,
                visible=bool(e and e.visible),
                left=c.enrollment_set.filter(user=u, left__isnull=False).exists(),
            )
        )
    return {"items": result}


def board(c, viewer):
    from django.db.models import Count, F, Q

    # 把计分窗口应用到每位参与者，不向浏览器发送未上榜的个人数据。
    players = c.enrollment_set.filter(left=None, user__is_active=True)
    if not c.team_goal:
        players = players.filter(visible=True)
    scores = players.annotate(
        total=Count(
            "user__learningtask",
            filter=Q(
                user__learningtask__status="done",
                user__learningtask__finished__gte=F("joined"),
                user__learningtask__finished__lt=min(c.finish, c.closed or c.finish),
            ),
        )
    ).order_by("-total", "pk")
    people = []
    total = 0
    for player in scores:
        total += player.total
        if player.visible:
            people.append((player.total, player.id))
    previous = None
    result = []
    for i, (score, num) in enumerate(sorted(people, key=lambda p: (-p[0], p[1]))):
        if previous != score:
            rank = i + 1
        previous = score
        result.append({"rank": rank, "alias": f"同学{num:04d}", "score": score})
    return {
        "items": result,
        "myAlias": f"同学{viewer.pk:04d}" if viewer.visible else None,
        "teamScore": total if c.team_goal else None,
    }


def handle(u, m, route, d, now):
    if route == "GET admin/actions":
        require(u.is_staff, "没有管理权限", 403)
        return {
            "items": list(
                Challenge.objects.exclude(disabled=None).values(
                    "id", "moderator_id", "reason", "disabled"
                )
            )
        }
    if route in ["GET challenges", "GET me/enrollments"]:
        data = rows(u, m, now)
        if route.endswith("enrollments"):
            data["items"] = [x for x in data["items"] if x["joined"] or x["left"]]
        return data
    if route == "POST challenges":
        require(m.host, "只有本班的挑战发起者可以发布挑战。", 403)
        room = Classroom.objects.select_for_update().get(pk=m.classroom_id)
        require(not room.frozen and not room.archived, "班级已停用。", 403)
        a, b = [datetime.fromisoformat(str(d.get(k))) for k in ("begin", "finish")]
        require(a.tzinfo and b.tzinfo and now <= a, "开始时间已过，请重新选择。", 400)
        require(a < b, "截止时间必须晚于开始时间。", 400)
        c = Challenge.objects.create(
            creator=u,
            classroom=room,
            title=title(d.get("title")),
            begin=a,
            finish=b,
            team_goal=number(d["teamGoal"], 999)
            if d.get("teamGoal") is not None
            else None,
        )
        return {"id": c.id}
    r = re.fullmatch(
        r"(GET|POST|PUT|DELETE) (admin/)?challenges/([0-9]+)/(me|visibility|board|close|disable)",
        route,
    )
    if not r:
        return None
    action = r[1] + " " + r[4]
    c = owned(
        Challenge.objects if r[1] == "GET" else Challenge.objects.select_for_update(),
        r[3],
    )
    if r[2]:
        require(u.is_staff and action == "POST disable", "没有管理权限", 403)
        if not c.disabled:
            c.reason = title(d.get("reason"), 200)
            Notice.challenge(c, "disable", "停用")
            c.disabled = now
            c.moderator = u
            c.save()
            Audit.objects.create(
                actor=u, action="停用挑战", target=f"挑战 #{c.pk}", reason=c.reason
            )
        return {}
    require(not c.classroom.frozen and not c.classroom.archived, "班级已停用。", 403)
    require(m.classroom_id == c.classroom_id, "该挑战仅限本班", 403)
    if action == "POST close":
        require(
            m.leader or (m.host and c.creator == u),
            "只有负责人或仍有发布权限的发起者可以关闭挑战。",
            403,
        )
        if not c.closed:
            require(not c.disabled)
            Notice.challenge(c, "close", "关闭")
            c.closed = now
            c.save()
        return {}
    e = c.enrollment_set.filter(user=u).first()
    if action == "PUT me":
        require(c.open_at(now), "目前不能报名，请查看挑战的起止时间。")
        require(not e or not e.left, "退出后本期不能再次参加")
        if not e:
            Enrollment.objects.create(challenge=c, user=u, joined=now)
        return {}
    require(e, "请先加入挑战", 403)
    if action == "DELETE me":
        e.leave(now)
        return {}
    require(not e.left, "已退出挑战", 403)
    if action == "PUT visibility":
        require(type(d.get("visible")) is bool, "请指定是否上榜", 400)
        require(not c.disabled or not d["visible"])
        e.visible = d["visible"]
        e.save()
        return {}
    require(
        action == "GET board" and not c.disabled,
        "暂时无法查看榜单，请刷新挑战列表。",
        403,
    )
    return board(c, e)
