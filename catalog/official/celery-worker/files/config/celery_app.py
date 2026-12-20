"""Aplikasi Celery. Aktifkan dengan ``from .celery_app import app as celery_app`` di config/__init__.py."""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")

app = Celery("[[ project_slug ]]")
app.conf.broker_url = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
app.conf.task_always_eager = os.environ.get("CELERY_EAGER", "").lower() in {"1", "true", "yes"}
app.conf.task_default_queue = "[[ project_slug ]]"
app.autodiscover_tasks()
