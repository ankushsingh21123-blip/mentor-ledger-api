"""Vercel entry point. The demo database lives in /tmp, so it is per instance and resets."""
import os
import sys

os.environ.setdefault("DB_PATH", "/tmp/mentor-ledger.sqlite3")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from django.core.management import call_command  # noqa: E402
from config.wsgi import application  # noqa: E402

call_command("migrate", interactive=False, verbosity=0)
app = application
