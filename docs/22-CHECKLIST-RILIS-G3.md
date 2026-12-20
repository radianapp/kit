# 22 — Checklist Rilis G3 dan Keputusan Pemilik (v0.1.0)

*Status: Menunggu keputusan pemilik | Tanggal: 2026-12-20 | Tiket: W-041*

Dokumen ini merangkum kesiapan rilis `v0.1.0` (Gerbang G3) dan keputusan yang hanya bisa diambil pemilik proyek. Agen tidak membuat tag, tidak menerbitkan ke PyPI, dan tidak mengubah visibilitas repo.

## 1. Status kesiapan

| Butir | Status | Bukti |
|---|---|---|
| Tiket rilis lolos G2 | Selesai | W-032 sampai W-036 disetujui G2 oleh pemilik; W-039, W-040, W-041, dan W-042 sudah lolos verify dan menunggu G2; status W-030 dan W-031 periksa di Web Console |
| Versi konsisten | Selesai | `pyproject.toml` dan `src/radian_kit/__init__.py` sama-sama `0.1.0` (`scripts/bump-version.sh 0.1.0`: "0.1.0 -> 0.1.0") |
| CHANGELOG | Selesai | Butir Belum Dirilis dipindah ke judul 0.1.0 (W-039) |
| Audit dependensi | Selesai (W-029) | `uv export --no-dev` dan `pip-audit`: tidak ada kerentanan diketahui |
| Pemindaian rahasia | Selesai (W-029) | Hanya fixture uji palsu; tidak ada rahasia nyata |
| Suite penuh paralel | Lulus (W-040) | `uv run pytest -n auto` exit 0 pada cabang `rakit/W-040` |
| Artefak | Terbangun (W-040) | wheel 271.778 bita, sdist 265.441 bita; wheel memuat katalog `@official` (W-036) |
| CI GitHub lintas OS | **Belum ada hasil** | Job tidak jalan karena penagihan akun; job `e2e-flutter` belum pernah jalan |
| `.env.example` bawaan template | **Tindakan pemilik** | Masih ada di `django-web` dan `django-api` dan ikut di wheel |

## 2. Checksum artefak (cabang `rakit/W-040`)

| Berkas | SHA-256 |
|---|---|
| `radian_kit-0.1.0-py3-none-any.whl` | `4077d8ffddfc43a858528c62559f98518220bce4c5d15419d0069be33830d6e8` |
| `radian_kit-0.1.0.tar.gz` | `c8ee7d938b0a1d48b01637bd7bf94971aa5f6087b533778f85dd690d0d1ebc31` |

Checksum berubah bila ada commit baru yang menyentuh isi paket; bangun ulang dan catat lagi sebelum tag.

## 3. Keputusan pemilik

| # | Keputusan | Pilihan | Rekomendasi |
|---|---|---|---|
| D1 | Nama paket di PyPI | `radian-kit` atau nama lain | Cek ketersediaan sendiri di pypi.org sebelum membuat tag; agen tidak mengirim nama proyek ke layanan luar |
| D2 | Trusted Publisher PyPI | Daftarkan publisher: repo `radianapp/kit`, workflow `release.yml`, environment `pypi` | Wajib sebelum tag; workflow memakai OIDC, tanpa token statis |
| D3 | Visibilitas repo | Privat (sekarang) atau publik | Publik bila PyPI dan GitHub Pages dipakai; tinjau isi riwayat Git lebih dulu |
| D4 | Isi 0.1.0 | Fase 1 dan Fase 2 dijadikan satu rilis 0.1.0 (sekarang), atau Fase 2 jadi 0.2.0 | 0.1.0 belum pernah di-tag, jadi satu rilis perdana wajar; ubah lewat `scripts/bump-version` bila memilih 0.2.0 |
| D5 | Tag | `v0.1.0` pada `main` setelah semua PR masuk dan CI hijau | Push tag memicu penerbitan ke PyPI; lakukan hanya setelah D1 sampai D3 |

## 4. Urutan eksekusi

1. Perbaiki penagihan GitHub, jalankan ulang CI semua PR, pastikan hijau (termasuk `e2e-flutter`).
2. Merge berurutan: #12, #13, #14, #15, #16, #17, #18, #19, lalu cabang W-039 sampai W-041; PR #10 (W-029) lebih dulu atau bersamaan karena sudah tercakup W-039.
3. Hapus dua `.env.example` (pemilik).
4. Putuskan D1 sampai D4.
5. Pastikan `main` bersih dan suite penuh hijau; bangun ulang artefak dan catat checksum.
6. Buat dan push tag `v0.1.0` (pemilik). Workflow Release memeriksa tag sama dengan versi paket, menerbitkan ke PyPI, lalu membuat GitHub Release.
7. Uji pasang dari PyPI di mesin bersih: `uv tool install radian-kit` lalu `kit init <folder> --preset django`.
8. Opsional: `rakit close <KEY>` per tiket untuk mengesahkan G3 di RAKIT (hanya atas permintaan pemilik).

## 5. Rollback

Bila rilis bermasalah: yank versi di PyPI (tidak dihapus), pengguna kembali dengan `uv tool install radian-kit==<versi-sebelumnya>`, perbaiki, dan terbitkan patch baru.
