"""Bantu penyaringan queryset dari kotak cari. Hanya memakai ORM (tanpa SQL mentah)."""
from functools import reduce
from operator import or_

from django.db.models import Q, QuerySet

MAX_TERM_LENGTH = 100


def clean_term(raw: str | None) -> str:
    return (raw or "").strip()[:MAX_TERM_LENGTH]


def apply_search(queryset: QuerySet, term: str | None, fields: list[str]) -> QuerySet:
    """Saring ``queryset`` bila ``term`` terisi: cocok bila SALAH SATU field memuat teksnya (tanpa beda huruf)."""
    term = clean_term(term)
    if not term or not fields:
        return queryset
    return queryset.filter(reduce(or_, (Q(**{f"{f}__icontains": term}) for f in fields)))
