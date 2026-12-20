# scripts/

Skrip operasional standar. Tiap skrip tersedia dalam dua rasa: `.sh` (Linux/macOS/Git Bash) dan `.ps1`
(PowerShell 7+/Windows PowerShell).

| Skrip | Fungsi | Contoh |
|---|---|---|
| `bump-version.{sh,ps1}` | Naikkan versi SemVer di `pyproject.toml` dan `src/radian_kit/__init__.py`; menolak versi tak valid atau berkas dengan baris versi ganda. | `scripts/bump-version.sh 0.2.0` / `pwsh scripts/bump-version.ps1 0.2.0` |
| `run-server.ps1` | Pembungkus `dev-local.ps1` untuk membuka Visual Board (`radian-kit ui --reload`): server dimulai ulang dan halaman dimuat ulang otomatis saat kode `.py` berubah. | `pwsh scripts/run-server.ps1` / `-NoReload`, `-NoWindow`, `-Port 8765` |
| `dev-local.{sh,ps1}` | `uv sync`, buat `state.db` terpisah di `.dev/`, daftarkan/sinkronkan workspace `@official` dari `catalog/official`, lalu jalankan `radian-kit` (default: `catalog search`). | `scripts/dev-local.sh init ../demo -t @official/django-web -y` |

Variabel lingkungan:

- `RADIAN_KIT_ROOT` — folder repositori (default: folder di atas `scripts/`); dipakai uji.
- `RADIAN_KIT_DB` — lokasi `state.db` (default `.dev/state.db`; tambahkan `.dev/` ke `.gitignore` bila belum).

Alur rilis: `bump-version` → pindahkan butir *Belum Dirilis* di `CHANGELOG.md` ke judul versi → `git tag vX.Y.Z` →
push tag; workflow `.github/workflows/release.yml` membangun dan menerbitkan ke PyPI lewat OIDC Trusted Publishing.
