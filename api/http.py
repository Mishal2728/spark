import json
from functools import wraps

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, RequestDataTooBig, ValidationError
from django.core.paginator import Paginator
from django.http import Http404, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from accounts.security import check_rate_limit

from .auth import bearer_token

_MAX_JSON_BYTES = 64 * 1024
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def success(data, status=200):
    return JsonResponse({"data": data}, status=status)


def error(code, message, status=400, fields=None):
    detail = {"code": code, "message": message}
    if fields is not None:
        detail["fields"] = {
            name: [{"code": "invalid", "message": issue} if isinstance(issue, str) else issue for issue in issues]
            for name, issues in fields.items()
        }
    return JsonResponse({"error": detail}, status=status)


def form_error(*forms):
    fields = {}
    for form in forms:
        for name, issues in form.errors.get_json_data().items():
            fields.setdefault(name, []).extend(issues)
    return error("validation_error", "Check the marked fields.", fields=fields)


def unauthorized():
    response = error("unauthenticated", "Provide a valid bearer token.", status=401)
    response["WWW-Authenticate"] = 'Bearer realm="Spark API"'
    return response


class ApiProblem(Exception):
    def __init__(self, code, message, status=400, fields=None):
        super().__init__(message)
        self.response = error(code, message, status=status, fields=fields)


def _invalid_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def json_body(request):
    if request.content_type != "application/json":
        raise ApiProblem("unsupported_media_type", "Send an application/json request body.", status=415)
    try:
        if int(request.META.get("CONTENT_LENGTH") or 0) > _MAX_JSON_BYTES:
            raise ApiProblem("body_too_large", "The request body is too large.", status=413)
        raw_body = request.body
        if len(raw_body) > _MAX_JSON_BYTES:
            raise ApiProblem("body_too_large", "The request body is too large.", status=413)
        body = json.loads(raw_body.decode("utf-8"), parse_constant=_invalid_constant)
        if not isinstance(body, dict):
            raise ApiProblem("invalid_json", "Send a JSON object.")
        # Escaped lone surrogates are not valid Unicode in fields written to the database.
        json.dumps(body, ensure_ascii=False).encode("utf-8")
    except RequestDataTooBig:
        raise ApiProblem("body_too_large", "The request body is too large.", status=413) from None
    except (ValueError, RecursionError):
        raise ApiProblem("invalid_json", "Send a valid JSON object.") from None
    return body


def paginate(request, queryset, serialize, size=20):
    page = Paginator(queryset, size).get_page(request.GET.get("page"))
    return {
        "items": [serialize(item) for item in page.object_list],
        "page": page.number,
        "pages": page.paginator.num_pages,
        "total": page.paginator.count,
    }


def endpoint(*methods, auth="optional", rate=None):
    """Apply method checks, bearer-only identity and common JSON responses to an API view."""
    allowed = list(methods)
    if "GET" in allowed and "HEAD" not in allowed:
        allowed.append("HEAD")
    allowed_header = ", ".join(allowed)

    def decorate(view):
        @csrf_exempt
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            request.api_method = request.method
            method = request.api_method
            if method not in allowed:
                response = error("method_not_allowed", "This method is unavailable for the resource.", status=405)
                response["Allow"] = allowed_header
            else:
                method = "GET" if method == "HEAD" else method
                request.api_token = None
                request.user = AnonymousUser()
                authorization = request.headers.get("Authorization")
                if auth != "none" and authorization:
                    request.api_token = bearer_token(authorization)
                    if request.api_token is not None:
                        request.user = request.api_token.user
                requires_auth = auth == "required" or (not isinstance(auth, str) and method in auth)
                if (auth != "none" and authorization and request.api_token is None) or (
                    requires_auth and not request.user.is_authenticated
                ):
                    response = unauthorized()
                elif rate and method not in _SAFE_METHODS and not check_rate_limit(request, *rate):
                    response = error("rate_limited", "Too many requests. Try again shortly.", status=429)
                    response["Retry-After"] = str(rate[2])
                else:
                    request.method = method
                    try:
                        response = view(request, *args, **kwargs)
                    except ApiProblem as problem:
                        response = problem.response
                    except Http404:
                        response = error("not_found", "The requested resource was not found.", status=404)
                    except PermissionDenied:
                        response = error("forbidden", "You cannot perform this action.", status=403)
                    except ValidationError as exc:
                        details = exc.message_dict if hasattr(exc, "error_dict") else {"__all__": exc.messages}
                        fields = {
                            name: [{"code": "invalid", "message": message} for message in messages]
                            for name, messages in details.items()
                        }
                        response = error("validation_error", "Check the marked fields.", fields=fields)
                    finally:
                        request.method = request.api_method
            if request.api_method == "HEAD":
                if response.streaming:
                    response.streaming_content = ()
                else:
                    response.setdefault("Content-Length", str(len(response.content)))
                    response.content = b""
            response["Cache-Control"] = "no-store"
            return response

        return wrapped

    return decorate
