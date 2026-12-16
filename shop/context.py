import json

from django.conf import settings

from .middleware import is_noindex_path


def cart_count(request):
    return {"cart_count": sum(i["qty"] for i in request.session.get("cart", []))}


def seo(request):
    schema = {
        "@context": "https://schema.org",
        "@type": "Bakery",
        "name": "Messack Bakes",
        "url": settings.SITE_URL.rstrip("/"),
        "address": {
            "@type": "PostalAddress",
            "streetAddress": "10 miles",
            "addressLocality": "Chibombo",
            "addressRegion": "Central Province",
        },
        "openingHoursSpecification": [{
            "@type": "OpeningHoursSpecification",
            "dayOfWeek": [
                "https://schema.org/Sunday",
                "https://schema.org/Monday",
                "https://schema.org/Tuesday",
                "https://schema.org/Wednesday",
                "https://schema.org/Thursday",
                "https://schema.org/Friday",
            ],
            "opens": "08:00",
            "closes": "17:00",
        }],
    }
    bakery_json = json.dumps(schema, ensure_ascii=False)
    bakery_json = bakery_json.replace("<", "\\u003C").replace(">", "\\u003E").replace("&", "\\u0026")
    return {
        "canonical_url": f"{settings.SITE_URL.rstrip('/')}{request.path}",
        "noindex": is_noindex_path(request.path),
        "bakery_json": bakery_json,
    }
