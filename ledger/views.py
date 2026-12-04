import json
from datetime import date
from pathlib import Path

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.db import IntegrityError
from django.db.models import Count
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .models import Assignment, Submission, Token

PAGE_MAX = 50


def err(code, message, status, **extra):
    return JsonResponse({"error": code, "message": message, **extra}, status=status)


def body(request):
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def authed(view):
    """Require a bearer token; pass the user as the first argument."""
    @csrf_exempt
    def wrapper(request, *args, **kwargs):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return err("unauthorized", "Send 'Authorization: Bearer <token>'.", 401)
        tok = Token.objects.filter(digest=Token.hash(header[7:].strip())).select_related("user").first()
        if not tok:
            return err("unauthorized", "Unknown token.", 401)
        return view(request, tok.user, *args, **kwargs)
    return wrapper


def index(request):
    html = Path(__file__).resolve().parent.parent / "index.html"
    return HttpResponse(html.read_text(), content_type="text/html")


def health(request):
    return JsonResponse({"status": "ok", "users": User.objects.count()})


def check_credentials(data):
    errors = {}
    u, p = data.get("username"), data.get("password")
    if not isinstance(u, str) or not (3 <= len(u) <= 30) or not u.replace("_", "").isalnum():
        errors["username"] = "3-30 chars, letters, digits, underscore."
    if not isinstance(p, str) or len(p) < 8:
        errors["password"] = "At least 8 characters."
    return u, p, errors


@csrf_exempt
def register(request):
    if request.method != "POST":
        return err("method_not_allowed", "Use POST.", 405)
    data = body(request)
    if data is None:
        return err("bad_json", "Body must be a JSON object.", 400)
    u, p, errors = check_credentials(data)
    if errors:
        return err("validation_failed", "Fix the listed fields.", 422, fields=errors)
    if User.objects.filter(username=u).exists():
        return err("conflict", "Username taken.", 409)
    user = User.objects.create_user(username=u, password=p)
    return JsonResponse({"user": u, "token": Token.issue(user)}, status=201)


@csrf_exempt
def login(request):
    if request.method != "POST":
        return err("method_not_allowed", "Use POST.", 405)
    data = body(request)
    if data is None:
        return err("bad_json", "Body must be a JSON object.", 400)
    user = authenticate(username=data.get("username"), password=data.get("password"))
    if not user:
        return err("unauthorized", "Wrong username or password.", 401)
    return JsonResponse({"user": user.username, "token": Token.issue(user)})


def clean_assignment(data, partial=False):
    errors, out = {}, {}
    if "title" in data or not partial:
        t = data.get("title")
        if not isinstance(t, str) or not t.strip() or len(t) > 120:
            errors["title"] = "Required, 1-120 chars."
        else:
            out["title"] = t.strip()
    if "level" in data:
        if data["level"] not in Assignment.LEVELS:
            errors["level"] = "One of: " + ", ".join(Assignment.LEVELS)
        else:
            out["level"] = data["level"]
    if "status" in data:
        if data["status"] not in Assignment.STATES:
            errors["status"] = "One of: " + ", ".join(Assignment.STATES)
        else:
            out["status"] = data["status"]
    if "due" in data:
        try:
            out["due"] = date.fromisoformat(data["due"]) if data["due"] else None
        except (TypeError, ValueError):
            errors["due"] = "Use YYYY-MM-DD."
    return out, errors


@authed
def assignments(request, user):
    if request.method == "GET":
        qs = user.assignments.all()
        for key in ("status", "level"):
            if request.GET.get(key):
                qs = qs.filter(**{key: request.GET[key]})
        try:
            limit = min(max(int(request.GET.get("limit", 10)), 1), PAGE_MAX)
            offset = max(int(request.GET.get("offset", 0)), 0)
        except ValueError:
            return err("validation_failed", "limit and offset must be integers.", 422)
        total = qs.count()
        return JsonResponse({"total": total, "limit": limit, "offset": offset,
                             "items": [a.as_dict() for a in qs[offset:offset + limit]]})
    if request.method == "POST":
        data = body(request)
        if data is None:
            return err("bad_json", "Body must be a JSON object.", 400)
        out, errors = clean_assignment(data)
        if errors:
            return err("validation_failed", "Fix the listed fields.", 422, fields=errors)
        return JsonResponse(Assignment.objects.create(owner=user, **out).as_dict(), status=201)
    return err("method_not_allowed", "Use GET or POST.", 405)


@authed
def assignment_detail(request, user, pk):
    a = user.assignments.filter(pk=pk).first()  # other users' rows look like 404
    if not a:
        return err("not_found", "No such assignment.", 404)
    if request.method == "GET":
        return JsonResponse({**a.as_dict(), "submissions": [s.as_dict() for s in a.submissions.all()]})
    if request.method == "PATCH":
        data = body(request)
        if data is None:
            return err("bad_json", "Body must be a JSON object.", 400)
        out, errors = clean_assignment(data, partial=True)
        if errors:
            return err("validation_failed", "Fix the listed fields.", 422, fields=errors)
        for k, v in out.items():
            setattr(a, k, v)
        a.save()
        return JsonResponse(a.as_dict())
    if request.method == "DELETE":
        a.delete()
        return HttpResponse(status=204)
    return err("method_not_allowed", "Use GET, PATCH or DELETE.", 405)


@authed
def submissions(request, user, pk):
    a = user.assignments.filter(pk=pk).first()
    if not a:
        return err("not_found", "No such assignment.", 404)
    if request.method != "POST":
        return err("method_not_allowed", "Use POST.", 405)
    data = body(request)
    if data is None:
        return err("bad_json", "Body must be a JSON object.", 400)
    url, notes, errors = data.get("repo_url"), data.get("notes", ""), {}
    if not isinstance(url, str) or not url.startswith(("https://github.com/", "https://gitlab.com/")):
        errors["repo_url"] = "Must be an https GitHub or GitLab URL."
    if not isinstance(notes, str) or len(notes) > 2000:
        errors["notes"] = "Text up to 2000 chars."
    if errors:
        return err("validation_failed", "Fix the listed fields.", 422, fields=errors)
    key = request.headers.get("Idempotency-Key")
    if key:
        existing = a.submissions.filter(idem_key=key).first()
        if existing:  # a retried request returns the original result
            return JsonResponse(existing.as_dict(), status=200)
    try:
        s = Submission.objects.create(assignment=a, notes=notes, repo_url=url, idem_key=key)
    except IntegrityError:
        return err("conflict", "Duplicate idempotency key.", 409)
    if a.status == "open":
        a.status = "in_review"
        a.save(update_fields=["status"])
    return JsonResponse(s.as_dict(), status=201)


@authed
def stats(request, user):
    by_status = dict(user.assignments.values_list("status").annotate(n=Count("id")))
    return JsonResponse({
        "assignments": user.assignments.count(),
        "by_status": {s: by_status.get(s, 0) for s in Assignment.STATES},
        "submissions": Submission.objects.filter(assignment__owner=user).count(),
    })
