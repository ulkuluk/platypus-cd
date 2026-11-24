# Requirements Document

## Introduction

Spec `engine-cli` mencakup Fase 0 (Fondasi) dan Fase 1 (Engine dan CLI) dari Bagian 5 `docs/Perencanaan.md`. Hasil akhirnya adalah Platypus yang bisa menghasilkan artefak delivery yang benar tanpa server: `.gitlab-ci.yml` untuk repo aplikasi, serta Helm values dan manifest Argo `Application` untuk repo GitOps. Semuanya dihasilkan dari service spec v1 dan environment profile.

Sumber: 4.9 (service spec v1, profile, contoh golden), 4.2 (arsitektur dan kontrak adapter), 4.6 (`SECURITY.md`), 2.1 (F-01, F-03, F-04, F-05, F-06, F-09), 5.1 (invarian), Bagian 6 poin 1-19, dan Bagian 7. Bagian 6 menggantikan contoh di 4.9 bila keduanya bertentangan, dan Bagian 7 menggantikan 4.9 dan Bagian 6 bila bertentangan. Penamaan mengikuti `.kiro/steering/structure.md`.

### Dalam scope

1. Kerangka repo: `pyproject.toml` (distribusi `platypus-cd`), `src/platypus_cd/`, `README.md`, `LICENSE` (Apache-2.0), kerangka `SECURITY.md`, `.gitattributes` yang memaksa akhir baris LF, `Makefile` dengan target `test`, `lint`, dan `schema`, serta satu workflow GitHub Actions di `.github/workflows/`.
2. Model Pydantic `ServiceSpec` dan `Profile`, serta `schemas/service-v1.json` yang dihasilkan dari model dan di-commit.
3. Chart referensi `charts/generic-service` sesuai kontrak values di 4.9.
4. Folder `golden/` berisi semua kasus positif dan negatif dari 4.9 dengan format Bagian 6 poin 8 dan 11.
5. Core engine dan renderer Jinja2 `SandboxedEnvironment`, dengan kontrak adapter dari 4.2.
6. Adapter `gitlab-ci`, `helm`, dan `argocd` (modul `platypus_cd.adapters.gitlab_ci`, `platypus_cd.adapters.helm`, `platypus_cd.adapters.argocd`).
7. Validasi output: jsonschema, `helm lint`, `kubeconform`, dan `yamllint`, semuanya tanpa jaringan.
8. CLI Typer dengan perintah `platypus validate` dan `platypus render` yang berjalan tanpa jaringan.

### Di luar scope

- API, database, worker, dan state machine job (Fase 2). Folder `api` dan `worker` tidak dibuat di spec ini (Bagian 6 poin 19).
- Adapter `vault-openbao` dan penulisan nilai secret ke backend (Fase 3).
- Mekanisme penyaluran secret ke pod oleh Chart_Referensi, yang diputuskan sebelum Fase 3 (Bagian 6 poin 18).
- Web UI, OIDC, RBAC, dan audit log (Fase 4).
- Adapter pembuatan branch, commit, dan MR, serta semua pemanggilan GitLab API (Fase 2).
- Lint CI GitLab lewat API (ditunda ke Fase 2). Pada Fase 1 `.gitlab-ci.yml` hanya diperiksa dengan `yamllint` dan golden file (Bagian 6 poin 9).
- Aturan "nama service unik per project" dari 4.9, karena konsep project baru ada di Fase 2.
- Multi-environment dalam satu `.gitlab-ci.yml`, yang ditunda bersama S-09 (Bagian 6 poin 17).
- Dukungan mirror image dan paket pada pipeline pengguna, yang ditunda setelah MVP (Bagian 6 poin 13).
- JSON Schema untuk Profile pada Fase 1 (Bagian 6 poin 15).
- Semua item pasca-MVP: S-01 sampai S-09, serta N-01 sampai N-09. Paket demo S-10 dikerjakan di Fase 5, bukan di spec ini.
- `charts/platypus` (S-04).

### Pilihan yang sengaja tidak ditetapkan di dokumen ini

Requirement hanya menyatakan kebutuhan. Pilihan berikut diusulkan di `design.md` untuk disetujui pengguna: dependency manager, linter dan formatter Python, alat pengukur cakupan test, letak folder tes (Bagian 6 poin 10), cara membundel schema untuk `kubeconform` termasuk CRD Argo `Application` (Bagian 6 poin 9), versi `helm`, `kubeconform`, dan `yamllint`, konfigurasi `yamllint`, letak modul validasi output, mekanisme registrasi adapter, format argumen CLI, serta nama kunci Helm values untuk mengganti nama Secret TLS. Klien GitLab tidak dibutuhkan di spec ini.

## Glossary

- **Platypus**: Produk yang dibangun di repo ini, dengan distribusi PyPI `platypus-cd` dan paket impor `platypus_cd`.
- **Kerangka_Repo**: Berkas dan folder dasar proyek: `pyproject.toml`, `src/platypus_cd/`, `README.md`, `LICENSE`, `SECURITY.md`, `.gitattributes`, `Makefile`, dan `.github/workflows/`.
- **CI_Proyek**: Workflow GitHub Actions di `.github/workflows/` untuk repo Platypus sendiri. Berbeda dari adapter GitHub Actions (S-05) yang ditunda.
- **Service_Spec**: Dokumen YAML versi 1 yang menjelaskan satu service web stateless dengan field sesuai tabel di 4.9. Dimodelkan oleh model Pydantic `ServiceSpec`.
- **Profile**: Dokumen YAML berisi semua nilai spesifik infra sesuai contoh profile di 4.9, termasuk daftar environment. Dimodelkan oleh model Pydantic `Profile`. Profile bersifat ketat dan tidak memuat token maupun kredensial.
- **Environment**: Satu entri di `Profile.environments`, dipilih berdasarkan `name` untuk satu kali validasi atau render. Environment tidak ada di Service_Spec.
- **Skema_Spec**: Berkas `schemas/service-v1.json`, yaitu JSON Schema yang dihasilkan dari model `ServiceSpec` dan di-commit.
- **Core**: Subpaket `platypus_cd.core`. Pustaka murni yang memuat model spec dan profile, renderer, dan kontrak adapter, tanpa operasi I/O.
- **Kontrak_Adapter**: Antarmuka tunggal ber-versi di 4.2: atribut `name` dan `contract_version`, serta operasi `validate`, `render`, dan `apply`.
- **Adapter**: Implementasi Kontrak_Adapter untuk satu target. Spec ini mencakup Adapter_GitLab_CI, Adapter_Helm, dan Adapter_ArgoCD.
- **Adapter_GitLab_CI**: Adapter dengan nama `gitlab-ci` di modul `platypus_cd.adapters.gitlab_ci` yang menghasilkan `.gitlab-ci.yml`.
- **Adapter_Helm**: Adapter dengan nama `helm` di modul `platypus_cd.adapters.helm` yang menghasilkan Helm values.
- **Adapter_ArgoCD**: Adapter dengan nama `argocd` di modul `platypus_cd.adapters.argocd` yang menghasilkan manifest Argo `Application`.
- **Renderer**: Komponen Core yang mengisi Template dengan data dari Service_Spec, Profile, dan Environment memakai Jinja2 `SandboxedEnvironment` dan ruamel.yaml.
- **Template**: Berkas template ber-versi milik sebuah Adapter. Versinya ditulis dalam bentuk `<adapter>@<versi>`, misalnya `helm@1.0.0`. Template dapat memuat konstanta yang menjadi bagian dari versinya, misalnya image kaniko pada Template `gitlab-ci`.
- **Artefak**: Hasil `render`, berupa path relatif dan isi file teks.
- **Repo_Aplikasi**: Repo kode service. Tujuan Artefak `.gitlab-ci.yml`.
- **Repo_GitOps**: Repo yang ditunjuk `Profile.gitops.repo`. Tujuan Artefak Helm values dan Argo `Application`.
- **Issue**: Satu temuan validasi dengan tingkat (`level`) bernilai `error` atau `warning`, `path` field (misalnya `spec.replicas.max` atau `profile.registry.host`), dan pesan berbahasa Inggris yang bisa ditindaklanjuti.
- **Validator_Spec**: Komponen yang memeriksa Service_Spec dan Profile terhadap model Pydantic, Skema_Spec, dan aturan lintas-field, lalu mengembalikan daftar Issue.
- **Validator_Output**: Komponen yang memeriksa Artefak dengan `yamllint`, `helm lint`, dan `kubeconform`. Komponen ini menjalankan program eksternal sehingga berada di luar Core.
- **Chart_Referensi**: Helm chart di `charts/generic-service` yang menerima kontrak values di 4.9.
- **CLI**: Perintah `platypus` yang dibangun dengan Typer di `platypus_cd.cli`.
- **Lokasi_Keluaran**: Folder yang ditentukan pengguna saat menjalankan `platypus render`, tempat CLI menulis Artefak.
- **Kasus_Golden**: Satu folder di `golden/` dengan format Bagian 6 poin 8 dan 11.
- **Kasus_Positif**: Kasus_Golden dengan folder `expected/`, yang berisi subfolder `app-repo/` untuk Artefak Repo_Aplikasi dan `gitops-repo/` untuk Artefak Repo_GitOps.
- **Kasus_Negatif**: Kasus_Golden dengan berkas `expected-errors.yaml`.
- **Penguji_Golden**: Test otomatis yang menjalankan semua Kasus_Golden dan membandingkan hasil dengan isi yang diharapkan.
- **Status_Tinjauan**: Field `status` di `case.yaml` sebuah Kasus_Golden, bernilai `draft` atau `reviewed`. Nilai `reviewed` hanya diberikan pengguna setelah membandingkan isi kasus dengan infra nyata.
- **Placeholder_Pola**: Penanda `{service}` dan `{env}` di pola profile (`values_path`, `app_path`, `namespace_pattern`, `secret_path_pattern`), diganti dengan `Service_Spec.name` dan `Environment.name`.
- **Nilai_Canary**: String unik buatan test untuk membuktikan bahwa nilai tidak bocor (4.6).

## Requirements

### Requirement 1: Kerangka repo

**User Story:** Sebagai kontributor, saya ingin kerangka repo yang mengikuti `structure.md`, agar kode, test, dan CI punya tempat yang jelas sejak awal.

#### Acceptance Criteria

1. THE Kerangka_Repo SHALL memuat `pyproject.toml` di level atas repo yang mendeklarasikan nama distribusi `platypus-cd` dan syarat versi Python minimal 3.12.
2. THE Kerangka_Repo SHALL menempatkan kode paket impor `platypus_cd` di `src/platypus_cd/` dengan subpaket `core`, `adapters`, dan `cli` yang masing-masing bisa diimpor sebagai `platypus_cd.core`, `platypus_cd.adapters`, dan `platypus_cd.cli`.
3. WHEN distribusi `platypus-cd` dipasang dari Kerangka_Repo, THE Kerangka_Repo SHALL menyediakan perintah konsol `platypus` yang menjalankan CLI di `platypus_cd.cli`.
4. THE Kerangka_Repo SHALL memuat `README.md` di level atas repo yang menyebut nama produk Platypus, nama distribusi `platypus-cd`, dan perintah CLI `platypus`.
5. THE Kerangka_Repo SHALL memuat `LICENSE` di level atas repo berisi teks lengkap Apache License 2.0 tanpa perubahan isi, sesuai lisensi final di Bagian 6 poin 12.
6. THE Kerangka_Repo SHALL memuat `Makefile` di level atas repo dengan target `test` yang menjalankan seluruh test, termasuk Penguji_Golden, lalu keluar dengan kode keluar 0 bila semua test lolos.
7. THE Kerangka_Repo SHALL memuat target `lint` di `Makefile` yang menjalankan pemeriksaan gaya kode atas kode di `src/platypus_cd/`, lalu keluar dengan kode keluar 0 bila tidak ada pelanggaran.
8. IF minimal satu test gagal saat target `test` dijalankan, atau minimal satu pelanggaran dilaporkan saat target `lint` dijalankan, THEN THE Kerangka_Repo SHALL membuat target tersebut keluar dengan kode keluar bukan 0.
9. THE CI_Proyek SHALL menjalankan target `lint` dan target `test` dari `Makefile` di dalam satu workflow GitHub Actions di `.github/workflows/`.
10. IF target `lint` atau target `test` keluar dengan kode keluar bukan 0, THEN THE CI_Proyek SHALL menandai workflow sebagai gagal.
11. THE Kerangka_Repo SHALL memakai `platypus_cd` sebagai satu-satunya paket impor level atas di `src/`, tanpa modul atau paket impor bernama `platypus` dan tanpa pernyataan impor dari modul bernama `platypus` di kode Python mana pun.
12. THE Kerangka_Repo SHALL membatasi subpaket di `src/platypus_cd/` pada `core`, `adapters`, dan `cli`, tanpa folder `api` dan `worker` pada spec ini.
13. WHEN event `push` atau `pull_request` terjadi pada repo, THE CI_Proyek SHALL menjalankan workflow di kriteria 9.
14. THE Kerangka_Repo SHALL memuat target `schema` di `Makefile` yang membuat ulang `schemas/service-v1.json` dari model `ServiceSpec`.
15. THE Kerangka_Repo SHALL memuat kerangka `SECURITY.md` di level atas repo yang memuat bagian cara melaporkan kerentanan dan bagian kebijakan penanganannya (4.6).
16. THE Kerangka_Repo SHALL memuat `.gitattributes` di level atas repo yang memaksa akhir baris LF untuk semua berkas di `golden/` dan untuk artefak yang dihasilkan.

### Requirement 2: Model Service_Spec dan aturan per field

**User Story:** Sebagai developer (Raka), saya ingin spec ditolak dengan pesan yang menunjuk field yang salah, agar saya bisa memperbaikinya sendiri.

#### Acceptance Criteria

1. WHEN Validator_Spec memvalidasi Service_Spec yang semua field-nya memenuhi kolom Tipe, Wajib, dan Aturan di tabel field 4.9, THE Validator_Spec SHALL mengembalikan daftar Issue yang tidak memuat satu pun Issue `error`.
2. IF field `version` diisi dengan nilai selain bilangan bulat 1, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.version`.
3. IF field `name` tidak memenuhi aturan DNS-1123 label, atau panjangnya di luar rentang 1 sampai 40 karakter (kedua batas termasuk), THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.name`.
4. IF field `description` memuat 201 karakter atau lebih, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.description`.
5. IF field `image.repository` memuat skema URL (misalnya `https://`), atau segmen path terakhirnya (bagian setelah `/` terakhir, atau seluruh nilai bila tidak ada `/`) memuat karakter `:` yang menandai tag (misalnya `team/payment-api:1.0`), THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.image.repository`. Karakter `:` pada segmen pertama yang berupa host registry (misalnya `registry:5000/app`) tidak dianggap tag (Bagian 6 poin 14).
6. IF field `port` bernilai kurang dari 1 atau lebih dari 65535, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.port`.
7. IF field `replicas.min` bernilai kurang dari 1, termasuk 0 dan bilangan negatif, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.replicas.min`.
8. IF field `replicas.cpuTarget` bernilai kurang dari 10 atau lebih dari 95, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.replicas.cpuTarget`.
9. IF field `cpu` atau `memory` di `resources.requests` atau `resources.limits` diisi dengan nilai yang tidak berformat quantity Kubernetes, THEN THE Validator_Spec SHALL mengembalikan satu Issue `error` untuk setiap field yang melanggar, dengan path lengkap field tersebut, misalnya `spec.resources.limits.memory`.
10. IF sebuah key di `env` tidak cocok secara utuh, dari karakter pertama sampai terakhir, dengan pola `[A-Z_][A-Z0-9_]*`, THEN THE Validator_Spec SHALL mengembalikan satu Issue `error` untuk setiap key yang melanggar, dengan path key tersebut di bawah `spec.env` dalam notasi Requirement 5 kriteria 2, misalnya `spec.env.log_level`.
11. IF `env` memuat 51 entri atau lebih, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.env`.
12. IF sebuah elemen di `secrets` tidak cocok secara utuh, dari karakter pertama sampai terakhir, dengan pola `[A-Z_][A-Z0-9_]*`, THEN THE Validator_Spec SHALL mengembalikan satu Issue `error` untuk setiap elemen yang melanggar, dengan path indeks elemen tersebut di bawah `spec.secrets`, misalnya `spec.secrets[0]`.
13. IF `ingress.host` diisi dengan nilai yang bukan hostname valid, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.ingress.host`.
14. IF `ingress.path` atau `probes.path` diisi dengan string yang karakter pertamanya bukan `/`, termasuk string kosong, THEN THE Validator_Spec SHALL mengembalikan satu Issue `error` untuk setiap field yang melanggar, dengan path `spec.ingress.path` atau `spec.probes.path`.
15. IF Service_Spec memuat field yang tidak tercantum di tabel field 4.9 pada level mana pun, termasuk key langsung di bawah `overrides` selain `helm` dan `argocd`, THEN THE Validator_Spec SHALL mengembalikan satu Issue `error` untuk setiap field tidak dikenal, dengan path field tersebut (misalnya `spec.replicas.maximum`).
16. THE Validator_Spec SHALL menerima key dan nilai apa pun, pada kedalaman berapa pun, di dalam `overrides.helm` dan `overrides.argocd`, kecuali key yang ditolak oleh Requirement 3 kriteria 10 sampai 12.
17. FOR ALL Service_Spec yang menghasilkan nol Issue `error`, mengubah objek `ServiceSpec` hasil validasi menjadi struktur data lalu memvalidasinya ulang SHALL menghasilkan nol Issue `error` dan objek `ServiceSpec` yang setara dengan objek pertama (round-trip).
18. WHEN field opsional tidak diisi di Service_Spec, THE Validator_Spec SHALL mengisi nilai default sesuai kolom Default di tabel field 4.9: `description` kosong, `image.tag` bernilai `latest`, `replicas.min` bernilai 1, `replicas.cpuTarget` bernilai 80, `env` kosong, `secrets` kosong, `ingress.enabled` bernilai false, `ingress.tls` bernilai true, `ingress.path` bernilai `/`, `probes.path` bernilai `/healthz`, `ci.dockerfile` bernilai `Dockerfile`, `ci.test.command` kosong, `ci.deployBranch` bernilai `main`, serta `overrides.helm` dan `overrides.argocd` kosong. Default `replicas.max` mengikuti Requirement 3 kriteria 13, dan default `resources` mengikuti Requirement 6 kriteria 7 dan 8.
19. IF field wajib `version`, `name`, `image.repository`, atau `port` tidak diisi, termasuk bila objek `image` tidak ada, THEN THE Validator_Spec SHALL mengembalikan satu Issue `error` untuk setiap field wajib yang tidak diisi, dengan path field tersebut, misalnya `spec.image.repository`.
20. IF nilai sebuah field memiliki tipe yang berbeda dari kolom Tipe di tabel field 4.9 (misalnya `port: '8080'` berupa string, `ingress.enabled` bukan bool, nilai `env` berupa angka atau bool, atau `overrides.helm` bukan object), THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path field tersebut tanpa mengonversi tipe nilai (Bagian 6 poin 15).

### Requirement 3: Aturan lintas-field dan overrides

**User Story:** Sebagai SRE (Dina), saya ingin kombinasi field yang tidak masuk akal ditolak sebelum render, agar artefak rusak tidak pernah dihasilkan.

#### Acceptance Criteria

1. IF nilai `replicas.max` lebih kecil dari nilai `replicas.min` setelah default di tabel field 4.9 diterapkan, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.replicas.max`.
2. IF nilai quantity `cpu` di `resources.limits` lebih kecil dari nilai quantity `cpu` di `resources.requests` setelah default dari `Profile.defaults.resources` diterapkan per field (Requirement 6 kriteria 7 dan 8), THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.resources.limits.cpu`.
3. IF nilai quantity `memory` di `resources.limits` lebih kecil dari nilai quantity `memory` di `resources.requests` setelah default dari `Profile.defaults.resources` diterapkan per field (Requirement 6 kriteria 7 dan 8), THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.resources.limits.memory`.
4. THE Validator_Spec SHALL membandingkan `resources.limits` dan `resources.requests` berdasarkan besaran quantity Kubernetes, bukan urutan teks, sehingga `500m` dan `0.5` dianggap sama besar.
5. IF sebuah nama muncul lebih dari satu kali di `secrets`, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.secrets`.
6. IF sebuah nama di `secrets` sama persis dengan sebuah key di `env`, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path indeks elemen tersebut di bawah `spec.secrets`, misalnya `spec.secrets[1]`.
7. IF `ingress.enabled` bernilai true dan `ingress.host` tidak diisi atau berupa string kosong, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.ingress.host`.
8. WHERE Profile mengisi `enforce_domain_suffix` dengan true, IF `ingress.host` diisi, tidak sama persis dengan `domain_suffix` milik Environment terpilih, dan tidak berakhir dengan karakter `.` yang diikuti `domain_suffix` tersebut, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.ingress.host`. Contohnya, dengan `domain_suffix: example.com`, nilai `pay.example.com` dan `example.com` diterima, sedangkan `badexample.com` ditolak (Bagian 6 poin 14).
9. WHERE Profile mengisi `enforce_domain_suffix` dengan false, THE Validator_Spec SHALL menerima `ingress.host` tanpa memeriksa akhiran `domain_suffix`.
10. IF `overrides.helm` memuat key `secrets` di level teratas, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.overrides.helm.secrets`.
11. IF `overrides.argocd` memuat key `project` di level teratas, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.overrides.argocd.project`.
12. IF `overrides.argocd` memuat key `destination` di level teratas, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.overrides.argocd.destination`.
13. WHEN Service_Spec divalidasi tanpa field `replicas.max`, THE Validator_Spec SHALL mengisi `replicas.max` dengan nilai `replicas.min` setelah default `replicas.min` (1) diterapkan.

### Requirement 4: Peringatan

**User Story:** Sebagai SRE (Dina), saya ingin spec yang sah tetapi berisiko tetap lolos dengan peringatan, agar developer sadar tanpa diblokir.

#### Acceptance Criteria

1. IF field `image.tag` diisi langsung dengan nilai `latest`, THEN THE Validator_Spec SHALL mengembalikan tepat satu Issue `warning` dengan path `spec.image.tag` dan pesan yang menyebut nilai `latest`.
2. IF field `image.tag` tidak diisi sehingga nilai default `latest` diterapkan, THEN THE Validator_Spec SHALL mengembalikan tepat satu Issue `warning` dengan path `spec.image.tag` dan pesan yang menyebut nilai `latest`.
3. IF field `image.tag` diisi dengan nilai selain `latest`, THEN THE Validator_Spec SHALL tidak mengembalikan Issue `warning` dengan path `spec.image.tag`.
4. IF daftar Issue dari Validator_Spec berisi satu atau lebih Issue `warning` dan tidak berisi Issue `error`, THEN THE Validator_Spec SHALL menyatakan Service_Spec valid.
5. WHEN pengguna menjalankan `platypus render` untuk Service_Spec yang hanya menghasilkan Issue `warning` dan Validator_Output tidak menghasilkan Issue `error`, THE CLI SHALL menulis semua Artefak dan keluar dengan kode keluar yang sama seperti render yang tidak menghasilkan Issue `warning`.
6. WHEN `platypus render` dijalankan untuk Service_Spec yang menghasilkan Issue `warning`, THE CLI SHALL menampilkan setiap Issue `warning` beserta tingkat, `path`, dan pesannya dalam keluaran perintah `platypus render` yang sama.

### Requirement 5: Format Issue

**User Story:** Sebagai developer (Raka), saya ingin setiap error dan peringatan punya format yang sama, agar CLI, test, dan nantinya API bisa memakainya tanpa terjemahan.

#### Acceptance Criteria

1. THE Validator_Spec SHALL menyusun setiap Issue dengan tiga bagian: tingkat (`level`) yang bernilai tepat satu dari `error` atau `warning`, `path`, dan pesan.
2. THE Validator_Spec SHALL menulis `path` Issue untuk Service_Spec dengan awalan `spec.` dan untuk Profile dengan awalan `profile.`, lalu nama field yang dipisahkan titik, sesuai format error di 4.4 dan Bagian 6 poin 15. Elemen list ditunjuk dengan indeks basis 0 dalam kurung siku (misalnya `spec.secrets[0]` atau `profile.environments[0].ingress_class`), dan key map ditunjuk dengan `.` diikuti nama key (misalnya `spec.env.LOG_LEVEL`), sehingga pelanggaran pada dua elemen atau key yang berbeda menghasilkan dua `path` yang berbeda.
3. WHEN satu Service_Spec memuat lebih dari satu pelanggaran, THE Validator_Spec SHALL mengembalikan tepat satu Issue untuk setiap pelanggaran dalam satu kali validasi, tanpa berhenti pada pelanggaran pertama.
4. WHEN Service_Spec, Profile, dan nama Environment yang sama divalidasi berulang kali, baik dalam satu proses maupun di proses terpisah, THE Validator_Spec SHALL mengembalikan daftar Issue yang sama, dengan isi tingkat, `path`, dan pesan yang sama dan urutan yang sama.
5. THE Validator_Spec SHALL mengisi pesan setiap Issue dengan teks yang tidak kosong dan menyebut aturan yang dilanggar, misalnya rentang 1 sampai 65535 yang diizinkan untuk `port`.
6. WHEN Service_Spec, Profile, dan nama Environment tidak memuat pelanggaran maupun kondisi yang memicu Issue `warning`, THE Validator_Spec SHALL mengembalikan daftar Issue kosong.
7. THE Platypus SHALL memakai struktur Issue yang sama (tingkat, `path`, dan pesan) untuk Issue dari Validator_Spec, dari Core (Requirement 8 kriteria 7), dan dari Validator_Output (Requirement 14 kriteria 5).
8. THE Platypus SHALL menulis pesan setiap Issue dari Validator_Spec, Core, dan Validator_Output dalam bahasa Inggris (Bagian 6 poin 16).

### Requirement 6: Model Profile dan pemilihan Environment

**User Story:** Sebagai SRE (Dina), saya ingin semua nilai infra berasal dari profile, agar tool bisa dipakai di infra yang berbeda tanpa mengubah kode.

#### Acceptance Criteria

1. WHEN Profile memuat bagian `git`, `registry`, `gitops`, `argocd`, `secrets`, `defaults`, `enforce_domain_suffix`, dan `environments` dengan struktur dan tipe nilai seperti contoh profile di 4.9, THE Validator_Spec SHALL menerima Profile tersebut tanpa Issue `error` yang berasal dari Profile.
2. WHEN sebuah entri di `Profile.environments` memuat field `name`, `argocd_destination`, `namespace_pattern`, `domain_suffix`, `ingress_class`, dan `secret_path_pattern` dengan tipe nilai seperti contoh profile di 4.9, THE Validator_Spec SHALL menerima entri tersebut tanpa Issue `error` yang berasal dari entri itu.
3. IF nama Environment yang diminta tidak sama dengan nilai `name` dari entri mana pun di `Profile.environments`, THEN THE Validator_Spec SHALL mengembalikan satu Issue `error` yang pesannya memuat nama Environment yang diminta beserta semua nilai `name` yang ada di `Profile.environments`.
4. IF sebuah field Profile yang dipakai Adapter_GitLab_CI, Adapter_Helm, atau Adapter_ArgoCD menurut tabel "Profile yang dibutuhkan adapter" di 4.9 tidak ada di Profile, THEN THE Validator_Spec SHALL mengembalikan satu Issue `error` untuk setiap field yang tidak ada, dengan `path` berawalan `profile.` yang menunjuk field Profile tersebut, misalnya `profile.registry.host`.
5. IF Validator_Spec mengembalikan Issue `error` menurut kriteria 3, 4, 11, 13, 14, atau 15, THEN THE Core SHALL mengembalikan daftar Issue tersebut tanpa menjalankan `render` Adapter mana pun dan tanpa mengembalikan Artefak.
6. WHEN Renderer membentuk nilai dari `Profile.gitops.values_path`, `Profile.gitops.app_path`, `namespace_pattern`, atau `secret_path_pattern` milik Environment terpilih, THE Renderer SHALL mengganti setiap kemunculan `{service}` dengan `Service_Spec.name` dan setiap kemunculan `{env}` dengan `Environment.name`. Contohnya, dengan `name: payment-api` dan Environment `staging`, pola `helm-values/{service}/{env}.yaml` menjadi `helm-values/payment-api/staging.yaml` dan pola `{service}-{env}` menjadi `payment-api-staging`.
7. WHEN field `cpu` atau `memory` di `resources.requests` tidak diisi di Service_Spec, THE Renderer SHALL memakai nilai field yang sama dari `Profile.defaults.resources.requests` untuk field tersebut saja, dan memakai nilai dari Service_Spec untuk field yang diisi (default per field, Bagian 6 poin 15).
8. WHEN field `cpu` atau `memory` di `resources.limits` tidak diisi di Service_Spec, THE Renderer SHALL memakai nilai field yang sama dari `Profile.defaults.resources.limits` untuk field tersebut saja, dan memakai nilai dari Service_Spec untuk field yang diisi (default per field, Bagian 6 poin 15).
9. WHEN `image.repository` tidak memuat host registry, yaitu `image.repository` tidak memuat `/`, atau segmen pertamanya (bagian sebelum `/` pertama) tidak memuat `.` maupun `:` dan tidak sama dengan `localhost`, THE Renderer SHALL membentuk alamat image dari `Profile.registry.host`, satu karakter `/`, lalu `image.repository`. Contohnya, `team/payment-api` dengan `registry.host: registry.example.com` menjadi `registry.example.com/team/payment-api`.
10. WHEN segmen pertama `image.repository` (bagian sebelum `/` pertama) memuat `.` atau `:`, atau sama dengan `localhost`, THE Renderer SHALL menganggap segmen tersebut sebagai host registry dan memakai `image.repository` apa adanya tanpa menambahkan `Profile.registry.host` (Bagian 6 poin 14).
11. IF Profile memuat field yang tidak dikenal pada level mana pun (misalnya `git.token`), THEN THE Validator_Spec SHALL mengembalikan satu Issue `error` untuk setiap field tidak dikenal, dengan path berawalan `profile.`, misalnya `profile.git.token`.
12. THE Validator_Spec SHALL menulis `path` setiap Issue yang berasal dari Profile dengan awalan `profile.` dan notasi Requirement 5 kriteria 2.
13. IF `Profile.secrets.kind` bernilai selain `openbao` atau `vault`, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `profile.secrets.kind`.
14. IF `Profile.gitops.values_path`, `Profile.gitops.app_path`, `namespace_pattern`, atau `secret_path_pattern` memuat penanda dalam kurung kurawal selain `{service}` dan `{env}` (misalnya `{team}`), THEN THE Validator_Spec SHALL mengembalikan satu Issue `error` untuk setiap field yang melanggar, dengan path field Profile tersebut, misalnya `profile.environments[0].namespace_pattern`.
15. IF nilai sebuah field Profile memiliki tipe yang berbeda dari tipe nilai di contoh profile 4.9 (misalnya `enforce_domain_suffix: 'false'` berupa string), THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path field Profile tersebut tanpa mengonversi tipe nilai.
16. THE Validator_Spec SHALL memvalidasi Profile dengan model Pydantic `Profile` tanpa JSON Schema Profile yang di-commit pada Fase 1.

### Requirement 7: Skema_Spec yang di-commit

**User Story:** Sebagai kontributor, saya ingin JSON Schema spec tersedia sebagai berkas di repo, agar kontrak spec bisa diperiksa tanpa menjalankan kode.

#### Acceptance Criteria

1. THE Kerangka_Repo SHALL memuat Skema_Spec di `schemas/service-v1.json` berupa dokumen JSON Schema hasil generate dari model `ServiceSpec` yang valid terhadap meta-schema draft JSON Schema yang dideklarasikan di dokumen tersebut.
2. IF Skema_Spec yang di-commit tidak identik byte demi byte dengan hasil generate ulang model `ServiceSpec` pada commit yang sama, THEN THE CI_Proyek SHALL menandai workflow sebagai gagal dengan keluaran yang menyebut `schemas/service-v1.json`.
3. WHEN Validator_Spec memvalidasi sebuah Service_Spec, THE Validator_Spec SHALL memvalidasi Service_Spec tersebut terhadap Skema_Spec dengan pustaka jsonschema, selain memvalidasinya dengan model `ServiceSpec`.
4. FOR ALL data Service_Spec mentah (sebelum nilai default diterapkan) yang diterima model `ServiceSpec`, validasi jsonschema terhadap Skema_Spec SHALL menerima data yang sama (konsistensi model dan skema).
5. FOR ALL data Service_Spec mentah (sebelum nilai default diterapkan) yang ditolak validasi jsonschema terhadap Skema_Spec, model `ServiceSpec` SHALL menolak data yang sama.
6. THE Skema_Spec SHALL menolak properti tambahan pada objek root Service_Spec serta objek `image`, `replicas`, `resources`, `resources.requests`, `resources.limits`, `ingress`, `probes`, `ci`, `ci.test`, dan `overrides`.
7. WHEN model `ServiceSpec` di-generate menjadi JSON Schema berulang kali dari kode yang sama, THE Kerangka_Repo SHALL menghasilkan isi Skema_Spec yang identik byte demi byte, tidak bergantung pada sistem operasi, zona waktu, maupun locale tempat generate dijalankan.
8. IF validasi jsonschema terhadap Skema_Spec menemukan pelanggaran, THEN THE Validator_Spec SHALL mengembalikan tepat satu Issue `error` untuk setiap pelanggaran, dengan path berawalan `spec.` sesuai Requirement 5 kriteria 2, termasuk bila model `ServiceSpec` juga mendeteksi pelanggaran yang sama.
9. THE Skema_Spec SHALL menerima key apa pun pada kedalaman berapa pun di dalam `overrides.helm` dan `overrides.argocd` tanpa menolaknya sebagai properti tambahan.

### Requirement 8: Core murni dan Kontrak_Adapter

**User Story:** Sebagai kontributor, saya ingin core yang bebas I/O dan kontrak adapter yang tunggal, agar menambah target baru tidak menyentuh core dan core bisa diuji dengan golden file.

#### Acceptance Criteria

1. THE Core SHALL menerima Service_Spec, Profile, dan nama Environment sebagai objek data di memori, bukan sebagai path berkas, dan mengembalikan daftar Issue serta daftar Artefak sebagai objek data di memori.
2. WHILE Core menjalankan validasi atau render, THE Core SHALL tidak membuka, membaca, atau menulis berkas, tidak membuka koneksi jaringan, tidak menjalankan proses eksternal, dan tidak memanggil operasi `apply` milik Adapter mana pun.
3. THE Kontrak_Adapter SHALL mendefinisikan atribut `name` dan `contract_version` bertipe string sesuai sketsa kontrak di 4.2.
4. THE Adapter_GitLab_CI SHALL memakai nilai `gitlab-ci` untuk atribut `name`, THE Adapter_Helm SHALL memakai nilai `helm`, dan THE Adapter_ArgoCD SHALL memakai nilai `argocd`.
5. WHEN sebuah Adapter yang memenuhi Kontrak_Adapter dan didefinisikan di luar subpaket `platypus_cd.core` didaftarkan lewat mekanisme registrasi adapter yang ditetapkan di design, THE Core SHALL menjalankan operasi `validate` dan `render` Adapter tersebut dan menyertakan Issue serta Artefak hasilnya di keluaran Core, tanpa perubahan pada berkas mana pun di `src/platypus_cd/core/`.
6. THE Core SHALL menandai setiap Artefak dengan tepat satu repo tujuan, yaitu Repo_Aplikasi atau Repo_GitOps.
7. IF operasi `validate` atau `render` sebuah Adapter melempar exception, THEN THE Core SHALL menangkap exception tersebut tanpa meneruskannya ke pemanggil dan mengembalikan Issue `error` yang menyebut nilai `name` Adapter tersebut dan nama operasi yang gagal (`validate` atau `render`).
8. THE Kontrak_Adapter SHALL mendefinisikan operasi `validate` yang menerima Service_Spec dan Profile, lalu mengembalikan daftar Issue. Daftar itu kosong bila tidak ada temuan.
9. THE Kontrak_Adapter SHALL mendefinisikan operasi `render` yang menerima Service_Spec dan Profile, lalu mengembalikan daftar Artefak. Setiap Artefak berisi path relatif dan isi file teks.
10. THE Kontrak_Adapter SHALL mendefinisikan operasi `apply` yang hanya dipakai untuk efek samping ke sistem eksternal, sesuai sketsa kontrak di 4.2.

### Requirement 9: Renderer dan Template ber-versi

**User Story:** Sebagai SRE (Dina), saya ingin hasil render selalu sama untuk input yang sama dan aman dari injeksi template, agar output bisa direview dan dipercaya.

#### Acceptance Criteria

1. THE Renderer SHALL memproses setiap Template dengan Jinja2 `SandboxedEnvironment`.
2. THE Renderer SHALL meneruskan semua nilai dari Service_Spec, Profile, dan Environment ke Template hanya sebagai data, dan tidak mengevaluasi nilai tersebut sebagai Template.
3. FOR ALL Service_Spec, Profile, dan Environment valid yang salah satu nilai string-nya memuat sintaks Jinja2 `{{ ... }}`, `{% ... %}`, atau `{# ... #}` (misalnya `{{ 7*7 }}`), mem-parse Artefak hasil render SHALL menghasilkan nilai string yang sama persis dengan nilai input tersebut, tanpa hasil evaluasinya (misalnya tanpa `49`).
4. FOR ALL Service_Spec valid, mem-parse Artefak Helm values hasil render SHALL menghasilkan `nameOverride` yang sama dengan `name`, `image.repository` yang sama dengan alamat image lengkap hasil Requirement 6 kriteria 9 dan 10, dan `image.tag` yang sama dengan `image.tag` setelah default diterapkan (round-trip).
5. WHEN Service_Spec, Profile, dan nama Environment yang sama di-render dua kali atau lebih, baik dalam satu proses maupun di proses terpisah, THE Renderer SHALL menghasilkan Artefak dengan path dan isi yang identik byte demi byte.
6. WHEN Service_Spec, Profile, dan nama Environment yang sama di-render dengan waktu sistem, zona waktu, locale, atau sistem operasi yang berbeda, THE Renderer SHALL menghasilkan Artefak dengan path dan isi yang identik byte demi byte, dengan akhir baris LF di semua sistem operasi (Bagian 6 poin 12).
7. THE Renderer SHALL menulis header versi Template sebagai baris pertama setiap Artefak Helm values, Artefak `.gitlab-ci.yml`, dan Artefak Argo `Application` dalam bentuk `# Dihasilkan oleh template <adapter>@<versi>. Ubah lewat spec, bukan manual.`, dengan `<adapter>` berisi nilai atribut `name` Adapter pemilik Template, sesuai contoh 4.9 dan Bagian 6 poin 13 (misalnya `# Dihasilkan oleh template argocd@1.0.0. Ubah lewat spec, bukan manual.`).
8. THE Renderer SHALL mengambil `<versi>` pada header dari metadata Template ber-versi milik Adapter, sehingga mengubah versi di metadata tersebut mengubah header Artefak tanpa perubahan berkas di `platypus_cd.core`.
9. FOR ALL Service_Spec valid, mem-parse Artefak Helm values hasil render SHALL menghasilkan `env` yang memuat tepat satu entri `name` dan `value` untuk setiap key di `env` Service_Spec, tanpa entri tambahan. Setiap `value` SHALL bertipe string dan sama persis dengan nilai di Service_Spec, termasuk nilai seperti `true`, `08`, `null`, serta string yang memuat `:`, `#`, atau baris baru.
10. FOR ALL Service_Spec valid dengan `secrets` tidak kosong, mem-parse Artefak Helm values hasil render SHALL menghasilkan `secrets.keys` yang berisi nama yang sama dengan `secrets` di Service_Spec, tanpa nama tambahan dan tanpa nama yang hilang.
11. IF evaluasi Template gagal, termasuk saat Template merujuk variabel yang tidak tersedia atau menjalankan operasi yang ditolak `SandboxedEnvironment`, THEN THE Renderer SHALL mengembalikan Issue `error` yang menyebut nama Adapter dan versi Template, dan tidak mengembalikan Artefak dari Template tersebut.

### Requirement 10: Adapter_Helm

**User Story:** Sebagai developer (Raka), saya ingin Helm values dihasilkan dari spec, agar saya tidak perlu memahami struktur values chart.

#### Acceptance Criteria

1. WHEN Service_Spec valid di-render untuk satu Environment, THE Adapter_Helm SHALL menghasilkan tepat satu Artefak Helm values yang ditandai untuk Repo_GitOps.
2. THE Adapter_Helm SHALL menempatkan Artefak Helm values di path hasil penggantian Placeholder_Pola pada `Profile.gitops.values_path`. Contohnya `helm-values/payment-api/staging.yaml` untuk Kasus_Positif `full`.
3. THE Adapter_Helm SHALL menulis kunci level teratas Helm values dalam urutan `nameOverride`, `image`, `containerPort`, `replicaCount`, `autoscaling`, `resources`, `env`, `secrets`, `ingress`, `probes`, sesuai contoh Helm values di 4.9. Kunci yang ditulis untuk Service_Spec tanpa `secrets`, tanpa ingress, atau tanpa autoscaling tetap mengikuti keputusan Pertanyaan terbuka nomor 1.
4. THE Adapter_Helm SHALL mengisi `nameOverride` dengan nilai `name` dari Service_Spec.
5. THE Adapter_Helm SHALL mengisi `image.repository` dengan alamat image lengkap hasil Requirement 6 kriteria 9 dan 10, dan `image.tag` dengan `image.tag` dari Service_Spec setelah default `latest` diterapkan.
6. THE Adapter_Helm SHALL mengisi `containerPort` dengan nilai `port` dari Service_Spec.
7. THE Adapter_Helm SHALL mengisi `replicaCount` dengan nilai `replicas.min` dari Service_Spec setelah default 1 diterapkan.
8. THE Adapter_Helm SHALL mengisi `resources.requests.cpu`, `resources.requests.memory`, `resources.limits.cpu`, dan `resources.limits.memory` masing-masing dengan nilai field tersebut dari Service_Spec, atau dari field yang sama di `Profile.defaults.resources` bila field tersebut tidak diisi di Service_Spec (default per field, Requirement 6 kriteria 7 dan 8).
9. WHEN `replicas.max` lebih besar dari `replicas.min`, THE Adapter_Helm SHALL mengisi `autoscaling.enabled` dengan true, `autoscaling.minReplicas` dengan `replicas.min`, `autoscaling.maxReplicas` dengan `replicas.max`, dan `autoscaling.targetCPUUtilizationPercentage` dengan `replicas.cpuTarget` setelah default 80 diterapkan.
10. WHEN `replicas.max` sama dengan `replicas.min`, termasuk saat `replicas.max` tidak diisi (Requirement 3 kriteria 13), THE Adapter_Helm SHALL mengisi `autoscaling.enabled` dengan false.
11. THE Adapter_Helm SHALL mengubah `env` menjadi daftar dengan jumlah entri yang sama dengan jumlah key di `env`. Setiap entri berisi `name` bernilai key dan `value` bernilai string dari key tersebut.
12. WHEN `secrets` tidak kosong, THE Adapter_Helm SHALL mengisi `secrets.provider` dengan `Profile.secrets.kind` (`openbao` atau `vault`). Nilai `secrets.path` diisi dari `secret_path_pattern` Environment terpilih setelah penggantian Placeholder_Pola, misalnya `apps/payment-api/staging`. Nilai `secrets.keys` diisi dengan semua nama di `secrets`, dalam urutan yang sama dengan Service_Spec.
13. THE Adapter_Helm SHALL mengisi `ingress.className` dengan `ingress_class` milik Environment terpilih.
14. THE Adapter_Helm SHALL mengisi `ingress.enabled`, `ingress.host`, `ingress.tls`, dan `ingress.path` dari field yang sama di Service_Spec setelah default diterapkan: `enabled` false, `tls` true, dan `path` `/`.
15. THE Adapter_Helm SHALL mengisi `probes.path` dengan `probes.path` dari Service_Spec setelah default `/healthz` diterapkan.
16. WHEN `overrides.helm` tidak kosong, THE Adapter_Helm SHALL menggabungkan `overrides.helm` ke Helm values dengan deep merge setelah kunci di kriteria 3 sampai 15 terbentuk. Pada path yang sama, nilai bukan-map dari `overrides.helm` menggantikan nilai hasil render. Map digabung per key secara rekursif, dan key yang belum ada ditambahkan. Perlakuan list tetap mengikuti keputusan Pertanyaan terbuka nomor 2.
17. THE Adapter_Helm SHALL membentuk blok `secrets` di Helm values hanya dari kunci `provider`, `path`, dan `keys`. Tidak ada bagian Artefak Helm values yang memuat nilai secret.
18. IF Profile atau Environment terpilih tidak memuat field yang dibutuhkan Adapter_Helm untuk membentuk Artefak bagi Service_Spec tersebut (`registry.host`, `gitops.values_path`, `defaults.resources`, `secrets.kind`, `ingress_class`, atau `secret_path_pattern`), THEN THE Adapter_Helm SHALL mengembalikan dari operasi `validate` satu Issue `error` untuk setiap field yang kurang, dengan path berawalan `profile.` sesuai Requirement 6 kriteria 12, misalnya `profile.environments[0].ingress_class`.

### Requirement 11: Adapter_ArgoCD

**User Story:** Sebagai SRE (Dina), saya ingin manifest Argo `Application` dihasilkan dengan konvensi yang sama untuk semua service, agar Argo menarik perubahan dari Git secara konsisten.

#### Acceptance Criteria

1. WHEN Service_Spec valid di-render untuk satu Environment, THE Adapter_ArgoCD SHALL menghasilkan tepat satu Artefak bertanda Repo_GitOps. Path Artefak itu adalah `Profile.gitops.app_path` setelah penggantian Placeholder_Pola, misalnya `argocd/payment-api-staging.yaml` untuk contoh spec dan profile 4.9 dengan Environment `staging`.
2. THE Adapter_ArgoCD SHALL menghasilkan manifest dengan `apiVersion: argoproj.io/v1alpha1`, `kind: Application`, serta kunci `metadata.name`, `metadata.namespace`, `metadata.labels`, `spec.project`, `spec.source`, `spec.destination`, dan `spec.syncPolicy`, sesuai contoh Argo `Application` di 4.9. Nilai `metadata.name` berbentuk `{service}-{env}`, yaitu `Service_Spec.name`, karakter `-`, lalu `Environment.name`, misalnya `payment-api-staging` (Bagian 6 poin 13).
3. THE Adapter_ArgoCD SHALL memasang label dengan key `app.kubernetes.io/managed-by` dan nilai `platypus` di `metadata.labels` pada setiap Artefak Argo `Application`.
4. THE Adapter_ArgoCD SHALL mengisi `metadata.namespace` dengan nilai yang sama persis dengan `Profile.argocd.namespace`, dan `spec.project` dengan nilai yang sama persis dengan `Profile.argocd.project`.
5. THE Adapter_ArgoCD SHALL mengisi `spec.source.repoURL` dalam bentuk `<Profile.git.host_url>/<Profile.gitops.repo>.git`, sesuai contoh 4.9 (`https://git.example.com/group/infra.git`).
6. THE Adapter_ArgoCD SHALL mengisi `spec.source.targetRevision` dengan nilai yang sama persis dengan `Profile.gitops.branch`, dan `spec.source.path` dengan nilai yang sama persis dengan `Profile.gitops.chart_path`.
7. THE Adapter_ArgoCD SHALL mengisi `spec.source.helm.valueFiles` dengan tepat satu entri. Entri itu adalah path relatif dari `Profile.gitops.chart_path` ke path Artefak Helm values yang dihasilkan Adapter_Helm pada render yang sama. Bila entri itu digabung dengan `Profile.gitops.chart_path` lalu dinormalisasi, hasilnya harus sama dengan path Artefak Helm values, misalnya `../../helm-values/payment-api/staging.yaml` untuk `charts/generic-service`.
8. THE Adapter_ArgoCD SHALL mengisi `spec.destination.server` dengan nilai yang sama persis dengan `argocd_destination` milik Environment terpilih.
9. THE Adapter_ArgoCD SHALL mengisi `spec.destination.namespace` dengan `namespace_pattern` milik Environment terpilih setelah penggantian Placeholder_Pola, misalnya `payment-api-staging` untuk contoh 4.9.
10. THE Adapter_ArgoCD SHALL mengisi `spec.syncPolicy` dengan `automated.prune: true`, `automated.selfHeal: true`, dan `syncOptions` berisi `CreateNamespace=true`, sesuai contoh Argo `Application` di 4.9.
11. WHEN `overrides.argocd` tidak kosong, THE Adapter_ArgoCD SHALL menggabungkan `overrides.argocd` ke `spec` Application dengan deep merge setelah semua kunci lain terbentuk. Penggabungan ini tidak mengubah `apiVersion`, `kind`, maupun `metadata`. Semantik penggabungan list mengikuti jawaban Pertanyaan terbuka nomor 2.
12. THE Adapter_ArgoCD SHALL menulis Artefak Argo `Application` dengan header versi Template `argocd@<versi>` sebagai baris pertama dalam bentuk yang ditetapkan Requirement 9 kriteria 7.

### Requirement 12: Adapter_GitLab_CI

**User Story:** Sebagai developer (Raka), saya ingin `.gitlab-ci.yml` dihasilkan dari spec, agar pipeline build dan pembaruan tag image langsung berjalan tanpa saya menulisnya.

#### Acceptance Criteria

1. WHEN Service_Spec valid di-render, THE Adapter_GitLab_CI SHALL menghasilkan tepat satu Artefak dengan path relatif `.gitlab-ci.yml` yang ditandai untuk Repo_Aplikasi sesuai Requirement 8 kriteria 6.
2. THE Adapter_GitLab_CI SHALL menulis Artefak `.gitlab-ci.yml` dengan header versi Template `gitlab-ci@<versi>` dalam bentuk yang ditetapkan Requirement 9 kriteria 7.
3. THE Adapter_GitLab_CI SHALL menulis kunci level atas Artefak `.gitlab-ci.yml` hanya berupa `stages`, `variables`, `test` (bila ada), `build`, dan `update-gitops`, dalam urutan tersebut, sesuai contoh `.gitlab-ci.yml` di 4.9.
4. WHEN `ci.test.command` berisi string tidak kosong, THE Adapter_GitLab_CI SHALL mengisi `stages` dengan tepat tiga entri `test`, `build`, dan `update-gitops` dalam urutan tersebut, dan membentuk job `test` dengan `stage: test`.
5. WHEN `ci.test.command` berisi string tidak kosong, THE Adapter_GitLab_CI SHALL mengisi `script` job `test` dengan tepat satu entri yang, setelah Artefak di-parse sebagai YAML, sama persis dengan nilai `ci.test.command`, dan mengisi `rules` job `test` dengan `if: $CI_COMMIT_BRANCH` sesuai contoh 4.9.
6. WHEN `ci.test.command` tidak diisi atau berupa string kosong, THE Adapter_GitLab_CI SHALL mengisi `stages` dengan tepat dua entri `build` dan `update-gitops` dalam urutan tersebut dan tidak menulis kunci `test` di level atas Artefak.
7. THE Adapter_GitLab_CI SHALL mengisi `variables.IMAGE` dengan alamat image lengkap hasil Requirement 6 kriteria 9 dan 10, tanpa tag.
8. THE Adapter_GitLab_CI SHALL membentuk job `build` yang perintahnya memakai `--dockerfile $CI_PROJECT_DIR/` diikuti nilai `ci.dockerfile` dan `--destination $IMAGE:$CI_COMMIT_SHORT_SHA`, sesuai contoh 4.9.
9. THE Adapter_GitLab_CI SHALL mengisi `rules` job `build` dan job `update-gitops` dengan satu kondisi `$CI_COMMIT_BRANCH == '<ci.deployBranch>'`, dengan `<ci.deployBranch>` berisi nilai `ci.deployBranch` setelah default diterapkan.
10. THE Adapter_GitLab_CI SHALL membentuk job `update-gitops` yang mengubah `.image.tag` menjadi nilai `CI_COMMIT_SHORT_SHA` pada berkas di Repo_GitOps dengan path yang identik dengan path Artefak Adapter_Helm untuk Environment terpilih (Requirement 10 kriteria 1 dan 2).
11. THE Adapter_GitLab_CI SHALL mengisi `script` job `update-gitops` sehingga, setelah Artefak di-parse sebagai YAML, `script` tersebut memuat tepat satu entri `git diff --quiet || git commit -am 'update image tag <Service_Spec.name> <Environment.name>'`, yang ditempatkan setelah entri `yq` dari kriteria 10 dan setelah kedua entri `git config` dari kriteria 16, dan diakhiri entri `git push origin <Profile.gitops.branch>` sebagai entri terakhir `script`. THE Adapter_GitLab_CI SHALL tidak menulis entri lain di Artefak yang menjalankan `git commit` tanpa awalan `git diff --quiet ||`. Tujuannya, pipeline yang diulang tanpa perubahan pada berkas Helm values tidak membuat commit dan tidak gagal di langkah commit. Fase 1 hanya memeriksa teks Artefak lewat golden file dan test, tanpa menjalankan pipeline.
12. THE Adapter_GitLab_CI SHALL membentuk alamat clone Repo_GitOps dari skema dan host `Profile.git.host_url`, kredensial `oauth2:${GITOPS_TOKEN}@` yang disisipkan setelah skema, dan path `Profile.gitops.repo` yang diakhiri `.git`, sehingga alamat tanpa kredensial identik dengan `spec.source.repoURL` di Requirement 11 kriteria 5.
13. THE Adapter_GitLab_CI SHALL merujuk token akses Repo_GitOps hanya sebagai referensi variabel CI `GITOPS_TOKEN` dan tidak menulis nilai token apa pun ke Artefak.
14. FOR ALL Service_Spec dan Profile yang valid, setiap host registry, repository image, host Git, `gitops.repo`, `gitops.branch`, `ci.deployBranch`, `ci.dockerfile`, nama service, dan nama Environment di Artefak `.gitlab-ci.yml` SHALL berasal dari Service_Spec, Profile, atau Environment terpilih. Bila profile dan spec memakai nilai yang berbeda dari contoh 4.9, Artefak SHALL tidak memuat string `registry.example.com`, `git.example.com`, `group/infra`, `payment-api`, maupun `staging`. Konstanta Template di kriteria 17 dikecualikan dari aturan ini.
15. IF `Profile.git.host_url`, `Profile.gitops.repo`, `Profile.gitops.branch`, atau `Profile.gitops.values_path` tidak diisi, THEN THE Adapter_GitLab_CI SHALL mengembalikan Issue `error` dengan path field Profile yang kurang sesuai Requirement 6 kriteria 4 dan tidak menghasilkan Artefak `.gitlab-ci.yml`.
16. THE Adapter_GitLab_CI SHALL membentuk job `update-gitops` yang mengatur identitas commit dengan `git config user.email` bernilai referensi variabel CI `$GITLAB_USER_EMAIL` dan `git config user.name` bernilai referensi variabel CI `$GITLAB_USER_LOGIN`, menggantikan `ci@example.com` dan `ci` di contoh 4.9 (Bagian 6 poin 13).
17. THE Adapter_GitLab_CI SHALL mengambil image kaniko untuk job `build`, image alpine untuk job `update-gitops`, dan paket `git` dan `yq` yang dipasang job `update-gitops` dari konstanta Template ber-versi milik Adapter_GitLab_CI, bukan dari Service_Spec maupun Profile (Bagian 6 poin 13).
18. THE Adapter_GitLab_CI SHALL menghasilkan `.gitlab-ci.yml` untuk tepat satu Environment, yaitu Environment terpilih, sehingga job `update-gitops` mengubah tepat satu berkas Helm values di Repo_GitOps (Bagian 6 poin 17).
19. THE Adapter_GitLab_CI SHALL mengisi `script` job `update-gitops` sehingga, setelah Artefak di-parse sebagai YAML, entri pertama `script` sama persis dengan `git clone --branch <Profile.gitops.branch> <alamat clone> gitops` dan entri kedua sama persis dengan `cd gitops`, keduanya ditempatkan sebelum entri `yq` dari kriteria 10. `<alamat clone>` adalah alamat bertoken dari kriteria 12. `<Profile.gitops.branch>` diisi dari field Profile yang sama dengan branch tujuan `git push origin <Profile.gitops.branch>` di kriteria 11, sehingga push menuju branch yang di-clone (Bagian 7 poin 4). THE Adapter_GitLab_CI SHALL tidak menulis entri lain di Artefak yang menjalankan `git clone`.

### Requirement 13: Chart_Referensi

**User Story:** Sebagai SRE (Dina), saya ingin chart referensi yang menerima kontrak values, agar golden path bisa diuji end-to-end tanpa chart buatan sendiri.

#### Acceptance Criteria

1. THE Chart_Referensi SHALL berada di folder `charts/generic-service`.
2. WHEN Chart_Referensi di-render dengan Helm values yang memuat semua kunci di Requirement 10 kriteria 3, termasuk blok `secrets` dengan `provider`, `path`, dan `keys`, THE Chart_Referensi SHALL menyelesaikan render tanpa error.
3. WHEN Chart_Referensi di-render dengan values bawaan chart atau dengan berkas Helm values di `expected/gitops-repo/` salah satu Kasus_Positif, THE Chart_Referensi SHALL menghasilkan tepat satu Deployment dan tepat satu Service. Container di Deployment memakai image `<image.repository>:<image.tag>`, port container `containerPort`, variabel lingkungan dari setiap entri `name` dan `value` di `env`, serta `resources.requests` dan `resources.limits` dari Helm values. Service meneruskan trafik ke port `containerPort`.
4. WHEN Chart_Referensi di-render dengan Helm values yang `ingress.enabled`-nya bernilai true, THE Chart_Referensi SHALL menghasilkan tepat satu Ingress dengan class dari `ingress.className`, rule untuk host `ingress.host`, dan path `ingress.path` yang mengarah ke Service pada kriteria 3. Ingress tersebut memuat entri TLS untuk `ingress.host` hanya jika `ingress.tls` bernilai true, dengan nama Secret TLS `<nameOverride>-tls` sebagai nilai bawaan (Bagian 6 poin 18).
5. IF Helm values memuat `ingress.enabled` bernilai false, THEN THE Chart_Referensi SHALL tidak menghasilkan resource Ingress.
6. WHEN Chart_Referensi di-render dengan Helm values yang `autoscaling.enabled`-nya bernilai true, THE Chart_Referensi SHALL menghasilkan tepat satu HorizontalPodAutoscaler yang menargetkan Deployment pada kriteria 3, dengan batas bawah replica dari `autoscaling.minReplicas`, batas atas replica dari `autoscaling.maxReplicas`, dan target utilisasi CPU dari `autoscaling.targetCPUUtilizationPercentage` dalam persen.
7. IF Helm values memuat `autoscaling.enabled` bernilai false, THEN THE Chart_Referensi SHALL tidak menghasilkan resource HorizontalPodAutoscaler dan SHALL mengisi jumlah replica Deployment dari `replicaCount`.
8. THE Chart_Referensi SHALL memasang readiness probe dan liveness probe HTTP pada container Deployment. Keduanya memakai path `probes.path` dan port `containerPort`.
9. WHEN `helm lint` dijalankan pada Chart_Referensi dengan values bawaan chart, THE Validator_Output SHALL mengembalikan nol Issue `error`.
10. WHEN `helm lint` dijalankan pada Chart_Referensi satu kali untuk setiap Kasus_Positif di Requirement 17 kriteria 1, memakai berkas Helm values di `expected/gitops-repo/` kasus tersebut, THE Validator_Output SHALL mengembalikan nol Issue `error` untuk masing-masing dari delapan kasus.
11. WHEN Chart_Referensi v0.1 di-render dua kali dengan Helm values yang identik kecuali keberadaan blok `secrets`, THE Chart_Referensi SHALL menghasilkan manifest yang identik pada kedua render, sehingga blok `secrets` diterima tanpa mengubah pod maupun resource lain (Bagian 6 poin 18).
12. WHERE Helm values hasil `overrides.helm` mengisi nama Secret TLS lain lewat kunci yang ditetapkan di design, THE Chart_Referensi SHALL memakai nama tersebut pada entri TLS Ingress sebagai pengganti `<nameOverride>-tls`.

### Requirement 14: Validasi output tanpa jaringan

**User Story:** Sebagai SRE (Dina), saya ingin output yang tidak lolos lint ditolak dengan menunjuk file dan baris, agar artefak rusak tidak pernah sampai ke tim (US-05).

#### Acceptance Criteria

1. WHEN Validator_Output dijalankan pada Artefak hasil render, THE Validator_Output SHALL memeriksa setiap Artefak dengan `yamllint`, yaitu `.gitlab-ci.yml`, Helm values, dan Argo `Application`.
2. WHEN Validator_Output dijalankan pada Artefak Helm values, THE Validator_Output SHALL menjalankan `helm lint` pada Chart_Referensi dengan isi Artefak Helm values tersebut sebagai values.
3. WHEN Validator_Output dijalankan pada Artefak Helm values, THE Validator_Output SHALL memeriksa dengan `kubeconform` setiap manifest yang dihasilkan dari render Chart_Referensi dengan isi Artefak Helm values tersebut.
4. THE Validator_Output SHALL memeriksa Artefak `.gitlab-ci.yml` pada Fase 1 dengan `yamllint` saja, tanpa `helm lint`, tanpa `kubeconform`, dan tanpa lint CI GitLab lewat API.
5. IF salah satu pemeriksaan `yamllint`, `helm lint`, atau `kubeconform` gagal, THEN THE Validator_Output SHALL mengembalikan Issue `error` yang pesannya memuat nama alat, path Artefak yang diperiksa, dan nomor baris bila keluaran alat memuat nomor baris.
6. THE Validator_Output SHALL menjalankan `yamllint`, `helm lint`, dan `kubeconform` tanpa membuka koneksi jaringan, dan `kubeconform` hanya memakai schema yang dibundel di repo sesuai kriteria 7.
7. THE Kerangka_Repo SHALL membundel di dalam repo semua schema yang dibutuhkan `kubeconform`, termasuk schema CRD Argo `Application`, untuk semua jenis resource di Artefak dan di manifest hasil render Chart_Referensi.
8. IF program `helm`, `kubeconform`, atau `yamllint` tidak ditemukan, THEN THE Validator_Output SHALL mengembalikan Issue `error` yang menyebut nama program tersebut dan tidak menyatakan pemeriksaan yang memerlukan program itu sebagai lolos.
9. WHEN Validator_Output dijalankan pada Artefak Argo `Application`, THE Validator_Output SHALL memeriksa Artefak tersebut dengan `kubeconform` memakai schema CRD Argo `Application` yang dibundel.
10. WHEN semua pemeriksaan pada kriteria 1, 2, 3, dan 9 lolos, THE Validator_Output SHALL mengembalikan daftar Issue tanpa Issue `error`.
11. THE Validator_Output SHALL memeriksa Artefak tanpa mengubah path maupun isi Artefak, sehingga Artefak setelah pemeriksaan tetap identik byte demi byte dengan Artefak yang dikembalikan Core.

### Requirement 15: Perintah `platypus validate`

**User Story:** Sebagai developer (Raka), saya ingin memeriksa spec saya dari terminal, agar kesalahan ketahuan sebelum ada artefak yang dihasilkan.

#### Acceptance Criteria

1. WHEN pengguna menjalankan `platypus validate` dengan berkas Service_Spec, berkas Profile, dan nama Environment yang bisa dibaca, THE CLI SHALL menjalankan Validator_Spec pada ketiga input tersebut tanpa menulis Artefak maupun berkas lain ke filesystem.
2. WHEN validasi tidak menghasilkan Issue `error`, termasuk bila daftar Issue hanya berisi Issue `warning`, THE CLI SHALL keluar dengan kode keluar 0.
3. IF validasi menghasilkan setidaknya satu Issue `error`, THEN THE CLI SHALL menampilkan semua Issue yang dikembalikan Validator_Spec, lalu keluar dengan kode keluar bukan 0.
4. IF berkas Service_Spec atau berkas Profile tidak ada atau tidak bisa dibaca, THEN THE CLI SHALL menampilkan pesan yang menyebut path berkas tersebut, tidak menampilkan Issue dari Validator_Spec, dan keluar dengan kode keluar bukan 0.
5. THE CLI SHALL menjalankan `platypus validate` tanpa koneksi jaringan dan tanpa server Platypus.
6. WHEN Validator_Spec mengembalikan satu atau lebih Issue, THE CLI SHALL menampilkan setiap Issue dengan tingkat (`error` atau `warning`), `path`, dan pesan sesuai Requirement 5, dalam urutan yang sama dengan urutan yang dikembalikan Validator_Spec.
7. IF berkas Service_Spec atau berkas Profile bukan YAML yang valid, THEN THE CLI SHALL menampilkan pesan yang hanya menyebut path berkas tersebut dan nomor baris kesalahan YAML, tanpa isi baris berkas tersebut, tidak menampilkan Issue dari Validator_Spec, dan keluar dengan kode keluar bukan 0 (Bagian 6 poin 17).
8. IF berkas Service_Spec, berkas Profile, atau nama Environment tidak diberikan saat `platypus validate` dijalankan, THEN THE CLI SHALL menampilkan pesan yang menyebut setiap input yang tidak diberikan, tidak menampilkan Issue dari Validator_Spec, dan keluar dengan kode keluar bukan 0.

### Requirement 16: Perintah `platypus render`

**User Story:** Sebagai SRE (Dina), saya ingin menghasilkan artefak di mesin lokal tanpa server, agar saya bisa mencoba dan mereview output tanpa memasang apa pun selain CLI.

#### Acceptance Criteria

1. WHEN pengguna menjalankan `platypus render` dengan berkas Service_Spec, berkas Profile, dan nama Environment, dan Validator_Spec tidak mengembalikan Issue `error`, THE CLI SHALL menghasilkan tepat satu Artefak dari Adapter_GitLab_CI, tepat satu Artefak dari Adapter_Helm, dan tepat satu Artefak dari Adapter_ArgoCD.
2. THE CLI SHALL menulis setiap Artefak Repo_Aplikasi di `<Lokasi_Keluaran>/app-repo/<path Artefak>` dan setiap Artefak Repo_GitOps di `<Lokasi_Keluaran>/gitops-repo/<path Artefak>`, dengan `<path Artefak>` sama dengan path relatif Artefak yang dikembalikan Core.
3. THE CLI SHALL menulis isi setiap Artefak identik byte demi byte dengan isi Artefak yang dikembalikan Core, tanpa mengubah akhir baris, encoding, maupun urutan isi.
4. THE CLI SHALL menentukan subfolder `app-repo/` atau `gitops-repo/` untuk setiap Artefak berdasarkan penanda repo tujuan dari Core (Requirement 8 kriteria 6).
5. THE CLI SHALL menyusun isi Lokasi_Keluaran dengan tata letak yang sama dengan folder `expected/` Kasus_Positif (Bagian 6 poin 11), sehingga tidak ada Artefak Repo_Aplikasi di bawah `gitops-repo/` dan tidak ada Artefak Repo_GitOps di bawah `app-repo/`.
6. IF Validator_Spec atau Core mengembalikan setidaknya satu Issue `error`, termasuk Issue untuk nama Environment yang tidak ada (Requirement 6 kriteria 3) dan Issue untuk Adapter yang melempar exception (Requirement 8 kriteria 7), THEN THE CLI SHALL menampilkan setiap Issue `error` tersebut lengkap dengan tingkat, `path`, dan pesan.
7. IF Validator_Spec atau Core mengembalikan setidaknya satu Issue `error`, THEN THE CLI SHALL tidak menjalankan Validator_Output dan tidak menulis Artefak apa pun.
8. IF Validator_Spec atau Core mengembalikan setidaknya satu Issue `error`, THEN THE CLI SHALL keluar dengan kode keluar bukan 0.
9. IF Validator_Output mengembalikan setidaknya satu Issue `error`, THEN THE CLI SHALL menampilkan setiap Issue tersebut beserta nama alat, path Artefak, dan nomor baris bila alat menyediakannya (Requirement 14 kriteria 5).
10. IF Validator_Output mengembalikan setidaknya satu Issue `error`, THEN THE CLI SHALL tidak menulis Artefak apa pun ke Lokasi_Keluaran dan keluar dengan kode keluar bukan 0 (Bagian 6 poin 17).
11. WHEN Validator_Spec, Core, dan Validator_Output tidak mengembalikan Issue `error`, THE CLI SHALL keluar dengan kode keluar 0, termasuk bila ada Issue `warning`.
12. IF berkas Service_Spec atau berkas Profile tidak ada atau bukan YAML yang valid, THEN THE CLI SHALL menampilkan pesan yang hanya menyebut path berkas tersebut dan, untuk YAML yang tidak valid, nomor baris kesalahan tanpa isi baris berkas tersebut, lalu keluar dengan kode keluar bukan 0 tanpa menulis Artefak apa pun (Bagian 6 poin 17).
13. THE CLI SHALL menjalankan `platypus render`, termasuk validasi Service_Spec, render, dan Validator_Output, tanpa koneksi jaringan.
14. THE CLI SHALL menjalankan `platypus render` tanpa server Platypus, yaitu tanpa API, worker, maupun database.

### Requirement 17: Isi folder golden

**User Story:** Sebagai SRE (Dina), saya ingin kasus golden yang mewakili semua jalur penting, agar setiap perubahan output terlihat dan bisa direview.

#### Acceptance Criteria

1. THE Kerangka_Repo SHALL memuat delapan folder Kasus_Positif di `golden/` dengan nama persis `minimal`, `full`, `no-ingress`, `no-autoscaling`, `no-secrets`, `no-test-stage`, `override-helm`, dan `warn-latest-tag`.
2. THE Kerangka_Repo SHALL memuat tujuh folder Kasus_Negatif di `golden/` dengan nama persis `invalid-name`, `invalid-port`, `max-below-min`, `ingress-without-host`, `secret-key-collides-env`, `unknown-field`, dan `override-touches-secrets`.
3. THE Kasus_Golden SHALL memuat berkas `case.yaml`, `spec.yaml`, dan `profile.yaml`. Berkas `case.yaml` memuat field `environment` yang nilainya sama dengan `name` salah satu Environment di `profile.yaml` milik kasus tersebut, dan field `status` yang menyimpan Status_Tinjauan sesuai Requirement 19.
4. THE Kasus_Positif SHALL memuat folder `expected/` berisi tepat satu berkas untuk setiap Artefak yang dihasilkan Adapter_GitLab_CI, Adapter_Helm, dan Adapter_ArgoCD, tanpa berkas lain: Artefak Repo_Aplikasi di `expected/app-repo/<path Artefak>` dan Artefak Repo_GitOps di `expected/gitops-repo/<path Artefak>` (Bagian 6 poin 11). Kasus_Positif SHALL tidak memuat `expected-errors.yaml`.
5. THE Kasus_Negatif SHALL memuat `expected-errors.yaml` berisi tepat satu Issue `error`, dan SHALL tidak memuat folder `expected/`.
6. IF Validator_Spec mengembalikan setidaknya satu Issue `warning` untuk sebuah Kasus_Positif, THEN THE Kasus_Positif SHALL memuat `expected-warnings.yaml` yang mencantumkan setiap Issue `warning` tersebut.
7. THE Kasus_Positif `full` SHALL memuat `spec.yaml` berisi contoh spec 4.9 tanpa perubahan, termasuk `tag: latest`, `profile.yaml` berisi contoh profile 4.9 tanpa perubahan, dan `case.yaml` dengan `environment: staging`.
8. THE Kasus_Positif `full` SHALL memuat di `expected/` tiga contoh output 4.9 yang diperbarui sesuai Bagian 6 poin 13, Bagian 7, dan Requirement 12: `expected/app-repo/.gitlab-ci.yml`, `expected/gitops-repo/helm-values/payment-api/staging.yaml`, dan `expected/gitops-repo/argocd/payment-api-staging.yaml` dengan header `argocd@1.0.0` dan `metadata.name` `payment-api-staging`. Berkas `expected/app-repo/.gitlab-ci.yml` SHALL memuat perubahan berikut terhadap contoh 4.9: (a) job `update-gitops` mengatur `git config user.email` dengan referensi variabel CI `$GITLAB_USER_EMAIL` dan `git config user.name` dengan referensi variabel CI `$GITLAB_USER_LOGIN`, tanpa string `ci@example.com` (Requirement 12 kriteria 16); (b) langkah commit berbentuk `git diff --quiet || git commit -am '<pesan>'`, dengan `<pesan>` sama dengan pesan commit di contoh 4.9 (Requirement 12 kriteria 11); (c) image kaniko di job `build`, image alpine di job `update-gitops`, serta paket yang dipasang job `update-gitops`, masing-masing identik dengan nilai konstanta Template `gitlab-ci@1.0.0` (Requirement 12 kriteria 17) dan menggantikan nilai di contoh 4.9; dan (d) clone Repo_GitOps memakai `--branch` dengan nilai `gitops.branch` dari contoh profile 4.9 (Requirement 12 kriteria 19, Bagian 7 poin 4).
9. THE Kasus_Positif `full`, `minimal`, dan `warn-latest-tag` SHALL masing-masing memuat `expected-warnings.yaml` berisi tepat satu Issue `warning` dengan path `spec.image.tag`.
10. THE Kasus_Positif `no-autoscaling` SHALL memuat `spec.yaml` yang mengisi `replicas.max` dengan nilai yang sama dengan `replicas.min`.
11. THE Kasus_Negatif SHALL memuat Service_Spec, Profile, dan Environment yang hanya melanggar satu aturan. Pasangan nama kasus, aturan, dan path Issue `error` di `expected-errors.yaml` adalah: `invalid-name` (Requirement 2 kriteria 3, `spec.name`), `invalid-port` (Requirement 2 kriteria 6, `spec.port`), `max-below-min` (Requirement 3 kriteria 1, `spec.replicas.max`), `ingress-without-host` (Requirement 3 kriteria 7, `spec.ingress.host`), `secret-key-collides-env` (Requirement 3 kriteria 6, indeks elemen yang bentrok di bawah `spec.secrets`, misalnya `spec.secrets[0]`), `unknown-field` (Requirement 2 kriteria 15, path field tidak dikenal), dan `override-touches-secrets` (Requirement 3 kriteria 10, `spec.overrides.helm.secrets`).
12. THE Kasus_Positif `no-test-stage` SHALL memuat `spec.yaml` dengan `ci.test.command` kosong.
13. THE Kasus_Positif `minimal` SHALL memuat `spec.yaml` yang hanya berisi field wajib dari tabel field 4.9, yaitu `version`, `name`, `image.repository`, dan `port`.
14. THE Kasus_Positif `no-ingress`, `no-secrets`, `override-helm`, dan `warn-latest-tag` SHALL memuat `spec.yaml` yang berturut-turut memiliki `ingress.enabled` tidak bernilai true, `secrets` kosong, `overrides.helm` tidak kosong tanpa key `secrets` di level teratas, dan `image.tag` bernilai `latest`.

### Requirement 18: Penguji_Golden

**User Story:** Sebagai kontributor, saya ingin semua kasus golden diuji otomatis, agar perubahan template atau adapter yang mengubah output tidak lolos tanpa disadari (invarian 7).

#### Acceptance Criteria

1. THE Penguji_Golden SHALL menjalankan setiap folder yang berada langsung di bawah `golden/` sebagai satu Kasus_Golden, dengan masukan `spec.yaml`, `profile.yaml`, dan Environment yang namanya sama dengan nilai field `environment` di `case.yaml` folder tersebut.
2. WHEN Kasus_Positif dijalankan, THE Penguji_Golden SHALL menyatakan lolos hanya jika himpunan path `app-repo/<path Artefak>` untuk Artefak Repo_Aplikasi dan `gitops-repo/<path Artefak>` untuk Artefak Repo_GitOps sama persis dengan himpunan path relatif berkas di `expected/`, yaitu tidak ada berkas yang kurang dan tidak ada yang berlebih, dan setiap Artefak identik byte demi byte dengan berkas di `expected/` yang path-nya sama.
3. WHEN Kasus_Positif dijalankan, THE Penguji_Golden SHALL menyatakan lolos hanya jika pasangan `level` dan `path` dari daftar Issue `warning` sama dengan pasangan `level` dan `path` di `expected-warnings.yaml`, dan setiap Issue `warning` memiliki pesan tidak kosong, atau daftar Issue `warning` kosong bila `expected-warnings.yaml` tidak ada. Teks pesan tidak dibandingkan (Bagian 6 poin 16).
4. WHEN Kasus_Positif dijalankan, THE Penguji_Golden SHALL menjalankan Validator_Output pada semua Artefak kasus tersebut dan menyatakan lolos hanya jika Validator_Output menghasilkan nol Issue `error`.
5. WHEN Kasus_Negatif dijalankan, THE Penguji_Golden SHALL menyatakan lolos hanya jika pasangan `level` dan `path` dari daftar Issue `error` sama dengan pasangan `level` dan `path` di `expected-errors.yaml`, dan setiap Issue `error` memiliki pesan tidak kosong. Teks pesan tidak dibandingkan (Bagian 6 poin 16).
6. IF sebuah folder Kasus_Golden tidak memuat `case.yaml`, `spec.yaml`, atau `profile.yaml`, THEN THE Penguji_Golden SHALL menyatakan kasus tersebut gagal dengan pesan yang menyebut nama kasus dan nama setiap berkas yang kurang.
7. IF sebuah Artefak berbeda walau satu byte dari berkas pasangannya di `expected/`, termasuk karena perubahan Template atau Adapter tanpa pembaruan `expected/`, THEN THE Penguji_Golden SHALL menyatakan Kasus_Positif tersebut gagal dengan pesan yang menyebut nama kasus dan path Artefak yang berbeda.
8. THE CI_Proyek SHALL menjalankan Penguji_Golden melalui target `test` di `Makefile` pada setiap run workflow.
9. IF validasi Kasus_Positif menghasilkan setidaknya satu Issue `error`, THEN THE Penguji_Golden SHALL menyatakan kasus tersebut gagal dengan pesan yang menyebut nama kasus dan setiap Issue `error` tersebut.
10. IF sebuah folder Kasus_Golden memuat `expected/` dan `expected-errors.yaml` sekaligus, atau tidak memuat keduanya, THEN THE Penguji_Golden SHALL menyatakan kasus tersebut gagal dengan pesan yang menyebut nama kasus dan pelanggaran aturan "tepat satu dari `expected/` dan `expected-errors.yaml`".
11. IF setidaknya satu Kasus_Golden gagal, THEN THE Penguji_Golden SHALL menyatakan hasil keseluruhan gagal setelah semua Kasus_Golden lain selesai dijalankan, sehingga target `test` gagal dan CI_Proyek menandai workflow gagal sesuai Requirement 1 kriteria 10.

### Requirement 19: Status tinjauan golden (gate Fase 0)

**User Story:** Sebagai SRE (Dina), saya ingin kasus golden awal ditandai sebagai draf, agar jelas mana yang sudah saya cocokkan dengan infra nyata.

#### Acceptance Criteria

1. THE Kasus_Golden SHALL mencatat tepat satu Status_Tinjauan di field `status` pada `case.yaml`, bernilai `draft` atau `reviewed` (Bagian 6 poin 8). Karena berada di `case.yaml`, status itu berada di luar folder `expected/` serta di luar berkas `expected-errors.yaml` dan `expected-warnings.yaml`, sehingga tidak ikut dibandingkan oleh Penguji_Golden.
2. THE Kerangka_Repo SHALL memberi Status_Tinjauan `draft` pada setiap Kasus_Golden yang dibuat dalam spec ini, yaitu 8 Kasus_Positif di Requirement 17 kriteria 1 dan 7 Kasus_Negatif di Requirement 17 kriteria 2.
3. THE Platypus SHALL tidak mengubah Status_Tinjauan Kasus_Golden mana pun, termasuk saat Penguji_Golden atau CLI dijalankan. Dengan begitu, nilai `reviewed` hanya berasal dari perubahan yang dibuat pengguna setelah isi kasus dicocokkan dengan infra nyata.
4. WHEN Penguji_Golden selesai berjalan, baik semua Kasus_Golden lolos maupun ada yang gagal, THE Penguji_Golden SHALL menampilkan daftar Kasus_Golden berstatus `draft`. Daftar itu memuat nama folder setiap kasus `draft` tepat satu kali, tidak memuat kasus berstatus `reviewed`, dan menyatakan secara eksplisit bila tidak ada kasus `draft`.
5. THE Penguji_Golden SHALL memberi hasil lolos atau gagal yang sama untuk sebuah Kasus_Golden, baik Status_Tinjauan kasus itu bernilai `draft` maupun `reviewed`.
6. IF field `status` di `case.yaml` sebuah Kasus_Golden tidak ada, atau bernilai selain `draft` dan `reviewed`, THEN THE Penguji_Golden SHALL menyatakan kasus tersebut gagal dengan pesan yang menyebut nama kasus dan menyatakan bahwa Status_Tinjauan tidak ada atau tidak sah.

### Requirement 20: Tanpa nilai secret

**User Story:** Sebagai manajer (Maya), saya ingin jaminan bahwa nilai secret tidak pernah masuk ke spec maupun artefak, agar risiko kebocoran nol sejak engine pertama (invarian 1).

#### Acceptance Criteria

1. THE Validator_Spec SHALL menerima `secrets` hanya bila nilainya berupa daftar dan setiap elemen daftar tersebut berupa string nama key.
2. IF `secrets` bukan daftar, misalnya map dari nama key ke nilai atau satu string tunggal, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path `spec.secrets` dan pesan Issue yang tidak memuat nilai apa pun dari `secrets`.
3. IF sebuah elemen `secrets` bukan string, misalnya map dari nama key ke nilai, THEN THE Validator_Spec SHALL mengembalikan Issue `error` dengan path indeks elemen tersebut di bawah `spec.secrets` (misalnya `spec.secrets[0]`) dan pesan Issue yang tidak memuat isi elemen tersebut.
4. IF Validator_Spec mengembalikan Issue dengan path `spec.secrets`, path di bawah `spec.secrets`, path `spec.overrides.helm.secrets`, atau path di bawah `spec.overrides.helm.secrets`, THEN THE Validator_Spec SHALL menyusun pesan Issue hanya dari `path` dan aturan yang dilanggar, tanpa menyalin nilai input dari field tersebut.
5. THE Core SHALL membatasi informasi secret di setiap Artefak pada nama key dari `secrets` dan path secret hasil penggantian Placeholder_Pola pada `secret_path_pattern` Environment.
6. FOR ALL Service_Spec yang memuat Nilai_Canary di `secrets` berbentuk map, di elemen `secrets` yang bukan string, atau di `overrides.helm.secrets`, tidak ada Issue, keluaran `platypus validate`, keluaran `platypus render`, maupun Artefak yang SHALL memuat Nilai_Canary tersebut.

### Requirement 21: Performa

**User Story:** Sebagai developer (Raka), saya ingin render dan lint selesai cepat, agar umpan balik terasa langsung.

#### Acceptance Criteria

1. WHEN render dan Validator_Output dijalankan untuk satu Kasus_Positif di runner CI_Proyek, THE Platypus SHALL menyelesaikan render semua Artefak dari Adapter_GitLab_CI, Adapter_Helm, dan Adapter_ArgoCD serta semua pemeriksaan Validator_Output (`yamllint`, `helm lint`, dan `kubeconform`) dalam 10 detik atau kurang. Pemenuhan target ini diperiksa manual dari hasil pengukuran di kriteria 4 (Bagian 6 poin 19).
2. THE CI_Proyek SHALL mengukur durasi tiap Kasus_Positif sebagai waktu dari awal render sampai Validator_Output selesai mengembalikan daftar Issue.
3. THE CI_Proyek SHALL mengukur durasi untuk setiap Kasus_Positif yang tercantum di Requirement 17 kriteria 1 pada setiap kali workflow berjalan.
4. WHEN pengukuran durasi selesai, THE CI_Proyek SHALL menampilkan nama dan durasi terukur setiap Kasus_Positif di log workflow.
5. IF durasi terukur sebuah Kasus_Positif lebih dari 10 detik, THEN THE CI_Proyek SHALL menampilkan nama Kasus_Positif tersebut, durasi terukurnya, dan keterangan bahwa target 10 detik terlampaui di log workflow sebagai informasi, tanpa menandai workflow sebagai gagal karena durasi tersebut.
6. WHEN durasi terukur setiap Kasus_Positif 10 detik atau kurang, THE CI_Proyek SHALL menampilkan keterangan bahwa target 10 detik terpenuhi di log workflow sebagai informasi untuk pemeriksaan manual.

### Requirement 22: Gate kualitas Fase 0 dan Fase 1

**User Story:** Sebagai SRE (Dina), saya ingin gate Fase 0 dan Fase 1 diperiksa secara otomatis bila memungkinkan, agar Fase 2 baru dimulai setelah fondasi benar.

#### Acceptance Criteria

1. IF cakupan baris (line coverage) test gabungan untuk `platypus_cd.core`, `platypus_cd.adapters.gitlab_ci`, `platypus_cd.adapters.helm`, dan `platypus_cd.adapters.argocd` pada satu run workflow CI_Proyek bernilai kurang dari 80%, THEN THE CI_Proyek SHALL menyatakan gate cakupan gagal dan menandai workflow sebagai gagal.
2. THE CI_Proyek SHALL menghitung cakupan baris gabungan di kriteria 1 hanya dari empat modul yang disebut di kriteria 1, tanpa menyertakan `platypus_cd.cli` maupun modul Validator_Output (Bagian 6 poin 10).
3. THE CI_Proyek SHALL menyatakan gate golden lolos hanya jika kedelapan Kasus_Positif di Requirement 17 kriteria 1 dan ketujuh Kasus_Negatif di Requirement 17 kriteria 2 lolos di Penguji_Golden pada run workflow yang sama.
4. WHILE akses jaringan diblokir, WHEN CI_Proyek menjalankan `platypus validate` dan `platypus render` untuk setiap Kasus_Positif, THE CI_Proyek SHALL menyatakan test lolos hanya jika kedua perintah keluar dengan kode keluar 0 dan setiap Artefak yang ditulis `platypus render` di Lokasi_Keluaran identik byte demi byte dengan berkas di `expected/` yang path relatifnya sama.
5. THE CI_Proyek SHALL menjalankan `helm lint` pada Chart_Referensi dengan values bawaan chart dan dengan Helm values dari setiap Kasus_Positif pada setiap run workflow CI_Proyek.
6. THE CI_Proyek SHALL menjalankan Penguji_Golden dan seluruh test pada setiap run workflow CI_Proyek tanpa melewatkan test berdasarkan berkas yang berubah, sehingga perubahan Template atau Adapter yang mengubah Artefak tanpa pembaruan `expected/` menggagalkan workflow (invarian 7).
7. WHEN Penguji_Golden selesai berjalan, THE Penguji_Golden SHALL menampilkan laporan gate Fase 0 yang menyatakan gate terpenuhi hanya jika ketiga syarat berikut terpenuhi: Skema_Spec ada di `schemas/service-v1.json` dan sama dengan hasil generate ulang model `ServiceSpec` (Requirement 7 kriteria 1 dan 2), `helm lint` Chart_Referensi di kriteria 5 lolos, dan semua Kasus_Golden berstatus `reviewed`. Laporan ini informatif dan diperiksa manual (Bagian 6 poin 19).
8. WHILE akses jaringan diblokir, WHEN CI_Proyek menjalankan Validator_Output pada Artefak setiap Kasus_Positif, THE CI_Proyek SHALL menyatakan test lolos hanya jika Validator_Output selesai tanpa Issue `error`, termasuk tanpa Issue `error` yang timbul karena kegagalan koneksi jaringan.
9. IF `helm lint` di kriteria 5 gagal untuk values bawaan chart atau untuk Helm values dari satu Kasus_Positif, THEN THE CI_Proyek SHALL menandai workflow sebagai gagal dan menyebut values yang gagal lint.
10. IF salah satu syarat gate Fase 0 di kriteria 7 tidak terpenuhi, THEN THE Penguji_Golden SHALL melaporkan gate Fase 0 sebagai belum terpenuhi dan menyebut setiap syarat yang tidak terpenuhi, termasuk nama setiap Kasus_Golden yang masih berstatus `draft`, tanpa membuat target `test` maupun workflow CI_Proyek gagal karena laporan tersebut. Kegagalan yang ditetapkan kriteria lain, misalnya Requirement 7 kriteria 2 dan kriteria 9, tetap menggagalkan workflow.

## Pemetaan gate

| Gate (Bagian 5) | Requirement | Perlakuan di CI_Proyek |
| --- | --- | --- |
| Fase 0: schema ter-commit | 1.14, 7.1, 7.2, 22.7 | Selisih schema (7.2) menggagalkan workflow; laporan gate Fase 0 (22.7) informatif, diperiksa manual |
| Fase 0: `helm lint` chart referensi lolos | 13.9, 13.10, 22.5, 22.9 | Kegagalan lint (22.9) menggagalkan workflow; laporan gate Fase 0 (22.7) informatif, diperiksa manual |
| Fase 0: golden files sudah ditinjau | 19.1 sampai 19.6, 22.7, 22.10 | Informatif, diperiksa manual |
| Fase 0: poin terbuka di 4.7 terjawab | 1.5 (lisensi final Apache-2.0, Bagian 6 poin 12) | Diperiksa manual |
| Fase 1: semua golden positif dan negatif lolos | 18.1 sampai 18.11, 22.3 | Menggagalkan workflow |
| Fase 1: render dan lint 10 detik atau kurang | 21.1 sampai 21.6 | Informatif, diperiksa manual |
| Fase 1: CLI berjalan tanpa jaringan | 14.6, 14.7, 15.5, 16.13, 22.4, 22.8 | Menggagalkan workflow |
| Fase 1: cakupan test engine 80% atau lebih | 22.1, 22.2 | Menggagalkan workflow |
| Invarian 7 | 18.7, 18.8, 22.6 | Menggagalkan workflow |

## Pertanyaan terbuka

Butir berikut belum dijawab. Usulan jawabannya ada di tabel keputusan di design.md dan menunggu persetujuan pengguna.

**Golden, adapter, dan chart**

1. **Isi golden selain `full`.** Dokumen hanya memberi output untuk `full`. Untuk kasus lain belum jelas, misalnya apakah blok `secrets` dihilangkan atau dikosongkan pada `no-secrets`, apa isi `ingress` pada `no-ingress`, dan apakah `minReplicas` dan seterusnya tetap ditulis saat `autoscaling.enabled` false. Requirement 17.13 menafsirkan `minimal` sebagai spec yang hanya berisi field wajib (`version`, `name`, `image.repository`, `port`).
2. **Semantik deep merge.** Belum jelas apakah list di `overrides.helm` dan `overrides.argocd` menggantikan atau ditambahkan ke list hasil render, dan apakah `overrides.argocd` yang mengisi `project` atau `destination` dengan nilai yang sama tetap ditolak. Requirement 3.11 dan 3.12 saat ini menolak keberadaan key tersebut.
3. **Peran jsonschema.** Validasi ada di model Pydantic dan di Skema_Spec. Aturan lintas-field tidak sepenuhnya bisa dinyatakan di JSON Schema. Requirement 7.4 dan 7.5 mewajibkan konsistensi dua arah untuk aturan struktural. Pembagian aturan antara keduanya perlu ditetapkan.
4. **Pemilihan adapter per profile.** US-06 dan F-02 menyebut adapter aktif per profile (`enabled_adapters` di ERD 4.3), tetapi contoh profile 4.9 tidak memuat field ini, dan Profile kini menolak field tidak dikenal. Spec ini selalu menjalankan ketiga adapter. Apakah pemilihan adapter perlu masuk Fase 1?
5. **Operasi `apply` pada adapter tanpa efek samping.** Ketiga adapter di spec ini tidak punya efek samping. Apakah `apply` cukup tidak melakukan apa-apa, atau tidak diimplementasikan untuk adapter ini?
6. **Kenaikan versi Template.** Dokumen tidak menjelaskan kapan versi Template (misalnya `helm@1.0.0`) harus naik. Apakah setiap perubahan isi Template, termasuk perubahan konstanta image kaniko dan alpine, wajib menaikkan versi?
7. **Versi Kubernetes untuk `kubeconform`.** Schema Kubernetes yang dibundel bergantung pada versi Kubernetes target. Versi tersebut belum disebut di dokumen.

**Kerangka repo dan CI**

8. **Isi `README.md`.** Isi minimum `README.md` di Fase 0 dan Fase 1 selain nama produk, nama distribusi, dan perintah CLI (Requirement 1.4) belum ditetapkan.
9. **Cakupan target `lint`.** Requirement 1.7 hanya menyebut `src/platypus_cd/`. Belum jelas apakah kode test, YAML di `golden/` dan `charts/`, serta pemeriksaan tipe ikut diperiksa.
10. **Susunan workflow.** Belum jelas apakah semua pemeriksaan CI (selisih Skema_Spec, durasi, cakupan, `helm lint`) wajib berada di satu workflow, dan apakah `test` tetap dijalankan bila `lint` gagal.
11. **`Makefile` di Windows.** Cara kontributor menjalankan target `Makefile` di Windows belum ditetapkan.
12. **Draft JSON Schema.** Draft JSON Schema yang dipakai Skema_Spec belum ditetapkan.

**Aturan Service_Spec**

13. **Hostname valid dan satuan panjang.** Definisi hostname valid untuk `ingress.host` belum ditetapkan, misalnya wildcard, titik di akhir, huruf besar, alamat IP, dan batas panjang. Satuan panjang karakter (code point atau byte) juga belum ditetapkan.
14. **Satuan "satu pelanggaran".** Requirement 5.3 meminta satu Issue per pelanggaran. Belum jelas cara menghitung field yang melanggar dua aturan, aturan lintas-field saat field terkait sudah gagal aturan per field, dan nama ganda yang muncul tiga kali.
15. **`null` dan arti kosong.** Perlakuan `null` eksplisit dan arti "kosong" (tidak diisi, string kosong, atau hanya spasi) untuk `description`, `ci.test.command`, dan `secrets` belum ditetapkan.
16. **Batas dan pola tambahan.** Batas atas `replicas`, keabsahan quantity bernilai 0, dan digest `@sha256:` di `image.repository` belum ditetapkan. Pola dan escaping untuk `ci.dockerfile`, `ci.deployBranch`, dan `ci.test.command` juga belum ditetapkan.
17. **Path Issue untuk nilai dari Profile.** Bila `limits` atau `requests` yang bermasalah berasal dari `Profile.defaults.resources`, belum jelas apakah path Issue tetap `spec.resources...` (Requirement 3.2 dan 3.3) atau menunjuk field Profile.
18. **Nama key secret di pesan Issue.** Belum jelas apakah pesan Issue boleh menyebut nama key secret (bukan nilainya) untuk nama ganda atau nama yang bentrok dengan `env` (Requirement 3.5, 3.6, dan 20.4).
19. **`domain_suffix` dan `overrides.argocd` bersarang.** Belum jelas apakah penegakan `domain_suffix` berlaku saat `ingress.enabled` false tetapi `ingress.host` diisi. Belum jelas juga apakah key `project` atau `destination` yang bersarang lebih dalam di `overrides.argocd` ikut ditolak.
20. **Peringatan `latest`.** Belum jelas apakah `Latest` atau `LATEST` juga memicu Issue `warning`, dan apakah Issue `warning` tetap dilaporkan bila ada Issue `error`.

**Profile dan Environment**

21. **Aturan `Environment.name`.** Perlakuan nama Environment ganda, kepekaan huruf besar-kecil, aturan karakter dan panjang `Environment.name`, serta daftar `environments` kosong belum ditetapkan. Hasil `{service}-{env}` bisa melewati batas panjang label DNS.
22. **Field Profile wajib, kosong, dan bersyarat.** Daftar field Profile yang wajib belum ditetapkan. Belum jelas juga apakah field Profile berisi string kosong dianggap kurang, kapan field yang dibutuhkan bersyarat (`ingress_class`, `domain_suffix`, `secrets.kind`, `secret_path_pattern`, `defaults.resources`) menjadi wajib, dan apakah `secrets.addr` dan `secrets.mount` wajib di Fase 1.

**Core dan Kontrak_Adapter**

23. **Parameter Environment di kontrak.** Sketsa kontrak 4.2 hanya menerima `spec` dan `profile`, padahal adapter membutuhkan Environment terpilih. Cara Environment diteruskan ke `validate` dan `render` belum ditetapkan.
24. **Skema_Spec dan Template sebagai data.** Requirement 8.2 melarang Core membaca berkas. Cara Skema_Spec dan Template sampai ke Core sebagai data belum ditetapkan.
25. **Format `contract_version`.** Format `contract_version` dan perilaku Core bila sebuah Adapter memakai versi kontrak yang tidak didukung belum ditetapkan.
26. **Kegagalan Adapter.** Belum jelas apakah Core tetap menjalankan Adapter lain setelah satu Adapter gagal, apakah Artefak tetap dikembalikan bila ada Issue `error`, dan apakah teks exception boleh masuk pesan Issue mengingat invarian 1. Pembagian Requirement 8.7 dan 9.11 juga perlu ditetapkan agar satu kegagalan tidak menghasilkan dua Issue.
27. **Urutan Artefak.** Belum jelas apakah urutan daftar Artefak dari Core harus deterministik.
28. **Default `resources` di Skema_Spec.** Default `resources` berasal dari Profile, sehingga Skema_Spec tidak bisa memuatnya tanpa melanggar invarian 5. Perlu konfirmasi bahwa Skema_Spec tidak memuat default `resources`.

**Renderer dan Adapter**

29. **Urutan entri dan encoding.** Urutan entri `env` di Helm values (urutan berkas atau alfabet) belum ditetapkan, dan urutan `secrets.keys` di Requirement 10.12 perlu dikonfirmasi. Encoding keluaran dan daftar sistem operasi yang wajib diuji untuk Requirement 9.6 juga belum ditetapkan.
30. **Kunci tambahan dari `overrides.helm`.** Letak kunci level atas baru dari `overrides.helm` terhadap urutan kunci di Requirement 10.3 belum ditetapkan.
31. **Detail Argo `Application`.** `syncPolicy` tidak punya field profile, sehingga belum jelas apakah nilainya konvensi Template atau nilai infra, dan apakah `overrides.argocd` boleh mengubahnya. Kasus tepi `repoURL` (`/` di akhir `host_url`, `.git` ganda), kasus tepi path relatif `valueFiles`, dan label tambahan di `metadata.labels` juga belum ditetapkan.
32. **Detail job CI.** Konteks build bila Dockerfile berada di subfolder, perilaku `git commit` saat pipeline diulang tanpa perubahan, dan peran `image.tag` dari spec yang tidak dipakai di CI belum jelas. Keputusan untuk perilaku `git commit`: job `update-gitops` memakai commit bersyarat `git diff --quiet || git commit -am '<pesan>'` dan meng-clone Repo_GitOps dengan `--branch <gitops.branch>` agar push menuju branch yang sama (Requirement 12 kriteria 11 dan 19, Requirement 17 kriteria 8, Bagian 7 poin 4).

**Chart_Referensi**

33. **Detail resource chart.** Jumlah replica Deployment saat HPA aktif, port Service, pengaruh `nameOverride` pada nama resource dan selector, serta isi values bawaan chart belum ditetapkan. Penanganan WARNING dari `helm lint`, jenis path Ingress, versi API HPA, dan konfirmasi "tepat satu" resource per jenis juga perlu diputuskan.

**Validator_Output**

34. **Struktur dan alur Issue Validator_Output.** Belum ditetapkan apakah path Artefak dan nomor baris menjadi bagian tersendiri dari struktur Issue atau cukup di pesan, serta cara memetakan peringatan dari `yamllint` dan `helm lint`. Belum ditetapkan juga apakah pemeriksaan berhenti di kegagalan pertama, urutan Issue, perlakuan resource tanpa schema di bundel, dan lokasi pencarian program eksternal.

**CLI**

35. **Format keluaran CLI.** Kanal keluaran (stdout atau stderr), format tampilan Issue, pembedaan kode keluar antara kesalahan input dan gagal validasi, serta tampilan saat tidak ada Issue belum ditetapkan. Laporan bila kedua berkas bermasalah dan perlakuan berkas YAML kosong atau bukan mapping juga belum ditetapkan.
36. **Penulisan Artefak.** Perilaku bila Lokasi_Keluaran sudah berisi berkas dan penanganan kegagalan tulis di tengah penulisan belum ditetapkan.

**Golden**

37. **Isi kasus lain.** Belum jelas apakah kasus positif selain `full`, `minimal`, dan `warn-latest-tag` memakai `tag: latest`, dan apa beda `warn-latest-tag` dengan `full`. Belum jelas juga apakah boleh ada kasus tambahan dan di mana field tidak dikenal diletakkan pada `unknown-field`.
38. **Isi folder `golden/`.** Perlakuan berkas non-kasus di `golden/`, berkas tak dikenal di folder kasus, `case.yaml` tanpa `environment` atau dengan field selain `environment` dan `status`, dan perbandingan warning di Kasus_Negatif belum ditetapkan. Perilaku Penguji_Golden bila program eksternal tidak terpasang di mesin kontributor juga belum ditetapkan.
39. **Status tinjauan.** Requirement 19.6 (kasus tanpa Status_Tinjauan dinyatakan gagal) dan Requirement 19.5 (hasil kasus tidak bergantung pada status) perlu dikonfirmasi. Belum jelas juga apakah status `reviewed` harus kembali ke `draft` saat isi `expected/` berubah.

**Secret, performa, dan gate**

40. **Nama key secret di Artefak lain.** Belum jelas apakah Artefak Argo `Application` dan `.gitlab-ci.yml` dilarang memuat nama key dari `secrets`, misalnya lewat `overrides.argocd`.
41. **Lingkup pengukuran performa.** Belum jelas apakah target 10 detik berlaku per kasus atau untuk semua kasus sekaligus (Requirement 21 memakai per kasus), apakah validasi spec, pembacaan berkas, dan start-up CLI termasuk dalam 10 detik, jenis runner yang dipakai, dan apakah durasi diukur sekali atau beberapa kali. Batas waktu untuk proses yang macet juga belum ditetapkan.
42. **Sumber hasil `helm lint` untuk laporan gate Fase 0.** Belum ditetapkan dari mana Penguji_Golden memperoleh hasil `helm lint` values bawaan chart untuk laporan di Requirement 22.7.
43. **Cara menjalankan gate.** Belum jelas apakah gate cakupan dan `helm lint` dijalankan lewat target `make` atau langkah workflow tersendiri.
