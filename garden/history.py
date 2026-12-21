import re

from .models import (
    FocusSession,
    LearningTask,
    Notice,
    PetGrowth,
    RequestRecord,
    RewardEntry,
    RewardPolicy,
    require,
)
from .rewards import page


def tasks(u):
    return LearningTask.objects.filter(owner=u).exclude(status="deleted")


def history(u, route, d, now):
    if route == "GET tasks":
        return dict(
            page(
                tasks(u)
                .order_by("-id")
                .values("id", "title", "minutes", "status", "finished"),
                d,
            ),
            completed=tasks(u).filter(status="done").count(),
        )
    if r := re.fullmatch(r"GET tasks/([0-9]+)", route):
        data = (
            tasks(u)
            .filter(id=r[1])
            .values("id", "title", "minutes", "status", "finished")
            .first()
        )
        require(data, "找不到任务", 404)
        return data
    preview = route.startswith("GET ")
    pattern = (
        r"GET tasks/([0-9]+)/deletion-preview" if preview else r"DELETE tasks/([0-9]+)"
    )
    r = re.fullmatch(pattern, route)
    if not r:
        return None
    task = LearningTask.objects.filter(owner=u, pk=r[1]).first()
    require(task, "找不到任务", 404)
    require(task.status != "active", "请先结束专注")
    if task.status == "deleted":
        return {"deleted": True}
    grant = RewardEntry.objects.filter(task=task).first()
    current = PetGrowth(u).summary()
    projected = PetGrowth.project(
        dict(
            x=current["xp"] - (grant.xp if grant else 0),
            n=current["balance"] - current["debt"] - (grant.stars if grant else 0),
        )
    )
    if preview:
        return dict(current=current, after=projected)
    require(
        d.get("expected", current) == current,
        "奖励余额已变动，请重新点“删除”核对金额。",
    )
    if grant:
        RewardPolicy.reverse(grant)
        Notice.objects.create(
            user=u,
            event=f"reverse-{grant.id}",
            text=f"已撤回第 {grant.id} 笔奖励。你可以在“伙伴”里查看明细。",
        )
    RequestRecord.objects.filter(user=u, result__task=task.id).update(
        result={"task": task.id}
    )
    task.title = ""
    task.finished = None
    task.status = "deleted"
    task.save()
    FocusSession.objects.filter(task=task).update(segments=[], receipt={}, elapsed=0)
    return {"deleted": True, "growth": PetGrowth(u).summary()}
