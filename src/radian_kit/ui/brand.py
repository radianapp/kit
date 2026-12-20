"""Identitas visual radian-kit: satu sumber logo SVG untuk Visual Board dan situs ``kit.radian.web.id``.

Keluarga Radian memakai ubin bergradasi 64x64 (Design = biru, Skill = hijau); Kit = oranye. Motif: empat blok
yang dirakit, satu blok sedang "masuk" ke tempatnya. ``site/favicon.svg`` harus identik dengan ``LOGO_SVG``
(dijaga oleh tes).
"""

from __future__ import annotations

from urllib.parse import quote

LOGO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">'
    '<defs><linearGradient id="rk-g" x1="8" y1="8" x2="56" y2="56" gradientUnits="userSpaceOnUse">'
    '<stop offset="0%" stop-color="#C2410C"/><stop offset="100%" stop-color="#FB923C"/></linearGradient></defs>'
    '<rect width="64" height="64" rx="16" fill="url(#rk-g)"/>'
    '<rect x="15" y="33" width="15" height="15" rx="4" fill="#FFFFFF"/>'
    '<rect x="34" y="33" width="15" height="15" rx="4" fill="#FFFFFF"/>'
    '<rect x="15" y="14" width="15" height="15" rx="4" fill="#FFFFFF"/>'
    '<rect x="37" y="11" width="15" height="15" rx="4" fill="#FFFFFF" fill-opacity="0.6"/>'
    '<path d="M41.5 29.5l-3 3" stroke="#FFFFFF" stroke-width="2.5" stroke-linecap="round"/>'
    "</svg>"
)


def logo_data_uri() -> str:
    """URI ``data:`` untuk favicon/logo (CSP Visual Board hanya mengizinkan ``img-src data:``)."""
    return "data:image/svg+xml," + quote(LOGO_SVG, safe="")
