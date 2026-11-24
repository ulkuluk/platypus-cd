---
inclusion: always
---

# Produk: Platypus

Platypus adalah nama produk yang di `docs/Perencanaan.md` disebut "Generator Delivery Self-Service". Ringkasan ini diambil dari bagian 1.1 sampai 1.3. Angka target dan persona bertanda (H) masih hipotesis dan belum divalidasi.

## Masalah (1.1)

Tim engineering kecil sampai menengah yang memakai GitLab, Helm, Argo CD, dan Vault/OpenBao menulis dan merawat artefak delivery setiap service secara manual. Artefak itu adalah `.gitlab-ci.yml`, Helm values, manifest Argo `Application`, dan secret di Vault. Perusahaan besar membuat dashboard internal, tetapi dashboard itu terikat pada konvensi infra mereka sendiri.

Pernyataan masalah: tim kecil sampai menengah tidak punya cara yang ringan, netral terhadap infra, dan bisa di-host sendiri untuk menghasilkan artefak delivery yang konsisten dari input esensial.

Akar masalah:

- Pekerjaan berulang dan rawan salah. Artefak disalin dari service lain, field terlewat, dan konfigurasi antar service tidak seragam.
- Pengetahuan konvensi hanya dimiliki satu atau dua orang, sehingga developer harus menunggu mereka.
- Secret ditangani manual, dikirim lewat chat atau ditulis lewat CLI tanpa jejak audit.
- Solusi yang ada tidak cocok. Backstage terlalu berat, Port dan Humanitec berbayar per kursi atau mahal, dan PaaS self-hosted berbasis Docker memakai paradigma lain.

## Tujuan dan metrik sukses (1.2)

| Tujuan | Metrik | Target (H) |
| --- | --- | --- |
| Onboarding service lebih cepat | Waktu dari form terisi sampai MR terbuka | Kurang dari 5 menit (baseline manual belum diukur, perkiraan 1-2 jam) |
| Output berkualitas | MR yang di-merge tanpa edit manual | 80% atau lebih |
| Aman | Nilai secret muncul di database, log, atau MR | 0, diuji otomatis |
| Netral terhadap infra | Profile infra berbeda yang lolos uji end-to-end | Minimal 3 sebelum rilis publik |
| Mudah dicoba | Waktu dari instalasi sampai MR pertama di mesin bersih | Kurang dari 30 menit |
| Andal | Retry job gagal tanpa efek ganda | 100% pada uji otomatis |
| Adopsi (setelah rilis) | Tim eksternal yang memakai rutin | 10 tim dalam 6 bulan (stretch) |

Jumlah fitur dan jumlah adapter sengaja tidak dijadikan ukuran sukses. Nilai produk ada pada kualitas dan keamanan output.

## Persona (1.3)

Prioritas desain: Dina (primer), Raka (sekunder), Maya dan Bima (pendukung adopsi). Persona perlu divalidasi lewat 5-10 wawancara.

- **Dina, SRE/platform engineer (pengguna utama dan admin).** Tim platform 1-3 orang di startup dengan 30-150 developer. Bekerja lewat MR, skeptis terhadap tool yang menyentuh produksi, dan takut tool yang bisa mengubah cluster langsung. Butuh cara menstandarkan keluaran tanpa membangun portal, dengan hasil yang bisa direview di Git.
- **Raka, backend developer (pengguna harian).** Pengalaman 2-5 tahun, tidak paham Helm, Argo, dan Vault secara mendalam, dan sering menunggu SRE. Butuh form sederhana, preview yang jelas, dan pesan error yang bisa ia tindak lanjuti sendiri.
- **Maya, engineering manager atau CTO (pengambil keputusan).** Menilai tool dari biaya total, risiko lock-in, dan jejak audit. Butuh solusi gratis atau murah, open source, keluaran standar yang bisa ditinggalkan kapan saja, dan audit log.
- **Bima, freelancer, agensi, atau pengelola homelab (adopter awal dan kontributor).** Mengelola banyak proyek klien di k3s atau cluster kecil, sering sendirian, dan sensitif biaya. Butuh instalasi cepat, profile berbeda per klien, dan dokumentasi yang benar-benar berjalan.
