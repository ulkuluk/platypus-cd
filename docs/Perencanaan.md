# Perencanaan Produk: Generator Delivery Self-Service

Draf 1, 16 November 2026. Isi: Bagian 1 (Definisi masalah dan tujuan) dan Bagian 2 (Kebutuhan).

> Catatan: persona, angka target, dan asumsi bertanda (H) adalah hipotesis yang perlu divalidasi. Data kompetitor dari halaman perbandingan dan harga per Oktober 2026; item bertanda (\*) berasal dari pengetahuan umum dan perlu dicek ulang sebelum dijadikan dasar keputusan.

## 1. Definisi masalah dan tujuan

### 1.1 Problem statement

Tim engineering kecil sampai menengah yang memakai GitLab, Helm, Argo CD, dan Vault/OpenBao harus menulis dan menjaga artefak delivery secara manual untuk setiap service: `.gitlab-ci.yml`, Helm values, manifest Argo `Application`, dan secret di Vault. Perusahaan yang lebih besar menyelesaikannya dengan dashboard internal, tetapi dashboard itu dibuat khusus untuk konvensi infra mereka sehingga tidak bisa dipakai tim lain.

Pernyataan masalahnya: **tim kecil sampai menengah tidak punya cara yang ringan, netral terhadap infra, dan bisa di-host sendiri untuk menghasilkan artefak delivery yang konsisten dari input esensial.**

Akar masalah yang terlihat:

- Pekerjaan berulang dan rawan salah: artefak disalin dari service lain, field terlewat, dan konfigurasi antar service tidak seragam.
- Pengetahuan terkunci pada satu atau dua orang yang paham konvensi, sehingga developer menunggu mereka.
- Penanganan secret manual: dikirim lewat chat atau ditulis ke Vault lewat CLI tanpa jejak audit yang jelas.
- Solusi yang ada tidak cocok: terlalu berat untuk dibangun dan dirawat (Backstage), berbayar per kursi atau mahal (Port, Humanitec), atau memakai paradigma lain (PaaS self-hosted berbasis Docker).

Untuk siapa: tim platform/DevOps/SRE sebagai pembangun dan admin, serta developer sebagai pengguna harian (lihat persona di 1.3).

### 1.2 Tujuan dan metrik sukses

| Tujuan | Metrik | Target (H) |
| --- | --- | --- |
| Mempercepat onboarding service baru | Waktu dari form terisi sampai MR terbuka | Kurang dari 5 menit (baseline manual belum diukur, perkiraan 1-2 jam) |
| Output berkualitas | Persentase MR yang di-merge tanpa edit manual | 80% atau lebih |
| Aman | Kasus nilai secret muncul di database, log, atau MR | 0, diuji otomatis |
| Netral terhadap infra | Jumlah profile infra berbeda yang lolos uji end-to-end | Minimal 3 sebelum rilis publik |
| Mudah dicoba | Waktu dari instalasi sampai MR pertama di mesin bersih | Kurang dari 30 menit |
| Andal | Retry job yang gagal tanpa efek ganda (idempoten) | 100% pada uji otomatis |
| Adopsi (setelah rilis) | Tim eksternal yang memakai secara rutin | 10 tim dalam 6 bulan (stretch) |

Hal yang sengaja tidak dijadikan ukuran sukses: jumlah fitur atau jumlah adapter. Nilai produk ini ada pada kualitas dan keamanan output, bukan cakupan.

### 1.3 Target pengguna (persona)

Persona di bawah ini hipotesis awal dan perlu divalidasi lewat 5-10 wawancara dengan praktisi.

**Dina, SRE/platform engineer (pengguna utama dan admin)**

- Profil: tim platform 1-3 orang di startup dengan 30-150 developer; nyaman dengan YAML, CLI, dan Git.
- Kebiasaan: punya template Helm dan pipeline sendiri; bekerja lewat MR; skeptis terhadap tool baru yang menyentuh produksi.
- Kendala: terus-menerus dimintai bantuan onboarding service; tidak punya waktu membangun portal; takut tool yang bisa mengubah cluster langsung.
- Butuh: cara menstandarkan keluaran tanpa menulis portal sendiri, dengan hasil yang bisa direview di Git.

**Raka, backend developer (pengguna harian)**

- Profil: developer 2-5 tahun pengalaman, fokus pada kode aplikasi.
- Kebiasaan: menyalin konfigurasi dari service lain; bertanya ke SRE ketika deploy bermasalah.
- Kendala: tidak paham Helm, Argo, dan Vault secara mendalam; takut salah konfigurasi; menunggu SRE untuk hal sederhana.
- Butuh: form sederhana, preview yang jelas, dan pesan error yang bisa ditindaklanjuti sendiri.

**Maya, engineering manager atau CTO (pengambil keputusan)**

- Profil: bertanggung jawab atas biaya, risiko, dan kepatuhan.
- Kebiasaan: menilai tool dari biaya total, risiko lock-in, dan jejak audit.
- Kendala: anggaran terbatas, tidak ingin menambah headcount platform, khawatir vendor lock-in.
- Butuh: solusi gratis atau murah, open source, keluaran standar yang bisa ditinggalkan kapan saja, dan audit log.

**Bima, freelancer, agensi, atau pengelola homelab (adopter awal dan kontributor)**

- Profil: mengelola banyak proyek klien dengan k3s atau cluster kecil, sering sendirian.
- Kebiasaan: ingin alur yang bisa diulang di banyak proyek; sensitif biaya; senang mencoba proyek open source.
- Kendala: tidak ada tim platform; waktu terbatas; infra tiap klien berbeda.
- Butuh: instalasi cepat, profile berbeda per klien, dan dokumentasi yang benar-benar berjalan.

Prioritas desain: Dina (primer), Raka (sekunder), Maya dan Bima (pendukung adopsi).

### 1.4 Riset kompetitor

| Alternatif | Jenis | Kelebihan | Kekurangan untuk kebutuhan ini |
| --- | --- | --- | --- |
| Backstage (Scaffolder) | Framework portal open source | Template menghasilkan repo dengan CI dan struktur standar; ekosistem plugin besar | Butuh keahlian React/Node dan tim untuk membangun, meng-host, dan merawat; template berupa kode yang harus dirawat; berat untuk tim kecil |
| Port | Portal SaaS no-code | Cepat dipakai; paket gratis sampai 15 kursi dan 10 ribu entitas; punya self-service actions yang memicu workflow | SaaS (bukan self-hosted); berbayar per kursi setelah batas gratis (mulai sekitar 30 dolar per kursi per bulan untuk paket Basic, angka bervariasi antar sumber); logika menghasilkan artefak tetap harus dirakit sendiri |
| Humanitec (Platform Orchestrator + Score) | Orkestrator komersial | Spec workload netral platform (Score); self-service provisioning infra | Mahal untuk tim kecil (mulai 2.199 dolar per bulan untuk 5 pengguna per Oktober 2026); orientasi enterprise; pendekatan orkestrator berbeda dari pendekatan artefak ke Git via MR (\*) |
| Coolify, Dokploy, CapRover, Dokku | PaaS self-hosted | Open source, mudah, git push deploy, murah dijalankan di VPS | Berbasis Docker/VPS dan bukan Helm + Argo + GitLab; tidak menghasilkan artefak GitOps; Coolify dilaporkan belum mendukung Kubernetes secara native menurut satu sumber lama (cek ulang) |
| Kubero | PaaS Kubernetes-native | Integrasi GitOps dengan banyak Git provider, CI/CD bawaan, CLI | Memakai model dan pipeline sendiri, bukan artefak standar yang bisa dibaca dan dipindahkan tim; pengguna terikat pada model Kubero (\*) |
| Cookiecutter, Copier, Yeoman (\*) | Generator scaffolding | Ringan, fleksibel, open source | Tanpa UI, RBAC, audit, integrasi secret, dan pembuatan MR; dijalankan manual di lokal |
| Argo CD ApplicationSet + generic Helm chart (\*) | Fitur bawaan GitOps | Mengurangi duplikasi manifest | Tidak ada antarmuka input, CI, maupun penanganan secret; butuh keahlian mendalam |

Sumber ringkasan: perbandingan portal developer dan harga (Dupple, Oktober 2026; Toolradar), perbandingan PaaS self-hosted (Coolify vs Dokploy, Kubero vs Coolify), dan dokumentasi publik Backstage.

**Celah yang bisa diisi**

1. Posisi tengah: lebih ringan dari Backstage, tetapi tetap berbasis Git, Helm, dan Argo (bukan PaaS Docker).
2. Keluaran standar tanpa format proprietary, dikirim lewat MR, sehingga tidak ada lock-in dan tool bisa dilepas kapan saja.
3. Satu pintu untuk empat hal sekaligus: CI, Helm values, Argo, dan secret.
4. Netral terhadap infra lewat environment profile dan adapter.
5. Open source dan gratis tanpa biaya per kursi, bisa di-host sendiri (termasuk lingkungan tertutup).
6. Validasi output otomatis dan mode import dari konfigurasi yang sudah ada.

**Risiko kompetitif yang perlu diakui**

- Paket gratis Port sudah cukup untuk banyak tim kecil, sehingga diferensiasi harus datang dari kemudahan instalasi dan kualitas keluaran, bukan sekadar harga.
- Backstage bisa meniru alur ini dengan template; keunggulan kita adalah tidak perlu membangun portal.
- Tanpa kualitas output yang konsisten, tool ini hanya terlihat seperti form biasa.

## 2. Kebutuhan (requirements)

### 2.1 Daftar fitur

**Must have (MVP)**

| ID | Fitur | Catatan |
| --- | --- | --- |
| F-01 | Service spec dengan JSON Schema dan validasi | Sumber kebenaran tunggal untuk semua adapter |
| F-02 | Environment profile: buat, ubah, tes koneksi | Registry, Git host, cluster/Argo, secret backend, konvensi nama; pilih environment per job |
| F-03 | Renderer dengan template ber-versi | Sandbox template untuk mencegah injeksi |
| F-04 | Adapter GitLab CI | Hasilkan `.gitlab-ci.yml` |
| F-05 | Adapter Helm values | Untuk satu generic chart; override mentah sebagai escape hatch |
| F-06 | Adapter Argo CD Application | Hasilkan manifest `Application` |
| F-07 | Adapter secret Vault/OpenBao | Tulis langsung ke backend, tidak disimpan di tool |
| F-08 | Pengiriman lewat MR | Buat branch, commit, buka MR |
| F-09 | Validasi output otomatis | `helm lint`, `kubeconform`, `yamllint`, lint CI GitLab |
| F-10 | Preview render dan diff | Tampil sebelum submit |
| F-11 | CLI dan web UI (form dari schema) | CLI untuk engine, UI sebagai lapisan tipis |
| F-12 | Login OIDC dan RBAC dasar | Peran admin dan member per project |
| F-13 | Status job dan retry idempoten | State machine per tahap |
| F-14 | Audit log | Siapa, kapan, apa yang berubah |
| F-15 | Deploy lewat Docker Compose | Instalasi satu perintah |

**Should have**

| ID | Fitur | Catatan |
| --- | --- | --- |
| S-01 | Update service lewat edit spec | Hasilkan MR baru dengan diff |
| S-02 | Rotasi secret | Tanpa MR jika nama key tidak berubah |
| S-03 | Mode import dari repo atau values yang ada | Tebak spec, user koreksi |
| S-04 | Helm chart untuk memasang tool itu sendiri | Selain Docker Compose |
| S-05 | Adapter GitHub Actions | Memperluas jangkauan pengguna |
| S-06 | Pemantauan status MR dan sinkronisasi Argo | Webhook atau polling |
| S-07 | Upgrade template lewat MR | Per service |
| S-08 | Generator manifest ExternalSecret | Integrasi External Secrets Operator |
| S-09 | Multi-environment per service | dev, staging, prod dalam satu spec |

**Nice to have**

| ID | Fitur |
| --- | --- |
| N-01 | Adapter Flux dan Kustomize |
| N-02 | Plugin SDK untuk pihak ketiga |
| N-03 | Dukungan Bitbucket dan Gitea |
| N-04 | Notifikasi Slack atau email |
| N-05 | Scorecard dan policy check (misalnya OPA) |
| N-06 | Katalog service |
| N-07 | Template kustom dari UI |
| N-08 | Mode hosted multi-tenant |
| N-09 | UI dua bahasa (Indonesia dan Inggris) |

### 2.2 User stories

**US-01 (Dina, admin)** Sebagai SRE, saya ingin membuat environment profile dan mengetes koneksinya, agar tool tahu registry, Git host, cluster, dan secret backend tanpa ada nilai yang di-hardcode.

- Kriteria: tes koneksi per komponen dengan pesan error yang spesifik; token tidak tampil di UI maupun log. (F-02)

**US-02 (Raka, developer)** Sebagai developer, saya ingin mengisi form service dan melihat preview file hasil generate, agar saya yakin sebelum membuat MR.

- Kriteria: validasi tampil saat mengetik; preview menampilkan semua file beserta diff terhadap repo. (F-01, F-10, F-11)

**US-03 (Raka)** Sebagai developer, saya ingin memasukkan nilai secret dengan aman, agar tidak perlu mengirimnya lewat chat.

- Kriteria: field masked; nilai tidak tersimpan di database, log, atau MR; tes otomatis memverifikasinya. (F-07)

**US-04 (Raka)** Sebagai developer, saya ingin satu klik submit yang membuka MR dan menampilkan status tiap tahap, agar saya tahu apa yang terjadi.

- Kriteria: tahap validasi, render, lint, secret, dan MR terlihat; link MR muncul di akhir. (F-08, F-13)

**US-05 (Dina)** Sebagai SRE, saya ingin output yang tidak lolos lint ditolak otomatis, agar MR rusak tidak pernah sampai ke tim.

- Kriteria: job berhenti di tahap lint dengan pesan error yang menunjuk file dan baris. (F-09)

**US-06 (Dina)** Sebagai SRE, saya ingin memilih adapter yang aktif per profile, agar tool menyesuaikan dengan infra kami (misalnya tanpa Vault).

- Kriteria: adapter yang tidak dipilih tidak muncul di form dan tidak dijalankan. (F-02, F-03)

**US-07 (Raka)** Sebagai developer, saya ingin mengubah spec service yang sudah ada dan melihat diff, agar perubahan konfigurasi tidak dilakukan manual. (S-01)

- Kriteria: MR baru berisi hanya perubahan yang relevan.

**US-08 (Raka)** Sebagai developer, saya ingin merotasi secret tanpa membuka MR jika nama key tidak berubah. (S-02)

- Kriteria: hanya tahap tulis secret yang berjalan; tercatat di audit log.

**US-09 (Maya, manajer)** Sebagai manajer, saya ingin melihat siapa mengubah apa dan kapan, agar audit dan investigasi insiden mudah. (F-14)

- Kriteria: log tidak bisa diubah lewat UI; bisa difilter per service dan pengguna.

**US-10 (Maya)** Sebagai manajer, saya ingin membatasi siapa boleh membuat service di project tertentu. (F-12)

- Kriteria: aksi di luar izin ditolak dengan pesan jelas dan tercatat.

**US-11 (Bima, adopter)** Sebagai pengguna baru, saya ingin menjalankan tool di mesin lokal dalam kurang dari 30 menit, agar saya bisa menilai nilainya cepat. (F-15)

- Kriteria: dari `docker compose up` sampai MR pertama tanpa mengubah kode; dokumentasi quickstart benar-benar teruji.

**US-12 (Dina)** Sebagai SRE, saya ingin mengulang job yang gagal tanpa membuat duplikasi, agar kegagalan sementara tidak merusak kondisi. (F-13)

- Kriteria: retry pada tahap MR memperbarui branch yang sudah ada, bukan membuat yang baru.

**US-13 (Dina)** Sebagai SRE, saya ingin mengimpor service yang sudah ada dari repo, agar tidak mulai dari nol. (S-03)

- Kriteria: spec hasil tebakan ditampilkan di form untuk dikoreksi sebelum disimpan.

**US-14 (Dina)** Sebagai SRE, saya ingin tahu service mana yang masih memakai template lama dan mengupgrade-nya lewat MR. (S-07)

- Kriteria: daftar service dengan versi template; MR upgrade dibuat per service.

**US-15 (kontributor)** Sebagai kontributor, saya ingin menulis adapter baru dengan interface yang jelas, agar tool bisa mendukung ekosistem lain. (N-02)

- Kriteria: interface adapter terdokumentasi, ber-versi, dan punya contoh serta test.

### 2.3 Kebutuhan non-fungsional

| Aspek | Kebutuhan | Target (H) |
| --- | --- | --- |
| Performa | Render dan lint cepat; UI responsif | Render + lint 10 detik atau kurang; respons UI p95 di bawah 500 ms; job sampai MR 60 detik atau kurang (di luar kecepatan Git host) |
| Pengguna bersamaan | Cukup untuk satu organisasi kecil sampai menengah | 50 pengguna terdaftar, 10 job bersamaan dengan antrean; worker bisa diskalakan secara horizontal (setelah MVP) |
| Keamanan: secret | Nilai secret tidak pernah disimpan | Tidak ada di database, log, MR, backup, maupun error message; diuji otomatis |
| Keamanan: akses | Autentikasi dan otorisasi | OIDC, RBAC per project, token Git dengan scope minimal, TLS, rate limit |
| Keamanan: aplikasi | Cegah serangan umum | Template di-sandbox (anti-injeksi), validasi URL profile (anti-SSRF), audit log append-only, token profile terenkripsi saat disimpan, pemindaian dependensi |
| Keandalan | Job tahan gangguan | State job persisten dan tahan restart; setiap tahap idempoten; retry dengan backoff; backup database |
| Offline dan air-gapped | Berjalan tanpa internet publik | Tidak ada panggilan keluar selain ke Git host, secret backend, Argo, dan OIDC yang dikonfigurasi; aset UI dan template dibundel tanpa CDN; image bisa di-mirror; CLI punya mode render lokal tanpa server dan tanpa jaringan. Dukungan offline-first di sisi browser (PWA) tidak dibutuhkan |
| Portabilitas | Mudah dipasang | Docker Compose dan Helm chart; SQLite untuk single node, Postgres untuk produksi; arsitektur amd64 dan arm64 |
| Observabilitas | Mudah dipantau | Log terstruktur, metrik Prometheus, endpoint health |
| Kompatibilitas | Versi yang didukung | Helm 4 (v4.2.4 diuji), Argo CD versi yang masih didukung, GitLab versi terbaru dan LTS, Vault/OpenBao KV v2 (daftar pasti ditetapkan saat implementasi) |
| Usability | Mudah dipakai non-ahli | Form dengan 10 field wajib atau kurang; pesan error yang bisa ditindaklanjuti; aksesibilitas dasar (keyboard, kontras) |
| Maintainability | Mudah dirawat dan dikembangkan | Kontrak adapter ber-versi, golden-file test per adapter, cakupan test engine 80% atau lebih, semantic versioning |
| Lisensi | Aman dipakai komunitas | Apache-2.0 atau MIT; dependensi kompatibel |

### 2.4 Batasan scope MVP

**Dibuat dulu (golden path)**

- Satu jenis workload: service web stateless (Deployment, Service, Ingress, HPA sederhana).
- GitLab sebagai Git host dan CI; Helm dengan satu generic chart; Argo CD; Vault/OpenBao KV.
- Engine dan CLI lebih dulu, lalu web UI sebagai lapisan tipis.
- Banyak profile didukung, tetapi tiap job memilih satu environment.
- OIDC, RBAC dasar, audit log, validasi output, preview dan diff.
- Instalasi lewat Docker Compose.

**Sengaja ditunda**

| Ditunda | Alasan |
| --- | --- |
| GitHub Actions, Flux, Kustomize, Bitbucket, Gitea | Tiap adapter menambah beban maintenance; buka setelah interface adapter stabil |
| Workload stateful, CronJob, worker | Menambah kompleksitas chart dan spec; butuh golden path stabil dulu |
| Import, rotasi secret, update service, upgrade template | Berguna tetapi bergantung pada alur dasar yang matang (Should have) |
| ExternalSecret, multi-environment dalam satu spec | Setelah alur secret dasar teruji |
| Plugin SDK publik, katalog, scorecard, notifikasi | Bukan nilai inti dan menggeser fokus dari kualitas output |
| Mode hosted multi-tenant | Mengubah arsitektur auth dan penyimpanan; tunggu keputusan model distribusi |

**Definition of done MVP**

1. Dari mesin bersih sampai MR pertama kurang dari 30 menit mengikuti dokumentasi quickstart.
2. Lolos uji end-to-end di minimal 2 infra berbeda, bukan hanya infra penulis.
3. Semua golden file adapter MVP lolos test.
4. Tes otomatis membuktikan nilai secret tidak ada di database, log, maupun MR.
5. Dokumentasi quickstart dan referensi spec tersedia dan sudah dicoba orang lain.

**Asumsi, risiko, dan pertanyaan terbuka**

- Model distribusi: saat ini diasumsikan open source self-hosted dan single-tenant. Keputusan hosted atau tidak memengaruhi auth dan penyimpanan.
- Persona dan baseline waktu manual belum divalidasi; lakukan 5-10 wawancara dan ukur waktu onboarding manual sebelum target dikunci.
- Risiko utama: scope creep adapter, template yang terlalu fleksibel, dan beban maintenance. Penangkalnya adalah satu golden path, opsi dibatasi, dan interface adapter dikunci sejak awal.
- Bagian berikutnya yang disarankan: service spec v1 beserta contoh output golden, lalu arsitektur detail dan rencana teknis.

## 3. Perancangan produk (UX/UI)

### 3.1 Prinsip UX

- Preview dulu, baru kirim: pengguna selalu melihat file hasil generate dan diff sebelum ada yang dikirim ke Git.
- Bahasa pengguna, bukan bahasa tool: form memakai istilah seperti nama service, port, dan secret; detail Helm dan Argo ada di preview dan opsi lanjutan.
- Error yang bisa ditindaklanjuti: setiap error menyebut field atau file dan baris yang bermasalah, plus langkah perbaikan.
- Aman secara default: field secret selalu masked dan tidak ada tombol untuk melihat nilai yang sudah dikirim.
- Pengungkapan bertahap: hanya field esensial yang wajib; sisanya ada di bagian Opsi lanjutan.
- Tanpa jalan buntu: layar kosong, gagal, atau tanpa izin selalu menunjukkan langkah berikutnya.

### 3.2 User flow

Ada tiga alur utama: setup awal oleh admin (sekali), onboarding service baru (alur utama), dan penanganan kegagalan. Alur lain diringkas di tabel.

#### Alur A: setup awal oleh admin

```mermaid
flowchart LR
  A([Instalasi selesai]) --> B[Login admin pertama via OIDC]
  B --> C[Hubungkan Git host]
  C --> D[Isi registry dan target cluster]
  D --> E[Hubungkan secret backend]
  E --> F{Semua tes koneksi lolos?}
  F -->|Tidak| G[Lihat error per komponen dan perbaiki]
  G --> C
  F -->|Ya| H[Pilih adapter aktif dan repo tujuan]
  H --> I[Atur project dan peran anggota]
  I --> J([Siap dipakai developer])
```

Catatan UX: wizard setup bisa dilanjutkan nanti (progres tersimpan), dan tiap langkah punya tombol Tes koneksi sendiri sehingga kesalahan ketahuan sedini mungkin.

#### Alur B: onboarding service baru (alur utama)

```mermaid
flowchart TD
  A([Buka aplikasi]) --> B{Sudah login?}
  B -->|Belum| C[Login via OIDC]
  B -->|Sudah| D[Dashboard]
  C --> D
  D --> E{Profile tersedia?}
  E -->|Belum| F[Minta admin membuat profile]
  E -->|Ada| G[Klik Service baru]
  G --> H[Langkah 1 Pilih project, profile, environment]
  H --> I[Langkah 2 Isi spec service]
  I --> J{Validasi lolos?}
  J -->|Tidak| I
  J -->|Ya| K[Langkah 3 Daftar secret dan nilainya]
  K --> L[Langkah 4 Preview file dan diff]
  L --> M{Hasil sudah benar?}
  M -->|Ubah| I
  M -->|Submit| N[Job berjalan dan status tampil per tahap]
  N --> O{Berhasil?}
  O -->|Gagal| P[Lihat error dan coba lagi tahap yang gagal]
  P --> N
  O -->|Berhasil| Q[Link MR ditampilkan]
  Q --> R([Review dan merge di Git, Argo sync, status service tampil])
```

| Langkah | Layar | Aksi pengguna | Respons sistem |
| --- | --- | --- | --- |
| 1 | Login | Klik Masuk | Redirect ke OIDC, kembali ke Dashboard |
| 2 | Dashboard | Klik Service baru | Membuka wizard; jika belum ada profile, tampilkan petunjuk menghubungi admin |
| 3 | Wizard langkah 1 | Pilih project, profile, environment | Memuat schema form sesuai adapter yang aktif di profile |
| 4 | Wizard langkah 2 | Isi nama, image, port, replicas, env, ingress | Validasi saat mengetik; draft tersimpan otomatis |
| 5 | Wizard langkah 3 | Daftar nama secret dan isi nilainya | Field masked; nilai tidak disimpan di server |
| 6 | Wizard langkah 4 | Periksa file dan diff, lalu Submit | Menjalankan job; tombol Submit nonaktif selama diproses |
| 7 | Status job | Memantau, atau meninggalkan halaman | Tahap tampil berurutan; link MR muncul saat siap |
| 8 | Di luar tool | Review dan merge MR di Git | Webhook atau polling memperbarui status menjadi merged lalu synced |

#### Alur C: kegagalan dan retry

| Gagal di tahap | Yang dilihat pengguna | Tindakan pengguna |
| --- | --- | --- |
| Validasi atau render | Error menunjuk field spec yang salah | Perbaiki form lalu submit ulang |
| Lint | Error menunjuk file dan baris hasil generate | Ubah spec atau opsi lanjutan, lalu submit ulang |
| Tulis secret | Pesan bahwa backend menolak atau tidak terjangkau; job berhenti sebelum MR | Periksa izin atau koneksi (hubungi admin), lalu isi ulang nilai secret karena nilai tidak disimpan |
| Pembuatan MR | Pesan error dari Git host | Klik Coba lagi; branch yang sudah ada diperbarui, bukan dibuat ulang |
| Setelah merge | Status Argo tidak sinkron | Tombol menuju aplikasi di Argo; tool tidak mengubah cluster |

#### Alur lain (ringkas)

| Alur | Langkah singkat |
| --- | --- |
| Update service | Dashboard, pilih service, Edit spec, preview diff, Submit, MR baru |
| Rotasi secret | Service detail, Rotasi secret, isi nilai baru, Submit; tanpa MR bila nama key tidak berubah |
| Import service lama | Impor, pilih repo, tool menebak spec, pengguna mengoreksi, simpan sebagai service |
| Upgrade template | Daftar service dengan template lama, pilih, tinjau perbedaan, Submit, MR upgrade |
| Lihat audit | Menu Audit, filter per service atau pengguna, lihat detail kejadian |

### 3.3 Daftar layar

| Layar | Tujuan | Pengguna utama | Elemen kunci |
| --- | --- | --- | --- |
| Login | Masuk via OIDC | Semua | Tombol Masuk, pesan error sesi |
| Dashboard | Ringkasan service dan job | Semua | Daftar service, status job terakhir, tombol Service baru |
| Wizard service baru (4 langkah) | Membuat service dan MR | Developer | Form dari schema, field secret, preview dan diff |
| Status job | Memantau satu job | Developer | Tahap berurutan, log aman, link MR, tombol Coba lagi |
| Detail service | Riwayat dan tindakan | Developer | Versi spec, riwayat job, Edit, Rotasi secret |
| Profile | Kelola environment profile | Admin | Form profile, tombol Tes koneksi, adapter aktif |
| Project dan anggota | Kelola akses | Admin project | Daftar anggota dan peran |
| Audit log | Menelusuri kejadian | Admin, manajer | Filter, detail kejadian |
| Pengaturan dan token | Token pribadi untuk CLI | Semua | Buat dan cabut token |

### 3.4 Kondisi khusus

- Kosong: dashboard tanpa service menampilkan ajakan Buat service pertama atau Impor service lama.
- Memuat: daftar dan preview memakai skeleton; job menampilkan tahap yang sedang berjalan, bukan spinner generik.
- Sesi habis: draft spec tersimpan di server sehingga pengguna kembali ke posisi terakhir; nilai secret tidak pernah disimpan dan harus diisi ulang.
- Tanpa izin: pesan menyebut peran yang dibutuhkan dan siapa yang bisa memberi izin.
- Konflik: bila repo atau branch berubah saat preview, tampilkan peringatan dan muat ulang diff sebelum submit.

## 4. Perancangan teknis

### 4.1 Tech stack

Pilihan di bawah disesuaikan dengan prinsip proyek: dependensi sedikit, mudah di-host sendiri, dan satu bahasa untuk engine, API, dan CLI. Sesuaikan dengan kemampuan tim; kolom alternatif menunjukkan pilihan pengganti yang masuk akal.

| Lapisan | Pilihan | Alasan | Alternatif |
| --- | --- | --- | --- |
| Bahasa backend dan engine | Python 3.12 | Ekosistem YAML, Jinja, dan DevOps kuat; satu pustaka bersama untuk API, worker, dan CLI | Go (satu binary, distribusi mudah) |
| API | FastAPI + Pydantic | Schema Pydantic langsung menghasilkan JSON Schema dan OpenAPI yang dipakai UI | Django REST Framework |
| Template | Jinja2 (SandboxedEnvironment) + ruamel.yaml | Sandbox mencegah injeksi; ruamel menjaga format dan komentar YAML | Go templates |
| Validasi | jsonschema, plus `helm`, `kubeconform`, `yamllint` di image worker | Menolak output rusak sebelum MR | Conftest/OPA untuk kebijakan |
| Antrean job | Worker terpisah dengan antrean berbasis PostgreSQL | Tanpa tambahan Redis; state job tahan restart | Celery atau RQ dengan Redis |
| Database | PostgreSQL (SQLAlchemy 2 + Alembic); SQLite untuk demo | Transaksi, JSONB, dan migrasi matang | MySQL |
| Frontend | React + TypeScript (Vite) sebagai SPA, dilayani oleh API | Satu image, tanpa kebutuhan SSR; form dari JSON Schema | Next.js bila tim lebih nyaman |
| CLI | Typer | Memakai engine yang sama; punya mode render lokal tanpa server | Cobra (jika memakai Go) |
| Auth | Authlib (OIDC, code flow + PKCE) | Standar, tanpa menyimpan password | Keycloak sebagai IdP bawaan untuk demo |
| Integrasi | python-gitlab atau klien REST sendiri, hvac untuk Vault/OpenBao | Klien matang untuk dua target utama |  |
| Observabilitas | structlog, prometheus-client, OpenTelemetry (opsional) | Log terstruktur dan metrik standar |  |
| Pengujian | pytest, golden-file test, Playwright (e2e), kind di CI | Golden file menjaga kualitas keluaran |  |
| Pengemasan | Docker multi-arch, Docker Compose, Helm chart | Sesuai kebutuhan portabilitas |  |
| CI/CD proyek | GitLab CI atau GitHub Actions; image ke GHCR | Rilis otomatis, SBOM, dan pemindaian image |  |
| Hosting | Dijalankan sendiri oleh pengguna; demo publik di VPS kecil atau k3s; dokumentasi di MkDocs atau Docusaurus | Sesuai model open source self-hosted |  |

Struktur repo (monorepo):

```
/core        engine: spec, renderer, profile, kontrak adapter
/adapters    gitlab-ci, helm, argocd, vault-openbao
/api         FastAPI
/worker      pengolah job
/web         React SPA
/cli         Typer
/charts      Helm chart untuk memasang tool ini
/golden      contoh input dan output yang benar
/docs        dokumentasi
```

### 4.2 Arsitektur sistem

Arsitektur awal berupa monolit modular: satu codebase dengan batas modul yang jelas (core, adapter, API, worker), dijalankan sebagai dua proses (API dan worker). Pemecahan menjadi layanan terpisah ditunda karena belum ada kebutuhan skala yang membenarkannya.

```mermaid
flowchart TB
  subgraph Klien
    UI[Web UI]
    CLI[CLI]
  end
  subgraph App[Aplikasi]
    API[API server]
    W[Worker]
    CORE[Core engine<br/>spec, renderer, profile]
    AD[Adapter plugins<br/>CI, Helm, Argo, Secret]
    DB[(PostgreSQL)]
  end
  subgraph Ext[Sistem eksternal]
    OIDC[OIDC provider]
    GIT[Git host]
    SEC[Vault atau OpenBao]
    ARGO[Argo CD]
  end
  UI --> API
  CLI --> API
  CLI -.->|mode lokal| CORE
  API --> OIDC
  API --> DB
  API -->|tulis secret| SEC
  API -->|antre job| DB
  W -->|ambil job| DB
  W --> CORE
  CORE --> AD
  AD -->|branch, commit, MR| GIT
  W -.->|baca status| ARGO
  GIT -.->|Argo menarik perubahan| ARGO
```

| Komponen | Tanggung jawab | Catatan |
| --- | --- | --- |
| Web UI | Form, preview, status job, administrasi | SPA; hanya berbicara dengan API |
| CLI | Akses terprogram dan mode render lokal | Mode lokal memakai core langsung tanpa server dan tanpa jaringan |
| API server | Auth, RBAC, validasi, preview, menerima job, menulis secret | Satu-satunya komponen yang memegang nilai secret, hanya di memori |
| Worker | Menjalankan tahap job: render, lint, buat MR, pantau status | Idempoten per tahap; state di database |
| Core engine | Service spec, renderer, environment profile, kontrak adapter | Pustaka murni tanpa efek samping |
| Adapter plugins | Menerjemahkan spec ke artefak dan berbicara dengan sistem eksternal | Satu adapter per target; versi kontrak dikunci |
| PostgreSQL | Spec, profile, job, audit log, kredensial terenkripsi | Tidak menyimpan nilai secret |
| OIDC provider | Identitas pengguna | Dikonfigurasi admin |
| Git host | Menerima MR berisi artefak | Satu-satunya jalur menuju cluster |
| Vault atau OpenBao | Penyimpanan secret | Tool hanya punya izin tulis pada path tertentu |
| Argo CD | Menyinkronkan Git ke cluster | Tool hanya membaca status |

**Keputusan arsitektur utama**

1. Git sebagai satu-satunya jalur ke cluster: tool tidak pernah menjalankan perintah ke cluster; Argo menarik perubahan dari Git.
2. Nilai secret ditulis langsung oleh API ke backend pada saat submit dan tidak masuk antrean maupun database. Konsekuensinya, tahap tulis secret tidak bisa diulang otomatis oleh worker; pengguna mengisi ulang nilai bila perlu.
3. Kontrak adapter tunggal dan ber-versi, supaya menambah target baru tidak menyentuh core.
4. Setiap tahap job idempoten dan state-nya disimpan, sehingga restart atau retry aman.
5. Core sebagai pustaka murni agar bisa dipakai CLI secara lokal dan diuji dengan golden file.

Sketsa kontrak adapter:

```python
class Adapter(Protocol):
    name: str
    contract_version: str

    def validate(self, spec: ServiceSpec, profile: Profile) -> list[Issue]: ...
    def render(self, spec: ServiceSpec, profile: Profile) -> list[Artifact]: ...  # path + isi file
    def apply(self, spec: ServiceSpec, profile: Profile, ctx: ApplyContext) -> Result: ...  # hanya yang berefek samping, misalnya secret
```

### 4.3 Desain database (ERD)

```mermaid
erDiagram
  USERS ||--o{ PROJECT_MEMBERS : has
  PROJECTS ||--o{ PROJECT_MEMBERS : has
  PROFILES ||--o{ ENVIRONMENTS : defines
  PROFILES ||--o{ CREDENTIALS : stores
  PROFILES ||--o{ PROJECTS : used_by
  PROJECTS ||--o{ SERVICES : contains
  TEMPLATES ||--o{ SERVICES : renders
  SERVICES ||--o{ SERVICE_SPECS : versions
  SERVICES ||--o{ JOBS : runs
  SERVICE_SPECS ||--o{ JOBS : used_by
  ENVIRONMENTS ||--o{ JOBS : targets
  JOBS ||--o{ JOB_STEPS : has
  JOBS ||--o{ ARTIFACTS : produces
  USERS ||--o{ AUDIT_LOGS : performs
  USERS {
    uuid id PK
    string oidc_subject UK
    string email
    string name
    string instance_role
    timestamp created_at
  }
  PROJECTS {
    uuid id PK
    string name
    string slug UK
    uuid profile_id FK
    string target_repo
    timestamp created_at
  }
  PROJECT_MEMBERS {
    uuid project_id FK
    uuid user_id FK
    string role
  }
  PROFILES {
    uuid id PK
    string name UK
    jsonb config
    jsonb enabled_adapters
    timestamp created_at
  }
  ENVIRONMENTS {
    uuid id PK
    uuid profile_id FK
    string name
    string namespace_pattern
    string domain_suffix
    string secret_path_pattern
  }
  CREDENTIALS {
    uuid id PK
    uuid profile_id FK
    string kind
    bytea ciphertext
    string key_id
    timestamp rotated_at
  }
  TEMPLATES {
    uuid id PK
    string adapter
    string version
    string checksum
  }
  SERVICES {
    uuid id PK
    uuid project_id FK
    uuid template_id FK
    string name
    string status
    uuid created_by FK
    timestamp created_at
  }
  SERVICE_SPECS {
    uuid id PK
    uuid service_id FK
    int version
    jsonb spec
    uuid created_by FK
    timestamp created_at
  }
  JOBS {
    uuid id PK
    uuid service_id FK
    uuid spec_id FK
    uuid environment_id FK
    string type
    string state
    string idempotency_key UK
    string branch
    string mr_url
    string error_code
    uuid created_by FK
    timestamp created_at
    timestamp finished_at
  }
  JOB_STEPS {
    uuid id PK
    uuid job_id FK
    string name
    string state
    text log_excerpt
    timestamp started_at
    timestamp finished_at
  }
  ARTIFACTS {
    uuid id PK
    uuid job_id FK
    string path
    string sha256
    text content
  }
  AUDIT_LOGS {
    uuid id PK
    uuid actor_id FK
    string action
    string target_type
    string target_id
    jsonb detail
    string prev_hash
    timestamp created_at
  }
```

**Catatan desain database**

- Tidak ada kolom yang menyimpan nilai secret. Kolom `spec` hanya memuat nama key secret, bukan nilainya.
- Token Git dan akses secret backend disimpan di `credentials` sebagai ciphertext (enkripsi envelope dengan master key dari KMS atau environment) dan tidak pernah dikembalikan oleh API setelah disimpan.
- `service_specs` bersifat append-only: setiap perubahan membuat versi baru sehingga riwayat dan diff selalu tersedia.
- `jobs.idempotency_key` bersifat unik agar submit ganda tidak membuat job ganda.
- `audit_logs` append-only dengan `prev_hash` (rantai hash) agar perubahan diam-diam terdeteksi; pengguna dirujuk lewat id, sehingga data pribadi bisa dianonimkan tanpa merusak rantai.
- `artifacts.content` menyimpan hasil render untuk preview dan riwayat; isinya tidak mengandung secret karena renderer hanya menerima nama key.
- Indeks yang diperlukan: `jobs(service_id, created_at)`, `jobs(state)`, `audit_logs(created_at)`, dan `service_specs(service_id, version)`.
- Ukuran awal kecil, sehingga SQLite cukup untuk demo dan PostgreSQL untuk penggunaan nyata.

### 4.4 Desain API

**Konvensi**

- REST di bawah `/api/v1`, format JSON, dokumentasi OpenAPI yang dihasilkan otomatis dari model Pydantic.
- Autentikasi: cookie sesi (UI) atau token pribadi di header `Authorization: Bearer <token>` (CLI dan otomasi).
- Aksi yang membuat job wajib menyertakan header `Idempotency-Key` supaya submit ganda tidak menghasilkan job ganda.
- Error memakai format `application/problem+json` (RFC 9457) dengan daftar kesalahan per field.
- Daftar memakai paginasi berbasis cursor.
- Nilai secret hanya diterima pada endpoint submit job dan rotasi secret, dan tidak pernah muncul di respons maupun log.

**Daftar endpoint**

| Method | Path | Fungsi | Peran minimum | Fase |
| --- | --- | --- | --- | --- |
| GET | `/auth/login`, `/auth/callback` | Mulai dan selesaikan login OIDC | Publik | MVP |
| POST | `/auth/logout` | Akhiri sesi | Semua | MVP |
| GET | `/me` | Profil pengguna dan peran | Semua | MVP |
| POST, DELETE | `/tokens`, `/tokens/{id}` | Buat dan cabut token pribadi | Semua | MVP |
| GET, POST | `/profiles` | Daftar dan buat profile | Admin | MVP |
| GET, PUT, DELETE | `/profiles/{id}` | Baca, ubah, hapus profile | Admin | MVP |
| POST | `/profiles/{id}/test` | Tes koneksi per komponen | Admin | MVP |
| GET, POST | `/projects` | Daftar dan buat project | Admin | MVP |
| GET, PUT | `/projects/{id}/members` | Kelola anggota dan peran | Admin project | MVP |
| GET | `/schemas/service` | JSON Schema spec yang aktif untuk sebuah profile | Viewer | MVP |
| GET, POST | `/projects/{id}/services` | Daftar dan buat service (draft) | Viewer, Member | MVP |
| GET | `/services/{id}` | Detail service | Viewer | MVP |
| PUT | `/services/{id}/spec` | Simpan versi spec baru | Member | MVP |
| GET | `/services/{id}/specs` | Riwayat versi spec | Viewer | MVP |
| POST | `/services/preview` | Render dan diff tanpa efek samping | Member | MVP |
| POST | `/services/{id}/jobs` | Submit job (create atau update) | Member | MVP |
| GET | `/jobs`, `/jobs/{id}` | Daftar job dan detail beserta tahap | Viewer | MVP |
| POST | `/jobs/{id}/retry` | Ulangi tahap yang gagal | Member | MVP |
| POST | `/jobs/{id}/cancel` | Batalkan job | Member | MVP |
| GET | `/audit` | Telusuri audit log | Admin project, Admin | MVP |
| GET | `/healthz`, `/readyz`, `/metrics` | Kesehatan dan metrik | Internal | MVP |
| POST | `/services/{id}/secrets/rotate` | Rotasi nilai secret | Member | Should |
| POST | `/imports/analyze` | Tebak spec dari repo yang ada | Member | Should |
| GET | `/templates` | Daftar template dan versi | Viewer | Should |
| POST | `/services/{id}/upgrade` | Upgrade template lewat MR | Member | Should |

**Contoh: preview**

```http
POST /api/v1/services/preview
{
  "profile_id": "3f1c...",
  "environment": "staging",
  "spec": {
    "name": "payment-api",
    "image": "registry.example.com/payment-api",
    "port": 8080,
    "replicas": { "min": 2, "max": 6 },
    "env": { "LOG_LEVEL": "info" },
    "secrets": ["DB_URL", "API_KEY"],
    "ingress": { "host": "pay.example.com", "tls": true }
  }
}
```

```http
200 OK
{
  "files": [
    { "path": ".gitlab-ci.yml", "adapter": "gitlab-ci", "content": "..." },
    { "path": "helm-values/payment-api/staging.yaml", "adapter": "helm", "content": "..." },
    { "path": "argocd/payment-api-staging.yaml", "adapter": "argocd", "content": "..." }
  ],
  "diff": [ { "path": "...", "status": "added" } ],
  "issues": []
}
```

**Contoh: submit job**

```http
POST /api/v1/services/{id}/jobs
Idempotency-Key: 9b2e7c1a-...
{
  "type": "create",
  "spec_version": 3,
  "environment": "staging",
  "secrets": { "DB_URL": "<nilai-rahasia>", "API_KEY": "<nilai-rahasia>" }
}
```

```http
202 Accepted
{
  "id": "job_01H...",
  "state": "queued",
  "steps": [
    { "name": "secret", "state": "succeeded" },
    { "name": "validate", "state": "pending" },
    { "name": "render", "state": "pending" },
    { "name": "lint", "state": "pending" },
    { "name": "merge_request", "state": "pending" }
  ],
  "links": { "self": "/api/v1/jobs/job_01H..." }
}
```

Tahap secret berjalan sinkron di dalam request ini, sehingga nilainya tidak pernah masuk antrean atau database. Respons tidak mengulang nilai secret.

**Contoh: status job dan error**

```http
GET /api/v1/jobs/{id}
200 OK
{
  "id": "job_01H...",
  "state": "mr_opened",
  "mr_url": "https://git.example.com/group/infra/-/merge_requests/42",
  "steps": [ { "name": "lint", "state": "succeeded" }, { "name": "merge_request", "state": "succeeded" } ]
}
```

```http
422 Unprocessable Content
Content-Type: application/problem+json
{
  "type": "https://docs.example.com/errors/validation",
  "title": "Spec tidak valid",
  "status": 422,
  "errors": [ { "path": "spec.port", "message": "Harus antara 1 dan 65535" } ]
}
```

Catatan: nama host dan path pada contoh hanya ilustrasi. Rincian field akan dikunci bersamaan dengan service spec v1.

### 4.5 Integrasi pihak ketiga

| Sistem | Tujuan | Cara integrasi | Izin minimum | Fase |
| --- | --- | --- | --- | --- |
| OIDC provider (GitLab, Keycloak, Google, dan lainnya) | Login pengguna | OIDC authorization code dengan PKCE | Scope `openid profile email` | MVP |
| GitLab | Membuat branch, commit, dan MR; membaca repo; lint CI | REST API v4 dengan project atau group access token | Akses ke repo tujuan dengan hak membuat MR (scope `api` bila memang dibutuhkan; verifikasi saat implementasi) | MVP |
| Vault atau OpenBao | Menulis secret | HTTP API (KV v2); auth AppRole atau Kubernetes auth | Policy hanya create dan update pada path aplikasi | MVP |
| Argo CD | Membaca status sinkronisasi | REST API dengan token baca saja | Hak get pada aplikasi terkait | Should |
| External Secrets Operator | Menghasilkan manifest `ExternalSecret` | Hanya menghasilkan manifest; tanpa koneksi runtime | Tidak ada | Should |
| GitHub | Adapter GitHub Actions dan PR | REST API atau GitHub App | Akses repo terbatas | Post-MVP |
| Slack atau email | Notifikasi hasil job | Webhook atau SMTP | Webhook tunggal | Nice |
| Prometheus dan OpenTelemetry | Metrik dan tracing | Endpoint `/metrics`, OTLP | Tidak ada | MVP (metrik) |

Contoh policy Vault/OpenBao dengan hak minimum (sesuaikan nama mount dan path):

```hcl
path "secret/data/apps/*" {
  capabilities = ["create", "update"]
}
```

**Prinsip integrasi**

- Setiap integrasi berada di balik adapter, dengan timeout, retry berbackoff, dan penanganan rate limit.
- Tool tidak membutuhkan hak baca atas nilai secret yang sudah tersimpan; cukup hak tulis pada path yang diizinkan.
- Token ditetapkan per profile, dengan masa berlaku dan scope sekecil mungkin, dan bisa dirotasi tanpa downtime.
- Pengujian memakai sistem sungguhan dalam container (misalnya GitLab CE dan OpenBao mode dev) pada CI, bukan hanya mock, agar perubahan versi API cepat ketahuan.
- Versi sistem eksternal yang didukung dicantumkan di dokumentasi dan diuji di CI.

### 4.6 Keamanan

#### Autentikasi

- Login hanya lewat OIDC (authorization code dengan PKCE); tool tidak menyimpan password pengguna.
- Sesi memakai cookie `HttpOnly`, `Secure`, `SameSite=Lax`, dengan perlindungan CSRF dan masa berlaku yang bisa diatur.
- CLI dan otomasi memakai token pribadi: disimpan dalam bentuk hash, punya scope dan masa berlaku, dan bisa dicabut kapan saja.
- Akun darurat (break-glass) bersifat opsional dan nonaktif secara default.

#### Hak akses per peran

Empat peran: Admin instance (mengelola seluruh instalasi), Admin project, Member, dan Viewer. Peran Admin project, Member, dan Viewer berlaku per project.

| Aksi | Admin instance | Admin project | Member | Viewer |
| --- | --- | --- | --- | --- |
| Kelola profile dan kredensial | Ya | Tidak | Tidak | Tidak |
| Buat project dan atur adapter | Ya | Tidak | Tidak | Tidak |
| Kelola anggota project | Ya | Ya | Tidak | Tidak |
| Buat dan ubah service | Ya | Ya | Ya | Tidak |
| Submit job dan retry | Ya | Ya | Ya | Tidak |
| Rotasi secret | Ya | Ya | Ya | Tidak |
| Lihat service, preview, dan riwayat job | Ya | Ya | Ya | Ya |
| Lihat audit log | Semua project | Project sendiri | Tidak | Tidak |
| Kelola token pribadi | Ya | Ya | Ya | Ya |

Otorisasi diperiksa di setiap endpoint pada sisi server (bukan hanya disembunyikan di UI) dan dicakup tes otomatis untuk skenario lintas project.

#### Perlindungan data

| Data | Sensitivitas | Perlakuan |
| --- | --- | --- |
| Nilai secret | Kritis | Hanya ada di memori API selama request; langsung ditulis ke secret backend; tidak masuk database, antrean, log, MR, atau pesan error |
| Token Git dan akses secret backend | Tinggi | Enkripsi envelope (AES-GCM) dengan master key dari KMS atau environment; tidak pernah dikembalikan oleh API; dapat dirotasi |
| Service spec dan artefak render | Menengah | Disimpan biasa; berisi nama key secret, bukan nilainya |
| Data pribadi pengguna (email, nama, OIDC subject, alamat IP) | Pribadi | Dikumpulkan seminimal mungkin; tanpa pelacakan pihak ketiga; akses dibatasi peran |
| Audit log | Menengah | Append-only dengan rantai hash; retensi dapat diatur; pengguna dirujuk lewat id |
| Log aplikasi | Menengah | Log terstruktur dengan scrubbing nilai sensitif |

**Perlindungan data pribadi**

- Hanya data yang dibutuhkan untuk identitas dan audit yang disimpan: email, nama, OIDC subject, dan alamat IP pada audit log.
- Pengguna yang meminta penghapusan datanya dianonimkan (identitas diganti pseudonim) tanpa merusak rantai audit.
- Retensi audit log dapat dikonfigurasi (usulan awal 1 tahun, H) dan tersedia ekspor data per pengguna.
- Tinjau kewajiban hukum yang relevan, misalnya UU Pelindungan Data Pribadi (UU No. 27 Tahun 2022) dan GDPR bila ada pengguna di Uni Eropa; ini catatan perencanaan, bukan nasihat hukum.

#### Ancaman dan mitigasi

| Ancaman | Mitigasi |
| --- | --- |
| Injeksi template (SSTI) | Jinja SandboxedEnvironment; input pengguna hanya menjadi data, bukan template; template dikunci dan ditinjau |
| SSRF lewat URL pada profile | Allowlist skema dan host; blokir alamat link-local dan metadata cloud serta rentang privat kecuali diizinkan admin |
| Kebocoran token | Enkripsi saat disimpan, scope minimal, tidak pernah dicatat di log, rotasi berkala, secret scanning di CI proyek |
| Kebocoran secret lewat error, log, atau MR | Scrubber otomatis dan tes dengan nilai canary yang memastikan nilai tidak muncul di mana pun |
| Pembajakan sesi dan CSRF | Cookie aman, token CSRF, Content-Security-Policy ketat, masa berlaku sesi |
| Eskalasi hak antar project | RBAC di setiap endpoint, tes otorisasi otomatis, repo target dibatasi allowlist per project |
| Penghapusan atau pemalsuan audit | Append-only, rantai hash, peran database terpisah untuk penulisan audit |
| Rantai pasok (dependensi dan image) | Lockfile, SBOM, pemindaian dependensi dan image, rilis bertanda tangan |
| Penyalahgunaan sumber daya (DoS) | Rate limit, batas ukuran spec, timeout job, batas job bersamaan |

#### Hardening dan operasional

- Container berjalan non-root dengan filesystem read-only, dan network policy yang membatasi keluar-masuk hanya ke sistem yang dikonfigurasi.
- TLS di ingress; backup database terenkripsi dan diuji pemulihannya.
- Prosedur rotasi master key dan token didokumentasikan.
- Berkas `SECURITY.md` memuat cara melaporkan kerentanan dan kebijakan penanganannya.
- Tinjauan keamanan (threat model sederhana) diulang sebelum rilis publik dan setiap kali ada integrasi atau adapter baru.

### 4.7 Keputusan desain

1. Tahap secret sinkron di API: disetujui. Nilai secret ditulis oleh API saat submit dan tidak pernah masuk antrean atau database. Konsekuensinya, retry pada tahap secret membutuhkan nilai yang diisi ulang pengguna (lihat 4.8).
2. Bahasa: Python 3.12 untuk engine, API, worker, dan CLI. Go tidak dipakai pada v1.
3. Paket demo disertakan: `compose.demo.yml` menjalankan tool bersama Keycloak dan OpenBao mode dev dengan satu user contoh. GitLab tidak termasuk. Hanya untuk mencoba, bukan untuk produksi. Ditambahkan ke daftar fitur sebagai S-10 (Should) dan dikerjakan di Fase 5.
4. Chart referensi `generic-service` disertakan di `/charts` agar golden path bisa diuji end-to-end (disetujui).
5. Tag image diperbarui oleh job CI yang mengubah values di repo GitOps (disetujui).
6. Lisensi: Apache-2.0 (usulan; dapat diganti MIT sebelum rilis pertama). Nama proyek: Platypus, dengan paket PyPI platypus-cd, modul Python platypus\_cd, dan perintah CLI platypus.

### 4.8 State machine job

Setiap job melewati tahap berurutan, dan state-nya disimpan di database pada tiap perpindahan. Tahap yang gagal bisa diulang tanpa efek ganda karena setiap tahap idempoten. Tahap secret berjalan sinkron di API sebelum job masuk antrean (keputusan 1 di 4.7).

```mermaid
stateDiagram-v2
  [*] --> received
  received --> secret_written: nilai secret ditulis
  received --> queued: tanpa secret
  received --> failed: tulis secret gagal
  secret_written --> queued
  queued --> validating
  queued --> cancelled: dibatalkan
  validating --> rendering: spec valid
  validating --> failed: spec tidak valid
  rendering --> linting: render berhasil
  rendering --> failed: render gagal
  linting --> opening_mr: lint lolos
  linting --> failed: lint gagal
  opening_mr --> mr_opened: MR dibuat atau diperbarui
  opening_mr --> failed: Git host menolak
  mr_opened --> merged: MR di-merge
  mr_opened --> closed: MR ditutup tanpa merge
  merged --> synced: Argo sinkron
  merged --> sync_failed: Argo tidak sinkron
  sync_failed --> synced: sinkron pulih
  failed --> queued: retry
  failed --> received: retry tahap secret dengan nilai baru
  synced --> [*]
  closed --> [*]
  cancelled --> [*]
```

| State | Arti | Dijalankan oleh | Efek samping | Aman diulang | Aksi pengguna |
| --- | --- | --- | --- | --- | --- |
| `received` | Request diterima, tahap secret berjalan | API | Menulis secret ke backend | Ya (menimpa nilai yang sama) | Tidak ada |
| `secret_written` | Secret sudah di backend | API | Tidak ada | Ya | Tidak ada |
| `queued` | Menunggu worker | Worker | Tidak ada | Ya | Batalkan |
| `validating` | Validasi spec dan profile | Worker | Tidak ada | Ya | Tidak ada |
| `rendering` | Menghasilkan artefak | Worker | Tidak ada | Ya | Tidak ada |
| `linting` | `helm lint`, `kubeconform`, `yamllint`, lint CI | Worker | Tidak ada | Ya | Tidak ada |
| `opening_mr` | Branch, commit, dan MR | Worker | Menulis ke Git host | Ya (branch dan MR yang sudah ada diperbarui) | Tidak ada |
| `mr_opened` | MR siap direview | Worker | Tidak ada | Ya | Review dan merge di Git |
| `merged` | MR sudah di-merge | Worker (pantau) | Tidak ada | Ya | Tidak ada |
| `synced` | Argo menyatakan sinkron | Worker (pantau) | Tidak ada | Ya | Terminal |
| `sync_failed` | Argo tidak sinkron | Worker (pantau) | Tidak ada | Ya | Periksa di Argo CD |
| `failed` | Gagal; menyimpan `failed_step` dan `error_code` | - | Tidak ada | Ya | Coba lagi |
| `closed` | MR ditutup tanpa merge | Worker (pantau) | Tidak ada | - | Terminal |
| `cancelled` | Dibatalkan sebelum `opening_mr` | API | Tidak ada | - | Terminal |

**Aturan**

1. Worker mengambil job dengan penguncian di database (misalnya `SELECT ... FOR UPDATE SKIP LOCKED`), sehingga satu job tidak diproses dua worker.
2. Setiap perpindahan state ditulis dalam satu transaksi bersama baris `job_steps` dan entri audit log.
3. Worker yang mati: job memiliki lease dengan batas waktu; lease yang kedaluwarsa mengembalikan job ke awal tahap yang belum selesai.
4. Error sementara (gangguan jaringan, HTTP 5xx, 429) diulang otomatis maksimal 3 kali dengan backoff eksponensial; error permanen (HTTP 4xx selain 429, validasi gagal) langsung menjadikan job `failed`.
5. Batas waktu per tahap (H): `validating` dan `rendering` 30 detik, `linting` 60 detik, `opening_mr` 60 detik.
6. Branch deterministik per service dan environment (misalnya `platypus/<service>-<environment>`). Bila MR untuk branch itu masih terbuka, job baru memperbarui MR yang sama; tidak ada MR ganda.
7. `cancel` hanya diterima sebelum `opening_mr` dimulai. Setelahnya MR ditutup manual di Git host.
8. Retry dari `failed` melanjutkan dari tahap yang gagal. Khusus kegagalan tahap secret, retry memerlukan nilai secret baru di body request, karena nilai tidak disimpan.
9. Pemantauan `merged` dan `synced` memakai webhook bila tersedia atau polling berkala, dan berhenti setelah batas waktu (usulan 24 jam, H). Job tetap `merged` dengan catatan bila Argo tidak terjangkau.
10. Job tidak pernah menyimpan nilai secret, baik di kolom, log tahap, maupun pesan error.

**Kode error (stabil, dipakai UI dan API)**

| `error_code` | Tahap | Arti |
| --- | --- | --- |
| `SPEC_INVALID` | validating | Spec melanggar schema atau aturan lintas-field |
| `PROFILE_INVALID` | validating | Profile atau environment tidak lengkap |
| `RENDER_FAILED` | rendering | Template atau adapter gagal menghasilkan artefak |
| `LINT_FAILED` | linting | Artefak tidak lolos validasi; detail berisi file dan baris |
| `SECRET_WRITE_FAILED` | received | Secret backend menolak atau tidak terjangkau |
| `GIT_UNREACHABLE` | opening\_mr | Git host tidak terjangkau atau melewati batas waktu |
| `GIT_REJECTED` | opening\_mr | Git host menolak (izin, branch terlindungi, konflik) |
| `TIMEOUT` | semua | Tahap melewati batas waktu |

### 4.9 Service spec v1

Service spec adalah kontrak tunggal antara UI, CLI, API, dan template. Bagian ini menetapkan field spec, profile yang dibutuhkan adapter, dan contoh input beserta output yang benar (golden). Contoh output di bawah adalah draf referensi: tetapkan versi finalnya di Fase 0 dengan mencocokkannya pada output infra nyata, lalu kunci sebagai golden file.

#### Contoh spec

```yaml
version: 1
name: payment-api
description: API pembayaran
image:
  repository: registry.example.com/team/payment-api
  tag: latest
port: 8080
replicas:
  min: 2
  max: 6
  cpuTarget: 80
resources:
  requests: { cpu: 100m, memory: 128Mi }
  limits: { cpu: 500m, memory: 512Mi }
env:
  LOG_LEVEL: info
secrets:
  - DB_URL
  - API_KEY
ingress:
  enabled: true
  host: pay.example.com
  tls: true
  path: /
probes:
  path: /healthz
ci:
  dockerfile: Dockerfile
  test:
    command: make test
  deployBranch: main
overrides:
  helm: {}
  argocd: {}
```

Environment (misalnya staging) tidak ada di spec. Environment dipilih saat job dibuat, dari environment yang didefinisikan di profile.

#### Field

| Field | Tipe | Wajib | Default | Aturan |
| --- | --- | --- | --- | --- |
| `version` | int | Ya | - | Harus bernilai 1 |
| `name` | string | Ya | - | DNS-1123 label, 1 sampai 40 karakter, unik per project |
| `description` | string | Tidak | kosong | Maksimal 200 karakter; hanya untuk tampilan |
| `image.repository` | string | Ya | - | Tanpa skema dan tanpa tag; bila tanpa host, host registry dari profile ditambahkan di depan |
| `image.tag` | string | Tidak | `latest` | Tag awal; selanjutnya diperbarui oleh CI; `latest` menghasilkan peringatan |
| `port` | int | Ya | - | 1 sampai 65535 |
| `replicas.min` | int | Tidak | 1 | 1 atau lebih |
| `replicas.max` | int | Tidak | sama dengan `min` | Tidak kurang dari `min`; autoscaling aktif hanya bila `max` lebih besar dari `min` |
| `replicas.cpuTarget` | int | Tidak | 80 | 10 sampai 95 (persen) |
| `resources.requests`, `resources.limits` (`cpu`, `memory`) | string | Tidak | dari profile | Format quantity Kubernetes; `limits` tidak kurang dari `requests` |
| `env` | map string ke string | Tidak | kosong | Key sesuai `[A-Z_][A-Z0-9_]*`, maksimal 50 entri; bukan untuk nilai rahasia |
| `secrets` | list string | Tidak | kosong | Hanya nama key (pola sama dengan `env`), unik, tidak boleh sama dengan key di `env`; nilai dikirim saat submit |
| `ingress.enabled` | bool | Tidak | false |  |
| `ingress.host` | string | Wajib bila `enabled` | - | Hostname valid; wajib berakhir dengan `domain_suffix` environment bila profile mengaktifkan penegakan |
| `ingress.tls` | bool | Tidak | true |  |
| `ingress.path` | string | Tidak | `/` | Diawali `/` |
| `probes.path` | string | Tidak | `/healthz` | Diawali `/`; dipakai untuk readiness dan liveness |
| `ci.dockerfile` | string | Tidak | `Dockerfile` | Path relatif terhadap root repo aplikasi |
| `ci.test.command` | string | Tidak | kosong | Bila kosong, stage test tidak dibuat |
| `ci.deployBranch` | string | Tidak | `main` | Branch yang memicu build dan pembaruan tag |
| `overrides.helm` | object | Tidak | kosong | Digabung (deep merge) ke Helm values; tidak boleh menyentuh blok `secrets` |
| `overrides.argocd` | object | Tidak | kosong | Digabung ke `spec` Application; tidak boleh mengubah `project` dan `destination` |

**Aturan umum**

- Spec bersifat ketat: field yang tidak dikenal ditolak, kecuali di dalam `overrides`.
- Menambah field opsional tidak mengubah `version`. Perubahan yang merusak kompatibilitas menaikkan `version` dan disertai migrator dari versi lama.
- Validasi menghasilkan error dengan `path` field (misalnya `spec.replicas.max`) sesuai format error di 4.4.
- JSON Schema dihasilkan dari model Pydantic dan di-commit sebagai `schemas/service-v1.json` sebagai artefak yang bisa diperiksa.
- Spec tidak pernah memuat nilai secret.

#### Profile yang dibutuhkan adapter

Profile menyimpan semua hal yang spesifik infra. Token dan kredensial tidak ada di sini; keduanya disimpan terenkripsi (lihat 4.3 dan 4.6).

```yaml
git:
  host_url: https://git.example.com
registry:
  host: registry.example.com
gitops:
  repo: group/infra
  branch: main
  chart_path: charts/generic-service
  values_path: helm-values/{service}/{env}.yaml
  app_path: argocd/{service}-{env}.yaml
argocd:
  namespace: argocd
  project: default
secrets:
  kind: openbao
  addr: https://openbao.example.com
  mount: secret
defaults:
  resources:
    requests: { cpu: 100m, memory: 128Mi }
    limits: { cpu: 500m, memory: 512Mi }
enforce_domain_suffix: false
environments:
  - name: staging
    argocd_destination: https://kubernetes.default.svc
    namespace_pattern: '{service}-{env}'
    domain_suffix: example.com
    ingress_class: nginx
    secret_path_pattern: apps/{service}/{env}
```

| Bagian | Dipakai oleh |
| --- | --- |
| `git`, `gitops.repo`, `gitops.branch` | Adapter GitLab (membuat branch, commit, MR) |
| `registry.host` | Adapter Helm dan CI (alamat image) |
| `gitops.chart_path`, `gitops.values_path`, `gitops.app_path` | Adapter Helm dan Argo (lokasi file di repo GitOps) |
| `argocd.*`, `environments[].argocd_destination`, `namespace_pattern` | Adapter Argo |
| `secrets.*`, `environments[].secret_path_pattern` | Adapter secret |
| `defaults.resources`, `environments[].ingress_class`, `domain_suffix`, `enforce_domain_suffix` | Adapter Helm dan validasi |

Asumsi MVP: chart dan values berada di repo GitOps yang sama. Chart referensi `generic-service` menerima blok values seperti pada contoh output di bawah (kontrak values). Pengguna dapat memakai chart sendiri selama mengikuti kontrak itu; pemetaan ke chart lain ditunda setelah MVP.

#### Pemetaan spec ke artefak

| Artefak | Dibentuk dari |
| --- | --- |
| `.gitlab-ci.yml` (repo aplikasi) | `ci.*`, `image.repository`, profile `gitops.*` dan `git.host_url` |
| Helm values (repo GitOps) | `name`, `image`, `port`, `replicas`, `resources`, `env`, `secrets` (nama dan path), `ingress`, `probes`, `overrides.helm` |
| Argo `Application` (repo GitOps) | `name`, environment terpilih, profile `argocd.*` dan `gitops.*`, `overrides.argocd` |
| Penulisan secret (bukan file) | Nama di `secrets` dan `secret_path_pattern`; nilai dari request submit |

Penulisan secret untuk contoh ini menuju path `secret/data/apps/payment-api/staging` (KV v2) dengan key `DB_URL` dan `API_KEY`. Semua key ditulis bersama dalam satu penulisan. Rotasi sebagian key memerlukan capability `patch` pada policy (verifikasi pada versi Vault atau OpenBao yang dipakai); tanpa itu, semua key ditulis ulang bersama.

#### Contoh output (golden) untuk environment staging

Helm values, disimpan di `helm-values/payment-api/staging.yaml`:

```yaml
# Dihasilkan oleh template helm@1.0.0. Ubah lewat spec, bukan manual.
nameOverride: payment-api
image:
  repository: registry.example.com/team/payment-api
  tag: latest
containerPort: 8080
replicaCount: 2
autoscaling:
  enabled: true
  minReplicas: 2
  maxReplicas: 6
  targetCPUUtilizationPercentage: 80
resources:
  requests:
    cpu: 100m
    memory: 128Mi
  limits:
    cpu: 500m
    memory: 512Mi
env:
  - name: LOG_LEVEL
    value: info
secrets:
  provider: openbao
  path: apps/payment-api/staging
  keys:
    - DB_URL
    - API_KEY
ingress:
  enabled: true
  className: nginx
  host: pay.example.com
  tls: true
  path: /
probes:
  path: /healthz
```

Argo `Application`, disimpan di `argocd/payment-api-staging.yaml`:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: payment-api-staging
  namespace: argocd
  labels:
    app.kubernetes.io/managed-by: platypus
spec:
  project: default
  source:
    repoURL: https://git.example.com/group/infra.git
    targetRevision: main
    path: charts/generic-service
    helm:
      valueFiles:
        - ../../helm-values/payment-api/staging.yaml
  destination:
    server: https://kubernetes.default.svc
    namespace: payment-api-staging
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
    syncOptions:
      - CreateNamespace=true
```

`.gitlab-ci.yml` di repo aplikasi (versi image dan tool pada contoh hanya ilustrasi; kunci versi pasti di Fase 0):

```yaml
# Dihasilkan oleh template gitlab-ci@1.0.0. Ubah lewat spec, bukan manual.
stages:
  - test
  - build
  - update-gitops

variables:
  IMAGE: registry.example.com/team/payment-api

test:
  stage: test
  script:
    - make test
  rules:
    - if: $CI_COMMIT_BRANCH

build:
  stage: build
  image:
    name: gcr.io/kaniko-project/executor:v1.23.2-debug
    entrypoint: ['']
  script:
    - /kaniko/executor --context $CI_PROJECT_DIR --dockerfile $CI_PROJECT_DIR/Dockerfile --destination $IMAGE:$CI_COMMIT_SHORT_SHA
  rules:
    - if: $CI_COMMIT_BRANCH == 'main'

update-gitops:
  stage: update-gitops
  image: alpine:3.20
  before_script:
    - apk add --no-cache git yq
  script:
    - git clone https://oauth2:${GITOPS_TOKEN}@git.example.com/group/infra.git gitops
    - cd gitops
    - yq -i '.image.tag = strenv(CI_COMMIT_SHORT_SHA)' helm-values/payment-api/staging.yaml
    - git config user.email ci@example.com
    - git config user.name ci
    - git commit -am 'update image tag payment-api staging'
    - git push origin main
  rules:
    - if: $CI_COMMIT_BRANCH == 'main'
```

Catatan untuk contoh CI: variabel `GITOPS_TOKEN` harus diatur pengguna di project aplikasi (masked, dengan izin tulis ke repo GitOps). Tool mencantumkannya sebagai checklist di deskripsi MR dan tidak pernah menyentuh nilainya. Stage `test` tidak dibuat bila `ci.test.command` kosong.

#### Kasus uji golden

Setiap kasus berupa folder di `/golden` berisi `spec.yaml`, `profile.yaml`, nama environment, dan folder `expected/` berisi file yang harus identik byte demi byte (kasus negatif berisi `expected-errors.yaml`).

| Kelompok | Kasus |
| --- | --- |
| Positif | `minimal`, `full` (contoh di atas), `no-ingress`, `no-autoscaling` (`min` sama dengan `max`), `no-secrets`, `no-test-stage`, `override-helm`, `warn-latest-tag` (lolos dengan peringatan) |
| Negatif | `invalid-name`, `invalid-port`, `max-below-min`, `ingress-without-host`, `secret-key-collides-env`, `unknown-field`, `override-touches-secrets` |

## 5. Roadmap implementasi

Pekerjaan dibagi enam fase dengan aturan satu gate per fase: fase berikutnya baru dimulai setelah gate fase sebelumnya lolos. Estimasi dalam minggu adalah perkiraan kasar untuk kerja paruh waktu (H) dan perlu dikalibrasi ulang setelah Fase 0. Total sampai MVP sekitar 15 sampai 20 minggu.

| Fase | Tujuan | Deliverable | Gate (kriteria selesai) | Estimasi (H) |
| --- | --- | --- | --- | --- |
| 0. Fondasi | Menetapkan kontrak | Service spec v1 final dan `schemas/service-v1.json`; profile contract; chart referensi `generic-service` (bila disetujui di 4.7); golden files dari infra nyata; monorepo, CI, lisensi, kerangka `SECURITY.md` | Golden files sudah ditinjau; `helm lint` chart referensi lolos; schema ter-commit; poin terbuka di 4.7 terjawab | 1-2 minggu |
| 1. Engine dan CLI | Menghasilkan artefak yang benar tanpa server | Core (spec, profile, renderer); adapter gitlab-ci, helm, argocd; validasi (jsonschema, `helm lint`, `kubeconform`, `yamllint`); CLI `validate` dan `render` | Semua golden positif dan negatif lolos; render dan lint 10 detik atau kurang; CLI berjalan tanpa jaringan; cakupan test engine 80% atau lebih | 3-4 minggu |
| 2. Job dan delivery lewat Git | Dari spec sampai MR | Skema database dan migrasi (4.3); API untuk profile, project, service, preview, dan job; worker dengan state machine 4.8; adapter GitLab (branch, commit, MR, lint CI) | E2E pada GitLab CE di container: submit menghasilkan MR; retry tidak membuat MR ganda; job yang workernya mati di tengah jalan pulih sendiri | 3-4 minggu |
| 3. Secret | Secret ditangani dengan aman | Adapter Vault/OpenBao; tahap secret sinkron di API; kredensial profile terenkripsi; scrubber log | Tes canary lolos (nilai tidak ada di database, log, MR, error, dan backup); policy minimum terdokumentasi; E2E dengan OpenBao mode dev di CI | 2 minggu |
| 4. Akses dan UI | Dipakai manusia | OIDC, RBAC, audit log berantai hash; UI (login, dashboard, profile dengan tes koneksi, wizard 4 langkah, status job, audit); Docker Compose standar; metrik dan health endpoint | User story MVP (US-01 sampai US-06 dan US-09 sampai US-12) lolos di tes e2e Playwright; tes otorisasi lintas project lolos | 4-5 minggu |
| 5. Demo, dokumentasi, rilis | Siap dipakai orang lain | `compose.demo.yml` (tool, Keycloak, OpenBao mode dev, user contoh); quickstart; referensi spec; panduan menghubungkan OIDC dan GitLab; uji di 2 infra berbeda; rilis v0.1.0 (image multi-arch dan SBOM) | Definition of done MVP (2.4) terpenuhi; orang di luar penulis mencapai MR pertama dalam kurang dari 30 menit mengikuti quickstart | 2-3 minggu |
| Pasca-MVP | Fitur Should have | S-01 update service, S-02 rotasi secret, S-03 import, S-04 Helm chart untuk tool, S-06 pemantauan status, S-07 upgrade template, S-08 ExternalSecret, S-09 multi-environment, S-05 GitHub Actions | Per fitur: user story dan test-nya lolos | Menyusul |

Catatan cakupan: pada MVP job berakhir di state `mr_opened`. State `merged`, `closed`, `synced`, dan `sync_failed` di 4.8 diaktifkan bersama S-06 (pemantauan status), jadi pada MVP status setelah MR dilihat langsung di Git host dan Argo CD.

### 5.1 Invarian yang tidak boleh dilanggar

Aturan ini berlaku di semua fase dan menjadi acuan bila ada tugas yang tampak bertentangan.

1. Nilai secret tidak boleh ada di database, antrean, log, MR, maupun pesan error.
2. Tool tidak pernah mengakses cluster; seluruh perubahan lewat Git.
3. Semua efek ke sistem eksternal berjalan lewat adapter dengan kontrak di 4.2; core tidak melakukan I/O.
4. Setiap tahap job idempoten.
5. Tidak ada nilai spesifik infra yang di-hardcode; semuanya berasal dari profile.
6. Spec bersifat ketat dan versi spec dijaga (4.9).
7. Setiap perubahan template atau adapter disertai pembaruan golden file dan test yang lolos.
8. Hal di luar scope MVP (2.4) tidak dikerjakan sebelum gate Fase 5 lolos.

### 5.2 Memecah pekerjaan untuk AI pengembang

- Satu fase menjadi satu unit kerja; jangan meminta seluruh aplikasi sekaligus.
- Pecah tiap fase menjadi tugas kecil yang masing-masing menyebut tujuan, file atau modul yang disentuh, dan test yang harus lolos. Mulai selalu dari test (golden file untuk adapter, tes API untuk endpoint).
- Bagian dokumen yang menjadi masukan tiap fase: Fase 0 dan 1 memakai 4.9 dan 4.2; Fase 2 memakai 4.3, 4.4, dan 4.8; Fase 3 memakai 4.5 dan 4.6; Fase 4 memakai Bagian 3, 4.4, dan 4.6; Fase 5 memakai 2.4 dan 4.7.
- Sertakan 5.1 pada setiap permintaan ke AI.

## 6. Keputusan struktur dan penamaan

Ditetapkan saat menyusun file steering. Bagian ini menggantikan 4.1 dan 4.8 bila ada pertentangan.

1. Satu distribusi PyPI `platypus-cd` dengan satu paket impor `platypus_cd`. Kode Python berada di `src/platypus_cd/` dengan subpaket `core`, `adapters`, `api`, `worker`, dan `cli`. Folder non-Python tetap di level atas: `web`, `charts`, `golden`, `schemas`, `docs`.
2. Nama adapter di antarmuka (profile, API, label) memakai tanda hubung: `gitlab-ci`, `helm`, `argocd`, `vault-openbao`. Modul Python-nya memakai garis bawah di `platypus_cd/adapters/`: `gitlab_ci`, `helm`, `argocd`, `vault_openbao`.
3. `/charts` berisi `generic-service` (chart referensi, Fase 0) dan `platypus` (chart untuk memasang tool, S-04, setelah MVP). Berkas lain di level atas: `schemas/service-v1.json` (4.9), `compose.yml` (Compose standar, F-15), `compose.demo.yml` (S-10), `SECURITY.md` (4.6), serta berkas dasar proyek `pyproject.toml`, `README.md`, `LICENSE`, `Makefile`, dan `.github/workflows/`. Folder `golden` berisi satu folder per kasus dengan `spec.yaml`, `profile.yaml`, dan `expected/` atau `expected-errors.yaml` (4.9).
4. Prefix branch yang dibuat tool: `platypus/<service>-<environment>`.
5. CI proyek ini memakai GitHub Actions karena repo berada di GitHub. Pilihan lain di 4.1 yang belum ditetapkan (klien GitLab, alat dokumentasi, OpenTelemetry) ditentukan pada fase yang membutuhkannya.
6. S-10 (paket demo) menjadi pengecualian eksplisit untuk invarian 8 di 5.1: dikerjakan di dalam Fase 5.
7. File steering tidak menyertakan seluruh dokumen. Intinya ditulis singkat dalam prosa dan merujuk nomor bagian di `docs/Perencanaan.md`.
8. Format kasus golden: setiap folder kasus berisi `case.yaml` (memuat `environment`, misalnya `environment: staging`, dan `status` bernilai `draft` atau `reviewed`; semua kasus awal `draft`), `spec.yaml`, `profile.yaml`, lalu `expected/` untuk kasus positif atau `expected-errors.yaml` untuk kasus negatif. Setiap kasus positif yang menghasilkan peringatan (termasuk `full` dan `minimal` bila tag `latest` dipakai) wajib menyertakan `expected-warnings.yaml`; `warn-latest-tag` tetap menjadi kasus khusus untuk peringatan itu.
9. Validasi output (`helm lint`, `kubeconform`, `yamllint`) harus berjalan tanpa jaringan; schema yang dibutuhkan, termasuk CRD Argo `Application`, dibundel di repo (caranya diusulkan di design). Lint CI GitLab lewat API ditunda ke Fase 2; pada Fase 1 `.gitlab-ci.yml` diperiksa dengan `yamllint` dan golden file.
10. Cakupan test 80% pada gate Fase 1 dihitung per baris untuk `platypus_cd.core` dan adapter `gitlab_ci`, `helm`, dan `argocd`; `cli` dan Validator\_Output tidak dihitung. Letak folder tes diusulkan di design.
11. Tata letak `expected/`: `expected/app-repo/` untuk Artefak Repo\_Aplikasi (`.gitlab-ci.yml`) dan `expected/gitops-repo/` untuk Artefak Repo\_GitOps (`helm-values/...` dan `argocd/...`).
12. Lisensi final: Apache-2.0. Kerangka `SECURITY.md` masuk Fase 0. Berkas `.gitattributes` di level atas memaksa akhir baris LF untuk `golden/` dan artefak yang dihasilkan.
13. Template ber-versi memuat konstanta image kaniko, image alpine, serta paket `git` dan `yq`. Job `update-gitops` memakai identitas commit `$GITLAB_USER_EMAIL` dan `$GITLAB_USER_LOGIN`, menggantikan `ci@example.com` dan `ci` di contoh 4.9. Dukungan mirror image dan paket pada pipeline pengguna ditunda setelah MVP. Contoh Argo `Application` juga diberi header versi template (`argocd@1.0.0`) seperti dua artefak lain, dan `metadata.name` Argo berbentuk `{service}-{env}`. Poin ini menggantikan contoh di 4.9 bila bertentangan.
14. `image.repository`: segmen pertama dianggap host registry bila memuat `.` atau `:` atau sama dengan `localhost` (aturan Docker); tag terdeteksi bila segmen path terakhir memuat `:`. `domain_suffix` dicocokkan pada batas label: sama persis, atau berakhir dengan `.` diikuti suffix.
15. Profile bersifat ketat: field tidak dikenal ditolak, path Issue Profile berawalan `profile.`, `secrets.kind` hanya `openbao` atau `vault`, dan Placeholder\_Pola selain `{service}` dan `{env}` ditolak. Default `resources` dari Profile diterapkan per field. Tipe tidak dikonversi: `port: '8080'` atau nilai `env` yang bukan string ditolak. Notasi path: indeks list `[0]` (basis 0) dan key map `.key`. Profile tidak punya JSON Schema pada Fase 1.
16. Perbandingan `expected-errors.yaml` dan `expected-warnings.yaml` memakai `level` dan `path` saja. Teks pesan tidak dibandingkan, tetapi tidak boleh kosong. Pesan Issue berbahasa Inggris.
17. MVP: satu service di-render untuk satu Environment pada Repo\_Aplikasi. Multi-environment dalam satu `.gitlab-ci.yml` ditunda bersama S-09. Perintah `platypus render` tidak menulis Artefak apa pun bila ada Issue `error`, dan pesan error parse YAML hanya menyebut path berkas dan nomor baris, tanpa isi baris.
18. Chart\_Referensi v0.1 menerima blok `secrets` tetapi tidak mengubah pod karenanya; mekanisme penyaluran secret (Vault Agent Injector atau ExternalSecret S-08) diputuskan sebelum Fase 3. Secret TLS ingress bernama `<nameOverride>-tls` dan bisa diganti lewat `overrides.helm`.
19. Gate di CI: pengukuran performa 10 detik hanya dicetak (informatif), dan laporan gate Fase 0 yang belum terpenuhi tidak menggagalkan workflow; keduanya diperiksa manual sampai diputuskan sebaliknya. Workflow dipicu oleh `push` dan `pull_request`. Python minimal 3.12. Target `make schema` membuat ulang `schemas/service-v1.json`. Folder `api` dan `worker` belum dibuat di spec ini.

## 7. Keputusan tambahan dari design Fase 1

Ditetapkan saat meninjau design spec `engine-cli`. Bagian ini menggantikan 4.9 dan Bagian 6 bila ada pertentangan.

1. Versi alat: Kubernetes 1.36.1 (schema kubeconform, `helm template`, dan `helm lint`), Helm v4.2.4 (hanya Helm 4 yang diuji; Helm 3 tidak), kubeconform v0.8.0, dan yamllint 1.38.0 yang dipin di `constraints.txt`. Angka final dan tautan sumbernya tercatat di `design.md`.
2. Image pembangun di `.gitlab-ci.yml`: fork komunitas `ghcr.io/osscontainertools/kaniko` dengan tag `v1.29.2-debug`, karena repo asli GoogleContainerTools/kaniko diarsipkan pada Juni 2025. Image ini adalah konstanta Template ber-versi. Catatan rantai pasok untuk README dan `SECURITY.md`: image GHCR bertanda tangan cosign (keyless) dan memiliki attestation SLSA Build L3, perintah verifikasinya dicantumkan dengan digest yang dipin, dan Platypus tidak memverifikasi tanda tangan saat pipeline berjalan. Image yang sama juga tersedia di Docker Hub (`martizih/kaniko`), dan penggantian image lewat profile ditunda setelah MVP.
3. Job `update-gitops` memakai `alpine:3.24` dengan paket `git` dan `yq-go`. Saat Alpine 3.25 dirilis, versi Template dinaikkan.
4. Job `update-gitops` meng-clone dengan `--branch <gitops.branch>` agar push menuju branch yang sama, dan commit bersyarat dengan `git diff --quiet || git commit -am '...'`.
5. Segmen kosong, `.`, dan `..` pada path Profile ditolak, tidak dinormalisasi.
6. Keterbatasan yang dicatat di README dan tidak diperbaiki di Fase 1: dua pipeline yang mendorong ke branch GitOps yang sama secara bersamaan dapat saling menolak push.
