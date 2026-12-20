"""Pengaturan staging: meniru production; hanya yang memang harus beda yang ditimpa.

Database, secret, dan email staging harus TERPISAH dari production (isi lewat .env staging).
"""
from .production import *  # noqa: F403
from .production import env

ENVIRONMENT = "staging"  # label untuk log, monitoring, dan banner di template

LOGGING["root"]["level"] = env("LOG_LEVEL", default="DEBUG")  # noqa: F405

# HSTS pendek: salah konfigurasi di domain staging tidak mengunci browser berbulan-bulan
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=300)
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
