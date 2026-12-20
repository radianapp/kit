"""Pilih modul pengaturan lewat DJANGO_SETTINGS_MODULE (config.settings.development|staging|production|test).

Bawaan manage.py, wsgi.py, dan asgi.py adalah production: lupa mengatur variabel gagal keras (SECRET_KEY wajib)
daripada jatuh ke DEBUG=True. Developer mengisi DJANGO_SETTINGS_MODULE=config.settings.development di .env.
"""
