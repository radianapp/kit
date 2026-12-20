# Deployment, Distribution & CI/CD — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.0 | Reviewed | 2026-12-13 | Rahadian Hadi |

## Environments
Karena `radian-kit` adalah aplikasi *local-first* (**ADR-01**), tidak ada server produksi terpusat yang harus dioperasikan:
- **Local Development:** Mesin pengelola (`uv run pytest`, `uv run radian-kit ui --dev`).
- **CI Test Matrix (GitHub Actions):** Runner otomatis pada `ubuntu-latest`, `macos-latest`, dan `windows-latest` dengan Python 3.12 dan 3.13.
- **Distribution Channels:** PyPI (rilis resmi untuk `uv tool install radian-kit`), TestPyPI (pra-rilis / kandidat rilis), dan GitHub Releases (changelog + arsip sumber).

## Services and Workers
- Tidak ada layanan backend cloud atau background worker terpusat.
- Saat pengguna menjalankan `radian-kit ui`, aplikasi menyalakan satu proses HTTP lokal ringan pada `127.0.0.1` dengan port acak yang tersedia, lalu membukanya di jendela desktop (`pywebview`) dan otomatis mematikan server saat jendela ditutup.
- Saat AI coding agent terhubung, `radian-kit mcp` berjalan sebagai proses lokal berbasis `stdio` yang hidup selama sesi agen aktif.

## Network and Security
- Server UI lokal **wajib bind hanya ke `127.0.0.1`** (tidak pernah `0.0.0.0`) untuk mencegah akses dari jaringan lokal sekitar.
- Setiap sesi UI memakai token acak sementara (header + cookie `HttpOnly`, `SameSite=Strict`) guna mencegah serangan *CSRF/DNS rebinding* dari tab browser lain.
- Publikasi paket ke PyPI menggunakan **GitHub OIDC Trusted Publishing** (tanpa menyimpan token PyPI statis di secrets repositori).
- Koneksi keluar hanya terjadi saat pengguna secara eksplisit menjalankan sinkronisasi workspace Git remote, instalasi paket `uv`, atau mengaktifkan LLM cloud (BYOK).

## Scheduling
- Tidak ada cron server. Sinkronisasi katalog workspace remote bersifat *on-demand* (tombol **Sinkronkan** atau `radian-kit sync`), dengan indikator usia cache di UI jika terakhir disinkronkan lebih dari 7 hari.

## Backup and Restore
- **Data Proyek Target:** `kit.yaml` dan `kit.lock.toml` berada di dalam repositori Git proyek target sehingga otomatis ikut cadangan Git.
- **Database Lokal (`~/.radian-kit/state.db`):** Sebelum setiap migrasi skema otomatis saat upgrade versi `radian-kit`, aplikasi menyalin cadangan `state.db.bak`. Pengguna juga dapat mengekspor/memulihkan pengaturan workspace via `radian-kit backup export` dan `radian-kit backup restore`.
- **Uji Pulih:** Pipeline integration test mencakup skenario hapus `state.db`, lalu pulihkan dari berkas ekspor dan `kit.lock.toml` proyek untuk memastikan seluruh status dapat direkonstruksi 100%.

## Monitoring and Alerts
- Tidak ada telemetri tersembunyi (*zero telemetry by default*) demi menghormati privasi developer open-source.
- Pelacakan kesehatan rilis dilakukan melalui GitHub Issues, statistik unduhan PyPI, dan status CI harian (*scheduled weekly smoke test* terhadap versi terbaru Django/Copier/`uv`).

## Rollback
- **Rollback Pengguna di Proyek Target (v0.2):** `radian-kit rollback` mengembalikan proyek ke snapshot/commit Git sebelum mutasi terakhir.
- **Rollback Versi Aplikasi:** Jika rilis baru di PyPI memiliki regresi kritis, pengguna dapat langsung kembali ke versi stabil sebelumnya lewat `uv tool install radian-kit==<versi-stabil>`, dan rilis bermasalah ditandai *yanked* di PyPI.

## Cost Estimate
Seluruh angka di bawah adalah estimasi rentang awal (*asumsi skala 100–500 developer aktif dalam 12 bulan*, selaras dengan `01-VISION-MISSION.md`):

| Item | Estimasi Biaya | Asumsi |
|---|---|---|
| Hosting repositori & CI/CD | Rp 0 / bulan | Repositori publik open-source menggunakan kuota gratis GitHub Actions & PyPI. |
| Server operasional pengguna | Rp 0 / bulan | Arsitektur 100% *local-first*. |
| Biaya AI / LLM | Rp 0 bagi pengelola | Pengguna memakai Ollama lokal gratis atau API key masing-masing (BYOK). |
| Domain & dokumentasi statis (opsional) | Rp 0 – Rp 250.000 / tahun | GitHub Pages gratis; biaya hanya untuk domain kustom bila diinginkan. |
