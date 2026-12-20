"""Pengaturan pengembangan lokal.

Registry radian-kit (KIT_INSTALLED_APPS / KIT_MIDDLEWARE di config/kit_apps.py dan config/kit_middleware.py)
sudah digabung di base.py dan diwarisi di sini.
"""
from .base import *  # noqa: F403

ENVIRONMENT = "development"
DEBUG = True
SECRET_KEY = SECRET_KEY or "dev-only-insecure-key"  # noqa: F405
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
