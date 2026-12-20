#!/usr/bin/env python
"""Titik masuk perintah administrasi Django."""
import os
import sys
from pathlib import Path


def main() -> None:
    # Muat .env lebih dulu agar DJANGO_SETTINGS_MODULE di .env berlaku (env OS tetap menang).
    import environ

    environ.Env.read_env(Path(__file__).resolve().parent / ".env")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
