import secrets

from django.contrib.auth.models import User
from django.db import models as m
from django.db.models import Q


class RuleError(Exception):
    def __init__(self, message, status=409):
        self.status = status
        super().__init__(message)


def require(ok, message="当前状态已改变，请刷新后再试", status=409):
    if not ok:
        raise RuleError(message, status)


def invite_code():
    return secrets.token_hex(6).upper()


class Classroom(m.Model):
    name = m.CharField(max_length=40)
    invite = m.CharField(max_length=12, unique=True, default=invite_code)
    frozen = m.BooleanField(default=False)
    archived = m.BooleanField(default=False)
    created = m.DateTimeField(auto_now_add=True)


class Audit(m.Model):
    actor = m.ForeignKey(User, on_delete=m.PROTECT)
    action = m.CharField(max_length=40)
    target = m.CharField(max_length=80)
    reason = m.CharField(max_length=200, blank=True)
    created = m.DateTimeField(auto_now_add=True, db_index=True)


class Member(m.Model):
    classroom = m.ForeignKey(Classroom, on_delete=m.PROTECT, null=True)
    leader = m.BooleanField(default=False)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["classroom"], condition=Q(leader=True), name="one_leader"
            ),
            m.CheckConstraint(
                condition=Q(classroom__isnull=False) | Q(leader=False, host=False),
                name="role_needs_class",
            ),
        ]

    def depart(self, now):
        require(not self.leader, "请先转让班级或解散班级。")
        Enrollment.objects.filter(
            user=self.user, challenge__classroom=self.classroom, left=None
        ).update(left=now, visible=False)
        self.classroom = None
        self.host = False
        self.save(update_fields=["classroom", "host"])

    user = m.OneToOneField(User, on_delete=m.CASCADE)
    host = m.BooleanField(default=False)
    remind = m.BooleanField(default=True)


class Pet(m.Model):
    owner = m.OneToOneField(User, on_delete=m.CASCADE)
    kind = m.CharField(max_length=10)
    outfit = m.CharField(max_length=96, blank=True)

    def equipped(self):
        return {
            RewardPolicy.slots[k]: k
            for k in self.outfit.split(",")
            if k in RewardPolicy.slots
        }

    def dress(self, item, owned, remove=False):
        require(isinstance(item, str) and (not item or item in owned), "请先兑换装扮")
        worn = self.equipped()
        if not item:
            worn.clear()
        else:
            slot = RewardPolicy.slots[item]
            if not remove:
                worn[slot] = item
            elif worn.get(slot) == item:
                del worn[slot]
        self.outfit = ",".join(worn.values())
        self.save(update_fields=["outfit"])


class LearningTask(m.Model):
    owner = m.ForeignKey(User, on_delete=m.CASCADE)
    title = m.CharField(max_length=60)
    minutes = m.PositiveIntegerField()
    status = m.CharField(max_length=12, default="ready")
    finished = m.DateTimeField(null=True)

    class Meta:
        indexes = [m.Index(fields=["owner", "finished"])]
        constraints = [
            m.CheckConstraint(
                condition=Q(minutes__range=(1, 180)), name="valid_minutes"
            )
        ]

    def start(self, now):
        require(self.status == "ready")
        require(Pet.objects.filter(owner=self.owner).exists(), "请先选择宠物")
        require(
            not FocusSession.objects.filter(user=self.owner, ended=None).exists(),
            "已有任务正在计时或已暂停。请先到“今天”结束这次专注。",
        )
        self.status = "active"
        self.save()
        return FocusSession.objects.create(user=self.owner, task=self, since=now)

    def finish(self, success, now):
        require(self.status == "active")
        self.status = "done" if success else "ready"
        self.finished = now if success else None
        self.save()


class FocusSession(m.Model):
    user = m.ForeignKey(User, on_delete=m.CASCADE)
    task = m.ForeignKey(LearningTask, on_delete=m.CASCADE)
    since = m.DateTimeField(null=True)
    ended = m.DateTimeField(null=True)
    elapsed = m.BigIntegerField(default=0)
    version = m.IntegerField(default=1)
    segments = m.JSONField(default=list)
    receipt = m.JSONField(default=dict)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["user"], condition=Q(ended=None), name="one_active"
            )
        ]

    def duration(self, now):
        return min(
            self.task.minutes * 60_000_000,
            self.elapsed + max(0, round((now - self.since).total_seconds() * 1e6))
            if self.since
            else self.elapsed,
        )

    def close_interval(self, now):
        previous = self.elapsed
        self.elapsed = self.duration(now)
        self.segments.append([self.since.isoformat(), self.elapsed - previous])

    def switch(self, now, pause):
        require(bool(self.since) == pause)
        if pause:
            self.close_interval(now)
            self.since = None
        else:
            self.since = now
        self.version += 1
        self.save()

    def complete_if_due(self, now):
        # 延迟重连时，完成时间仍取最后一个有效区间的终点。
        from datetime import datetime, timedelta

        limit = self.task.minutes * 60_000_000
        if self.duration(now) < limit:
            return None
        if self.since:
            due = self.since + timedelta(microseconds=limit - self.elapsed)
        else:
            start, length = next(row for row in reversed(self.segments) if row[1])
            due = datetime.fromisoformat(start) + timedelta(microseconds=length)
        return self.end(due)

    def end(self, now):
        require(not self.ended)
        if self.since:
            self.close_interval(now)
        self.ended = now
        self.since = None
        success = self.elapsed == self.task.minutes * 60_000_000
        self.task.finish(success, now)
        self.receipt = {
            "id": self.pk,
            "seconds": self.elapsed // 1000000,
            "success": success,
        }
        if success:
            self.receipt.update(RewardPolicy.grant(self.task))
        self.save()
        return self.receipt


class RequestRecord(m.Model):
    user = m.ForeignKey(User, on_delete=m.CASCADE)
    key = m.CharField(max_length=80)
    digest = m.CharField(max_length=64)
    result = m.JSONField()

    class Meta:
        constraints = [m.UniqueConstraint(fields=["user", "key"], name="user_request")]


class RewardEntry(m.Model):
    owner = m.ForeignKey(User, on_delete=m.PROTECT)
    task = m.OneToOneField(LearningTask, on_delete=m.PROTECT, null=True)
    original = m.OneToOneField("self", on_delete=m.PROTECT, null=True)
    item = m.CharField(max_length=16, null=True)
    xp = m.IntegerField(default=0)
    stars = m.IntegerField()
    created = m.DateTimeField(auto_now_add=True)
    policy = m.CharField(max_length=12, default="v1")

    class Meta:
        indexes = [m.Index(fields=["owner", "-created"])]
        constraints = [m.UniqueConstraint(fields=["owner", "item"], name="buy_once")]

    def save(self, *args, **kwargs):
        require(self._state.adding, "流水不能改写")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuleError("流水不能删除")


class PetGrowth:
    def __init__(self, user):
        self.entries = RewardEntry.objects.filter(owner=user)

    def summary(self):
        totals = self.entries.aggregate(x=m.Sum("xp"), n=m.Sum("stars"))
        return self.project(totals)

    @staticmethod
    def project(totals):
        xp = totals["x"] or 0
        n = totals["n"] or 0
        return dict(xp=xp, level=1 + xp // 50, balance=max(n, 0), debt=max(-n, 0))


class RewardPolicy:
    catalog = {
        "hat": ("head", "帽子", 3),
        "crown": ("head", "星冠", 12),
        "scarf": ("neck", "围巾", 5),
        "bow": ("neck", "领结", 6),
        "bag": ("back", "背包", 8),
        "wings": ("back", "蝶翼", 15),
    }
    prices = {k: spec[2] for k, spec in catalog.items()}
    slots = {k: spec[0] for k, spec in catalog.items()}

    @staticmethod
    def grant(task):
        require(task.status == "done")
        e = RewardEntry.objects.create(owner=task.owner, task=task, xp=10, stars=5)
        return dict(
            entry=e.id,
            xp=e.xp,
            stars=e.stars,
            level=PetGrowth(task.owner).summary()["level"],
        )

    @staticmethod
    def reverse(grant):
        return RewardEntry.objects.create(
            owner=grant.owner,
            original=grant,
            xp=-grant.xp,
            stars=-grant.stars,
            policy=grant.policy,
        )

    @classmethod
    def purchase(cls, user, item):
        require(isinstance(item, str) and item in cls.prices, "没有这件装扮", 400)
        g = PetGrowth(user)
        require(not g.entries.filter(item=item).exists(), "已拥有这件装扮")
        require(
            g.summary()["balance"] >= cls.prices[item],
            "星星不够，完成学习任务后再来兑换。",
        )
        RewardEntry.objects.create(owner=user, item=item, stars=-cls.prices[item])


class Challenge(m.Model):
    team_goal = m.PositiveSmallIntegerField(null=True, blank=True)
    classroom = m.ForeignKey(Classroom, on_delete=m.PROTECT)
    creator = m.ForeignKey(User, on_delete=m.PROTECT)
    title = m.CharField(max_length=60)
    begin = m.DateTimeField()
    finish = m.DateTimeField()
    closed = m.DateTimeField(null=True)
    reason = m.CharField(max_length=200, blank=True)
    moderator = m.ForeignKey(
        User, on_delete=m.PROTECT, null=True, related_name="actions"
    )
    disabled = m.DateTimeField(null=True)

    def open_at(self, now):
        return not self.closed and not self.disabled and self.begin <= now < self.finish


class Enrollment(m.Model):
    challenge = m.ForeignKey(Challenge, on_delete=m.CASCADE)
    user = m.ForeignKey(User, on_delete=m.CASCADE)
    joined = m.DateTimeField()
    left = m.DateTimeField(null=True)
    visible = m.BooleanField(default=False)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["challenge", "user"], name="single_join")
        ]

    def score(self):
        c = self.challenge
        return LearningTask.objects.filter(
            owner=self.user,
            status="done",
            finished__gte=self.joined,
            finished__lt=min(c.finish, c.closed or c.finish),
        ).count()

    def leave(self, now):
        self.visible = False
        self.left = self.left or now
        self.save()


class Goal(m.Model):
    user = m.ForeignKey(User, on_delete=m.CASCADE)
    day = m.DateField()
    minutes = m.PositiveIntegerField()

    class Meta:
        constraints = [m.UniqueConstraint(fields=["user", "day"], name="daily_goal")]


class Notice(m.Model):
    user = m.ForeignKey(User, on_delete=m.CASCADE)
    event = m.CharField(max_length=80)
    text = m.CharField(max_length=200)
    created = m.DateTimeField(auto_now_add=True)
    read = m.BooleanField(default=False)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["user", "event"], name="single_notice")
        ]

    @classmethod
    def challenge(cls, c, event, message):
        cls.objects.bulk_create(
            [
                cls(
                    user_id=i,
                    event=f"{event}-{c.id}",
                    text=f"挑战“{c.title}”已{message}",
                )
                for i in c.enrollment_set.filter(left=None).values_list(
                    "user_id", flat=True
                )
            ],
            ignore_conflicts=True,
        )
