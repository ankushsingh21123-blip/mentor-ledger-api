import json

from django.test import TestCase


class ApiTests(TestCase):
    def post(self, path, data, token=None, **headers):
        h = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
        h.update(headers)
        return self.client.post(path, json.dumps(data), content_type="application/json", **h)

    def user(self, name="intern1"):
        r = self.post("/api/auth/register", {"username": name, "password": "longenough1"})
        self.assertEqual(r.status_code, 201)
        return r.json()["token"]

    def test_register_validation_and_conflict(self):
        r = self.post("/api/auth/register", {"username": "a!", "password": "x"})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(set(r.json()["fields"]), {"username", "password"})
        self.user()
        self.assertEqual(self.post("/api/auth/register", {"username": "intern1", "password": "longenough1"}).status_code, 409)

    def test_login(self):
        self.user()
        self.assertEqual(self.post("/api/auth/login", {"username": "intern1", "password": "nope"}).status_code, 401)
        self.assertIn("token", self.post("/api/auth/login", {"username": "intern1", "password": "longenough1"}).json())

    def test_auth_required(self):
        self.assertEqual(self.client.get("/api/assignments").status_code, 401)
        self.assertEqual(self.client.get("/api/assignments", HTTP_AUTHORIZATION="Bearer bad").status_code, 401)

    def test_assignment_crud_and_validation(self):
        t = self.user()
        bad = self.post("/api/assignments", {"title": "", "level": "wild", "due": "12/20"}, t)
        self.assertEqual(bad.status_code, 422)
        self.assertEqual(set(bad.json()["fields"]), {"title", "level", "due"})
        a = self.post("/api/assignments", {"title": "Paginate", "level": "medium", "due": "2026-12-20"}, t)
        self.assertEqual(a.status_code, 201)
        pk = a.json()["id"]
        h = {"HTTP_AUTHORIZATION": f"Bearer {t}"}
        p = self.client.patch(f"/api/assignments/{pk}", json.dumps({"status": "done"}), content_type="application/json", **h)
        self.assertEqual(p.json()["status"], "done")
        self.assertEqual(self.client.delete(f"/api/assignments/{pk}", **h).status_code, 204)
        self.assertEqual(self.client.get(f"/api/assignments/{pk}", **h).status_code, 404)

    def test_ownership_isolation(self):
        t1, t2 = self.user("intern1"), self.user("intern2")
        pk = self.post("/api/assignments", {"title": "Private"}, t1).json()["id"]
        self.assertEqual(self.client.get(f"/api/assignments/{pk}", HTTP_AUTHORIZATION=f"Bearer {t2}").status_code, 404)
        self.assertEqual(self.client.get("/api/assignments", HTTP_AUTHORIZATION=f"Bearer {t2}").json()["total"], 0)

    def test_pagination_and_filter(self):
        t = self.user()
        for i in range(7):
            self.post("/api/assignments", {"title": f"T{i}", "level": "hard" if i % 2 else "easy"}, t)
        h = {"HTTP_AUTHORIZATION": f"Bearer {t}"}
        r = self.client.get("/api/assignments?limit=3&offset=3", **h).json()
        self.assertEqual((r["total"], len(r["items"])), (7, 3))
        self.assertEqual(self.client.get("/api/assignments?level=hard", **h).json()["total"], 3)
        self.assertEqual(self.client.get("/api/assignments?limit=abc", **h).status_code, 422)

    def test_submission_idempotency_and_status(self):
        t = self.user()
        pk = self.post("/api/assignments", {"title": "Ship"}, t).json()["id"]
        url = f"/api/assignments/{pk}/submissions"
        bad = self.post(url, {"repo_url": "http://evil.example/x"}, t)
        self.assertEqual(bad.status_code, 422)
        first = self.post(url, {"repo_url": "https://github.com/a/b"}, t, HTTP_IDEMPOTENCY_KEY="k1")
        again = self.post(url, {"repo_url": "https://github.com/a/b"}, t, HTTP_IDEMPOTENCY_KEY="k1")
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(first.json()["id"], again.json()["id"])
        detail = self.client.get(f"/api/assignments/{pk}", HTTP_AUTHORIZATION=f"Bearer {t}").json()
        self.assertEqual((detail["status"], len(detail["submissions"])), ("in_review", 1))

    def test_stats_and_errors_are_json(self):
        t = self.user()
        self.post("/api/assignments", {"title": "A"}, t)
        s = self.client.get("/api/stats", HTTP_AUTHORIZATION=f"Bearer {t}").json()
        self.assertEqual(s["by_status"]["open"], 1)
        r = self.client.get("/api/nope")
        self.assertEqual((r.status_code, r.json()["error"]), (404, "not_found"))
        self.assertEqual(self.post("/api/auth/login", "[]").status_code, 400)
