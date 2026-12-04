import hashlib
import secrets

from django.contrib.auth.models import User
from django.db import models


class Token(models.Model):
    """Bearer token. Only the SHA-256 digest is stored."""
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    digest = models.CharField(max_length=64, unique=True)
    created = models.DateTimeField(auto_now_add=True)

    @staticmethod
    def hash(raw):
        return hashlib.sha256(raw.encode()).hexdigest()

    @classmethod
    def issue(cls, user):
        raw = secrets.token_hex(24)
        cls.objects.create(user=user, digest=cls.hash(raw))
        return raw


class Assignment(models.Model):
    LEVELS = ("easy", "medium", "hard")
    STATES = ("open", "in_review", "done")
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="assignments")
    title = models.CharField(max_length=120)
    level = models.CharField(max_length=10, default="easy")
    status = models.CharField(max_length=10, default="open")
    due = models.DateField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def as_dict(self):
        return {"id": self.id, "title": self.title, "level": self.level,
                "status": self.status, "due": self.due.isoformat() if self.due else None,
                "created": self.created.isoformat()}


class Submission(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="submissions")
    notes = models.TextField(max_length=2000, blank=True)
    repo_url = models.URLField()
    idem_key = models.CharField(max_length=80, null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["assignment", "idem_key"], name="uniq_idem_per_assignment")]

    def as_dict(self):
        return {"id": self.id, "assignment": self.assignment_id, "notes": self.notes,
                "repo_url": self.repo_url, "created": self.created.isoformat()}
