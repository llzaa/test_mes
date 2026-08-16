from django.http import JsonResponse


def rate_limited(request, exception=None):
    return JsonResponse(
        {"errors": {"non_field_errors": ["Забагато спроб. Спробуйте пізніше."]}},
        status=429,
    )
