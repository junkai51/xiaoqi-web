from django.urls import path
from django.views.generic import TemplateView

from . import accounts, community, management_views, views, webguard

urlpatterns = [
    path("healthz", webguard.health),
    path("manage", management_views.manage),
    path(
        "sw.js",
        TemplateView.as_view(
            template_name="sw.js", content_type="application/javascript"
        ),
    ),
    path("class", community.classroom),
    path("register", accounts.register),
    path("account", accounts.profile),
    path("help", TemplateView.as_view(template_name="help.html")),
    path("", views.home),
    path("api/<path:route>", views.api),
]
