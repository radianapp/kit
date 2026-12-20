# QA, Testing & UAT Plan — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.0 | Reviewed | 2026-12-13 | Rahadian Hadi |

## Test Pyramid
1. **Unit Tests (~60%):** Validasi skema manifest Pydantic, Dependency & Conflict Resolver, kalkulasi checksum SHA-256, generator file registry terisolasi (`kit_apps.py`/`kit_urls.py`), dan parser `kit.yaml`/`kit.lock.toml`.
2. **Integration Tests (~30%):** Eksekusi end-to-end di folder temporer (`tmp_path`) meliputi Copier scaffold, pemasangan paket dummy, deteksi modifikasi lokal, `verify`, `upgrade`/`rollback` pada repo Git temporer, serta pemanggilan tool MCP lokal.
3. **UI & E2E Smoke Tests (~10%):** Pengujian endpoint server lokal + alur Visual Board (drag/preset → preview diff → apply → verify) serta uji instalasi paket di Windows, macOS, dan Linux pada CI.

## Test Case Matrix

| TC ID | Story | Kategori | Skenario Uji | Hasil yang Diharapkan | Fase |
|---|---|---|---|---|---|
| TC-01 | US-01 | Fungsional | Tambah 2 workspace dengan objek bernama sama (`auth`) | Keduanya terindeks terpisah (`@local/auth` vs `@community/auth`) dengan label kepercayaan benar | v0.1 |
| TC-02 | US-02 | Fungsional | Buka detail objek valid & objek dengan manifest rusak | Objek valid menampilkan panduan & parameter; manifest rusak ditolak dengan pesan jelas | v0.1 |
| TC-03 | US-03 | Fungsional | Inisialisasi proyek baru memilih Template Utama A vs B | Struktur kerangka proyek sesuai template terpilih dan tercatat di `kit.yaml` | v0.1 |
| TC-04 | US-04 | Fungsional | Tambah kartu objek lewat Visual Board & lewat CLI | Kedua jalur menghasilkan file `kit.yaml` yang identik dan tampil sinkron di UI | v0.1 |
| TC-05 | US-05 | Negatif | Pasang objek yang butuh prasyarat hilang atau bentrok URL prefix | Prasyarat ditawarkan otomatis; konflik memblokir tombol Terapkan | v0.1 |
| TC-06 | US-06 | Fungsional | Jalankan Dry-Run lalu Terapkan objek ke proyek target | Preview menampilkan daftar perubahan akurat; pasca-terapkan `kit.lock.toml` & `audit_events` terisi | v0.1 |
| TC-07 | US-07 | Integritas | Pasang lalu cabut objek fitur pada proyek Django target | Hanya `config/kit_apps.py` & `config/kit_urls.py` berubah; `settings.py` utama tidak tersentuh | v0.1 |
| TC-08 | US-08 | Fungsional | Edit manual 1 file UI salinan lalu jalankan `verify` | Status proyek berubah menjadi *Sudah diubah lokal* dengan nama file spesifik di detail | v0.1 |
| TC-09 | US-09 | Integrasi | Panggil tool MCP `search_objects`, `apply`, dan `verify` | Respon terstruktur valid dan hasil identik dengan perintah CLI | v0.1 |
| TC-10 | US-10 | Fungsional | Naikkan versi objek di workspace lalu jalankan cek upgrade | Pre-flight check memverifikasi kompatibilitas stack dan memperbarui objek dengan aman | v0.2 |
| TC-11 | US-11 | Negatif | Coba upgrade saat Git kotor; lalu uji Eject & Rollback | Upgrade memberi peringatan saat Git kotor; file *ejected* tidak tertimpa; rollback memulihkan kondisi awal | v0.2 |
| TC-12 | US-12 | Keamanan | Jalankan `validate` pada objek komunitas berisi shell hook / pola rahasia | Validator memblokir paket dengan laporan pelanggaran keamanan yang spesifik | v0.2 |
| TC-13 | US-13 | Fungsional | Jalankan Auto-Harvest pada folder fitur proyek dummy | Draf objek kit + manifest terbentuk di workspace lokal dan lolos `validate` | v0.3 |
| TC-14 | US-14 | Fungsional | Jalankan AI Merge pada konflik & ekspor Laporan Audit | Usulan merge tampil untuk disetujui user; laporan audit bebas rahasia & sesuai data SQLite | v0.3 |
| TC-15 | FR-01/06 | Keamanan | Pasang paket komunitas mencoba path traversal (`../../outside`) | Mesin installer menolak mutlak penulisan file di luar root proyek target | v0.1 |

## Test Data
Seluruh pengujian hanya menggunakan **data dummy sintetis** yang dibuat otomatis di direktori temporer:
- 2 Template Utama minimal dummy (`django-web-dummy`, `django-api-dummy`).
- 3 objek fitur/UI dummy (`@local/sample-auth`, `@community/sample-auth`, `@local/sample-ui-modal`).
- 1 objek negatif dummy untuk uji keamanan (berisi path traversal dan deklarasi hook tak diizinkan).
- Tidak ada kredensial asli, data pengguna nyata, atau proyek produksi yang dipakai dalam suite pengujian.

## Release Gate
Rilis v0.1 (dan setiap rilis minor berikutnya) dinyatakan **siap rilis** hanya jika seluruh kriteria berikut terpenuhi:
1. 100% test case wajib pada fase tersebut lulus (`TC-01`–`TC-09` dan `TC-15` untuk v0.1) di CI Linux, macOS, dan Windows.
2. Cakupan tes (*coverage*) pada *Core Engine* (resolver, installer, lockfile, verifier) minimal **85%**.
3. Uji coba nyata (*dogfooding*) berhasil pada minimal **2 proyek Django milik pengelola** dari nol hingga `verify` hijau.
4. Tidak ada temuan keamanan kritis (path traversal, eksekusi shell diam-diam, kebocoran `.env` ke audit log).
5. Dokumentasi instalasi (`uv tool install`) dan panduan 5 menit pertama teruji di mesin bersih.
