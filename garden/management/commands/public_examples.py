"""一次性建立示例班。重启不覆盖账号、口令或进度。"""

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from garden.models import (
    Challenge,
    Classroom,
    Enrollment,
    LearningTask,
    Member,
    Pet,
    RewardPolicy,
    User,
)
from garden.trials import LABEL, ROSTER


class Command(BaseCommand):
    help = "初始化两组与正式班级隔离的试用数据。"

    @transaction.atomic
    def handle(self, **options):
        prior = User.objects.filter(username__in=ROSTER)
        if prior.exists():
            if prior.count() != len(ROSTER) or prior.filter(is_staff=True).exists():
                raise CommandError("试用账号有冲突，已停止导入。")
            return
        now = timezone.now()
        classes = [
            Classroom.objects.create(name="试用" + n + "班") for n in ("一", "二")
        ]
        users = {}
        for name, (nick, count) in ROSTER.items():
            room = classes[int(name == "demo.he")]
            leader = name in ("demo.lead", "demo.he")
            user = User.objects.create(
                username=name,
                first_name=nick,
                password="pbkdf2_sha256$1000000$keGLihiUcAsfhhhFO2ZaUw$BJ26gjswaynBYkGL9cD8LWyCs4ge1rAPVp0XQUTTN2s=",
            )
            users[name] = user
            Member.objects.create(
                user=user,
                classroom=room,
                leader=leader,
                host=leader or name == "demo.mo",
            )
            pet = Pet.objects.create(
                owner=user, kind="rabbit" if name in ("demo.yu", "demo.lead") else "cat"
            )
            for i in reversed(range(count)):
                end = now - timedelta(days=i, minutes=2)
                task = LearningTask.objects.create(
                    owner=user,
                    title=("复习类图", "核对测试用例", "整理课堂笔记", "练习状态转换")[
                        i % 4
                    ],
                    minutes=(25, 35, 15, 40, 30, 20, 45)[i % 7],
                )
                task.start(end - timedelta(minutes=task.minutes)).end(end)
            for item in ["hat", "bag", "scarf"] if count >= 5 else ["scarf"]:
                RewardPolicy.purchase(user, item)
                pet.dress(item, [item])
            LearningTask.objects.create(owner=user, title=LABEL, minutes=1)
        for i, title in ((1, "二班晨读"), (0, "一起复习"), (0, "赶走瞌睡云")):
            c = Challenge.objects.create(
                classroom=classes[i],
                creator=users["demo.he" if i else "demo.lead"],
                title=title,
                begin=now - timedelta(days=12),
                finish=now + timedelta(days=90),
                team_goal=26 if title == "赶走瞌睡云" else None,
            )
            for name, user in users.items():
                if user.member.classroom_id == classes[i].pk:
                    Enrollment.objects.create(
                        user=user,
                        challenge=c,
                        joined=c.begin,
                        visible=name != "demo.mo",
                    )
        self.stdout.write("五个试用账号已就绪。")
