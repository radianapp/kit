# 17 — Stack Adapter Contract & Multi-Stack Architecture

*Version: 1.5 | Status: Active | Date: 2026-12-13 | Decision: D-07*

Dokumen ini membekukan kontrak antarmuka **Stack Adapter** agar *Shared Core* `radian-kit` (Visual Board, CLI, resolver manifest, Copier, `kit.lock.toml`, dan Local MCP Server) bersifat **100% stack-agnostic**, sementara detail framework diisolasi dalam modul adapter tipis.

## 1. Generalisasi Skema Manifest (v1.0 → v1.1)

Untuk memisahkan Core dari asumsi Django/Python, tiga titik *coupling* pada skema v1.0 digeneralisasi pada skema **v1.1** (`schemas/models.py`):

| Area Skema | Bentuk v1.0 (Django-only) | Bentuk v1.1 (Stack-Agnostic) | Dampak ke Core |
|---|---|---|---|
| `compatibility` | `python`, `django`, `stack_tags` | `stack` (`django` \| `fastapi` \| `flutter` \| `nextjs` \| `laravel` \| custom), `runtime: dict[str, str]`, `stack_tags` | Visual Board memfilter katalog otomatis berdasarkan `project.stack`. |
| `install` paket | `uv_packages: list[str]` | `packages: list[str]`, `dev_packages: list[str]` | Adapter menerjemahkan ke `uv`, `flutter pub`, `pnpm`/`npm`, atau `composer`. |
| `install.wiring` | `DjangoWiringSpec` tetap | `wiring: dict[str, Any]` divalidasi oleh schema milik masing-masing `StackAdapter` | Core tidak pernah mengenal istilah khusus framework (`django_apps`, `GoRoute`, dll.). |

*Catatan kompatibilitas:* Validator Pydantic di `schemas/models.py` tetap mendukung pembacaan manifest `schema_version: "1.0"` lama dengan memetakan `uv_packages` secara otomatis ke `packages` dan `stack="django"` agar migrasi mulus.

## 2. Kontrak Antarmuka `StackAdapter`

Setiap ekosistem framework cukup mengimplementasikan satu kelas adapter yang memenuhi protokol berikut:

```python
from pathlib import Path
from typing import Any, Protocol
from pydantic import BaseModel

class StackAdapter(Protocol):
    name: str  # "django" | "fastapi" | "flutter" | "nextjs" | "laravel"

    def detect(self, project_root: Path) -> DetectionResult:
        """Deteksi apakah folder proyek cocok dengan stack ini beserta versi runtime."""

    def validate_wiring(self, raw_wiring: dict[str, Any]) -> BaseModel:
        """Validasi blok install.wiring sesuai skema resmi stack ini."""

    def sync_packages(
        self,
        add: list[str],
        remove: list[str],
        dev: bool = False,
        dry_run: bool = True,
    ) -> CommandPlan:
        """Susun (atau jalankan) perintah tambah/hapus dependensi via package manager stack."""

    def apply_wiring(
        self,
        project_root: Path,
        object_id: str,
        wiring: BaseModel,
        dry_run: bool = True,
    ) -> FileDiffPlan:
        """Tambahkan registrasi object_id ke file Isolated Registry milik stack."""

    def revert_wiring(
        self,
        project_root: Path,
        object_id: str,
        dry_run: bool = True,
    ) -> FileDiffPlan:
        """Cabut hanya registrasi milik object_id tanpa menyentuh kode buatan developer."""

    def doctor(self, project_root: Path) -> list[CheckResult]:
        """Jalankan pemeriksaan kesehatan dan verifikasi standar stack."""
```

### Invarian Wajib Semua Adapter
1. **Dry-Run First:** `sync_packages`, `apply_wiring`, dan `revert_wiring` wajib mendukung `dry_run=True` agar Panel Pratinjau Perubahan di Visual Board bekerja seragam lintas stack.
2. **Zero Invasive Edit:** Adapter hanya boleh menulis ke file **Isolated Registry** milik `radian-kit` (bukan menyunting file utama buatan developer memakai regex).
3. **Safe Uninstall:** `revert_wiring` tidak pernah menghapus migrasi database, data produksi, atau file yang berstatus `is_ejected: true`.
4. **Plugin Discovery:** Adapter eksternal/komunitas dapat didaftarkan melalui Python entry-point `radian_kit.adapters` di `pyproject.toml`.

## 3. Pemetaan 5 Stack & Pola Isolated Registry

| Stack | Deteksi Proyek | Package Manager | Isolated Registry (Wiring) | Pengait 1-Baris di Proyek Existing | Perintah `doctor` |
|---|---|---|---|---|---|
| **Django** | `manage.py` + `pyproject.toml` | `uv` (`pyproject.toml`) | `config/kit_apps.py`, `config/kit_urls.py` | Import `KIT_APPS` & `kit_urlpatterns` | `manage.py check`, `pytest` |
| **FastAPI** | `pyproject.toml` (`fastapi`) | `uv` (`pyproject.toml`) | `app/kit_registry.py` | `register_kit(app)` di `app/main.py` | `python -c "import app.main"`, `pytest` |
| **Flutter** | `pubspec.yaml` (`sdk: flutter`) | `flutter pub` | `lib/kit/kit_routes.dart`, `lib/kit/kit_providers.dart` | `...kitRoutes` (GoRouter) & `...kitProviderOverrides` (Riverpod) | `flutter analyze`, `flutter test` |
| **Next.js / React** | `package.json` (`next` / `react`) | `pnpm` / `npm` / `bun` | `src/kit/registry.ts` + `src/app/(kit)/` | Bungkus `<KitProviders>` di `src/app/layout.tsx` | `tsc --noEmit`, `npm run lint` |
| **Laravel** | `artisan` + `composer.json` | `composer` (+ `npm` opsional) | `bootstrap/kit_providers.php`, `routes/kit.php` | Require `routes/kit.php` & merge `kit_providers.php` di `bootstrap/app.php` | `php artisan route:list`, `php artisan test` |

## 4. Contoh Blok `install.wiring` per Stack

### Django (`compatibility.stack: django`)
```yaml
wiring:
  django_apps: ["kit_audit"]
  url_includes:
    - prefix: "audit/"
      module: "kit_audit.urls"
  middleware: []
```

### FastAPI (`compatibility.stack: fastapi`)
```yaml
wiring:
  routers:
    - module: "app.kit.audit.router"
      symbol: "router"
      prefix: "/api/v1/audit"
  middlewares: []
  lifespan_hooks: []
```

#### Implementasi FastAPI Adapter (W-033)
- **Registry terisolasi tunggal:** `app/kit_registry.py` berisi tiga daftar *string* (`KIT_ROUTERS` = `(modul, simbol, prefix)`, `KIT_MIDDLEWARES`, `KIT_LIFESPAN_HOOKS`) dengan blok bermarka per objek, sama seperti Django. Registry tidak mengimpor apa pun; `app/kit_loader.py` (milik Template Utama) memuatnya lewat `load_kit(app)` dan `lifespan_hooks()`, jadi `app/main.py` tidak pernah disunting installer.
- **Deteksi:** `pyproject.toml` + `app/main.py` + dependensi `fastapi`. Paket lewat `uv add/remove`; `doctor` memeriksa registry, pemuat, impor `app.main`, dan pytest.
- **Konflik:** prefix router yang sama (atau modul:simbol bila tanpa prefix), middleware, dan hook ganda ditolak lintas objek.
- **Katalog:** Template `@official/fastapi-api` (pydantic-settings, `/health`, tes bawaan) dan objek contoh `fastapi-request-id` (middleware ASGI) serta `fastapi-items-example` (router CRUD + hook lifespan). `kit init -t @official/fastapi-api` memilih adapter dari stack template; `kit validate` memakai `fastapi-api` sebagai proyek dasar bagi objek FastAPI.

### Flutter (`compatibility.stack: flutter`)
```yaml
wiring:
  routes:
    - path: "/settings"
      import_uri: "package:app/features/settings/presentation/settings_screen.dart"
      builder: "SettingsScreen"
  providers:
    - import_uri: "package:app/features/settings/providers/theme_provider.dart"
      symbol: "themeNotifierProvider"
```

#### Implementasi Flutter Adapter (W-034)
- **Registry terisolasi dua berkas:** `lib/kit/kit_routes.dart` (`kitRoutes`, daftar `GoRoute`) dan `lib/kit/kit_providers.dart` (`kitProviders`, penginisialisasi `(ref) => ref.watch(provider)`), masing-masing dengan blok impor dan blok entri bermarka per objek (`// >>> radian-kit: @ns/slug`). `lib/core/router/app_router.dart` dan `lib/app.dart` milik Template Utama memuatnya (`...kitRoutes`, loop `kitProviders`), jadi berkas itu tidak pernah disunting installer. Rute memakai screen berkonstruktor `const` tanpa argumen wajib.
- **Deteksi:** `pubspec.yaml` + `lib/main.dart` + dependensi `flutter: sdk: flutter`; versi dari `environment.flutter`. Paket lewat `flutter pub add/remove` (`nama` atau `nama:^1.2.3`, dev memakai `dev:`); `doctor` memeriksa registry, pemuat, `flutter analyze`, dan `flutter test`.
- **Parameter `package_name`:** impor Dart berbentuk `package:<nama>/...`, sehingga `[[ package_name ]]` boleh dipakai di wiring dan berkas objek; bawaannya dibaca dari `name:` di `pubspec.yaml` proyek.
- **Katalog:** Template `@official/flutter-app` (feature-first, Riverpod 3, GoRouter, tema bertoken, `dart_defines.sample.json`) dan objek contoh `flutter-settings-screen` (Notifier + layar + tes). `kit init mobile -t @official/flutter-app` memilih adapter dari stack template. Diuji dengan Flutter SDK nyata (`pub get`, `analyze`, `test`); folder platform dibuat pengguna dengan `flutter create . --platforms=android,ios`.

### Next.js / React (`compatibility.stack: nextjs`)
```yaml
wiring:
  providers:
    - import_path: "@/kit/theme/ThemeProvider"
      component: "ThemeProvider"
  nav_items:
    - label: "Pengaturan"
      href: "/settings"
  route_groups: ["(kit)"]
```

### Laravel (`compatibility.stack: laravel`)
```yaml
wiring:
  service_providers:
    - "App\\Kit\\Audit\\AuditServiceProvider"
  route_files:
    - "routes/kit/audit.php"
  middleware_aliases: {}
```

## 5. Urutan Rilis Adapter Bertahap

1. **v0.1 (MVP):** Membekukan kontrak `StackAdapter` & skema v1.1 di Core, dengan implementasi konkret **Django Adapter** (`django-web`, `django-api`, dan 8 komponen Gelombang 1).
2. **v0.2:** Merilis **FastAPI Adapter** (sudah tersedia, W-033; ekosistem Python/`uv` terdekat) dan **Flutter Adapter** (sudah tersedia, W-034; validasi adapter non-Python pertama untuk membuktikan Core 100% agnostik).
3. **v0.3:** Merilis **Next.js/React Adapter** dan **Laravel Adapter**, sekaligus membuka dokumentasi SDK bagi komunitas via entry-point `radian_kit.adapters`.
