# Mentor Ledger API

A small Django backend for tracking intern assignments and project submissions, built as a proof project for a backend internship application (OpalCode, Backend Development). Built with AI assistance. The data is synthetic and the demo database resets per server instance.

Stack: Django 5 (no DRF), SQLite, token auth, JSON validation, pagination, idempotent submissions.

## Endpoints
- `POST /api/auth/register`, `POST /api/auth/login` return a bearer token (only its SHA-256 digest is stored).
- `GET|POST /api/assignments` with `status`, `level`, `limit` (max 50), `offset`.
- `GET|PATCH|DELETE /api/assignments/<id>`. Other users' rows return 404.
- `POST /api/assignments/<id>/submissions` with an `Idempotency-Key` header. A retry returns the first result.
- `GET /api/stats`, `GET /api/health`.

Errors are JSON: 400 bad JSON, 401 auth, 404, 405, 409 conflict, 422 field errors.

## Run and test
    pip install -r requirements.txt
    python manage.py migrate && python manage.py runserver
    python manage.py test        # 8 tests

## Known limits
SQLite in `/tmp` on Vercel, so data is not durable. No rate limiting or password reset.
