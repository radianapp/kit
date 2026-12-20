import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """User kustom. WAJIB ada sejak awal: tidak bisa diganti setelah migrasi pertama. Tambah field di sini."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        verbose_name = "User"
