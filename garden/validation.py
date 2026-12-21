from .models import require


def number(n, high):
    require(type(n) is int and 1 <= n <= high, "请输入 1 至 %d 之间的整数" % high, 400)
    return n


def title(t, n=60):
    require(
        type(t) is str and 0 < len(t.strip()) <= n, "请填写 1 至 %d 个字符" % n, 400
    )
    return t.strip()


def owned(qs, pk):
    obj = qs.filter(pk=pk).first()
    require(obj, "记录不存在", 404)
    return obj
