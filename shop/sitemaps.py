from types import SimpleNamespace
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Product


class SiteSitemap(Sitemap):
    def get_urls(self, page=1, site=None, protocol=None):
        site_url = urlsplit(settings.SITE_URL)
        site = SimpleNamespace(domain=site_url.netloc)
        return super().get_urls(page=page, site=site, protocol=site_url.scheme)


class PublicPageSitemap(SiteSitemap):
    changefreq = "monthly"
    priority = 0.8
    page_names = ("home", "about", "gallery", "design", "inspo")

    def items(self):
        return self.page_names

    def location(self, item):
        return reverse(item)


class CakeSitemap(SiteSitemap):
    changefreq = "weekly"
    priority = 0.7

    def items(self):
        return Product.objects.filter(active=True).order_by("slug")

    def location(self, item):
        return reverse("product", args=[item.slug])
