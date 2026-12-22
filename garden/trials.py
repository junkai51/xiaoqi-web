"""共享试用账号使用注册表单不接受的保留名称，只能处理示例内容。"""

import re

from django.conf import settings
from django.core.cache import cache

from .models import require

ROSTER = {
    "demo.lin": ("小林", 9),
    "demo.yu": ("小雨", 7),
    "demo.mo": ("墨墨", 5),
    "demo.lead": ("小竹", 4),
    "demo.he": ("小禾", 3),
}
LABEL = "一分钟练习"


def trial(user):
    return user.username in ROSTER


def allow(method, route, data, user):
    if settings.PUBLIC:
        bucket = f"trial-write:{user.pk}"
        cache.add(bucket, 0, 60)
        try:
            require(cache.incr(bucket) <= 60, "操作过于频繁，请稍等一分钟再试。", 429)
        except ValueError:
            cache.set(bucket, 1, 60)
    key = method + " " + route
    if key == "POST tasks":
        require(
            data == {"title": LABEL, "minutes": 1}, "试用账号只能添加一分钟练习。", 403
        )
        return
    require(
        re.fullmatch(
            r"POST (tasks/\d+/sessions|sessions/\d+/(pause|resume|end|complete)|me/purchases)"
            r"|PUT (me/outfit|challenges/\d+/visibility|me/notices/\d+/read)",
            key,
        ),
        "试用账号不能执行这项操作。请使用个人账号。",
        403,
    )
