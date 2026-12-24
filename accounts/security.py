from functools import wraps

from django.core.cache import cache
from django.http import HttpResponse


def check_rate_limit(request, scope, maximum, seconds):
    """Count the attempt using the same local throttle for browser and API writes."""
    actor = f"user:{request.user.pk}" if request.user.is_authenticated else request.META.get("REMOTE_ADDR", "local")
    key = f"spark:limit:{scope}:{actor}"
    if cache.add(key, 1, timeout=seconds):
        return True
    try:
        return cache.incr(key) <= maximum
    except ValueError:
        cache.add(key, 1, timeout=seconds)
        return True


def rate_limit(scope, maximum=10, seconds=60):
    """Throttle writes in the local, single-process development server."""
    def decorate(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method == "POST" and not check_rate_limit(request, scope, maximum, seconds):
                return HttpResponse(
                    "Too many attempts. Wait a minute and try again.",
                    status=429,
                    headers={"Retry-After": str(seconds)},
                )
            return view(request, *args, **kwargs)
        return wrapped
    return decorate
