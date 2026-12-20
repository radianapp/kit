# Vision and Mission — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.0 | Reviewed | 2026-12-13 | Rahadian Hadi |

## Vision
Menjadikan perakitan dan pemeliharaan proyek web modular semudah menyusun balok bangunan visual—di mana developer tidak lagi membuang waktu menulis ulang fondasi yang sama, sementara AI coding agent dapat fokus penuh pada logika bisnis yang bernilai unik.

## Market Thesis
- **Masalah yang nyata dan berulang:** Developer yang sering membangun proyek baru (agensi, konsultan, solo founder, tim produk internal) menghabiskan porsi besar waktu awal untuk menyalin kerangka proyek, autentikasi, komponen antarmuka, dan perintah kerja secara manual *(asumsi berbasis pengalaman developer; verifikasi lewat 5–10 wawancara komunitas sebelum rilis publik)*.
- **Celah pada era AI coding:** Pustaka instruksi/skill membantu AI mengikuti konvensi, tetapi AI tetap mengetik ulang ratusan baris boilerplate setiap kali proyek baru dimulai—boros token, lambat, dan rentan inkonsistensi kecil.
- **Celah pada alat yang ada:** Pembuat template statis berhenti saat proyek selesai dibuat; manajer paket standar tidak nyaman untuk komponen antarmuka yang sering diubah lokal; dan hampir tidak ada alat lokal yang menggabungkan pengalaman visual sederhana, audit kepatuhan, *compatibility-checked upgrade*, dan jembatan resmi ke AI coding agent dalam satu alur kerja.

## Personas

### 1. Developer Utama (Solo / Tech Lead)
- **Konteks:** Membangun 3–10 proyek web per tahun di laptop sendiri bersama AI coding agent.
- **Kebutuhan:** Memulai proyek baru dalam hitungan menit dengan fondasi teruji, menambah/mencabut fitur dengan aman, mengecek proyek mana yang tertinggal versi, dan menarik fitur bagus dari proyek lama ke katalog pribadinya.
- **Hambatan saat ini:** Copy-paste manual antar repositori, takut merusak konfigurasi proyek berjalan saat upgrade, dan lelah mengulang instruksi ke AI.

### 2. Kontributor Open-Source (Pembuat Kit)
- **Konteks:** Developer berpengalaman yang ingin membagikan template, modul fitur, atau paket antarmuka kepada tim atau komunitas.
- **Kebutuhan:** Ruang kerja (*workspace*) terpisah agar karyanya tidak bentrok dengan paket orang lain, format aturan objek yang jelas, dan cara otomatis memvalidasi paketnya sebelum dibagikan.

### 3. AI Coding Agent (Aktor Pendamping)
- **Konteks:** Agen pemrograman yang bekerja di proyek target developer.
- **Kebutuhan:** Mengetahui objek apa saja yang tersedia di katalog dan sudah terpasang di proyek, memanggil aksi kit secara terstruktur, serta menjalankan verifikasi sebelum menyatakan tugas selesai.

## Monetization and Unit Economics
`radian-kit` dirancang sebagai **proyek open-source gratis** dengan arsitektur *local-first*:

| Komponen Biaya / Pendapatan | Rentang Estimasi (Asumsi) | Keterangan |
|---|---|---|
| Biaya infrastruktur server pengguna | Rp 0 / pengguna / bulan | Seluruh proses berjalan di mesin lokal pengguna; distribusi melalui repositori Git dan indeks paket publik. |
| Biaya AI / LLM | Ditanggung langsung oleh pengguna (BYOK atau model lokal gratis) | Tidak ada biaya API yang ditanggung pengelola proyek. |
| Biaya operasional pengelola (domain/situs dokumentasi) | Rp 0 – Rp 250.000 / tahun *(asumsi)* | Situs dokumentasi statis dapat di-host gratis; domain opsional. |
| Model keberlanjutan (opsional jangka panjang) | Donasi/sponsor komunitas atau paket template/konsultasi komersial terpisah | Bukan prioritas v0.1–v0.3; fokus utama adalah adopsi dan kualitas produk. |

## Anti-goals
- Tidak membangun platform cloud berbayar untuk menyimpan kode proyek pengguna.
- Tidak menjadi IDE, editor kode, atau pengganti sistem kontrol versi.
- Tidak menjejalkan istilah teknis berbelit di layar utama; kesederhanaan dan rasa menyenangkan saat dipakai adalah identitas produk ini.
- Tidak mencoba mendukung semua bahasa pemrograman sejak hari pertama; fokus penuh pada satu ekosistem terlebih dahulu hingga matang.
