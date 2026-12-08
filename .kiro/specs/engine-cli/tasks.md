# Implementation Plan: engine-cli

## Overview

Daftar tugas ini mengubah `design.md` spec `engine-cli` menjadi langkah kode bertahap untuk Fase 0 dan Fase 1: kerangka repo, model `ServiceSpec` dan `Profile`, Skema_Spec, Validator_Spec, Renderer, tiga Adapter (`gitlab-ci`, `helm`, `argocd`), Chart_Referensi, Validator_Output tanpa jaringan, CLI `platypus validate` dan `platypus render`, kasus golden, Penguji_Golden, serta CI_Proyek. Bahasa implementasi adalah Python 3.12, sesuai `design.md` dan `tech.md`.

Urutan otoritas sama dengan `design.md`: Bagian 7 `docs/Perencanaan.md`, lalu Bagian 6, lalu `requirements.md`, lalu `design.md` dan bagian lain `docs/Perencanaan.md`. Rujukan `(K-n)` dan `(K-Tn)` menunjuk baris [Tabel keputusan](design.md#tabel-keputusan). Nomor Property sama dengan nomor di bagian Correctness Properties `design.md`.

Aturan kerja untuk semua tugas:

- Semua perintah Python dijalankan setelah virtualenv aktif: `source .venv/bin/activate` di root repo. Perintah ditulis dalam bentuk `python -m ...`. Di luar venv hanya ada `python3`.
- Setiap tugas menyebut tujuan, berkas yang disentuh, test yang harus lolos, dan nomor requirement.
- Tugas yang membutuhkan jaringan diberi label **[JARINGAN]** di judul dan dipisah dari tugas lain. Tidak ada test yang boleh membutuhkan jaringan. `tests/conftest.py` memasang penjaga socket autouse sejak tugas 1.6.
- Test yang membutuhkan `helm` atau `kubeconform` diberi marker `external_tools`. Bila program itu tidak ada, test gagal dengan pesan yang menyebut programnya, bukan di-skip (K-38).
- Cakupan baris dihitung sejak tugas 1. Setiap checkpoint menjalankan `make test`, yang ikut gagal bila cakupan empat modul turun di bawah 80%. Karena itu unit test ditulis bersama kodenya.
- Bila sebuah tugas tampak bertentangan dengan invarian di `tech.md`, atau design tidak menetapkan pilihan yang dibutuhkan, hentikan pekerjaan dan tanyakan kepada pengguna.
- Tidak ada tugas untuk API, database, worker, adapter `vault-openbao`, web UI, maupun pembuatan branch, commit, atau MR di GitLab.

## Tasks

- [ ] 1. Kerangka repo
  - [x] 1.1 Inisialisasi repo git, `.gitignore`, dan `.gitattributes`
    - Tujuan: workspace menjadi repo git agar checkpoint bisa membuat commit. Jalankan `git init -b main` di `/home/ulkuluk/platypus`. Remote tidak dibuat di spec ini. Folder `.venv/` sudah ada dan tidak boleh ter-commit.
    - `.gitignore` berisi `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `.hypothesis/`, `.coverage`, dan `htmlcov/` (K-T15).
    - `.gitattributes` memaksa akhir baris LF untuk semua berkas di `golden/` dan untuk artefak yang dihasilkan, termasuk `schemas/service-v1.json` (misalnya `golden/** text eol=lf` dan `schemas/** text eol=lf`).
    - Berkas: `.gitignore`, `.gitattributes`.
    - Test yang harus lolos: `git rev-parse --is-inside-work-tree` mencetak `true`; `git check-ignore .venv` berhasil; `git status --porcelain` tidak memuat `.venv/`. Isi kedua berkas diperiksa ulang oleh test smoke repo di tugas 10.7.
    - _Requirements: 1.16_

  - [x] 1.2 Tulis `pyproject.toml`
    - Tujuan: metadata distribusi dan konfigurasi alat di satu berkas.
    - Isi: build backend setuptools; `name = "platypus-cd"`; `requires-python = ">=3.12"`; lisensi Apache-2.0; versi dinamis dari `platypus_cd.__version__`; layout `src/`; perintah konsol `platypus = "platypus_cd.cli:main"`.
    - Dependensi runtime dengan rentang versi: pydantic, jsonschema, jinja2, ruamel.yaml, typer, yamllint. Jinja2 dan ruamel.yaml diberi rentang sempit setelah versi terpasang diketahui di tugas 1.7 (K-T14).
    - Extra `dev` di `[project.optional-dependencies]`: pytest, hypothesis, coverage, ruff (K-T1, K-T2, K-T4, K-T5).
    - `[tool.ruff]` dengan `target-version = "py312"` untuk `src` dan `tests`.
    - `[tool.pytest.ini_options]`: `testpaths = ["tests"]`, marker `external_tools` terdaftar, `--strict-markers`.
    - `[tool.coverage.run]` dan `[tool.coverage.report]`: cakupan baris, `include` hanya `src/platypus_cd/core/`, `src/platypus_cd/adapters/gitlab_ci/`, `src/platypus_cd/adapters/helm/`, dan `src/platypus_cd/adapters/argocd/` termasuk submodulnya, `fail_under = 80`. Pola `include` harus mencakup berkas bersarang; hal ini diverifikasi di tugas 1.8 dari daftar berkas di `coverage report`.
    - Berkas: `pyproject.toml`.
    - Test yang harus lolos: `python -m pip install -e .[dev]` di tugas 1.7 berhasil; test smoke di tugas 1.6 lolos.
    - _Requirements: 1.1, 1.3, 22.1, 22.2_

  - [x] 1.3 Buat paket kosong `src/platypus_cd`
    - Tujuan: subpaket yang dibutuhkan design bisa diimpor sejak awal.
    - Buat `src/platypus_cd/__init__.py` (berisi `__version__`), `core/__init__.py`, `adapters/__init__.py`, `adapters/gitlab_ci/__init__.py`, `adapters/helm/__init__.py`, `adapters/argocd/__init__.py`, dan `cli/__init__.py`. Setiap `__init__.py` di empat modul yang diukur cakupannya memuat minimal satu pernyataan (misalnya `__all__: list[str] = []`) agar coverage punya data untuk dilaporkan.
    - `cli/__init__.py` berisi fungsi `main()` sementara yang mengembalikan kode keluar 0. Fungsi ini diganti oleh app Typer di tugas 8.4.
    - Tidak ada folder `api` maupun `worker`, dan tidak ada paket atau modul bernama `platypus`.
    - Berkas: `src/platypus_cd/**/__init__.py`.
    - Test yang harus lolos: test smoke di tugas 1.6.
    - _Requirements: 1.2, 1.11, 1.12_

  - [x] 1.4 Tulis `LICENSE`, kerangka `README.md`, dan kerangka `SECURITY.md`
    - Tujuan: berkas dasar proyek tersedia di Fase 0.
    - `LICENSE`: salin teks Apache License 2.0 tanpa perubahan dari `/usr/share/common-licenses/Apache-2.0` di mesin ini, tanpa jaringan. Catat sha256 berkas untuk test smoke repo di tugas 10.7.
    - `README.md`: kerangka yang menyebut produk Platypus, distribusi `platypus-cd`, perintah CLI `platypus`, dan instalasi `pip install -c constraints.txt -e .[dev]`. Isi lengkap ditulis di tugas 10.5.
    - `SECURITY.md`: kerangka dengan bagian cara melaporkan kerentanan dan bagian kebijakan penanganannya (4.6). Catatan rantai pasok ditulis di tugas 10.6.
    - Berkas: `LICENSE`, `README.md`, `SECURITY.md`.
    - Test yang harus lolos: `cmp LICENSE /usr/share/common-licenses/Apache-2.0` berhasil.
    - _Requirements: 1.4, 1.5, 1.15_

  - [x] 1.5 Tulis `Makefile`
    - Tujuan: target `lint`, `test`, dan `schema` sesuai design. Setiap resep satu perintah `python -m ...` (K-11).
    - `lint`: `python -m ruff check src tests` lalu `python -m ruff format --check src tests`.
    - `test`: `python -m coverage run -m pytest` lalu `python -m coverage report`. Kegagalan salah satu perintah membuat target keluar bukan 0.
    - `schema`: `python -m platypus_cd.cli.write_schema schemas/service-v1.json`. Modul `write_schema` dibuat di tugas 3.3; sampai saat itu target ini belum dijalankan.
    - Berkas: `Makefile`.
    - Test yang harus lolos: `make lint` dan `make test` di tugas 1.8.
    - _Requirements: 1.6, 1.7, 1.8, 1.14_

  - [x] 1.6 Tulis `tests/conftest.py` minimal dan test smoke
    - Tujuan: `make test` punya test yang terkumpul. Tanpa test, pytest keluar dengan kode 5 dan target `test` gagal.
    - `tests/conftest.py`: fixture autouse yang menolak `socket.connect` dan `socket.create_connection` ke alamat jaringan (AF_INET dan AF_INET6) dengan error yang jelas (K-T12). Profil Hypothesis ditambahkan di tugas 3.10.
    - `tests/repo/test_repo_layout.py`: test smoke yang mengimpor `platypus_cd`, `platypus_cd.core`, `platypus_cd.adapters`, `platypus_cd.adapters.gitlab_ci`, `platypus_cd.adapters.helm`, `platypus_cd.adapters.argocd`, dan `platypus_cd.cli`. Impor ini membuat coverage mencatat data untuk keempat modul, sehingga `coverage report` tidak berhenti dengan "No data to report".
    - Test untuk penjaga socket: koneksi ke `127.0.0.1` dari kode Python ditolak.
    - Berkas: `tests/conftest.py`, `tests/repo/test_repo_layout.py`.
    - Test yang harus lolos: `python -m pytest` keluar 0 dengan minimal dua test terkumpul.
    - _Requirements: 1.6, 22.4, 22.8_

  - [x] 1.7 **[JARINGAN]** Pasang dependensi dan buat `constraints.txt`
    - Tujuan: versi persis semua dependensi Python dev dan CI tercatat dari versi yang benar-benar terpasang, bukan dari tebakan (K-T1).
    - Langkah:
      1. `python -m pip install -e .[dev]` di `.venv`.
      2. Persempit rentang Jinja2 dan ruamel.yaml di `pyproject.toml` ke rilis minor yang terpasang (K-T14).
      3. `python -m pip freeze --exclude-editable > constraints.txt`. Pastikan yamllint terpin di `1.38.0` sesuai K-T8; bila resolver memilih versi lain, pasang `yamllint==1.38.0` lalu ulangi freeze.
      4. Tentukan paket yang hanya terpasang di Windows (misalnya `colorama` lewat click/typer) dengan resolver pip untuk platform Windows, misalnya `python -m pip download --platform win_amd64 --python-version 3.12 --only-binary=:all: -c constraints.txt -d <folder sementara> <dependensi langsung>`. Tambahkan entri `nama==versi` untuk paket itu ke `constraints.txt` dengan versi hasil resolver tersebut. pip mengabaikan entri untuk paket yang tidak dipasang di suatu platform, sehingga entri ini aman di Ubuntu. Job `test-windows` di tugas 10.3 memverifikasinya nanti.
      5. Verifikasi dengan memasang ulang: `python -m pip install -c constraints.txt -e .[dev]` berhasil tanpa konflik.
    - Berkas: `constraints.txt`, `pyproject.toml`.
    - Test yang harus lolos: instalasi ulang di langkah 5 berhasil; `python -m pip check` tidak melaporkan masalah; setiap baris `constraints.txt` berbentuk `nama==versi` (diperiksa otomatis di tugas 10.7).
    - _Requirements: 1.1, 1.6_

  - [x] 1.8 Checkpoint kerangka repo
    - Jalankan `make lint` dan `make test`; keduanya harus keluar 0. Pastikan `coverage report` berjalan, mencantumkan berkas dari keempat modul yang diukur, dan tidak mencantumkan `platypus_cd/cli`.
    - Commit dengan `git add` per berkas (bukan `git add -A`), lalu periksa bahwa `.venv/` tidak ikut. Tanyakan kepada pengguna bila ada pertanyaan.

- [x] 2. Issue, Artifact, dan model spec dan profile
  - [x] 2.1 Implementasikan `core/issues.py`
    - Tujuan: satu struktur Issue untuk semua komponen.
    - Isi: `Level` (`error`, `warning`), `Issue` (frozen, `level`, `path`, `message`), `format_path(prefix, parts)` dengan `.key` dan `[i]` basis 0 serta escape karakter tak tercetak di key, kunci urut `(kelompok, path_natural, level, message)` dengan perbandingan indeks sebagai angka, dan fungsi penghapus duplikat lalu pengurut.
    - Berkas: `src/platypus_cd/core/issues.py`, `tests/unit/core/test_issues.py`.
    - Test yang harus lolos: unit test untuk `format_path` (`spec.secrets[0]`, `spec.env.LOG_LEVEL`, key berisi karakter kontrol), urutan `[2]` sebelum `[10]`, urutan kelompok `profile`, Environment, `spec`, Adapter, Validator_Output, serta penghapusan duplikat.
    - _Requirements: 5.1, 5.2, 5.4, 5.7_

  - [x] 2.2 Implementasikan `core/artifacts.py`
    - Tujuan: Artefak membawa tepat satu repo tujuan.
    - Isi: `Repo` (`app-repo`, `gitops-repo`) dan `Artifact` (frozen, `repo`, `path`, `content`, `adapter`). Konstruktor menolak path absolut, path dengan segmen `..`, dan isi yang tidak diakhiri tepat satu `\n` atau memuat `\r`.
    - Berkas: `src/platypus_cd/core/artifacts.py`, `tests/unit/core/test_artifacts.py`.
    - Test yang harus lolos: unit test untuk nilai `Repo` yang sama dengan nama subfolder `expected/`, serta penolakan path dan isi yang tidak sah.
    - _Requirements: 8.6, 8.9, 9.6_

  - [x] 2.3 Implementasikan `core/quantity.py`
    - Tujuan: quantity Kubernetes diperiksa dengan pola dan dibandingkan berdasarkan besaran.
    - Isi: konstanta pola quantity tanpa tanda (angka desimal, lalu satu sufiks `Ki Mi Gi Ti Pi Ei`, `n u m k M G T P E`, atau eksponen `e<n>`), yang dipakai model spec dan profile, serta `parse_quantity(s) -> Decimal` (K-16).
    - Berkas: `src/platypus_cd/core/quantity.py`, `tests/unit/core/test_quantity.py`.
    - Test yang harus lolos: unit test `500m == 0.5`, `1Ki == 1024`, `1e3 == 1k`, nol sah, nilai bertanda dan sufiks tidak dikenal ditolak pola.
    - _Requirements: 2.9, 3.4_

  - [x] 2.4 Implementasikan model `ServiceSpec` di `core/spec.py`
    - Tujuan: aturan per field spec dinyatakan satu kali di model Pydantic.
    - Isi: model dan sub-model dengan `ConfigDict(strict=True, extra="forbid")`, alias `cpuTarget` dan `deployBranch`, pola dan batas sesuai tabel ServiceSpec di design (K-13, K-15, K-16), default statis, default dinamis (`replicas.max`, `resources.*`, `ingress.host`) disimpan `None`, `overrides.helm` dan `overrides.argocd` berupa object bebas dengan key string, `propertyNames` untuk key `env` lewat `json_schema_extra`, dan `to_data(spec)` = `model_dump(by_alias=True, exclude_none=True)`.
    - Berkas: `src/platypus_cd/core/spec.py`, `tests/unit/core/test_spec_model.py`.
    - Test yang harus lolos: unit test menerima contoh spec 4.9; menolak tiap contoh pelanggaran Requirement 2 (nama, deskripsi 201 karakter, repository dengan skema atau tag, port, replica, cpuTarget, quantity, key `env`, 51 entri `env`, elemen `secrets`, host, path, field tidak dikenal termasuk `overrides.other`, tipe salah tanpa konversi, `null` eksplisit); default statis Requirement 2.18 diterapkan.
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 2.10, 2.11, 2.12, 2.13, 2.14, 2.15, 2.16, 2.18, 2.19, 2.20, 20.1_

  - [x] 2.5 Implementasikan model `Profile` di `core/profile.py`
    - Tujuan: semua nilai infra berasal dari Profile yang ketat.
    - Isi: `Profile`, `Environment`, dan `SelectedEnvironment` (`index`, `env`) dengan aturan tabel Profile di design: `git.host_url` tanpa path dan `/` akhir, `gitops.repo` tanpa `.git`, `chart_path`, `values_path`, dan `app_path` relatif tanpa segmen kosong, `.`, dan `..` (K-31, Bagian 7 poin 5), `secrets.kind` opsional dengan nilai `openbao` atau `vault`, `secrets.addr` dan `secrets.mount` opsional, `defaults.resources` memakai pola quantity, `environments` minimal satu entri, `Environment.name` label DNS-1123 panjang 1-22 (K-21), `secret_path_pattern` opsional, dan string wajib tidak kosong (K-22).
    - Berkas: `src/platypus_cd/core/profile.py`, `tests/unit/core/test_profile_model.py`.
    - Test yang harus lolos: unit test menerima contoh profile 4.9; menolak field tidak dikenal (`git.token`), tipe salah (`enforce_domain_suffix: 'false'`), `secrets.kind` lain, path dengan `//`, `.`, atau `..`, dan string kosong.
    - _Requirements: 6.1, 6.2, 6.4, 6.11, 6.13, 6.15, 6.16_

  - [x] 2.6 Implementasikan `core/contract.py`
    - Tujuan: Kontrak_Adapter tunggal dan ber-versi.
    - Isi: `CONTRACT_VERSION = "1"`, `SUPPORTED_CONTRACT_VERSIONS = {"1"}`, `Adapter` (Protocol dengan `name`, `contract_version`, `validate`, `render`, `apply` yang menerima `SelectedEnvironment` sebagai parameter ketiga), `ApplyContext`, dan `Result(changed: bool)` (K-5, K-23, K-25).
    - Berkas: `src/platypus_cd/core/contract.py`, `tests/unit/core/test_contract.py`.
    - Test yang harus lolos: unit test bahwa kelas palsu di luar `platypus_cd.core` yang memenuhi Protocol diterima pemeriksa tipe runtime.
    - _Requirements: 8.3, 8.8, 8.9, 8.10_

  - [x] 2.7 Checkpoint Issue, Artifact, dan model
    - Jalankan `make lint` dan `make test`; keduanya harus keluar 0. Commit berkas kelompok ini. Tanyakan kepada pengguna bila ada pertanyaan.

- [ ] 3. Skema_Spec dan Validator_Spec
  - [x] 3.1 Implementasikan katalog pesan `core/messages.py`
    - Tujuan: pesan Issue berbahasa Inggris disusun dari kode aturan dan parameter, tanpa menyalin nilai input (K-18).
    - Isi: satu entri per kode aturan (tipe, wajib, tidak dikenal, enum, pola, panjang, rentang, jumlah entri, aturan lintas-field, Environment tidak ada, peringatan `latest`, key overrides terlarang, Adapter gagal, versi kontrak tidak didukung, path Artefak ganda, Template gagal) dan fungsi pembentuk pesan.
    - Berkas: `src/platypus_cd/core/messages.py`, `tests/unit/core/test_messages.py`.
    - Test yang harus lolos: unit test bahwa setiap kode menghasilkan pesan tidak kosong, pesan `port` menyebut rentang 1 sampai 65535, pesan `latest` menyebut `latest`, dan fungsi pembentuk tidak menerima nilai input sebagai parameter.
    - _Requirements: 5.5, 5.8, 20.4_

  - [x] 3.2 Implementasikan `core/schema.py`
    - Tujuan: Skema_Spec dihasilkan di memori dari model.
    - Isi: `spec_json_schema()` dengan generator kustom yang menambahkan `$schema` draft 2020-12 dan `$id` konstanta serta tidak menulis `default: null` untuk default dinamis (K-12, K-28); `spec_json_schema_bytes()` dengan `json.dumps(..., indent=2, sort_keys=True, ensure_ascii=False) + "\n"` dalam UTF-8; validator `Draft202012Validator` ter-cache.
    - Berkas: `src/platypus_cd/core/schema.py`, `tests/unit/core/test_schema.py`.
    - Test yang harus lolos: unit test bahwa skema valid terhadap meta-schema draft 2020-12; `additionalProperties: false` ada di root, `image`, `replicas`, `resources`, `resources.requests`, `resources.limits`, `ingress`, `probes`, `ci`, `ci.test`, dan `overrides`; `overrides.helm` dan `overrides.argocd` menerima key bersarang apa pun; tidak ada default `resources`; dua kali generate menghasilkan bytes yang sama.
    - _Requirements: 7.1, 7.6, 7.7, 7.9_

  - [x] 3.3 Implementasikan `cli/write_schema.py`, commit `schemas/service-v1.json`, dan siapkan pencatat laporan sesi
    - Tujuan: target `make schema` menulis Skema_Spec, dan selisih berkas yang di-commit menggagalkan test.
    - `cli/write_schema.py` menulis bytes dari `core.spec_json_schema_bytes()` dengan `write_bytes`, tanpa redirect shell.
    - Jalankan `make schema` untuk membuat `schemas/service-v1.json`.
    - `tests/session_report.py`: kunci `pytest.StashKey` dan fungsi pencatat untuk tiga data laporan sesi, yaitu hasil perbandingan Skema_Spec, hasil `helm lint` values bawaan chart (dipakai tugas 6.1), dan durasi per Kasus_Positif (dipakai tugas 9.7). Hook pembaca laporan dibuat di tugas 10.1 (K-42).
    - `tests/unit/core/test_schema_file.py`: membandingkan berkas yang di-commit dengan `spec_json_schema_bytes()` byte demi byte, pesan kegagalan menyebut `schemas/service-v1.json`, dan mencatat hasilnya lewat `tests/session_report.py`.
    - Berkas: `src/platypus_cd/cli/write_schema.py`, `schemas/service-v1.json`, `tests/session_report.py`, `tests/unit/core/test_schema_file.py`.
    - Test yang harus lolos: `test_schema_file.py` lolos; mengubah satu byte berkas membuat test gagal dengan pesan yang menyebut `schemas/service-v1.json`.
    - _Requirements: 1.14, 7.1, 7.2, 22.7_

  - [x] 3.4 Buat `core/resolve.py` dengan fungsi pola
    - Tujuan: Validator_Spec butuh pemeriksaan Placeholder_Pola dan hasil `namespace_pattern`. Fungsi resolve lain ditambahkan di tugas 4.1.
    - Isi: `substitute(pattern, service, env)` dan `unknown_placeholders(pattern)`.
    - Berkas: `src/platypus_cd/core/resolve.py`, `tests/unit/core/test_resolve.py`.
    - Test yang harus lolos: unit test `helm-values/{service}/{env}.yaml` menjadi `helm-values/payment-api/staging.yaml`, `{service}-{env}` menjadi `payment-api-staging`, dan `{team}` terdeteksi sebagai penanda tidak dikenal.
    - _Requirements: 6.6, 6.14_

  - [x] 3.5 Implementasikan tahap 1 dan 2 Validator_Spec (Profile dan Environment)
    - Tujuan: Issue Profile berawalan `profile.` dan pemilihan Environment.
    - Isi di `core/spec_validation.py`: validasi model `Profile`, pemetaan error Pydantic dari `loc` dan `type` ke Issue lewat `messages.py` (teks error Pydantic tidak pernah dipakai), Placeholder_Pola yang tidak dikenal per field, nama Environment unik, lalu pencarian Environment dengan satu Issue di `profile.environments` yang pesannya memuat nama yang diminta dan semua nama yang ada.
    - Berkas: `src/platypus_cd/core/spec_validation.py`, `tests/unit/core/test_validation_profile.py`.
    - Test yang harus lolos: unit test path `profile.git.token`, `profile.registry.host` (field hilang), `profile.secrets.kind`, `profile.environments[0].namespace_pattern`; Environment tidak ada menghasilkan satu Issue dengan semua nama.
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.11, 6.12, 6.13, 6.14, 6.15, 6.16_

  - [x] 3.6 Implementasikan tahap 3 Validator_Spec (struktural)
    - Tujuan: hasil jsonschema dan Pydantic digabung menjadi satu Issue per path.
    - Isi: `iter_errors` dari validator Skema_Spec, validasi model `ServiceSpec`, normalisasi ke `(path, kode_aturan)`, prioritas tipe, lalu wajib atau tidak dikenal, lalu enum, pola, dan panjang atau rentang (K-14), pemetaan khusus `required`, `additionalProperties`, dan `propertyNames`. Pesan hanya dari `messages.py`; teks jsonschema dan Pydantic tidak pernah dipakai.
    - Berkas: `src/platypus_cd/core/spec_validation.py`, `tests/unit/core/test_validation_structural.py`.
    - Test yang harus lolos: unit test satu Issue per path walau jsonschema dan Pydantic sama-sama melapor; path `spec.replicas.maximum`, `spec.env.log_level`, `spec.secrets[0]`, `spec.image.repository` saat `image` tidak ada; `secrets` berupa map menghasilkan Issue di `spec.secrets` tanpa nilai apa pun di pesan.
    - _Requirements: 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 2.10, 2.11, 2.12, 2.13, 2.14, 2.15, 2.19, 2.20, 5.3, 7.3, 7.8, 20.2, 20.3, 20.4_

  - [x] 3.7 Implementasikan tahap 4 Validator_Spec (peringatan `latest`)
    - Tujuan: tag `latest` lolos dengan peringatan.
    - Isi: satu Issue `warning` di `spec.image.tag` bila tag tidak diisi atau sama persis dengan `latest`, selama `image` berupa mapping dan `tag` berupa string atau tidak diisi, walau ada Issue `error` lain (K-20).
    - Berkas: `src/platypus_cd/core/spec_validation.py`, `tests/unit/core/test_validation_warnings.py`.
    - Test yang harus lolos: unit test untuk tag tidak diisi, `latest`, `Latest` (tanpa warning), dan tag lain.
    - _Requirements: 4.1, 4.2, 4.3, 4.4_

  - [x] 3.8 Implementasikan tahap 5 Validator_Spec (lintas-field)
    - Tujuan: kombinasi field yang tidak masuk akal ditolak sebelum render.
    - Isi: `replicas.max` dinamis sama dengan `min`; `max >= min`; `limits >= requests` per field setelah default per field dari `Profile.defaults.resources` dengan path `spec.resources.limits.<field>` dan pesan yang menyebut asal Profile (K-17); nama ganda `secrets` di `spec.secrets` satu kali; bentrok `secrets` dengan `env` di `spec.secrets[i]`; `ingress.host` wajib saat `enabled`; akhiran `domain_suffix` pada batas label selama host diisi (K-19); key level atas terlarang di overrides; hasil `namespace_pattern` harus label DNS-1123 paling panjang 63. Aturan dilewati bila field terkait sudah gagal di tahap 3 atau bila tahap 1 dan 2 gagal untuk aturan yang butuh Profile.
    - Berkas: `src/platypus_cd/core/spec_validation.py`, `tests/unit/core/test_validation_cross_field.py`.
    - Test yang harus lolos: unit test tiap aturan Requirement 3, termasuk `pay.example.com` dan `example.com` diterima serta `badexample.com` ditolak, `500m` sama dengan `0.5`, dan nama ganda tiga kali menghasilkan satu Issue.
    - _Requirements: 2.18, 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9, 3.10, 3.11, 3.12, 3.13_

  - [x] 3.9 Implementasikan `engine.check` dan API publik Core
    - Tujuan: satu titik masuk untuk validasi yang juga menjalankan `validate` setiap Adapter.
    - Isi di `core/engine.py`: `CheckResult`, `check(spec_data, profile_data, environment, adapters)` yang menjalankan lima tahap Validator_Spec, lalu `validate` setiap Adapter bila tidak ada Issue `error`; Adapter dengan `contract_version` di luar `SUPPORTED_CONTRACT_VERSIONS` menghasilkan Issue `adapter.<name>` tanpa dipanggil; exception dari `validate` menjadi satu Issue `adapter.<name>` yang menyebut name, operasi `validate`, dan nama kelas exception, tanpa teks exception; Issue diurutkan dengan kunci dari tugas 2.1. `core/__init__.py` mengekspor `check`, `evaluate` (dibuat di tugas 5.1), dan `spec_json_schema`.
    - Berkas: `src/platypus_cd/core/engine.py`, `src/platypus_cd/core/__init__.py`, `tests/unit/core/test_engine_check.py`.
    - Test yang harus lolos: unit test dengan Adapter palsu: versi kontrak `"2"` ditolak, exception di `validate` tidak diteruskan, contoh 4.9 tanpa Issue `error`, input tanpa pelanggaran dan tag eksplisit menghasilkan daftar kosong.
    - _Requirements: 5.3, 5.6, 5.7, 8.1, 8.5, 8.7_

  - [x] 3.10 Tulis generator Hypothesis dan profil `ci`
    - Tujuan: generator bersama untuk semua property test.
    - `tests/strategies.py`: `valid_inputs()`, `spec_mutations()`, `profile_mutations()` (setiap mutasi melanggar tepat satu aturan dan mencatat path yang diharapkan), `tricky_str()`, dan `canary()` sesuai bagian Generator utama di design.
    - `tests/conftest.py`: profil Hypothesis `ci` dengan `max_examples` minimal 100, `derandomize=True`, `deadline=None`, dimuat secara bawaan.
    - Berkas: `tests/strategies.py`, `tests/conftest.py`, `tests/unit/test_strategies.py`.
    - Test yang harus lolos: unit test bahwa contoh dari `valid_inputs()` lolos model `ServiceSpec` dan `Profile`, dan setiap mutasi menghasilkan path yang tercatat.
    - _Requirements: 5.3, 20.6_

  - [x]* 3.11 Tulis property test untuk input valid
    - **Property 1: Input valid tidak menghasilkan error**
    - **Validates: Requirements 2.1, 4.4, 5.6, 6.1, 6.2**
    - Berkas: `tests/property/test_p01_valid_inputs.py`

  - [x]* 3.12 Tulis property test untuk satu pelanggaran field spec
    - **Property 2: Satu pelanggaran field spec menghasilkan tepat satu error di path-nya**
    - **Validates: Requirements 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 2.10, 2.11, 2.12, 2.13, 2.14, 2.15, 2.19, 2.20, 7.8, 20.1**
    - Berkas: `tests/property/test_p02_spec_mutation.py`

  - [x]* 3.13 Tulis property test untuk pelanggaran independen
    - **Property 4: Pelanggaran independen dilaporkan bersama**
    - **Validates: Requirements 5.2, 5.3**
    - Berkas: `tests/property/test_p04_independent_violations.py`

  - [x]* 3.14 Tulis property test untuk bentuk Issue
    - **Property 5: Setiap Issue berbentuk sah**
    - **Validates: Requirements 5.1, 5.5**
    - Berkas: `tests/property/test_p05_issue_shape.py`

  - [x]* 3.15 Tulis property test untuk konsistensi model dan Skema_Spec
    - **Property 6: Model dan Skema_Spec konsisten**
    - **Validates: Requirements 7.4, 7.5**
    - Berkas: `tests/property/test_p06_model_schema.py`

  - [x]* 3.16 Tulis property test untuk isi overrides
    - **Property 7: Isi overrides bebas kecuali key terlarang**
    - **Validates: Requirements 2.16, 3.10, 3.11, 3.12, 7.9**
    - Berkas: `tests/property/test_p07_overrides.py`

  - [x]* 3.17 Tulis property test untuk perbandingan quantity
    - **Property 9: Perbandingan quantity berdasarkan besaran**
    - **Validates: Requirements 3.2, 3.3, 3.4**
    - Berkas: `tests/property/test_p09_quantity.py`

  - [x]* 3.18 Tulis property test untuk nama secret ganda dan bentrok
    - **Property 10: Nama secret ganda dan bentrok dengan env**
    - **Validates: Requirements 3.5, 3.6**
    - Berkas: `tests/property/test_p10_secret_names.py`

  - [x]* 3.19 Tulis property test untuk host ingress dan akhiran domain
    - **Property 11: Host ingress dan akhiran domain**
    - **Validates: Requirements 3.7, 3.8, 3.9**
    - Berkas: `tests/property/test_p11_ingress_host.py`

  - [x]* 3.20 Tulis property test untuk peringatan tag
    - **Property 12: Peringatan tag `latest`**
    - **Validates: Requirements 4.1, 4.2, 4.3**
    - Berkas: `tests/property/test_p12_latest_warning.py`

  - [x]* 3.21 Tulis property test untuk round-trip ServiceSpec
    - **Property 14: Round-trip ServiceSpec**
    - **Validates: Requirements 2.17**
    - Berkas: `tests/property/test_p14_roundtrip.py`

  - [x]* 3.22 Tulis property test untuk Environment yang tidak ada
    - **Property 15: Environment yang tidak ada**
    - **Validates: Requirements 6.3**
    - Berkas: `tests/property/test_p15_missing_environment.py`

  - [-] 3.23 Checkpoint Skema_Spec dan Validator_Spec
    - Jalankan `make lint` dan `make test`; keduanya harus keluar 0, termasuk selisih Skema_Spec dan cakupan 80%. Commit berkas kelompok ini, termasuk `schemas/service-v1.json`. Tanyakan kepada pengguna bila ada pertanyaan.

- [ ] 4. Resolve, Renderer, dan deep merge
  - [ ] 4.1 Lengkapi `core/resolve.py`
    - Tujuan: fungsi murni bersama untuk ketiga Adapter.
    - Isi: `image_address(repository, registry_host)` (segmen pertama host bila memuat `.` atau `:` atau sama dengan `localhost`), `effective_resources(spec, profile)` per field, `values_path`, `app_path`, `value_file_ref(values_path, chart_path)` sebagai fungsi murni per segmen tanpa `os` dan tanpa `posixpath.relpath` (pecah dengan `split("/")`, hitung prefiks sama, `..` sebanyak sisa segmen chart, hasil kosong menjadi `.`), dan `gitops_repo_url(profile)`.
    - Berkas: `src/platypus_cd/core/resolve.py`, `tests/unit/core/test_resolve.py`.
    - Test yang harus lolos: unit test empat baris tabel `value_file_ref` di design dibandingkan juga dengan `posixpath.relpath` sebagai oracle; `team/payment-api` menjadi `registry.example.com/team/payment-api`; `registry:5000/app` dan `localhost/app` dipakai apa adanya; default resources per field; `gitops_repo_url` contoh 4.9 menjadi `https://git.example.com/group/infra.git`.
    - _Requirements: 6.6, 6.7, 6.8, 6.9, 6.10, 10.2, 11.1, 11.5, 11.7, 12.10, 12.12_

  - [ ] 4.2 Implementasikan `core/yamlio.py`
    - Tujuan: gaya skalar YAML dipilih sehingga nilai tetap string di YAML 1.2 dan YAML 1.1.
    - Isi: `scalar_style(s)` dengan aturan plain, single-quoted, atau double-quoted dari design, berdasarkan load ulang `k: <s>` dan `- <s>` dengan aturan YAML 1.2 dan YAML 1.1; fungsi pembentuk objek ruamel.yaml dengan `indent(mapping=2, sequence=4, offset=2)`, `width` besar, `allow_unicode=True`, tanpa `---`.
    - Berkas: `src/platypus_cd/core/yamlio.py`, `tests/unit/core/test_yamlio.py`.
    - Test yang harus lolos: unit test `yes`, `on`, `08`, `0x1F`, `1e3`, `null`, `~`, `2024-01-01`, `a: b`, `a #b`, `- x`, kutip, baris baru, tab, string kosong, dan Unicode tetap string yang sama setelah load YAML 1.2 dan YAML 1.1; `git clone ...` dan `git diff --quiet || git commit -am '...'` bergaya plain.
    - _Requirements: 9.9, 9.5_

  - [ ] 4.3 Implementasikan `core/merge.py`
    - Tujuan: deep merge overrides yang mudah diprediksi (K-2, K-30).
    - Isi: `deep_merge(base, override)`: map digabung rekursif, nilai lain termasuk list dan `null` menggantikan nilai dasar, key baru ditambahkan di akhir map pada levelnya dalam urutan override.
    - Berkas: `src/platypus_cd/core/merge.py`, `tests/unit/core/test_merge.py`.
    - Test yang harus lolos: unit test map bersarang, list menggantikan, `null` menggantikan, urutan key baru, input tidak dimutasi.
    - _Requirements: 10.16, 11.11_

  - [ ] 4.4 Implementasikan Renderer `core/render.py`
    - Tujuan: Template ber-versi menjadi teks Artefak yang deterministik dan aman dari injeksi.
    - Isi: `Template` (`adapter`, `version`, `source`, `constants`), `TemplateRenderError`, dan `render_yaml(template, context, overrides, merge_at)` dengan `ImmutableSandboxedEnvironment`, `StrictUndefined`, `autoescape=False`, `trim_blocks`, `lstrip_blocks`, `finalize=yaml_scalar` (hanya `str`, `int`, `bool`), load ruamel.yaml round-trip, `deep_merge` di `merge_at` dengan string override yang tidak aman sebagai plain dibungkus kutip, dump, lalu header `# Dihasilkan oleh template <adapter>@<version>. Ubah lewat spec, bukan manual.` Hasil diakhiri tepat satu `\n` dan hanya memakai LF.
    - Berkas: `src/platypus_cd/core/render.py`, `tests/unit/core/test_render.py`.
    - Test yang harus lolos: unit test variabel tidak ada dan operasi yang ditolak sandbox menjadi `TemplateRenderError`; tipe `float`, `list`, dan `None` di `{{ }}` ditolak; nilai `{{ 7*7 }}` di context tetap literal; header memakai `adapter` dan `version` dari objek `Template`; overrides digabung di `()` dan `("spec",)`; baris kosong antar job dipertahankan.
    - _Requirements: 9.1, 9.2, 9.5, 9.6, 9.7, 9.8, 9.11_

  - [ ] 4.5 Checkpoint resolve, Renderer, dan deep merge
    - Jalankan `make lint` dan `make test`; keduanya harus keluar 0. Commit berkas kelompok ini. Tanyakan kepada pengguna bila ada pertanyaan.

- [ ] 5. Tiga Adapter (gitlab-ci, helm, argocd)
  - [ ] 5.1 Implementasikan `engine.evaluate`
    - Tujuan: render semua Adapter dengan laporan lengkap dan tanpa Artefak bila ada error (K-26, K-27).
    - Isi di `core/engine.py`: `EngineResult`; `evaluate` menjalankan `check`, berhenti tanpa render bila ada Issue `error`, memanggil `render` setiap Adapter dalam `try` (`TemplateRenderError` menjadi satu Issue yang menyebut `<name>@<versi>`, exception lain menjadi satu Issue yang menyebut name, operasi `render`, dan nama kelas exception), menolak `(repo, path)` ganda dengan Issue untuk Adapter kedua, membuang semua Artefak bila ada error, dan mengurutkan Artefak dengan `(repo, path)`. `apply` tidak pernah dipanggil.
    - Berkas: `src/platypus_cd/core/engine.py`, `tests/unit/core/test_engine_evaluate.py`.
    - Test yang harus lolos: unit test dengan Adapter palsu: Adapter yang gagal tidak menghentikan Adapter berikutnya, path ganda ditolak, urutan Artefak tidak bergantung urutan daftar, `apply` tidak dipanggil, Adapter yang didefinisikan di modul test diterima tanpa perubahan `core/`.
    - _Requirements: 6.5, 8.1, 8.2, 8.5, 8.6, 8.7, 9.11_

  - [ ]* 5.2 Tulis property test untuk pelanggaran Profile
    - **Property 3: Satu pelanggaran Profile menghasilkan tepat satu error dan mencegah render**
    - **Validates: Requirements 6.4, 6.5, 6.11, 6.12, 6.13, 6.14, 6.15**
    - Berkas: `tests/property/test_p03_profile_mutation.py`

  - [ ]* 5.3 Tulis property test untuk exception Adapter
    - **Property 29: Exception Adapter terisolasi**
    - **Validates: Requirements 8.7**
    - Berkas: `tests/property/test_p29_adapter_exception.py`

  - [ ] 5.4 **[JARINGAN]** Verifikasi path executor di image kaniko
    - Tujuan: memastikan `/kaniko/executor` ada di `ghcr.io/osscontainertools/kaniko:v1.29.2-debug`, sesuai asumsi K-T17, sebelum Template ditulis.
    - Cara: periksa manifest dan layer image dari registry (misalnya `docker pull` lalu `docker run --rm --entrypoint ls ghcr.io/osscontainertools/kaniko:v1.29.2-debug -l /kaniko/executor`, atau alat inspeksi registry yang setara). Tidak ada berkas repo yang diubah.
    - Bila path berbeda atau tidak bisa diverifikasi, hentikan pekerjaan dan tanyakan kepada pengguna.
    - Berkas: tidak ada.
    - Test yang harus lolos: hasil verifikasi dilaporkan kepada pengguna.
    - _Requirements: 12.8, 12.17_

  - [ ] 5.5 Tulis Template `gitlab-ci@1.0.0`
    - Tujuan: Template dan konstantanya menjadi satu versi.
    - Isi `adapters/gitlab_ci/template.py`: `TEMPLATE` dengan `adapter="gitlab-ci"`, `version="1.0.0"`, konstanta `kaniko_image = "ghcr.io/osscontainertools/kaniko:v1.29.2-debug"`, `alpine_image = "alpine:3.24"`, `apk_packages = "git yq-go"`, dan sumber Jinja2 yang menghasilkan bentuk `.gitlab-ci.yml` kasus `full` di design: job `test` bersyarat, `build` dengan `entrypoint: ['']` dan perintah kaniko dalam satu ekspresi, `update-gitops` dengan `before_script` apk, lalu `script` berurutan clone `--branch`, `cd gitops`, `yq`, dua `git config`, commit bersyarat, dan `git push origin <gitops.branch>`. Setiap `{{ ... }}` menghasilkan satu skalar utuh dan entri gabungan disusun dengan `~`.
    - Berkas: `src/platypus_cd/adapters/gitlab_ci/template.py`.
    - Test yang harus lolos: test Adapter di tugas 5.6 dan test aturan Template di tugas 5.20.
    - _Requirements: 12.3, 12.11, 12.16, 12.17, 12.19_

  - [ ] 5.6 Implementasikan `GitLabCIAdapter`
    - Tujuan: Adapter `gitlab-ci` menghasilkan satu `.gitlab-ci.yml` untuk Repo_Aplikasi.
    - Isi `adapters/gitlab_ci/__init__.py`: `name = "gitlab-ci"`, `contract_version = "1"`, `validate` memeriksa `git.host_url`, `gitops.repo`, `gitops.branch`, dan `gitops.values_path` dengan path `profile.*`, `render` menyusun context dari `resolve` (alamat image, `values_path`, alamat clone bertoken `oauth2:${GITOPS_TOKEN}@` setelah skema), dan `apply` no-op yang mengembalikan `Result(changed=False)`.
    - Berkas: `src/platypus_cd/adapters/gitlab_ci/__init__.py`, `tests/unit/adapters/test_gitlab_ci.py`.
    - Test yang harus lolos: unit test contoh spec dan profile 4.9 menghasilkan teks yang sama persis dengan blok `.gitlab-ci.yml` kasus `full` di design; `ci.test.command` kosong menghilangkan job `test` dan entri `test` di `stages`; `validate` pada Profile tanpa validasi melaporkan field yang kurang; `GITOPS_TOKEN` hanya muncul sebagai `${GITOPS_TOKEN}`.
    - _Requirements: 8.4, 8.10, 12.1, 12.2, 12.3, 12.4, 12.5, 12.6, 12.7, 12.8, 12.9, 12.10, 12.11, 12.12, 12.13, 12.15, 12.16, 12.17, 12.18, 12.19_

  - [ ]* 5.7 Tulis property test untuk proyeksi `.gitlab-ci.yml`
    - **Property 25: Proyeksi `.gitlab-ci.yml`**
    - **Validates: Requirements 12.1, 12.3, 12.4, 12.5, 12.6, 12.7, 12.8, 12.9, 12.11, 12.13, 12.16, 12.19**
    - Berkas: `tests/property/test_p25_gitlab_ci.py`

  - [ ]* 5.8 Tulis property test untuk nilai infra yang tidak di-hardcode
    - **Property 27: Tanpa nilai infra yang di-hardcode**
    - **Validates: Requirements 12.14**
    - Berkas: `tests/property/test_p27_no_hardcode.py`

  - [ ] 5.9 Tulis Template `helm@1.0.0`
    - Tujuan: bentuk Helm values tetap sesuai K-1.
    - Isi `adapters/helm/template.py`: `TEMPLATE` dengan `adapter="helm"`, `version="1.0.0"`, sumber Jinja2 dengan kunci level atas berurutan `nameOverride`, `image`, `containerPort`, `replicaCount`, `autoscaling` (selalu empat kunci), `resources`, `env` (list, `[]` bila kosong), `secrets` (hanya bila `spec.secrets` tidak kosong, berisi `provider`, `path`, `keys`), `ingress` (`enabled`, `className`, `tls`, `path`, dan `host` hanya bila diisi), `probes`.
    - Berkas: `src/platypus_cd/adapters/helm/template.py`.
    - Test yang harus lolos: test Adapter di tugas 5.10 dan test aturan Template di tugas 5.20.
    - _Requirements: 10.3, 10.17_

  - [ ] 5.10 Implementasikan `HelmAdapter`
    - Tujuan: Adapter `helm` menghasilkan satu Helm values untuk Repo_GitOps.
    - Isi `adapters/helm/__init__.py`: `name = "helm"`, `validate` mewajibkan `profile.secrets.kind` dan `profile.environments[<i>].secret_path_pattern` hanya bila `spec.secrets` tidak kosong (K-22), `render` dengan `overrides=spec.overrides.helm` dan `merge_at=()` serta path dari `resolve.values_path`, dan `apply` no-op.
    - Berkas: `src/platypus_cd/adapters/helm/__init__.py`, `tests/unit/adapters/test_helm.py`.
    - Test yang harus lolos: unit test contoh 4.9 menghasilkan Helm values 4.9 dengan header `helm@1.0.0`; `max == min` menghasilkan `autoscaling.enabled: false`; tanpa `secrets` tidak ada blok `secrets`; `secrets` terisi tanpa `secrets.kind` menghasilkan Issue `profile.secrets.kind`; nilai `env` seperti `true` dan `08` tetap string; overrides bersarang dan list digabung sesuai K-2.
    - _Requirements: 8.4, 8.10, 9.4, 9.9, 9.10, 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 10.9, 10.10, 10.11, 10.12, 10.13, 10.14, 10.15, 10.16, 10.17, 10.18, 20.5_

  - [ ]* 5.11 Tulis property test untuk replica dan autoscaling
    - **Property 8: Replica dan autoscaling**
    - **Validates: Requirements 3.1, 3.13, 10.9, 10.10**
    - Berkas: `tests/property/test_p08_replicas.py`

  - [ ]* 5.12 Tulis property test untuk proyeksi Helm values
    - **Property 20: Proyeksi Helm values**
    - **Validates: Requirements 9.4, 9.10, 10.1, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 10.11, 10.12, 10.13, 10.14, 10.15, 10.17, 20.5**
    - Berkas: `tests/property/test_p20_helm_values.py`

  - [ ]* 5.13 Tulis property test untuk nilai `env`
    - **Property 21: Nilai env tetap string**
    - **Validates: Requirements 9.9, 10.11**
    - Berkas: `tests/property/test_p21_env_strings.py`

  - [ ] 5.14 Tulis Template `argocd@1.0.0`
    - Tujuan: manifest Argo `Application` dengan konvensi yang sama untuk semua service.
    - Isi `adapters/argocd/template.py`: `TEMPLATE` dengan `adapter="argocd"`, `version="1.0.0"`, sumber Jinja2 untuk `apiVersion: argoproj.io/v1alpha1`, `kind: Application`, `metadata` (`name` `{service}-{env}`, `namespace`, label `app.kubernetes.io/managed-by: platypus` saja), `spec.project`, `spec.source` (`repoURL`, `targetRevision`, `path`, `helm.valueFiles` satu entri), `spec.destination`, dan `spec.syncPolicy` (`automated.prune: true`, `automated.selfHeal: true`, `syncOptions: [CreateNamespace=true]`).
    - Berkas: `src/platypus_cd/adapters/argocd/template.py`.
    - Test yang harus lolos: test Adapter di tugas 5.15 dan test aturan Template di tugas 5.20.
    - _Requirements: 11.2, 11.3, 11.10, 11.12_

  - [ ] 5.15 Implementasikan `ArgoCDAdapter`
    - Tujuan: Adapter `argocd` menghasilkan satu Argo `Application` untuk Repo_GitOps.
    - Isi `adapters/argocd/__init__.py`: `name = "argocd"`, `render` dengan path `resolve.app_path`, `repoURL` dari `resolve.gitops_repo_url`, `valueFiles` dari `resolve.value_file_ref`, namespace tujuan dari `namespace_pattern`, overrides `spec.overrides.argocd` di `merge_at=("spec",)`, dan `apply` no-op.
    - Berkas: `src/platypus_cd/adapters/argocd/__init__.py`, `tests/unit/adapters/test_argocd.py`.
    - Test yang harus lolos: unit test contoh 4.9 menghasilkan `argocd/payment-api-staging.yaml` dengan header `argocd@1.0.0`, `metadata.name: payment-api-staging`, dan `valueFiles` `../../helm-values/payment-api/staging.yaml`; overrides `syncPolicy` diterima; `apiVersion`, `kind`, dan `metadata` tidak berubah oleh overrides.
    - _Requirements: 8.4, 8.6, 8.10, 11.1, 11.2, 11.3, 11.4, 11.5, 11.6, 11.7, 11.8, 11.9, 11.10, 11.11, 11.12_

  - [ ]* 5.16 Tulis property test untuk proyeksi Argo Application
    - **Property 23: Proyeksi Argo Application**
    - **Validates: Requirements 8.6, 11.2, 11.3, 11.4, 11.5, 11.6, 11.8, 11.10**
    - Berkas: `tests/property/test_p23_argocd.py`

  - [ ]* 5.17 Tulis property test untuk referensi `valueFiles`
    - **Property 24: Referensi valueFiles kembali ke path Helm values**
    - **Validates: Requirements 11.7**
    - Berkas: `tests/property/test_p24_value_files.py`

  - [ ]* 5.18 Tulis property test untuk deep merge overrides
    - **Property 22: Deep merge overrides**
    - **Validates: Requirements 10.16, 11.11**
    - Berkas: `tests/property/test_p22_deep_merge.py`

  - [ ] 5.19 Implementasikan `builtin_adapters()`
    - Tujuan: registrasi Adapter berupa tuple eksplisit; Core menerima daftar Adapter sebagai argumen (K-T10).
    - Isi `adapters/__init__.py`: `builtin_adapters()` mengembalikan `GitLabCIAdapter`, `HelmAdapter`, dan `ArgoCDAdapter`.
    - Berkas: `src/platypus_cd/adapters/__init__.py`, `tests/unit/adapters/test_registry.py`.
    - Test yang harus lolos: unit test `evaluate` contoh 4.9 dengan `builtin_adapters()` menghasilkan tepat tiga Artefak (satu `app-repo`, dua `gitops-repo`) dengan nama Adapter `gitlab-ci`, `helm`, dan `argocd`.
    - _Requirements: 8.4, 8.5, 16.1_

  - [ ] 5.20 Tulis test aturan dan sidik jari Template
    - Tujuan: setiap perubahan Template atau konstantanya menaikkan versi (K-6), dan setiap `{{ ... }}` menghasilkan satu skalar utuh.
    - Isi: test statis bahwa setiap `{{ ... }}` di ketiga Template berada setelah `key: ` atau `- ` dan diakhiri akhir baris; tabel sha256 sumber dan konstanta per `<adapter>@<versi>` (`gitlab-ci@1.0.0`, `helm@1.0.0`, `argocd@1.0.0`) yang membuat test gagal bila isi berubah tanpa versi baru; konstanta `gitlab-ci@1.0.0` sama dengan nilai K-T17 dan K-T18.
    - Berkas: `tests/unit/adapters/test_templates.py`.
    - Test yang harus lolos: test ini lolos; mengubah satu karakter Template tanpa menaikkan versi membuatnya gagal.
    - _Requirements: 9.7, 9.8, 12.17_

  - [ ] 5.21 Tulis test AST kemurnian Core
    - Tujuan: Core tidak melakukan I/O dan tidak bergantung pada Adapter atau CLI.
    - Isi: test yang mem-parse semua berkas `src/platypus_cd/core/*.py` dan gagal bila ada impor `os`, `subprocess`, `socket`, `pathlib`, `shutil`, `io`, `platypus_cd.adapters`, atau `platypus_cd.cli`, atau pemakaian `posixpath.relpath` dan `posixpath.abspath`.
    - Berkas: `tests/unit/core/test_purity_ast.py`.
    - Test yang harus lolos: test ini lolos.
    - _Requirements: 8.2_

  - [ ] 5.22 Tulis property test Core tanpa I/O (wajib)
    - **Property 28: Core tanpa I/O**
    - **Validates: Requirements 8.2**
    - Penjaga pada `builtins.open`, `socket.socket`, dan `subprocess.Popen` dipasang selama `check` dan `evaluate`; Adapter pengintai memastikan `apply` tidak dipanggil.
    - Berkas: `tests/property/test_p28_core_no_io.py`

  - [ ] 5.23 Tulis property test determinisme (wajib)
    - **Property 17: Determinisme**
    - **Validates: Requirements 5.4, 7.7, 9.5**
    - Berkas: `tests/property/test_p17_determinism.py`

  - [ ] 5.24 Tulis property test sintaks template sebagai literal (wajib)
    - **Property 18: Sintaks template di nilai tetap literal**
    - **Validates: Requirements 9.2, 9.3**
    - Berkas: `tests/property/test_p18_template_literal.py`

  - [ ]* 5.25 Tulis property test untuk field opsional dan default
    - **Property 13: Field opsional yang tidak diisi sama dengan nilai default**
    - **Validates: Requirements 2.18, 6.7, 6.8**
    - Berkas: `tests/property/test_p13_defaults.py`

  - [ ]* 5.26 Tulis property test untuk substitusi pola dan alamat image
    - **Property 16: Substitusi pola dan alamat image**
    - **Validates: Requirements 6.6, 6.9, 6.10, 10.2, 11.1, 11.9**
    - Berkas: `tests/property/test_p16_substitution.py`

  - [ ]* 5.27 Tulis property test untuk header versi Template
    - **Property 19: Header versi Template**
    - **Validates: Requirements 9.7, 11.12, 12.2**
    - Berkas: `tests/property/test_p19_header.py`

  - [ ]* 5.28 Tulis property test untuk konsistensi antar Artefak
    - **Property 26: Konsistensi antar Artefak**
    - **Validates: Requirements 12.10, 12.12, 12.18**
    - Berkas: `tests/property/test_p26_cross_artifact.py`

  - [ ] 5.29 Checkpoint tiga Adapter
    - Jalankan `make lint` dan `make test`; keduanya harus keluar 0, termasuk Property 17, 18, dan 28. Commit berkas kelompok ini. Tanyakan kepada pengguna bila ada pertanyaan.

- [ ] 6. Chart referensi `charts/generic-service`
  - [ ] 6.1 Tulis `Chart.yaml`, `values.yaml`, dan `_helpers.tpl`, serta kerangka test chart
    - Tujuan: chart dasar yang lolos `helm lint --strict --kube-version 1.36.1` dengan values bawaan.
    - `Chart.yaml`: `apiVersion: v2`, `name: generic-service`, `version: 0.1.0`, `type: application`.
    - `values.yaml`: nilai netral sesuai tabel Chart_Referensi di design, tanpa blok `secrets`.
    - `templates/_helpers.tpl`: `generic-service.name` dari `nameOverride` atau nama chart, dipotong 63 karakter, serta label `app.kubernetes.io/name` dan `app.kubernetes.io/instance`.
    - `tests/chart/test_chart.py` (marker `external_tools`): helper yang menjalankan `helm` dengan `HELM_CACHE_HOME`, `HELM_CONFIG_HOME`, dan `HELM_DATA_HOME` di folder sementara dan gagal dengan pesan yang menyebut `helm` bila program tidak ada; test `helm lint --strict --kube-version 1.36.1` untuk values bawaan yang mencatat hasilnya lewat `tests/session_report.py` (K-42).
    - Berkas: `charts/generic-service/Chart.yaml`, `charts/generic-service/values.yaml`, `charts/generic-service/templates/_helpers.tpl`, `tests/chart/test_chart.py`.
    - Test yang harus lolos: test lint values bawaan lolos.
    - _Requirements: 13.1, 13.9, 22.5, 22.9_

  - [ ] 6.2 Tulis `templates/deployment.yaml`
    - Tujuan: tepat satu Deployment `apps/v1` sesuai kontrak values.
    - Isi: `replicas` dari `replicaCount` hanya bila autoscaling nonaktif, image `<image.repository>:<image.tag>`, port bernama `http` dari `containerPort`, `env`, `resources`, readiness dan liveness `httpGet` ke `probes.path` dan port `http`.
    - Berkas: `charts/generic-service/templates/deployment.yaml`, `tests/chart/test_chart.py`.
    - Test yang harus lolos: test `helm template --kube-version 1.36.1` memeriksa image, port, env, resources, probe, dan `replicas` saat autoscaling nonaktif maupun aktif.
    - _Requirements: 13.3, 13.7, 13.8_

  - [ ] 6.3 Tulis `templates/service.yaml`
    - Tujuan: tepat satu Service `v1` `ClusterIP` yang meneruskan trafik ke `containerPort`.
    - Isi: `port` sama dengan `containerPort`, `targetPort: http`, selector label dari helper.
    - Berkas: `charts/generic-service/templates/service.yaml`, `tests/chart/test_chart.py`.
    - Test yang harus lolos: test port Service dan selector yang cocok dengan label Deployment.
    - _Requirements: 13.3_

  - [ ] 6.4 Tulis `templates/ingress.yaml`
    - Tujuan: Ingress `networking.k8s.io/v1` hanya bila `ingress.enabled`.
    - Isi: `ingressClassName` dari `ingress.className`, rule host dan path `ingress.path` dengan `pathType: Prefix` ke Service, TLS hanya bila `ingress.tls` dengan `secretName` dari `ingress.tlsSecretName` atau `<name>-tls` (K-33).
    - Berkas: `charts/generic-service/templates/ingress.yaml`, `tests/chart/test_chart.py`.
    - Test yang harus lolos: test Ingress ada saat aktif dan tidak ada saat nonaktif, TLS bawaan `<nameOverride>-tls`, `ingress.tlsSecretName` menggantikan nama itu, dan tanpa TLS saat `ingress.tls` false.
    - _Requirements: 13.4, 13.5, 13.12_

  - [ ] 6.5 Tulis `templates/hpa.yaml`
    - Tujuan: HPA `autoscaling/v2` hanya bila `autoscaling.enabled`.
    - Isi: target Deployment, `minReplicas`, `maxReplicas`, target CPU `Utilization` dari `targetCPUUtilizationPercentage`.
    - Berkas: `charts/generic-service/templates/hpa.yaml`, `tests/chart/test_chart.py`.
    - Test yang harus lolos: test HPA ada saat aktif dengan nilai yang benar, tidak ada saat nonaktif, dan tepat satu resource per jenis.
    - _Requirements: 13.6, 13.7_

  - [ ] 6.6 Tulis test chart untuk values hasil Core dan blok `secrets`
    - Tujuan: chart menerima Helm values yang dihasilkan Adapter_Helm, dan blok `secrets` tidak mengubah manifest.
    - Isi: Helm values dari `evaluate` contoh 4.9 lolos `helm lint --strict --kube-version 1.36.1` dan `helm template`; dua render yang hanya berbeda pada keberadaan blok `secrets` menghasilkan manifest identik.
    - Berkas: `tests/chart/test_chart.py`.
    - Test yang harus lolos: kedua test ini lolos.
    - _Requirements: 13.2, 13.11_

  - [ ] 6.7 Checkpoint chart referensi
    - Jalankan `make lint` dan `make test`; keduanya harus keluar 0 dengan `helm` v4.2.4 di `PATH`. Commit berkas kelompok ini. Tanyakan kepada pengguna bila ada pertanyaan.

- [ ] 7. Schema kubeconform dan Validator_Output
  - [ ] 7.1 **[JARINGAN]** Pasang `kubeconform` v0.8.0 dan verifikasi `helm` v4.2.4 secara lokal
    - Tujuan: mesin pengembangan memakai versi alat yang sama dengan CI (K-T8).
    - `kubeconform`: unduh `kubeconform-linux-amd64.tar.gz` dari rilis v0.8.0, verifikasi dengan berkas `CHECKSUMS` rilis yang sama, lalu pasang binary ke direktori di `PATH` (misalnya `/usr/local/bin` atau `~/.local/bin`; tanyakan kepada pengguna bila butuh `sudo`).
    - `helm`: sudah terpasang di `/usr/local/bin/helm` (v4.2.4). Unduh `helm-v4.2.4-linux-amd64.tar.gz` dan `.sha256sum` resmi dari `get.helm.sh`, verifikasi SHA-256 arsip, lalu bandingkan binary di arsip dengan binary terpasang. Bila berbeda, laporkan kepada pengguna sebelum mengganti apa pun.
    - Berkas: tidak ada berkas repo.
    - Test yang harus lolos: `kubeconform -v` mencetak `v0.8.0`; `helm version` mencetak `v4.2.4`; kedua verifikasi checksum berhasil.
    - _Requirements: 14.6, 14.8_

  - [ ] 7.2 **[JARINGAN]** Unduh schema kubeconform ke `schemas/kubeconform/`
    - Tujuan: semua schema yang dibutuhkan `kubeconform` dibundel di repo (K-T7).
    - Dari [yannh/kubernetes-json-schema](https://github.com/yannh/kubernetes-json-schema), folder `v1.36.1-standalone-strict/`: schema Deployment (`apps/v1`), Service (`v1`), Ingress (`networking.k8s.io/v1`), dan HorizontalPodAutoscaler (`autoscaling/v2`) dengan nama berkas sesuai pola yang dicari kubeconform, disimpan di `schemas/kubeconform/v1.36.1-standalone-strict/`.
    - Dari [datreeio/CRDs-catalog](https://github.com/datreeio/CRDs-catalog) commit `5cf8adaf7733`: `argoproj.io/application_v1alpha1.json`, disimpan di `schemas/kubeconform/crds/argoproj.io/application_v1alpha1.json`.
    - `schemas/kubeconform/README.md`: sumber, versi, hash commit lengkap masing-masing sumber, tanggal salin, dan lisensi masing-masing sumber sesuai berkas lisensi repo asalnya.
    - Berkas: `schemas/kubeconform/v1.36.1-standalone-strict/*.json`, `schemas/kubeconform/crds/argoproj.io/application_v1alpha1.json`, `schemas/kubeconform/README.md`.
    - Test yang harus lolos: `kubeconform -strict -kubernetes-version 1.36.1` dengan `-schema-location` lokal saja memvalidasi hasil `helm template` contoh 4.9 dan Argo `Application` contoh 4.9 tanpa jaringan (dijalankan manual di sini, lalu otomatis di tugas 7.7 dan 7.8).
    - _Requirements: 14.6, 14.7, 14.9_

  - [ ] 7.3 Implementasikan `cli/resources.py`
    - Tujuan: CLI menemukan Chart_Referensi dan schema bundel dari checkout repo (K-T16).
    - Isi: `Resources` (path chart, path schema Kubernetes, path schema CRD) dan pencari yang naik dari lokasi paket `platypus_cd` sampai menemukan `charts/generic-service/Chart.yaml` dan `schemas/kubeconform/`. Bila tidak ditemukan, hasilnya menyebut resource yang hilang.
    - Berkas: `src/platypus_cd/cli/resources.py`, `tests/unit/cli/test_resources.py`.
    - Test yang harus lolos: unit test dengan tata letak sementara (ditemukan dan hilang) serta test bahwa checkout repo ini ditemukan dan semua berkas schema bundel berupa JSON yang valid.
    - _Requirements: 14.2, 14.7_

  - [ ] 7.4 Implementasikan dasar `cli/output_validator.py`
    - Tujuan: kerangka Validator_Output yang menulis Artefak ke folder sementara dan menjalankan program dengan aman.
    - Isi: `KUBERNETES_VERSION = "1.36.1"` (K-7); penulisan Artefak ke folder sementara dengan tata letak `app-repo/` dan `gitops-repo/` tanpa mengubah objek Artefak; pencarian `helm` dan `kubeconform` dengan `shutil.which`, `yamllint` lewat `sys.executable -m yamllint`; pemanggil proses dengan timeout 60 detik dan `HELM_*_HOME` di folder sementara; Issue `error` untuk program tidak ada, timeout, dan keluar non-nol tanpa temuan yang bisa dipetakan, dengan `path` `<repo>/<path Artefak>` dan pesan diawali nama alat (K-34).
    - Berkas: `src/platypus_cd/cli/output_validator.py`, `tests/unit/cli/test_output_validator_base.py`.
    - Test yang harus lolos: unit test program tidak ada menghasilkan Issue yang menyebut nama program dan pemeriksaan tidak dianggap lolos; timeout menghasilkan Issue berisi "timeout"; Artefak identik sebelum dan sesudah pemeriksaan.
    - _Requirements: 5.7, 5.8, 14.5, 14.8, 14.11_

  - [ ] 7.5 Implementasikan pemeriksaan `yamllint`
    - Tujuan: setiap Artefak diperiksa `yamllint`; `.gitlab-ci.yml` hanya diperiksa `yamllint` di Fase 1.
    - Isi: konfigurasi konstanta (`extends: default`, `document-start` dan `line-length` dinonaktifkan) lewat `-d`, `-f parsable --strict`, dan parser baris `file:line:col: [level] pesan (aturan)` menjadi Issue (K-T9).
    - Berkas: `src/platypus_cd/cli/output_validator.py`, `tests/unit/cli/test_output_validator_yamllint.py`, `tests/unit/cli/data/yamllint/`.
    - Test yang harus lolos: unit test parser dari keluaran rekaman (dibuat lokal dengan menjalankan yamllint pada berkas rusak) menghasilkan pesan seperti `yamllint: gitops-repo/argocd/payment-api-staging.yaml:7:3: wrong indentation (indentation)`; test bahwa `.gitlab-ci.yml` tidak dikirim ke `helm` atau `kubeconform`.
    - _Requirements: 14.1, 14.4, 14.5_

  - [ ] 7.6 Implementasikan pemeriksaan `helm lint` dan `helm template`
    - Tujuan: setiap Artefak Helm values diperiksa terhadap Chart_Referensi.
    - Isi: `helm lint --strict --kube-version 1.36.1 <chart> -f <values>` dan `helm template <release> <chart> -f <values> --kube-version 1.36.1`; parser `helm lint` yang mengelompokkan baris `[WARNING]` atau `[ERROR]` beserta baris lanjutan berindentasi menjadi satu Issue, mengabaikan `[INFO]` dan baris ringkasan `Error: ...`.
    - Berkas: `src/platypus_cd/cli/output_validator.py`, `tests/unit/cli/test_output_validator_helm.py`, `tests/unit/cli/data/helm/`.
    - Test yang harus lolos: unit test parser dari keluaran rekaman Helm v4.2.4 (dibuat lokal dari chart uji rusak di folder sementara, misalnya API deprecated dan template rusak); keluar non-nol tanpa temuan menghasilkan satu Issue berisi kode keluar.
    - _Requirements: 14.2, 14.5_

  - [ ] 7.7 Implementasikan pemeriksaan `kubeconform`
    - Tujuan: manifest hasil `helm template` dan Argo `Application` divalidasi dengan schema bundel tanpa jaringan.
    - Isi: `kubeconform -strict -kubernetes-version 1.36.1 -output json` dengan dua `-schema-location` lokal (folder Kubernetes dan pola CRD `crds/{{ .Group }}/{{ .ResourceKind }}_{{ .ResourceAPIVersion }}.json` atau setara yang diverifikasi pada v0.8.0), tanpa lokasi bawaan dan tanpa opsi abaikan schema hilang; parser JSON menjadi Issue; resource tanpa schema menjadi Issue `error`.
    - Berkas: `src/platypus_cd/cli/output_validator.py`, `tests/unit/cli/test_output_validator_kubeconform.py`, `tests/unit/cli/data/kubeconform/`.
    - Test yang harus lolos: unit test parser dari keluaran JSON rekaman; test argumen tidak memuat lokasi bawaan maupun `-ignore-missing-schemas`.
    - _Requirements: 14.3, 14.5, 14.6, 14.7, 14.9_

  - [ ] 7.8 Implementasikan `check_artifacts` dan test integrasinya
    - Tujuan: semua pemeriksaan dijalankan sampai selesai dengan urutan Issue per Artefak lalu per alat.
    - Isi: `check_artifacts(artifacts, resources, timeout_s=60.0)` memanggil `yamllint`, `helm lint`, `helm template` lalu `kubeconform`, dan `kubeconform` untuk Argo `Application`; resource yang hilang dari `cli.resources` menjadi Issue `error`.
    - Berkas: `src/platypus_cd/cli/output_validator.py`, `tests/unit/cli/test_output_validator_check.py`, `tests/integration/test_output_validator_tools.py`.
    - Test yang harus lolos: unit test urutan Issue dengan pemanggil proses palsu; test integrasi bermarker `external_tools` bahwa Artefak contoh 4.9 menghasilkan nol Issue `error` dengan penjaga socket aktif, dan Artefak yang dirusak menghasilkan Issue berisi nama alat, path, dan nomor baris.
    - _Requirements: 14.1, 14.2, 14.3, 14.5, 14.6, 14.9, 14.10, 14.11, 22.8_

  - [ ] 7.9 Checkpoint Validator_Output
    - Jalankan `make lint` dan `make test`; keduanya harus keluar 0 dengan `helm` dan `kubeconform` di `PATH`. Commit berkas kelompok ini, termasuk `schemas/kubeconform/`. Tanyakan kepada pengguna bila ada pertanyaan.

- [ ] 8. CLI
  - [ ] 8.1 Implementasikan pembaca YAML di `cli/io.py`
    - Tujuan: input dibaca dengan aman dan pesan error tidak membocorkan isi berkas.
    - Isi: `load_yaml(path)` dengan ruamel.yaml mode `safe` YAML 1.2; key ganda, tag tidak dikenal, dokumen kosong, dan dokumen bukan mapping menjadi `InputError`; berkas tidak ada atau tidak bisa dibaca menjadi `InputError`. Pesan hanya memuat path berkas dan, untuk kesalahan YAML, nomor baris dari `problem_mark`; teks exception ruamel.yaml tidak dipakai.
    - Berkas: `src/platypus_cd/cli/io.py`, `tests/unit/cli/test_io_load.py`.
    - Test yang harus lolos: unit test tiap jenis kesalahan, nomor baris yang benar, dan pesan tanpa isi baris.
    - _Requirements: 15.4, 15.7, 16.12_

  - [ ] 8.2 Implementasikan penulis Artefak di `cli/io.py`
    - Tujuan: Artefak ditulis lengkap atau tidak sama sekali (K-36).
    - Isi: `write_artifacts(artifacts, out)` menolak `out` yang sudah berisi berkas, menulis ke folder sementara di induk yang sama dengan `write_bytes(content.encode("utf-8"))` di `<repo>/<path>`, lalu rename ke `out`; bila gagal di tengah jalan, folder sementara dihapus dan `out` tidak berubah.
    - Berkas: `src/platypus_cd/cli/io.py`, `tests/unit/cli/test_io_write.py`.
    - Test yang harus lolos: unit test tata letak `app-repo/` dan `gitops-repo/`, bytes sama dengan isi UTF-8 ber-LF, folder tidak kosong ditolak, folder kosong diterima, kegagalan tulis yang disimulasikan meninggalkan `out` tidak berubah tanpa folder sementara.
    - _Requirements: 16.2, 16.3, 16.4, 16.5_

  - [ ]* 8.3 Tulis property test untuk tata letak berkas keluaran
    - **Property 33: Tata letak dan isi berkas keluaran**
    - **Validates: Requirements 16.2, 16.3, 16.4, 16.5**
    - Berkas: `tests/property/test_p33_output_layout.py`

  - [ ] 8.4 Implementasikan app Typer dan perintah `platypus validate`
    - Tujuan: developer memeriksa spec dari terminal tanpa server dan tanpa jaringan.
    - Isi `cli/__init__.py`: app Typer dengan `pretty_exceptions_enable=False` dan tanpa warna (K-T11); opsi `--spec`, `--profile`, `--env` dideklarasikan opsional lalu diperiksa sendiri sehingga satu pesan menyebut setiap input yang kurang; kedua berkas dibaca dan kesalahan keduanya dilaporkan; `check` dengan `builtin_adapters()`; Issue ke stderr dengan format `<level> <path>: <message>` dalam urutan Core; `No issues found.` ke stdout; kode keluar 0, 1, atau 2 (K-35); `main()` menangkap exception tak terduga dan mencetak `internal error (<NamaKelas>)` dengan kode 1. Fungsi `main()` sementara dari tugas 1.3 diganti.
    - Berkas: `src/platypus_cd/cli/__init__.py`, `tests/unit/cli/test_cli_validate.py`.
    - Test yang harus lolos: unit test dengan `CliRunner` untuk input valid (kode 0), hanya warning (kode 0), error (kode 1), argumen kurang (kode 2, semua opsi disebut), berkas tidak ada dan YAML rusak (kode 2), tidak ada berkas yang ditulis; test subprocess bahwa perintah konsol `platypus --help` dari instalasi editable berjalan.
    - _Requirements: 1.3, 5.7, 15.1, 15.2, 15.3, 15.4, 15.5, 15.6, 15.7, 15.8_

  - [ ] 8.5 Implementasikan perintah `platypus render`
    - Tujuan: Artefak dihasilkan di mesin lokal tanpa server.
    - Isi: opsi `--spec`, `--profile`, `--env`, `--out` (wajib, folder belum ada atau kosong); `evaluate` dengan `builtin_adapters()`; bila ada Issue `error` dari Core, cetak Issue, jangan panggil Validator_Output, jangan tulis apa pun, kode 1; lalu `check_artifacts` dari `cli.output_validator` lewat satu titik panggil yang bisa diganti di test; bila ada Issue `error`, cetak dan kode 1 tanpa menulis; bila lolos, tulis dengan `write_artifacts`, cetak warning ke stderr dan daftar berkas ke stdout, kode 0.
    - Berkas: `src/platypus_cd/cli/__init__.py`, `tests/unit/cli/test_cli_render.py`.
    - Test yang harus lolos: unit test dengan `CliRunner` dan Validator_Output palsu: render sukses menulis tiga berkas, warning tidak mengubah kode keluar, error Core tidak memanggil Validator_Output dan tidak membuat `--out`, error Validator_Output tidak menulis berkas, `--out` berisi berkas menghasilkan kode 2.
    - _Requirements: 4.5, 4.6, 16.1, 16.2, 16.3, 16.4, 16.5, 16.6, 16.7, 16.8, 16.9, 16.10, 16.11, 16.12, 16.13, 16.14_

  - [ ]* 8.6 Tulis property test untuk CLI saat ada error
    - **Property 31: CLI saat ada error**
    - **Validates: Requirements 15.3, 15.6, 16.7, 16.8**
    - Berkas: `tests/property/test_p31_cli_errors.py`

  - [ ] 8.7 Tulis property test Nilai_Canary tidak bocor (wajib)
    - **Property 30: Nilai_Canary tidak bocor**
    - **Validates: Requirements 20.2, 20.3, 20.4, 20.6**
    - Memakai `CliRunner` di dalam proses dan Validator_Output palsu; memeriksa pesan dan path Issue dari `check`, stdout dan stderr `platypus validate` dan `platypus render`, serta isi Artefak.
    - Berkas: `tests/property/test_p30_canary.py`

  - [ ] 8.8 Tulis property test pesan error YAML (wajib)
    - **Property 32: Pesan error YAML hanya path dan nomor baris**
    - **Validates: Requirements 15.7, 16.12**
    - Berkas: `tests/property/test_p32_yaml_error_message.py`

  - [ ] 8.9 Checkpoint CLI
    - Jalankan `make lint` dan `make test`; keduanya harus keluar 0, termasuk Property 30 dan 32. Commit berkas kelompok ini. Tanyakan kepada pengguna bila ada pertanyaan.

- [ ] 9. Kasus golden dan Penguji_Golden
  - [ ] 9.1 Implementasikan `test_golden_artifacts` di `tests/golden/test_golden.py`
    - Tujuan: Penguji_Golden memeriksa byte, warning, dan error setiap kasus tanpa program eksternal.
    - Isi: pengumpul kasus dari folder langsung di bawah root golden yang bisa diganti di test (berkas di root diabaikan); model ketat `case.yaml` (`environment`, `status` bernilai `draft` atau `reviewed`); pemeriksaan berkas wajib, aturan "tepat satu dari `expected/` dan `expected-errors.yaml`", dan berkas tak dikenal; test ber-parameter `test_golden_artifacts[<kasus>]` tanpa marker yang memanggil `core.evaluate` dengan `builtin_adapters()`, membandingkan himpunan `"<repo>/<path>"` dan bytes dengan `expected/`, membandingkan `(level, path)` warning dengan `expected-warnings.yaml` (atau daftar kosong), membandingkan `(level, path)` error Kasus_Negatif dengan `expected-errors.yaml`, dan memastikan pesan tidak kosong. Pesan kegagalan menyebut nama kasus dan path yang bermasalah. Status `draft` atau `reviewed` tidak memengaruhi hasil, dan sha256 `case.yaml` sebelum dan sesudah test sama.
    - Berkas: `tests/golden/test_golden.py`, `tests/unit/test_golden_harness.py`.
    - Test yang harus lolos: unit test pengumpul dengan folder golden sementara: berkas kurang, `expected/` dan `expected-errors.yaml` bersamaan atau tidak ada keduanya, `status` hilang atau tidak sah, berkas tak dikenal, dan satu byte berbeda masing-masing menghasilkan kegagalan dengan nama kasus.
    - _Requirements: 17.3, 17.4, 17.5, 18.1, 18.2, 18.3, 18.5, 18.6, 18.7, 18.9, 18.10, 18.11, 19.1, 19.3, 19.5, 19.6_

  - [ ] 9.2 Buat kasus `full`
    - Tujuan: kasus acuan dari contoh 4.9 dengan perubahan Bagian 6 poin 13 dan Bagian 7.
    - Isi: `spec.yaml` dan `profile.yaml` berisi contoh 4.9 tanpa perubahan; `case.yaml` dengan `environment: staging` dan `status: draft`; `expected/app-repo/.gitlab-ci.yml` sama dengan blok `.gitlab-ci.yml` kasus `full` di design; `expected/gitops-repo/helm-values/payment-api/staging.yaml` sesuai contoh Helm values 4.9; `expected/gitops-repo/argocd/payment-api-staging.yaml` sesuai contoh 4.9 dengan header `argocd@1.0.0` dan `metadata.name: payment-api-staging`; `expected-warnings.yaml` dengan satu warning `spec.image.tag`. Isi `expected/` ditulis dari contoh dokumen, bukan disalin dari hasil render. Bila hasil render berbeda dari contoh itu, hentikan pekerjaan dan tanyakan kepada pengguna mana yang benar.
    - Berkas: `golden/full/**`.
    - Test yang harus lolos: `test_golden_artifacts[full]`.
    - _Requirements: 17.3, 17.4, 17.6, 17.7, 17.8, 17.9, 19.2_

  - [ ] 9.3 Buat kasus `minimal` dan `warn-latest-tag`
    - Tujuan: kasus dengan peringatan tag `latest`.
    - `minimal`: `spec.yaml` hanya `version`, `name`, `image.repository`, `port`. `warn-latest-tag`: spec sederhana tanpa secrets dan ingress dengan `image.tag: latest` eksplisit (K-37). Keduanya punya `expected-warnings.yaml` dengan satu warning `spec.image.tag`, `case.yaml` berstatus `draft`, dan `expected/` yang diperiksa baris demi baris terhadap Requirement 10, 11, dan 12. Hasil render boleh dipakai sebagai draf awal `expected/` hanya setelah pemeriksaan itu.
    - Berkas: `golden/minimal/**`, `golden/warn-latest-tag/**`.
    - Test yang harus lolos: `test_golden_artifacts[minimal]` dan `test_golden_artifacts[warn-latest-tag]`.
    - _Requirements: 17.1, 17.3, 17.4, 17.6, 17.9, 17.13, 17.14, 19.2_

  - [ ] 9.4 Buat kasus `no-ingress`, `no-autoscaling`, dan `no-secrets`
    - Tujuan: jalur tanpa ingress, tanpa autoscaling, dan tanpa secrets.
    - `no-ingress`: `ingress.enabled: false` tanpa `host`. `no-autoscaling`: `replicas.max` sama dengan `replicas.min`. `no-secrets`: tanpa `secrets`, sehingga Helm values tanpa blok `secrets`. Semua memakai tag eksplisit selain `latest` sehingga tanpa `expected-warnings.yaml`, `case.yaml` berstatus `draft`, dan `expected/` diperiksa seperti tugas 9.3.
    - Berkas: `golden/no-ingress/**`, `golden/no-autoscaling/**`, `golden/no-secrets/**`.
    - Test yang harus lolos: `test_golden_artifacts` untuk ketiga kasus.
    - _Requirements: 17.1, 17.3, 17.4, 17.10, 17.14, 19.2_

  - [ ] 9.5 Buat kasus `no-test-stage` dan `override-helm`
    - Tujuan: jalur tanpa stage test dan dengan overrides Helm.
    - `no-test-stage`: `ci.test.command: ""`. `override-helm`: `overrides.helm` berisi map bersarang dan satu list, misalnya `ingress.tlsSecretName` dan `podAnnotations`, tanpa key `secrets`. Tag eksplisit selain `latest`, `case.yaml` berstatus `draft`, dan `expected/` diperiksa seperti tugas 9.3.
    - Berkas: `golden/no-test-stage/**`, `golden/override-helm/**`.
    - Test yang harus lolos: `test_golden_artifacts` untuk kedua kasus.
    - _Requirements: 17.1, 17.3, 17.4, 17.12, 17.14, 19.2_

  - [ ] 9.6 Buat tujuh Kasus_Negatif
    - Tujuan: setiap kasus negatif melanggar tepat satu aturan.
    - Kasus turunan `no-ingress` dengan tag eksplisit: `invalid-name` (`spec.name`), `invalid-port` (`spec.port`), `max-below-min` (`spec.replicas.max`), `ingress-without-host` (`spec.ingress.host`), `secret-key-collides-env` (`spec.secrets[<i>]`), `unknown-field` (`spec.replicas.maximum`), `override-touches-secrets` (`spec.overrides.helm.secrets`). Setiap kasus punya `case.yaml` berstatus `draft`, `spec.yaml`, `profile.yaml`, dan `expected-errors.yaml` dengan tepat satu Issue `error`, tanpa `expected/`.
    - Berkas: `golden/invalid-name/**`, `golden/invalid-port/**`, `golden/max-below-min/**`, `golden/ingress-without-host/**`, `golden/secret-key-collides-env/**`, `golden/unknown-field/**`, `golden/override-touches-secrets/**`.
    - Test yang harus lolos: `test_golden_artifacts` untuk ketujuh kasus.
    - _Requirements: 17.2, 17.3, 17.5, 17.11, 19.2_

  - [ ] 9.7 Implementasikan `test_golden_output_validation`
    - Tujuan: Artefak setiap Kasus_Positif lolos Validator_Output, dan durasinya diukur.
    - Isi di `tests/golden/test_golden.py`: test ber-parameter `test_golden_output_validation[<kasus>]` khusus Kasus_Positif bermarker `external_tools` yang memanggil `core.evaluate` sendiri, menjalankan `check_artifacts`, lolos bila nol Issue `error`, dan mencatat durasi dari awal `evaluate` sampai Validator_Output selesai lewat `tests/session_report.py` (K-41).
    - Berkas: `tests/golden/test_golden.py`.
    - Test yang harus lolos: test ini lolos untuk kedelapan Kasus_Positif dengan penjaga socket aktif.
    - _Requirements: 18.4, 21.2, 21.3, 22.3, 22.8_

  - [ ] 9.8 Perluas test chart ke Helm values setiap Kasus_Positif
    - Tujuan: chart lolos lint dan menghasilkan resource yang benar untuk semua Helm values golden.
    - Isi di `tests/chart/test_chart.py`: test ber-parameter per Kasus_Positif yang menjalankan `helm lint --strict --kube-version 1.36.1` dan `helm template --kube-version 1.36.1` dengan berkas Helm values di `expected/gitops-repo/`, memeriksa tepat satu Deployment dan Service, image, port, env, resources, serta Ingress dan HPA sesuai nilai `enabled`. Pesan kegagalan menyebut values yang gagal.
    - Berkas: `tests/chart/test_chart.py`.
    - Test yang harus lolos: test ini lolos untuk kedelapan kasus.
    - _Requirements: 13.3, 13.10, 22.5, 22.9_

  - [ ] 9.9 Tulis test CLI offline
    - Tujuan: `platypus validate` dan `platypus render` berjalan tanpa jaringan dan hasilnya sama dengan golden.
    - Isi: untuk setiap Kasus_Positif, jalankan perintah konsol `platypus validate` dan `platypus render` sebagai subprocess (marker `external_tools`, karena render menjalankan Validator_Output), periksa kode keluar 0, lalu bandingkan setiap berkas di `--out` dengan `expected/` byte demi byte dan himpunan path-nya.
    - Berkas: `tests/cli/test_cli_offline.py`.
    - Test yang harus lolos: test ini lolos untuk kedelapan kasus, termasuk saat dijalankan di dalam `unshare --net` di tugas 10.8.
    - _Requirements: 15.5, 16.13, 16.14, 22.4_

  - [ ] 9.10 Tulis test determinisme lintas lingkungan
    - Tujuan: hasil render dan Skema_Spec tidak bergantung pada zona waktu dan locale.
    - Isi: subprocess Python yang me-render kasus `full` dan menghasilkan `spec_json_schema_bytes()` dengan beberapa kombinasi `TZ` dan `LANG`/`LC_ALL`, lalu membandingkan bytes antar kombinasi dan dengan `expected/`. Test ini tanpa marker sehingga juga berjalan di Windows.
    - Berkas: `tests/cli/test_determinism_env.py`.
    - Test yang harus lolos: test ini lolos.
    - _Requirements: 7.7, 9.5, 9.6_

  - [ ] 9.11 Checkpoint golden
    - Jalankan `make lint` dan `make test`; keduanya harus keluar 0, termasuk 8 Kasus_Positif dan 7 Kasus_Negatif. Commit berkas kelompok ini, termasuk `golden/`. Tanyakan kepada pengguna bila ada pertanyaan.

- [ ] 10. CI dan gate
  - [ ] 10.1 Implementasikan hook laporan sesi di `tests/conftest.py`
    - Tujuan: setiap run `make test` mencetak daftar kasus `draft`, durasi per Kasus_Positif, dan laporan gate Fase 0 tanpa mengubah hasil test.
    - Isi: `pytest_terminal_summary` yang membaca data dari `tests/session_report.py` dan status kasus di `golden/`: (a) daftar kasus `draft`, tiap nama tepat satu kali, atau pernyataan eksplisit bila tidak ada; (b) nama dan durasi setiap Kasus_Positif, lalu keterangan target 10 detik terpenuhi, atau nama, durasi, dan keterangan target terlampaui untuk setiap kasus di atas 10 detik; (c) laporan gate Fase 0 yang terpenuhi hanya bila Skema_Spec sama, `helm lint` values bawaan lolos, dan semua kasus `reviewed`, serta menyebut setiap syarat yang tidak terpenuhi dan nama kasus `draft`. Hook tidak pernah mengubah kode keluar.
    - Berkas: `tests/conftest.py`.
    - Test yang harus lolos: test hook di tugas 10.2.
    - _Requirements: 19.4, 21.4, 21.5, 21.6, 22.7, 22.10_

  - [ ] 10.2 Tulis test hook laporan dengan `pytester`
    - Tujuan: isi laporan sesi benar untuk berbagai kondisi.
    - Isi: test `pytester` untuk kasus campuran `draft` dan `reviewed`, tanpa kasus `draft`, durasi di bawah dan di atas 10 detik, gate terpenuhi dan tidak terpenuhi, serta kode keluar sesi tidak berubah karena laporan.
    - Berkas: `tests/unit/test_report_hook.py`.
    - Test yang harus lolos: test ini lolos.
    - _Requirements: 19.4, 21.4, 21.5, 21.6, 22.7, 22.10_

  - [ ] 10.3 Tulis workflow `.github/workflows/ci.yml`
    - Tujuan: CI_Proyek menjalankan `make lint` dan `make test` di setiap `push` dan `pull_request`.
    - Job `lint` (`ubuntu-latest`): Setup Python 3.12, `pip install -c constraints.txt -e .[dev]`, `make lint`.
    - Job `test` (`ubuntu-latest`): Setup Python 3.12, `pip install -c constraints.txt -e .[dev]`, unduh `helm-v4.2.4-linux-amd64.tar.gz` dari `get.helm.sh` dan verifikasi dengan berkas `.sha256sum` resmi, unduh `kubeconform-linux-amd64.tar.gz` v0.8.0 dan verifikasi dengan `CHECKSUMS` rilis, lalu jalankan `make test` di dalam `sudo unshare --net` yang kembali ke user runner dengan `PATH` yang sama. Semua unduhan selesai sebelum langkah `make test`. Versi alat dicatat sebagai variabel di workflow.
    - Cara cadangan (K-T12): bila `sudo unshare --net` tidak berjalan di runner GitHub, langkah `make test` dijalankan tanpa `unshare`. Penjaga socket di `conftest.py`, `-schema-location` lokal di `kubeconform`, dan `HELM_*_HOME` di folder sementara sudah aktif di semua test, sehingga cadangan tidak butuh perubahan kode. Pada cadangan ini program eksternal tidak diblokir di tingkat jaringan. Kelayakan di runner baru terlihat setelah repo punya remote, yang berada di luar spec ini.
    - Job `test-windows` (`windows-latest`): Setup Python 3.12, `pip install -c constraints.txt -e .[dev]`, `python -m pytest -m "not external_tools"`. Job ini memverifikasi entri Windows di `constraints.txt` dan byte golden di Windows.
    - Ketiga job berjalan paralel, `test` tetap berjalan walau `lint` gagal, dan tidak ada filter path (K-10).
    - Berkas: `.github/workflows/ci.yml`.
    - Test yang harus lolos: test smoke repo di tugas 10.7 memeriksa pemicu, job, perintah, dan versi alat di workflow.
    - _Requirements: 1.9, 1.10, 1.13, 7.2, 18.8, 21.3, 22.1, 22.3, 22.4, 22.5, 22.6, 22.8, 22.9_

  - [ ] 10.4 **[JARINGAN]** Konfirmasi ulang digest image kaniko
    - Tujuan: digest yang dipin di README dan `SECURITY.md` masih benar (K-T17).
    - Baca digest index `ghcr.io/osscontainertools/kaniko:v1.29.2-debug` dari GHCR dan pastikan registry memuat tag tanda tangan cosign untuk digest itu. Bandingkan dengan `sha256:b3cadc638a5b0a7e8ae7b3b76704821b2b5f191163222da401283541c8fa2d41` di design. Bila berbeda, hentikan pekerjaan dan tanyakan kepada pengguna sebelum menulis README.
    - Berkas: tidak ada.
    - Test yang harus lolos: hasil konfirmasi dilaporkan kepada pengguna.
    - _Requirements: 1.4, 1.15_

  - [ ] 10.5 Lengkapi `README.md`
    - Tujuan: README berisi semua butir K-8.
    - Isi: nama produk, distribusi, perintah CLI, ringkasan satu paragraf, status Fase 1, instalasi dari checkout dengan `pip install -c constraints.txt -e .[dev]`, contoh `platypus validate` dan `platypus render`, program eksternal dan versinya (Helm v4.2.4, kubeconform v0.8.0, yamllint 1.38.0), perintah `make` dan padanan `python -m ...` untuk Windows (K-11), lisensi. Tambahan: (a) hanya Helm 4 yang didukung, v4.2.4 diuji, Helm 3 tidak diuji; (b) catatan rantai pasok kaniko K-T17 dengan perintah verifikasi cosign dan `gh attestation verify` memakai digest dari tugas 10.4; (c) versi Template `gitlab-ci` dinaikkan saat Alpine 3.25 dirilis (K-T18); (d) keterbatasan Fase 1: dua pipeline yang push ke branch GitOps yang sama secara bersamaan dapat saling menolak push.
    - Berkas: `README.md`.
    - Test yang harus lolos: test smoke repo di tugas 10.7.
    - _Requirements: 1.4_

  - [ ] 10.6 Lengkapi `SECURITY.md`
    - Tujuan: kebijakan keamanan dan catatan rantai pasok yang sama dengan README.
    - Isi: cara melaporkan kerentanan, kebijakan penanganannya (4.6), dan catatan rantai pasok image kaniko K-T17 poin (a) sampai (e) dengan digest dari tugas 10.4.
    - Berkas: `SECURITY.md`.
    - Test yang harus lolos: test smoke repo di tugas 10.7.
    - _Requirements: 1.15_

  - [ ] 10.7 Lengkapi test smoke repo
    - Tujuan: struktur repo dan isi berkas dasar diperiksa otomatis.
    - Isi di `tests/repo/test_repo_layout.py`: `pyproject.toml` (nama `platypus-cd`, `requires-python >=3.12`, perintah konsol `platypus`, include coverage dan `fail_under = 80`); setiap baris `constraints.txt` berbentuk `nama==versi` dan memuat semua dependensi langsung, dengan `yamllint==1.38.0`; sha256 `LICENSE` sama dengan teks Apache-2.0; `README.md` menyebut Platypus, `platypus-cd`, `platypus`, Helm 4, digest kaniko, Alpine 3.25, dan keterbatasan push bersamaan; `SECURITY.md` memuat kedua bagian wajib; `.gitattributes` memaksa LF untuk `golden/`; `.gitignore` memuat `.venv/`; workflow dipicu `push` dan `pull_request` dengan job `lint`, `test`, `test-windows` dan memanggil `make lint` dan `make test`; `src/` hanya memuat `platypus_cd` dengan subpaket `core`, `adapters`, `cli`; tidak ada impor modul `platypus` di kode Python mana pun (pemeriksaan AST); `golden/` memuat tepat 8 Kasus_Positif dan 7 Kasus_Negatif dengan nama di Requirement 17; berkas schema bundel ada.
    - Berkas: `tests/repo/test_repo_layout.py`.
    - Test yang harus lolos: test ini lolos.
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.9, 1.11, 1.12, 1.13, 1.15, 1.16, 14.7, 17.1, 17.2, 19.2_

  - [ ] 10.8 Checkpoint CI dan gate
    - Jalankan `make lint` dan `make test`; keduanya harus keluar 0. Jalankan juga `make test` di dalam network namespace dengan perintah yang sama seperti workflow (`sudo unshare --net` yang kembali ke user saat ini); tanyakan kepada pengguna sebelum memakai `sudo`. Jalankan `python -m pytest -m "not external_tools"` untuk meniru job `test-windows`. Commit berkas kelompok ini. Tanyakan kepada pengguna bila ada pertanyaan.

- [ ] 11. Checkpoint akhir: jalankan semua gate dan laporkan hasilnya kepada pengguna
  - Jalankan `make lint` dan `make test` di dalam `sudo unshare --net` (atau cara cadangan K-T12 bila tidak bisa), lalu laporkan hasil setiap gate kepada pengguna:
    - golden byte (`test_golden_artifacts`) untuk 8 Kasus_Positif dan 7 Kasus_Negatif, dan Validator_Output (`test_golden_output_validation`) untuk 8 Kasus_Positif;
    - cakupan baris empat modul dari `coverage report`, minimal 80%;
    - durasi per Kasus_Positif terhadap target 10 detik Requirement 21 (diperiksa manual);
    - test CLI offline;
    - `helm lint --strict --kube-version 1.36.1` Chart_Referensi untuk values bawaan dan Helm values setiap Kasus_Positif;
    - selisih Skema_Spec `schemas/service-v1.json`;
    - laporan gate Fase 0, termasuk daftar kasus golden yang masih berstatus `draft`.
  - Pastikan semua test lolos, lalu tanyakan kepada pengguna bila ada pertanyaan, termasuk peninjauan kasus `draft` terhadap infra nyata.

## Notes

- Sub-tugas bertanda `*` adalah property test opsional dan boleh dilewati untuk MVP yang lebih cepat. Property 17, 18, 28, 30, dan 32 wajib dan tidak bertanda `*`. Unit test, test contoh, test golden, test chart, test integrasi, dan test smoke repo tidak opsional.
- Setiap property test memakai profil Hypothesis `ci` dan diberi komentar `# Feature: engine-cli, Property <n>: <judul property>`.
- Tugas berlabel **[JARINGAN]**: 1.7 (instalasi pip dan pembuatan `constraints.txt`), 5.4 (verifikasi path executor kaniko), 7.1 (pemasangan `kubeconform` dan verifikasi `helm`), 7.2 (unduh schema kubeconform dan CRD Argo), dan 10.4 (konfirmasi digest kaniko). Tugas lain dan semua test berjalan tanpa jaringan.
- Checkpoint di akhir tiap kelompok tidak dimasukkan ke graf dependensi. Setiap checkpoint menjalankan `make lint` dan `make test`, lalu membuat commit dengan `git add` per berkas. Repo tidak diberi remote di spec ini.
- Pemilihan versi action GitHub (`actions/checkout`, `actions/setup-python`) sebagai tag atau SHA tidak ditetapkan design; tanyakan kepada pengguna saat mengerjakan tugas 10.3.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2", "1.3", "1.4", "1.5", "1.6"] },
    { "id": 1, "tasks": ["1.7"] },
    { "id": 2, "tasks": ["2.1", "2.2", "2.3"] },
    { "id": 3, "tasks": ["2.4", "2.5"] },
    { "id": 4, "tasks": ["2.6"] },
    { "id": 5, "tasks": ["3.1", "3.2", "3.4"] },
    { "id": 6, "tasks": ["3.3", "3.5"] },
    { "id": 7, "tasks": ["3.6"] },
    { "id": 8, "tasks": ["3.7"] },
    { "id": 9, "tasks": ["3.8"] },
    { "id": 10, "tasks": ["3.9"] },
    { "id": 11, "tasks": ["3.10"] },
    { "id": 12, "tasks": ["3.11", "3.12", "3.13", "3.14", "3.15", "3.16", "3.17", "3.18", "3.19", "3.20", "3.21", "3.22"] },
    { "id": 13, "tasks": ["4.1", "4.2", "4.3"] },
    { "id": 14, "tasks": ["4.4"] },
    { "id": 15, "tasks": ["5.1", "5.4", "5.9", "5.14"] },
    { "id": 16, "tasks": ["5.2", "5.3", "5.5", "5.10", "5.15"] },
    { "id": 17, "tasks": ["5.6", "5.11", "5.12", "5.13", "5.16", "5.17", "5.18"] },
    { "id": 18, "tasks": ["5.7", "5.8", "5.19"] },
    { "id": 19, "tasks": ["5.20", "5.21"] },
    { "id": 20, "tasks": ["5.22", "5.23", "5.24", "5.25", "5.26", "5.27", "5.28"] },
    { "id": 21, "tasks": ["6.1"] },
    { "id": 22, "tasks": ["6.2"] },
    { "id": 23, "tasks": ["6.3"] },
    { "id": 24, "tasks": ["6.4"] },
    { "id": 25, "tasks": ["6.5"] },
    { "id": 26, "tasks": ["6.6"] },
    { "id": 27, "tasks": ["7.1", "7.2"] },
    { "id": 28, "tasks": ["7.3"] },
    { "id": 29, "tasks": ["7.4"] },
    { "id": 30, "tasks": ["7.5"] },
    { "id": 31, "tasks": ["7.6"] },
    { "id": 32, "tasks": ["7.7"] },
    { "id": 33, "tasks": ["7.8"] },
    { "id": 34, "tasks": ["8.1"] },
    { "id": 35, "tasks": ["8.2", "8.4"] },
    { "id": 36, "tasks": ["8.3", "8.5"] },
    { "id": 37, "tasks": ["8.6", "8.7", "8.8"] },
    { "id": 38, "tasks": ["9.1"] },
    { "id": 39, "tasks": ["9.2", "9.3", "9.4", "9.5", "9.6"] },
    { "id": 40, "tasks": ["9.7", "9.8", "9.9", "9.10"] },
    { "id": 41, "tasks": ["10.1", "10.3", "10.4"] },
    { "id": 42, "tasks": ["10.2", "10.5", "10.6"] },
    { "id": 43, "tasks": ["10.7"] }
  ]
}
```
