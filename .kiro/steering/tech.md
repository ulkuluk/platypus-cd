---
inclusion: always
---

# Teknologi dan aturan wajib

Sumber: `docs/Perencanaan.md` bagian 4.1, 4.7, 5.1, dan Bagian 6. Bagian 6 menggantikan 4.1 dan 4.8 bila ada pertentangan.

## Invarian wajib (5.1)

Invarian berikut wajib dipatuhi di setiap tugas dan di semua fase. Bila sebuah tugas tampak bertentangan dengan invarian, invarian yang menjadi acuan. Hentikan pekerjaan dan tanyakan kepada pengguna.

1. Nilai secret tidak boleh ada di database, antrean, log, MR, maupun pesan error. API menulis nilai secret langsung ke secret backend saat submit (4.7 poin 1).
2. Tool tidak pernah mengakses cluster. Seluruh perubahan lewat Git, lalu Argo CD menarik perubahan dari Git.
3. Semua efek ke sistem eksternal berjalan lewat adapter dengan kontrak di 4.2. Core tidak melakukan I/O. Kontraknya tunggal dan ber-versi: tiap adapter punya nama dan versi kontrak serta tiga operasi. Operasi `validate` memeriksa spec dan profile lalu mengembalikan daftar issue. Operasi `render` menghasilkan artefak berupa path dan isi file. Operasi `apply` hanya untuk efek samping, misalnya menulis secret. Menambah target baru tidak boleh menyentuh core.
4. Setiap tahap job idempoten. State tiap tahap disimpan sehingga restart dan retry aman.
5. Tidak ada nilai spesifik infra yang di-hardcode. Semuanya berasal dari profile.
6. Spec bersifat ketat dan versinya dijaga (4.9). Field yang tidak dikenal ditolak, kecuali di dalam `overrides`. Menambah field opsional tidak mengubah `version`. Perubahan yang merusak kompatibilitas menaikkan `version` dan disertai migrator dari versi lama. Spec tidak pernah memuat nilai secret.
7. Setiap perubahan template atau adapter disertai pembaruan golden file dan test yang lolos.
8. Hal di luar scope MVP (2.4) tidak dikerjakan sebelum gate Fase 5 lolos.
   - Scope MVP: workload service web stateless (Deployment, Service, Ingress, HPA sederhana); GitLab sebagai Git host dan CI; Helm dengan satu generic chart; Argo CD; Vault/OpenBao KV; engine dan CLI lebih dulu, lalu web UI sebagai lapisan tipis; banyak profile tetapi satu environment per job; OIDC, RBAC dasar, audit log, validasi output, preview dan diff; instalasi lewat Docker Compose.
   - Ditunda: adapter GitHub Actions, Flux, Kustomize, Bitbucket, Gitea; jenis workload stateful, CronJob, dan worker (bukan komponen `worker` Platypus); import, rotasi secret, update service, upgrade template; ExternalSecret dan multi-environment dalam satu spec; plugin SDK publik, katalog, scorecard, notifikasi; mode hosted multi-tenant.
   - Pengecualian eksplisit: S-10 (paket demo `compose.demo.yml`) dikerjakan di dalam Fase 5 (4.7 poin 3, Bagian 6 poin 6).

## Tech stack (4.1)

Prinsip: dependensi sedikit, mudah di-host sendiri, dan satu bahasa untuk engine, API, worker, dan CLI.

| Lapisan | Pilihan |
| --- | --- |
| Bahasa | Python 3.12 |
| API | FastAPI + Pydantic. Model Pydantic menghasilkan JSON Schema dan OpenAPI yang dipakai UI |
| Template | Jinja2 `SandboxedEnvironment` + ruamel.yaml |
| Validasi | jsonschema, ditambah `helm`, `kubeconform`, dan `yamllint` di image worker |
| Antrean job | Worker terpisah dengan antrean berbasis PostgreSQL, tanpa Redis |
| Database | PostgreSQL dengan SQLAlchemy 2 + Alembic; SQLite untuk demo |
| Frontend | React + TypeScript (Vite) sebagai SPA yang dilayani oleh API |
| CLI | Typer, memakai engine yang sama, punya mode render lokal tanpa server |
| Auth | Authlib (OIDC, code flow + PKCE) |
| Integrasi | hvac untuk Vault/OpenBao; klien GitLab belum ditetapkan |
| Observabilitas | structlog, prometheus-client |
| Pengujian | pytest, golden-file test, Playwright (e2e), kind di CI |
| Pengemasan | Docker multi-arch, Docker Compose, Helm chart |
| CI/CD proyek | GitHub Actions (Bagian 6 poin 5); image ke GHCR sebagai `ghcr.io/<akun>/platypus`; rilis otomatis, SBOM, dan pemindaian image |
| Hosting | Dijalankan sendiri oleh pengguna |

GitHub Actions di atas adalah CI untuk repo Platypus sendiri. Adapter GitHub Actions (S-05) tetap ditunda sesuai invarian 8.

## Keputusan desain (4.7)

1. Tahap secret berjalan sinkron di API (disetujui). Nilai secret tidak pernah masuk antrean atau database. Akibatnya, retry pada tahap secret memerlukan nilai yang diisi ulang pengguna (4.8).
2. Python 3.12 dipakai untuk engine, API, worker, dan CLI. Go tidak dipakai pada v1.
3. Paket demo `compose.demo.yml` menjalankan tool bersama Keycloak dan OpenBao mode dev dengan satu user contoh. GitLab tidak termasuk. Paket ini hanya untuk mencoba, bukan untuk produksi. Statusnya S-10 (Should) dan dikerjakan di Fase 5.
4. Chart referensi `generic-service` disertakan di `/charts` agar golden path bisa diuji end-to-end (disetujui).
5. Tag image diperbarui oleh job CI yang mengubah values di repo GitOps (disetujui).
6. Lisensi final adalah Apache-2.0 (Bagian 6 poin 12). Penamaan produk, paket, dan CLI ada di `structure.md`.

## Belum ditetapkan

Pilihan berikut ditentukan pada fase yang membutuhkannya (Bagian 6 poin 5). Jangan memilih sendiri; tanyakan kepada pengguna.

- Klien GitLab: python-gitlab atau klien REST sendiri.
- OpenTelemetry: opsional.
- Alat dokumentasi: MkDocs atau Docusaurus.
- Tempat demo publik: VPS kecil atau k3s.

## Lingkungan pengembangan lokal

- Pengembangan lokal berjalan di Ubuntu (saat ini 24.04) dengan virtualenv `.venv` di root repo (Python 3.12).
- Perintah Python hanya dijalankan setelah `.venv` aktif: `source .venv/bin/activate`. Perintah `python` hanya ada di dalam venv. Di luar venv hanya ada `python3`.
- Dependensi dipasang dengan `pip install -c constraints.txt -e .[dev]`.
