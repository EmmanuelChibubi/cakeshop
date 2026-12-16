from django.conf import settings
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path, re_path
from django.views.static import serve
from shop.sitemaps import CakeSitemap, PublicPageSitemap
from shop.views import robots_txt

urlpatterns = [path("admin/", admin.site.urls), path("", include("shop.urls"))]
urlpatterns += [
    path("robots.txt", robots_txt, name="robots_txt"),
    path(
        "sitemap.xml",
        sitemap,
        {"sitemaps": {"pages": PublicPageSitemap, "cakes": CakeSitemap}},
        name="sitemap",
    ),
]
urlpatterns += [
    re_path(
        rf"^{settings.MEDIA_URL.lstrip('/')}(?P<path>.*)$",
        serve,
        {"document_root": settings.MEDIA_ROOT},
    ),
]
