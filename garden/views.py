import hashlib
import json
import re

from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.timezone import now as clock
from django.views.decorators.csrf import ensure_csrf_cookie

from .models import (
    FocusSession,
    LearningTask,
    Member,
    Pet,
    RequestRecord,
    RuleError,
    require,
)
from .rewards import PetGrowth, rewards, wardrobe
from .trials import allow, trial
from .validation import number, owned, title


@ensure_csrf_cookie
def home(request):
    return render(request, "index.html")


def csrf_failure(request, reason=""):
    return JsonResponse({"error": "请刷新页面后重新提交"}, status=403)


def snapshot(s, now):
    return {
        "id": s.id,
        "task": s.task_id,
        "limit": s.task.minutes * 60,
        "title": s.task.title,
        "seconds": s.duration(now) // 1000000,
        "serverTime": now.isoformat(),
        "continuous": int((now - s.since).total_seconds()) if s.since else 0,
        "paused": not s.since,
        "version": s.version,
    }


def state(u, m, now):
    pet = Pet.objects.filter(owner=u).first()
    s = FocusSession.objects.filter(user=u, ended=None).first()
    tasks = list(
        LearningTask.objects.filter(owner=u)
        .exclude(status="deleted")
        .order_by("-id")
        .values("id", "title", "status", "minutes", "finished")[:50]
    )
    data = {
        "trial": trial(u),
        "skinKey": f"pet-v1-{u.pk}-{int(u.date_joined.timestamp())}",
        "name": u.first_name or u.username,
        "room": m.classroom.name if m.classroom_id else "未加入班级",
        "classId": m.classroom_id,
        "leader": m.leader,
        "host": m.host and not m.classroom.frozen,
        "admin": u.is_staff,
        "pet": pet.kind if pet else None,
        "tasks": tasks,
        "current": snapshot(s, now) if s else None,
    }
    from .stats import statistics

    today = timezone.localtime(now).date()
    data.update(
        today=statistics(u, today, today)["days"][0],
        remind=m.remind,
        unread=u.notice_set.filter(read=False).count(),
    )
    data.update(wardrobe(u), growth=PetGrowth(u).summary())
    return data


def dispatch(u, m, method, path, d, now):
    route = method + " " + path
    if route == "GET sessions/current":
        current = FocusSession.objects.filter(user=u, ended=None).first()
        return snapshot(current, now) if current else {}
    if route == "GET me":
        return state(u, m, now)
    if route == "PUT me/pet":
        kind = d.get("kind")
        require(kind in ["cat", "rabbit"], "请选择猫或兔", 400)
        pet, _ = Pet.objects.get_or_create(owner=u, defaults={"kind": kind})
        require(pet.kind == kind, "已经选过宠物")
        return {"kind": pet.kind}
    if route == "POST tasks" or re.fullmatch(r"PATCH tasks/[0-9]+", route):
        t = (
            LearningTask(owner=u)
            if method == "POST"
            else owned(LearningTask.objects.filter(owner=u), path.split("/")[1])
        )
        require(t.status == "ready")
        t.title = title(d.get("title"))
        t.minutes = number(d.get("minutes"), 180)
        t.save()
        return {"id": t.pk}
    if r := re.fullmatch(r"POST tasks/([0-9]+)/sessions", route):
        return snapshot(
            owned(LearningTask.objects.filter(owner=u), r[1]).start(now), now
        )
    if r := re.fullmatch(r"POST sessions/([0-9]+)/(end|pause|resume|complete)", route):
        s = owned(FocusSession.objects.filter(user=u), r[1])
        require(s.task.status != "deleted", "任务已删除", 404)
        if s.ended and r[2] in ("end", "complete"):
            return s.receipt
        if r[2] == "complete":
            return s.complete_if_due(now) or {"current": snapshot(s, now)}
        require(not s.ended and d.get("version", s.version) == s.version)
        if r[2] == "end":
            return s.complete_if_due(now) or s.end(now)
        s.switch(now, r[2] == "pause")
        return snapshot(s, now)
    from .stats import tools

    result = tools(u, m, route, d, now)
    if result is not None:
        return result
    from .history import history

    result = history(u, route, d, now)
    if result is not None:
        return result
    from .challenges import handle

    result = handle(u, m, route, d, now)
    if result is not None:
        return result
    result = rewards(u, route, d)
    if result is not None:
        return result
    raise RuleError("接口不存在", 404)


def api(request, route):
    from uuid import uuid4

    response = handle_api(request, route)
    response["X-Request-ID"] = uuid4().hex
    return response


def handle_api(request, route):
    try:
        method = request.method
        d = json.loads(request.body or "{}")
        require(isinstance(d, dict), "格式错误", 400)
        if method == "POST" and route == "auth/login":
            u = authenticate(
                request,
                username=title(d.get("username"), 150).lower(),
                password=title(d.get("password"), 200),
            )
            require(u and hasattr(u, "member"), "账号或密码错误", 401)
            login(request, u)
            return JsonResponse({"name": u.first_name or u.username})
        u = request.user
        require(u.is_authenticated, "请登录", 401)
        if method == "POST" and route == "auth/logout":
            logout(request)
            return JsonResponse({})
        require(
            not (set(d) | set(request.GET))
            & {
                "user",
                "owner",
                "user_id",
                "seconds",
                "elapsed",
                "since",
                "start",
                "reward",
                "xp",
                "status",
                "room",
                "ended",
            },
            "不能指定归属、时长或奖励",
            400,
        )
        if method == "GET":
            return JsonResponse(
                dispatch(u, u.member, method, route, request.GET, clock())
            )
        with transaction.atomic():
            m = Member.objects.select_for_update().get(user=u)
            if trial(u):
                allow(method, route, d, u)
                if route == "tasks":
                    require(
                        not LearningTask.objects.filter(
                            owner=u, status__in=("active", "ready")
                        ).exists(),
                        "请先完成已有练习。",
                    )
                    require(
                        LearningTask.objects.filter(
                            owner=u, finished__date=timezone.localdate()
                        ).count()
                        < 30,
                        "今天的示例练习已用完。",
                    )
            key = request.headers.get("Idempotency-Key")
            if key:
                require(len(key) <= 80, "请求标识过长", 400)
                digest = hashlib.sha256(
                    json.dumps([method, route, d], sort_keys=True).encode()
                ).hexdigest()
                rec = RequestRecord.objects.filter(user=u, key=key).first()
                if rec:
                    require(rec.digest == digest, "同一请求的内容已改变")
                    if rec.result.get("task"):
                        require(
                            LearningTask.objects.filter(owner=u, id=rec.result["task"])
                            .exclude(status="deleted")
                            .exists(),
                            "任务已删除",
                            404,
                        )
                    return JsonResponse(rec.result)
            result = dispatch(u, m, method, route, d, clock())
            if key and "current" not in result:
                RequestRecord.objects.create(
                    user=u, key=key, digest=digest, result=result
                )
        return JsonResponse(result)
    except RuleError as e:
        return JsonResponse({"error": str(e)}, status=e.status)
    except (ValueError, OverflowError):
        return JsonResponse({"error": "输入格式有误"}, status=400)
