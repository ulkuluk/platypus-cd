# Kebijakan keamanan

> Kerangka. Isi lengkap, termasuk catatan rantai pasok, ditulis di tahap berikutnya.

## Cara melaporkan kerentanan

Jangan laporkan kerentanan lewat issue publik, pull request, atau diskusi terbuka.

Kirim laporan secara privat ke: **[PLACEHOLDER: kanal pelaporan privat belum ditetapkan]**

Sertakan dalam laporan:

- versi atau commit Platypus yang terdampak;
- langkah untuk mereproduksi;
- dampak yang Anda perkirakan.

Jangan sertakan nilai secret, token, atau data pribadi yang asli di dalam laporan.

## Kebijakan penanganan

- Laporan diterima secara privat dan tidak dipublikasikan sebelum perbaikan tersedia.
- Pelapor diberi kabar tentang status laporan sampai laporan selesai ditangani.
- Perbaikan dirilis dalam versi baru, disertai catatan keamanan yang menjelaskan dampak dan langkah pembaruan.
- Kebocoran nilai secret ke database, antrean, log, MR, atau pesan error diperlakukan sebagai kerentanan kritis.
- Tinjauan keamanan (threat model sederhana) diulang sebelum rilis publik dan setiap kali ada integrasi atau adapter baru.
