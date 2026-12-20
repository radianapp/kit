"""Pengaturan produksi: semua rahasia dari environment; gagal cepat bila kurang."""
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import env

ENVIRONMENT = "production"

if not SECRET_KEY:  # noqa: F405
    raise ImproperlyConfigured("SECRET_KEY wajib diisi pada produksi.")
if not ALLOWED_HOSTS:  # noqa: F405
    raise ImproperlyConfigured("ALLOWED_HOSTS wajib diisi pada produksi (pisahkan dengan koma).")

DEBUG = False
# Hanya bila proxy di depan SELALU menimpa X-Forwarded-Proto:
# SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},  # stdout: dibaca journald / docker logs
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}
