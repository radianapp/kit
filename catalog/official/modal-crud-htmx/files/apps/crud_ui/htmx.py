"""Pembantu view HTMX untuk form modal: kembalikan 422 saat form tidak valid agar HTMX menukar isi modal."""
from django.shortcuts import render


def render_form(request, template_name, form, status=None, **context):
    if status is None:
        status = 422 if request.method == "POST" and not form.is_valid() else 200
    return render(request, template_name, {"form": form, **context}, status=status)
