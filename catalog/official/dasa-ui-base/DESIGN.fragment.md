# Pola dasar Dasa UI

- Semua halaman turunan `templates/base.html`; isi di `{% block content %}`.
- Tombol aksi utama memakai `btn btn--cta`; aksi sekunder `btn`. Kartu memakai `card`.
- Form: label `field__label`, pesan galat `field__error`; jangan membuat gaya input baru.
- Tema: atribut `data-theme` pada `<html>` (`light`, `dark`, atau `auto`).
