import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from garden.models import Member, User


class Command(BaseCommand):
    help = "首次部署在空库中创建管理账号。重复启动保留已修改的密码。"

    @transaction.atomic
    def handle(self, **options):
        name = "xiaoqi_admin"
        if User.objects.filter(is_staff=True, is_active=True).exists():
            return
        password = os.getenv("GARDEN_ADMIN_PASSWORD", "")
        if len(password) < 24 or User.objects.exists():
            raise CommandError("初始化需要空库和至少 24 位的独立管理口令。")
        user = User.objects.create_user(
            name, password=password, first_name="平台管理员", is_staff=True
        )
        Member.objects.create(user=user)
        self.stdout.write("已创建管理账号，请在第一次登录后修改密码。")
