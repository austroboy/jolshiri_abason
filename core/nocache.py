from django.utils.cache import patch_cache_control


class FreshPagesMiddleware:
    """Pages are rebuilt for each visit, so tell browsers to check back instead of showing a stored copy.
    Static files are cached separately with versioned names."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.get("Content-Type", "").startswith("text/html") and not response.has_header("Cache-Control"):
            patch_cache_control(response, no_cache=True, private=True)
        return response
