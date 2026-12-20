# Legal, Privacy & Compliance — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.0 | Reviewed | 2026-12-13 | Rahadian Hadi |

> *Catatan: Dokumen ini adalah analisis kepatuhan awal pada tahap blueprint, bukan nasihat hukum resmi. Konfirmasikan ke penasihat hukum profesional apabila di kemudian hari proyek berkembang menjadi layanan komersial atau menangani data teregulasi.*

## Data Privacy
- **Arsitektur Local-First & Zero Telemetry:** `radian-kit` berjalan sepenuhnya di perangkat lokal pengguna. Pengelola tidak mengumpulkan, menyimpan, atau memproses kode sumber, nama proyek, maupun data pribadi pengguna di server mana pun.
- **Data yang Disimpan Lokal:** Path folder proyek, metadata workspace Git, dan riwayat aksi (`audit_events`) hanya tersimpan di `~/.radian-kit/state.db` pada mesin pengguna dan dapat dihapus kapan saja oleh pengguna (selaras dengan [`docs/06-DATABASE-DESIGN.md`](06-DATABASE-DESIGN.md)).
- **Perlindungan Rahasia & Data Pribadi:** Kontrak lingkungan pada manifest objek hanya mencatat *nama kunci* variabel (mis. `DATABASE_URL`), tidak pernah nilainya. Pemindai bawaan menolak penyimpanan pola rahasia (token, private key, password) pada manifest maupun log audit.
- **Penggunaan Fitur AI (Opsional):** Jika pengguna secara sadar mengaktifkan LLM cloud (BYOK), pengiriman konteks kode tunduk pada kebijakan privasi penyedia LLM pilihan pengguna; pengguna selalu memiliki opsi 100% lokal (Ollama) atau mematikan fitur AI sepenuhnya.

## Copyright and Terms
- **Lisensi Proyek Utama:** Disarankan memakai lisensi open-source permisif **MIT** atau **Apache-2.0** (tercatat di `OQ-02` pada `README.md`) agar adopsi komunitas dan penggunaan di proyek komersial developer berjalan tanpa hambatan.
- **Hak Cipta Objek Kit Komunitas:** Setiap objek kit di workspace komunitas wajib mencantumkan field `license` dan `author` di dalam `kit-object.yaml`. Hak cipta objek tetap milik kontributor masing-masing; pengelola `radian-kit` tidak mengklaim kepemilikan atas paket komunitas.
- **Kepatuhan Lisensi Dependensi:** Seluruh dependensi inti (`Typer`, `Pydantic`, `Copier`, `pywebview`, `Dasa UI v3`) diverifikasi kompatibilitas lisensinya (MIT/BSD/Apache-2.0) sebelum rilis v0.1; dependensi berlisensi GPL ketat dihindari agar tidak memaksa perubahan lisensi proyek.

## Regulatory Notes
- Karena tidak ada pemrosesan data pribadi terpusat, tidak ada transaksi pembayaran, dan tidak ada penyimpanan data finansial/kesehatan oleh pengelola, kewajiban kepatuhan regulasi sektoral (seperti UU PDP Indonesia / GDPR) bagi pengelola berada pada tingkat minimum.
- Namun, untuk pengguna yang memakai `radian-kit` di lingkungan perusahaan (*enterprise*), transparansi **audit trail lokal** (`kit.lock.toml` + `audit_events`) dan daftar lisensi objek membantu memenuhi kebutuhan audit internal *Software Bill of Materials (SBOM)* perusahaan mereka.

## Takedown and Audit Procedure
- **Keamanan Supply-Chain Workspace Resmi:** Workspace `@official` hanya menerima objek melalui *Pull Request* yang lulus CI (`radian-kit validate`) dan peninjauan manual pengelola.
- **Prosedur Pelaporan & Pencabutan (Security & Takedown):**
  1. Repositori menyediakan berkas `SECURITY.md` dengan jalur pelaporan kerentanan atau pelanggaran hak cipta pada daftar workspace resmi/terindeks.
  2. Apabila sebuah paket komunitas yang terdaftar di indeks publik terbukti berbahaya (*malicious*) atau melanggar hak cipta, pengelola segera mencabut rujukannya dari direktori indeks resmi dan menerbitkan peringatan keamanan (*GitHub Security Advisory*).
  3. Di sisi pengguna lokal, setiap objek komunitas selalu dilabeli status kepercayaan *Komunitas* (**ADR-04**) dan tidak diizinkan menjalankan skrip shell otomatis tanpa persetujuan eksplisit pengguna.
