# Architecture Decision Records (ADR) — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.0 | Reviewed | 2026-12-13 | Rahadian Hadi |

Seluruh ADR di dokumen ini selaras dengan [`DECISIONS.md`](../DECISIONS.md) (`D-01`–`D-06`).

## ADR-01: Distribusi CLI & Jendela Desktop Lokal via `uv tool` + `pywebview`
- **Status:** Accepted (Merujuk `D-02`)
- **Context:** Inti mesin `radian-kit` berjalan di ekosistem Python (mengorkestrasi Copier, `uv`, Git, dan analisis proyek Django), namun pengguna menginginkan pengalaman aplikasi desktop lokal yang ringan dan mudah diinstal oleh komunitas open-source di Windows, macOS, dan Linux.
- **Options:**
  1. **Electron / Tauri standalone installer (`.exe`/`.dmg`):** Tampilan native penuh, tetapi membutuhkan bundling runtime Python, pipeline build lintas OS kompleks, dan sertifikat *code signing* berbayar agar tidak diblokir OS.
  2. **Satu paket Python (`uv tool install radian-kit`) + jendela desktop lokal (`pywebview` / app-mode browser ke `127.0.0.1`):** Ukuran paket di bawah 10 MB, instalasi satu perintah, memanfaatkan webview bawaan OS (Edge WebView2 / WebKit / GTK), dan nol hambatan *code signing*.
- **Decision:** Memilih **Opsi 2** untuk v0.1–v0.2. Server HTTP lokal hanya bind ke `127.0.0.1` dengan token sesi acak per peluncuran. Wrapper Tauri opsional dapat dipertimbangkan di masa depan setelah adopsi komunitas besar.
- **Consequences / Trade-offs:** Instalasi sangat cepat bagi developer Python; prasyaratnya mesin pengguna sudah memasang `uv` (atau `pipx`), yang sudah umum di komunitas Django modern.

## ADR-02: Arsitektur 3 Lapis Objek + Lockfile + SQLite Lokal
- **Status:** Accepted (Merujuk `D-01`)
- **Context:** Objek yang ingin disalin lintas proyek memiliki sifat perubahan berbeda: kerangka proyek perlu sinkronisasi template, fitur backend perlu manajemen versi paket, sedangkan halaman/komponen UI perlu bebas diedit lokal.
- **Options:**
  1. **Semua objek dijadikan package `pip`/`uv`:** Rapi untuk backend, tetapi menyakitkan untuk halaman HTML/HTMX/Cotton yang butuh kustomisasi tampilan per proyek.
  2. **Semua objek copy-paste file mentah:** Fleksibel, tetapi perbaikan bug backend tidak pernah tersinkronisasi antar proyek.
  3. **Model 3 lapis hibrida:** (a) **Copier** untuk Template Utama, (b) **Reusable Python/Django Package via `uv`** untuk fitur/model/command stabil, dan (c) **Copy-Own Registry** dengan pelacakan checksum SHA-256 di `kit.lock.toml` untuk halaman/komponen UI. Indeks katalog & audit log disimpan di SQLite lokal (`~/.radian-kit/state.db`).
- **Decision:** Memilih **Opsi 3** dengan validasi manifest memakai Pydantic v2 dan CLI memakai Typer.
- **Consequences / Trade-offs:** Mesin installer menangani 3 mekanisme eksekusi di balik layar, tetapi kompleksitas tersebut disembunyikan dari pengguna lewat satu format manifest `kit-object.yaml` yang seragam.

## ADR-03: Isolasi *Wiring* Proyek Django ke File Registry Khusus
- **Status:** Accepted (Merujuk `D-03`)
- **Context:** Menambah, mencabut, atau meng-upgrade fitur Django mengharuskan perubahan pada daftar aplikasi terpasang (`INSTALLED_APPS`), middleware, dan routing URL. Menyunting langsung `settings.py` dan `urls.py` yang sudah dimodifikasi developer rawan merusak sintaks Python.
- **Options:**
  1. **AST / Regex patching langsung ke `settings.py` dan `urls.py`:** Tidak perlu konvensi template, namun rapuh terhadap variasi gaya kode developer.
  2. **Managed Registry Files (`config/kit_apps.py`, `config/kit_urls.py`):** Template Utama meng-import daftar dari file registry khusus dalam 1 baris; mesin `radian-kit` hanya menulis dan memverifikasi file registry tersebut.
- **Decision:** Memilih **Opsi 2**. Untuk proyek lama (*brownfield*) yang belum memakai template `radian-kit`, perintah `init --adopt` cukup menambahkan 2 baris import tersebut secara eksplisit dengan preview diff.
- **Consequences / Trade-offs:** Pemasangan, pencabutan, dan verifikasi menjadi 100% deterministik dan aman; pengembang perlu mematuhi konvensi agar tidak mengedit manual file yang bertanda *managed by radian-kit*.

## ADR-04: Keamanan Multi-Workspace & Manifest Deklaratif Default
- **Status:** Accepted (Merujuk `D-04`)
- **Context:** Dukungan open-source memungkinkan developer memasang objek kit dari repositori pihak ketiga di mesin lokalnya. Eksekusi skrip instalasi asing membawa risiko *supply-chain attack*.
- **Options:**
  1. **Izinkan post-install shell script bebas seperti pembuat template umum:** Sangat fleksibel, tetapi berisiko tinggi bagi keamanan mesin lokal.
  2. **Manifest 100% deklaratif secara default + Namespace + Label Kepercayaan:** Objek hanya mendeklarasikan salin file, dependensi `uv`, variabel env (tanpa nilai), dan registry wiring. Hook eksekusi eksternal diblokir default kecuali disetujui eksplisit di layar preview. Setiap workspace diisolasi lewat namespace (`@local`, `@official`, `@<vendor>`).
- **Decision:** Memilih **Opsi 2**.
- **Consequences / Trade-offs:** Beberapa skenario instalasi ekstrem membutuhkan langkah manual yang ditulis di bagian *Post-Install Guide* manifest, namun keamanan pengguna komunitas terjaga secara kuat sejak v0.1.

## ADR-05: Arsitektur Hybrid Closed-Loop (Deterministik + MCP Lokal + Skills + 2 Adapter)
- **Status:** Accepted (Merujuk `D-05`)
- **Context:** Pengguna menginginkan keterlibatan AI di seluruh workflow (rekomendasi, verifikasi, harvest, merge, laporan) tanpa kehilangan akurasi dan tanpa *vendor lock-in*.
- **Options:**
  1. **AI mengeksekusi langsung perubahan file via prompt CLI:** Cepat dibuat, tetapi tidak deterministik, boros token, dan sulit diaudit.
  2. **Shared Core Deterministik + Local MCP Server (`stdio`) + Agent Skills + 2 Adapter Ringan (LLM Connector & Stack Adapter):** Seluruh operasi file/lockfile/verify tetap deterministik; AI agent eksternal memanggil fungsi resmi via MCP; fitur AI internal (rekomendasi/harvest/laporan) melewati LLM Connector (Ollama/LiteLLM lokal atau BYOK API).
- **Decision:** Memilih **Opsi 2**.
- **Consequences / Trade-offs:** Tambahan lapisan kontrak MCP di v0.1 relatif ringan karena langsung membungkus *core service layer* yang sama dengan CLI dan UI, namun memberikan kompatibilitas luas ke hampir semua AI coding agent modern.

## ADR-06: Prinsip UI Progressive Disclosure 2 Lapis & Sinkronisasi 2-Arah `kit.yaml`
- **Status:** Accepted (Merujuk `D-06`)
- **Context:** Visual Canvas *drag-and-drop* harus menyenangkan dan bebas jargon teknis, tetapi developer berpengalaman tetap membutuhkan kecepatan kerja harian dan transparansi penuh saat terjadi error.
- **Options:**
  1. **Canvas-only UI yang menyimpan state hanya di database internal:** Menyenangkan secara visual, namun tidak ramah Git/CLI dan sulit dikolaborasikan dengan AI.
  2. **Visual Board/Canvas tersinkronisasi 2-arah dengan `kit.yaml` + Preset 1-klik + Progressive Disclosure 2 lapis:** Permukaan memakai bahasa manusia (*Siap Dipakai*, *Ada Perubahan Lokal*); panel *Lihat Detail* membuka diff, checksum, audit log, dan perintah CLI ekuivalen.
- **Decision:** Memilih **Opsi 2** dengan tampilan ringan berbasis Dasa UI v3 + HTMX/Alpine untuk v0.1, dan peningkatan ke *node-graph* interaktif penuh pada v0.3.
- **Consequences / Trade-offs:** `kit.yaml` dapat di-commit ke Git dan diedit lewat UI, CLI, maupun AI tanpa kehilangan sinkronisasi.
