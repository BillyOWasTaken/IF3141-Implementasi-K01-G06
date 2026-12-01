# Hasil Uji Kinerja Sistem Kintakun

Pengukuran terhadap kebutuhan kualitas layanan Milestone 3 (QR-08, QR-09, QR-10) pada modul `kintakun_b2b_pricing`. Dilakukan 1 Desember 2026.

## Lingkungan

| Komponen | Nilai |
|---|---|
| Perangkat | Laptop pengembang, Intel Core i7-12700H (20 thread), RAM 15 GB |
| Perangkat lunak | Odoo 17.0 Community (build 20260908), PostgreSQL 18.6, Docker (server dan database di mesin yang sama) |
| Mode server | Satu proses Odoo multithread (`workers = 0`), tanpa `--dev` |
| Data | Data master Kintakun (4 agen, 6 produk), aturan harga Reguler 5% dan Prioritas 7% yang telah disetujui |

## Hasil

| ID | Skenario | Target | n | Rata-rata (s) | P95 (s) | Maks (s) | Memenuhi target | Status |
|---|---|---|---|---|---|---|---|---|
| QR-09 | Kalkulasi harga khusus, 10 pengguna bersamaan | ≥ 95% permintaan ≤ 2 detik | 200 | 0,395 | 0,459 | 0,557 | 100% | Lulus |
| QR-10 | Muat formulir quick-entry (sisi server) | ≤ 3 detik | 30 | 0,021 | 0,024 | 0,040 | 100% | Lulus |
| QR-10 | Muat halaman quick-entry di browser | ≤ 3 detik | 10 | 0,392 | – | 1,013 | 100% | Lulus |
| QR-10 | Penerbitan SO 50 baris (Confirm) | ≤ 5 detik | 5 | 0,590 | 0,610 | 0,610 | 100% | Lulus |
| QR-08 | Validasi pengiriman sampai stok terpotong dan draf faktur terbentuk | ≤ 10 detik | 5 | 0,183 | 0,282 | 0,282 | 100% | Lulus |

## Metode

- **QR-09.** Sepuluh akun Staf Sales simultan masing-masing menyimpan 20 pesanan agen prioritas (1 baris), lalu membaca kembali status harga dan harga akhir. Waktu dihitung dari simpan sampai harga akhir siap ditampilkan. Setiap respons diperiksa berstatus *Pricelist Applied*.
- **QR-10, muat formulir.** Sisi server: pemuatan definisi view dan nilai awal formulir Sales Order. Browser: Chromium headless membuka menu Quick-Entry Pesanan Agen sampai kolom Agen B2B siap diisi. Nilai maksimum 1,013 detik terjadi pada muat pertama dengan cache kosong.
- **QR-10, penerbitan SO.** Waktu tombol Confirm pada pesanan 50 baris, termasuk pembentukan delivery order dan reservasi stok.
- **QR-08.** Waktu tombol Validate pada delivery order yang lolos fulfillment check. Sinkronisasi berjalan dalam proses yang sama, sehingga saat respons diterima stok sudah terpotong dan draf faktur sudah terbentuk (diperiksa pada setiap sampel). Bagian kegagalan pada QR-08 (percobaan ulang 3 kali dalam ≤ 15 menit dan log untuk Manajer IT) diverifikasi oleh automated test `TestSyncRetry`.

## Batasan

Pengukuran dilakukan di satu mesin tanpa latensi jaringan dan dengan data uji kecil. Di jaringan kantor Kintakun, waktu muat halaman akan bertambah sebesar latensi jaringan.

## Menjalankan ulang

Gunakan database uji, karena skrip membuat pesanan dan menambah stok:

```bash
python3 scripts/ukur_kinerja.py --url http://localhost:8069 --db <database_uji> --output hasil.md
```

Pengukuran muat halaman di browser dilakukan terpisah dengan Playwright, tidak termasuk dalam skrip.
