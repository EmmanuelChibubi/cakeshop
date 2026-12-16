from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Product


class PublicPageSitemap(Sitemap):
    changefreq = "monthly"
    priority = 0.8
    page_names = ("home", "about", "gallery", "design", "inspo")

    def items(self):
        return self.page_names

    def location(self, item):
        return f"{settings.SITE_URL.rstrip('/')}{reverse(item)}"


class CakeSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.7

    def items(self):
        return Product.objects.filter(active=True).order_by("slug")

    def location(self, item):
        return f"{settings.SITE_URL.rstrip('/')}{reverse('product', args=[item.slug])}"
