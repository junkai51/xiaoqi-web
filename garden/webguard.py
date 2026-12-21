"""个人响应不进入浏览器缓存。限流用于单进程的小组试用环境。"""

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.utils.cache import add_never_cache_headers


def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"ok": True})


class Guard:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.get_host()
        if (
            settings.PUBLIC
            and request.method == "POST"
            and request.path in {"/register", "/api/auth/login", "/class", "/account"}
        ):
            # 单工作进程使用站点总量和账号限额，不信任客户端提供的地址。
            account = request.session.get("_auth_user_id", "guest")
            key = f"gate:{request.path}:{account}"
            limit = 20 if request.path == "/register" else 80
            cache.add(key, 0, 60)
            try:
                hits = cache.incr(key)
            except ValueError:
                hits = 1
            if hits > limit:
                message = "操作过于频繁，请稍等一分钟再试。"
                if request.path.startswith("/api/"):
                    return JsonResponse({"error": message}, status=429)
                return HttpResponse(
                    message, status=429, content_type="text/plain; charset=utf-8"
                )
        response = self.get_response(request)
        add_never_cache_headers(response)
        response["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'"
        )
        return response
