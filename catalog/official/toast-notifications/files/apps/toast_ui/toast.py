"""Kirim toast lewat header HX-Trigger (JSON). Pesan dibersihkan: hanya teks, tanpa HTML."""
import json

LEVELS = {"info", "success", "warning", "error"}


def add_toast(response, message: str, level: str = "info"):
    if level not in LEVELS:
        raise ValueError(f"level toast tidak valid: {level!r}")
    existing = response.headers.get("HX-Trigger")
    payload = json.loads(existing) if existing and existing.startswith("{") else {}
    payload["toast"] = {"message": str(message)[:300], "level": level}
    response.headers["HX-Trigger"] = json.dumps(payload, ensure_ascii=True)
    return response
