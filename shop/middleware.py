NOINDEX_PREFIXES = (
    "/admin/",
    "/cart/",
    "/checkout/",
    "/pay/",
    "/production/",
    "/track/",
)


def is_noindex_path(path):
    return any(path.startswith(prefix) for prefix in NOINDEX_PREFIXES)


class SearchRobotsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path == "/sitemap.xml":
            response.headers.pop("X-Robots-Tag", None)
        elif is_noindex_path(request.path):
            response["X-Robots-Tag"] = "noindex, nofollow"
        return response
