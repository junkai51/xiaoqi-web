import re
from datetime import date, datetime, time, timedelta

from django.utils.timezone import localtime

from .models import FocusSession, Goal, Notice, require
from .rewards import page


def split_days(segments):
    cumulative = 0
    for start, micros in segments:
        cursor = localtime(datetime.fromisoformat(start))
        until = cursor + timedelta(microseconds=micros)
        while cursor < until:
            midnight = datetime.combine(
                cursor.date() + timedelta(days=1), time.min, cursor.tzinfo
            )
            edge = min(midnight, until)
            delta = round((edge - cursor).total_seconds() * 1e6)
            yield cursor.date(), (cumulative + delta) // 1000000 - cumulative // 1000000
            cumulative += delta
            cursor = edge


def statistics(u, first, last, detail=False):
    require(
        1 < first.year <= last.year < 9999 and 0 <= (last - first).days < 366,
        "请选择不超过 366 天的日期范围",
        400,
    )
    days = {}
    goals = list(Goal.objects.filter(user=u, day__lte=last).order_by("-day"))
    goal = 30
    for i in range((last - first).days + 1):
        day = first + timedelta(days=i)
        while goals and goals[-1].day <= day:
            goal = goals.pop().minutes
        days[day] = dict(day=day.isoformat(), seconds=0, completed=0, goal=goal)
    qs = (
        FocusSession.objects.filter(
            user=u,
            task__status="done",
            task__finished__date__gte=first,
            ended__isnull=False,
        )
        .exclude(receipt={})
        .values_list("ended", "segments", "receipt")
    )
    if detail:
        qs = qs.values_list("ended", "segments", "receipt", "task__title").order_by(
            "-ended", "-pk"
        )
    for end, segments, receipt, *titles in qs:
        if not receipt.get("success"):
            continue
        day = localtime(end).date()
        if day in days:
            days[day]["completed"] += 1
        portions = {}
        for day, seconds in split_days(segments):
            if day in days:
                days[day]["seconds"] += seconds
                if detail and seconds:
                    portions[day] = portions.get(day, 0) + seconds
        for day, seconds in portions.items():
            days[day].setdefault("tasks", []).append(
                dict(title=titles[0], seconds=seconds)
            )
    return dict(
        days=list(days.values()), total=sum(x["seconds"] for x in days.values())
    )


def tools(u, m, route, d, now):
    today = localtime(now).date()
    if route == "GET me/week":
        offset = d.get("offset", "0")
        require(
            isinstance(offset, str)
            and re.fullmatch(r"[0-9]{1,2}", offset)
            and int(offset) <= 52,
            "请选择最近 53 周内的日期",
            400,
        )
        first = today - timedelta(days=today.weekday(), weeks=int(offset))
        current = statistics(u, first, first + timedelta(days=6), detail=True)
        days = current["days"]
        previous = statistics(u, first - timedelta(days=7), first - timedelta(days=1))
        count = 7 if int(offset) else today.weekday() + 1
        current.update(
            previous=sum(day["seconds"] for day in previous["days"][:count]),
            completed=sum(day["completed"] for day in days),
            reached=sum(day["seconds"] >= day["goal"] * 60 for day in days),
            elapsedDays=count,
            today=str(today),
        )
        return current
    if route == "GET me/stats":
        return statistics(
            u,
            date.fromisoformat(d.get("from", str(today))),
            date.fromisoformat(d.get("to", str(today))),
            detail=d.get("detail") == "1",
        )
    if route == "PUT me/goals/today":
        from .validation import number

        minutes = number(d.get("minutes"), 480)
        Goal.objects.update_or_create(user=u, day=today, defaults={"minutes": minutes})
        return {"minutes": minutes}
    if route == "PUT me/preferences":
        require(type(d.get("remind")) is bool, "请选择是否提示", 400)
        m.remind = d["remind"]
        m.save()
        return {"remind": m.remind}
    if route == "GET me/notices":
        qs = Notice.objects.filter(user=u)
        return dict(
            page(qs.order_by("-id").values("id", "text", "read", "created"), d),
            unread=qs.filter(read=False).count(),
        )
    if r := re.fullmatch("PUT me/notices/([0-9]+)/read", route):
        require(
            Notice.objects.filter(user=u, id=r[1]).update(read=True), "通知不存在", 404
        )
        return {"read": True}
