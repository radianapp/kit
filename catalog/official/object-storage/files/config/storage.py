"""Susun STORAGES untuk S3/MinIO dari environment. Pakai di settings: ``STORAGES = build_storages(env)``."""
from collections.abc import Mapping


def build_storages(env: Mapping[str, str]) -> dict:
    """Tanpa ``S3_BUCKET`` kembali ke penyimpanan berkas lokal (aman untuk development dan tes)."""
    default = {"BACKEND": "django.core.files.storage.FileSystemStorage"}
    bucket = env.get("S3_BUCKET", "")
    if bucket:
        options = {"bucket_name": bucket, "default_acl": None, "querystring_auth": True}
        if env.get("S3_ENDPOINT_URL"):
            options["endpoint_url"] = env["S3_ENDPOINT_URL"]
        default = {"BACKEND": "storages.backends.s3.S3Storage", "OPTIONS": options}
    return {
        "default": default,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
