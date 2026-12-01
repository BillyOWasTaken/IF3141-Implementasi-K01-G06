# KINTAKUN ERP

Sistem informasi Kintakun untuk Tugas Besar IF3141 Sistem Informasi 2026/2027, dibangun di atas Odoo 17 Community dan PostgreSQL 18 yang berjalan di Docker.

Kelompok 06, kelas K01. Dosen pengampu: Dr. Lenny Putri Yulianti, S.T., M.T.

| NIM | Nama |
|---|---|
| 13524121 | Billy Ontoseno Irawan |
| 13524055 | Junior Natra Situmorang |
| 13523016 | Clarissa Nethania Tambunan |
| 13524049 | Arina Azka |
| 13524127 | Fazri Arrashyi Putra |
| 13524019 | Kevin Wirya Valerian |

## Deskripsi

Kintakun memproduksi dan menjual sprei, bedcover, dan selimut, sebagian besar secara grosir kepada agen resmi di berbagai kota. Pesanan agen dulu masuk lewat WhatsApp, lalu Staf Sales menghitung diskonnya di Excel. Akibatnya harga sering salah hitung, barang salah kirim, dan angka penjualan, stok, serta piutang berbeda antara divisi Sales, Inventory, dan Finance.

KINTAKUN ERP memakai modul Sales, Purchase, Inventory, Invoicing, dan Contacts bawaan Odoo, ditambah dua modul buatan kelompok. `kintakun_base` menyimpan data agen, katalog motif dan ukuran, serta delapan role pengguna. `kintakun_b2b_pricing` adalah custom add-on from scratch yang menghitung harga khusus agen dari aturan yang disetujui Direktur Utama, mengurutkan pengiriman agen prioritas, memeriksa barang sebelum surat jalan terbit, dan membuat faktur piutang begitu barang dikirim.

## Fitur

| ID | Fitur |
|---|---|
| F-01 | Login dan hak akses untuk 8 role: Staf Sales, Manajer Sales, Direktur Utama, Staf Inventory, Manajer Inventory, Manajer Procurement, Manajer Finance, Manajer IT |
| F-02 | Data master agen dan aturan harga (Reguler 5%, Prioritas 7%, promo musiman). Aturan harga dan perubahan tier agen baru berlaku setelah Direktur Utama menyetujuinya |
| F-03 | Input pesanan agen dari katalog motif dan ukuran |
| F-04 | Diskon terhitung otomatis dan terkunci. Pesanan ditahan bila melewati kuota wilayah, dan perlu otorisasi Direktur bila piutang agen melebihi batas kredit |
| F-05 | Sales order mendapat nomor antrean, dan pengiriman agen prioritas diberi bintang serta berada paling atas di gudang |
| F-06 | Tombol Validate terkunci sampai motif, ukuran, dan jumlah barang cocok dengan pesanan; setelah itu surat jalan bisa dicetak |
| F-07 | Stok berkurang dan draf faktur terbentuk saat barang dikirim. Kalau faktur gagal dibuat, sistem mencoba lagi tiga kali lalu memberi tahu Manajer IT. Menu Monitoring menampilkan stok, kebutuhan pengadaan, dan piutang |

## Build

Butuh Docker dengan `docker compose` v2 dan Git.

```bash
git clone git@github.com:BillyOWasTaken/IF3141-odoo-K01-G06.git
cd IF3141-odoo-K01-G06
cp .env.example .env        # Windows: copy .env.example .env, lalu ganti POSTGRES_PASSWORD
docker compose run --rm web odoo -d odoo_app -i kintakun_b2b_pricing --stop-after-init --without-demo=all
```

Perintah terakhir membuat database `odoo_app` dan memasang semua modul beserta data master dan akun pengguna, kira-kira 2 sampai 4 menit. Build berhasil kalau log berakhir dengan:

```text
... INFO odoo_app odoo.modules.loading: Modules loaded.
```

## Run

```bash
docker compose up -d
```

Buka http://localhost:8069 lalu login dengan salah satu akun di bawah.

![Halaman login](docs/screenshots/01-login.png)

Setelah login, buka aplikasi KINTAKUN ERP dari ikon menu kiri atas. Menu yang muncul bergantung pada role.

![Aplikasi KINTAKUN ERP](docs/screenshots/02-menu-kintakun.png)

Perintah lain:

| Keperluan | Perintah |
|---|---|
| Berhenti | `docker compose down` |
| Lihat log | `docker compose logs -f web` |
| Perbarui modul setelah `git pull` | `docker compose run --rm web odoo -d odoo_app -u kintakun_base --stop-after-init`, lalu `docker compose restart web` |
| Jalankan test | `docker compose run --rm web odoo -d odoo_test -i kintakun_b2b_pricing --test-enable --test-tags /kintakun_base,/kintakun_b2b_pricing --stop-after-init --without-demo=all` |
| Ukur kinerja (database uji) | `python3 scripts/ukur_kinerja.py --db <database_uji>` |
| Hapus semua data | `docker compose down -v` |

## Akun

Kredensial ini hanya untuk pengembangan dan demo.

| Role | Login | Password |
|---|---|---|
| Administrator | `admin` | `admin` |
| Staf Sales | `staf_sales` | `kintakun123` |
| Manajer Sales | `manajer_sales` | `kintakun123` |
| Direktur Utama | `direktur` | `kintakun123` |
| Staf Inventory | `staf_inventory` | `kintakun123` |
| Manajer Inventory | `manajer_inventory` | `kintakun123` |
| Manajer Procurement | `manajer_procurement` | `kintakun123` |
| Manajer Finance | `manajer_finance` | `kintakun123` |
| Manajer IT | `manajer_it` | `kintakun123` |

## Kesimpulan dan saran

Ketujuh fitur memenuhi FR-01 sampai FR-06 dan skenario uji Milestone 4, dibuktikan oleh 57 automated test. Pengukuran kinerja di laptop pengembang memenuhi target QR-08, QR-09, dan QR-10: harga tampil rata-rata 0,4 detik untuk 10 pengguna bersamaan, dan SO 50 baris terbit dalam 0,6 detik.

Pengembangan berikutnya yang kami sarankan adalah portal agar agen bisa memasukkan pesanan sendiri, pencatatan cashback agen sebagai nota kredit, peringatan dini untuk stok yang lambat terjual, dan penggantian seluruh password bawaan sebelum sistem dipakai di produksi.
