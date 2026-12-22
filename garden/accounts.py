import re

from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .models import Member, RuleError, User, require
from .trials import trial
from .validation import title


def checked_password(data, user):
    password = data.get("password", "")
    require(password == data.get("confirm"), "两次输入的密码不同，请重新输入。", 400)
    require(
        10 <= len(password) <= 128 and password == password.strip(),
        "密码须为 10 至 128 个字符，首尾不能有空格。",
        400,
    )
    try:
        validate_password(password, user)
    except ValidationError as exc:
        raise RuleError(
            "请换一个不易猜到的密码，避免使用账号、常见密码或纯数字。", 400
        ) from exc
    return password


def done(request, url, message):
    request.session["flash"] = message
    return redirect(url)


def screen(request, template, **context):
    return render(
        request, template, {"flash": request.session.pop("flash", ""), **context}
    )


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("/")
    err = ""
    if request.method == "POST":
        data = request.POST
        try:
            name = data.get("username", "").strip().lower()
            require(
                re.fullmatch("[a-z][a-z0-9_]{2,23}", name),
                "账号须以字母开头，由 3 至 24 个英文字母、数字或下划线组成。",
                400,
            )
            user = User(username=name, first_name=title(data.get("nickname"), 20))
            user.set_password(checked_password(data, user))
            with transaction.atomic():
                user.save()
                Member.objects.create(user=user)
            login(request, user)
            return redirect("/")
        except IntegrityError:
            err = "这个账号已有人使用，请换一个。"
        except RuleError as exc:
            err = str(exc)
    return screen(request, "register.html", error=err)


@require_http_methods(["GET", "POST"])
def profile(request):
    u = request.user
    if not u.is_authenticated:
        return redirect("/")
    if trial(u):
        return redirect("/")
    error = ""
    if request.method == "POST":
        data = request.POST
        try:
            if data.get("action") == "nickname":
                u.first_name = title(data.get("nickname"), 20)
                u.save(update_fields=["first_name"])
                return done(request, "/account", "昵称已保存。")
            require(
                u.check_password(data.get("current", "")),
                "原密码不正确，请重新输入。",
                400,
            )
            u.set_password(checked_password(data, u))
            u.save(update_fields=["password"])
            update_session_auth_hash(request, u)
            return done(request, "/account", "密码已修改。其他设备需要重新登录。")
        except RuleError as exc:
            error = str(exc)
    return screen(request, "profile.html", error=error)
