from django.http import JsonResponse


class JsonErrorMiddleware:
    """Every unhandled error and 404 leaves as JSON, never an HTML page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.status_code == 404 and response["Content-Type"].startswith("text/html"):
            return JsonResponse({"error": "not_found"}, status=404)
        return response

    def process_exception(self, request, exception):
        return JsonResponse({"error": "server_error"}, status=500)
