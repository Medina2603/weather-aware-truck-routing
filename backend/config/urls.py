from django.conf import settings
from django.urls import include, path, re_path
from django.views.generic import TemplateView

urlpatterns = [
    path("api/", include("routing.urls")),
]

# In production the built React app is served by Django (one deployable unit).
if settings.FRONTEND_DIST.joinpath("index.html").exists():
    urlpatterns.append(re_path(r"^(?!api/).*$", TemplateView.as_view(template_name="index.html")))
