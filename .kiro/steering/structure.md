---
inclusion: always
---

# Struktur repo dan penamaan

Sumber: `docs/Perencanaan.md` bagian 4.1 dan Bagian 6. Bagian 6 menggantikan 4.1 bila ada pertentangan. Rujukan bagian lain dicantumkan per item.

## Tata letak monorepo

Repo ini berisi satu distribusi PyPI `platypus-cd` dengan satu paket impor `platypus_cd`. Kode Python berada di `src/platypus_cd/`. Folder non-Python berada di level atas.

```
src/platypus_cd/
  core/              engine: spec, renderer, profile, kontrak adapter
  adapters/          gitlab_ci, helm, argocd, vault_openbao
  api/               FastAPI
  worker/            pengolah job
  cli/               Typer
web/                 React SPA
charts/
  generic-service/   chart referensi untuk golden path (Fase 0, 4.7 poin 4)
  platypus/          chart untuk memasang tool ini (S-04, setelah MVP)
golden/              kasus uji: input dan output yang benar (4.9)
tests/               test pytest: unit, property, golden, chart, CLI, smoke repo (design engine-cli K-T6)
schemas/
  service-v1.json    JSON Schema spec, dihasilkan dari model Pydantic dan di-commit (4.9)
  kubeconform/       schema Kubernetes dan CRD Argo yang dibundel untuk validasi offline (design engine-cli K-T7)
docs/                dokumentasi
compose.yml          Docker Compose standar (F-15)
compose.demo.yml     paket demo: tool, Keycloak, OpenBao mode dev (S-10, 4.7 poin 3)
SECURITY.md          cara melaporkan kerentanan dan kebijakan penanganannya (4.6)
pyproject.toml       metadata distribusi `platypus-cd` (Bagian 6 poin 3)
constraints.txt      versi persis dependensi Python dev dan CI, dipakai `pip install -c constraints.txt -e .[dev]` (design engine-cli K-T1)
README.md            pengantar proyek (Bagian 6 poin 3)
LICENSE              teks lisensi (Bagian 6 poin 3)
Makefile             target `test` dan `lint` (Bagian 6 poin 3)
.github/workflows/   CI proyek dengan GitHub Actions (Bagian 6 poin 3 dan 5)
.gitattributes       memaksa akhir baris LF untuk golden/ dan artefak yang dihasilkan (Bagian 6 poin 12)
.gitignore           mengabaikan `.venv/`, cache, dan data coverage (design engine-cli K-T15)
```

Catatan:

- `charts/platypus` termasuk S-04, yang berada di luar scope MVP. Jangan buat sebelum gate Fase 5 lolos (invarian 8 di `tech.md`).
- `core` adalah pustaka murni tanpa I/O. Semua efek ke sistem eksternal berada di `adapters` (invarian 3).
- Folder tes adalah `tests/` di level atas (Bagian 6 poin 10, disetujui 24 November 2026 bersama `schemas/kubeconform/`, `.gitignore`, dan `constraints.txt`).
- Lokasi yang tidak disebut di sini belum ditetapkan. Tanyakan kepada pengguna sebelum membuat folder atau berkas level atas yang baru.

## Folder `golden` (4.9, Bagian 6 poin 8 dan 11)

Satu folder per kasus, dinamai sesuai nama kasus. Setiap folder kasus berisi:

- `case.yaml`, yang memuat `environment` (misalnya `environment: staging`) dan `status` bernilai `draft` atau `reviewed`. Semua kasus awal berstatus `draft`.
- `spec.yaml` dan `profile.yaml`.
- `expected/` untuk kasus positif, dengan `expected/app-repo/` untuk artefak repo aplikasi (`.gitlab-ci.yml`) dan `expected/gitops-repo/` untuk artefak repo GitOps (`helm-values/...` dan `argocd/...`) (Bagian 6 poin 11). Isinya harus identik byte demi byte dengan hasil render.
- `expected-errors.yaml` untuk kasus negatif.
- `expected-warnings.yaml` wajib untuk setiap kasus positif yang menghasilkan peringatan, termasuk `full` dan `minimal` bila tag `latest` dipakai. `warn-latest-tag` tetap menjadi kasus khusus untuk peringatan itu.

Daftar kasus:

- Kasus positif: `minimal`, `full`, `no-ingress`, `no-autoscaling`, `no-secrets`, `no-test-stage`, `override-helm`, `warn-latest-tag`.
- Kasus negatif: `invalid-name`, `invalid-port`, `max-below-min`, `ingress-without-host`, `secret-key-collides-env`, `unknown-field`, `override-touches-secrets`.

## Konvensi penamaan

Penamaan berikut wajib dipakai secara konsisten.

| Hal | Nama |
| --- | --- |
| Produk | Platypus |
| Distribusi PyPI | `platypus-cd` |
| Paket impor Python | `platypus_cd` |
| Perintah CLI | `platypus`, misalnya `platypus validate` dan `platypus render` |
| Label managed-by pada manifest Argo | `app.kubernetes.io/managed-by: platypus` |
| Image container | `ghcr.io/<akun>/platypus` |
| Branch yang dibuat tool | `platypus/<service>-<environment>` (Bagian 6 poin 4) |

Jangan memakai `platypus` sebagai nama modul impor Python karena bentrok dengan paket lain di PyPI. Selalu gunakan `platypus_cd`.

### Nama adapter

Di antarmuka (profile, API, dan label), nama adapter memakai tanda hubung. Di kode Python, nama modulnya memakai garis bawah dan berada di `platypus_cd/adapters/`.

| Nama di antarmuka | Modul Python |
| --- | --- |
| `gitlab-ci` | `platypus_cd.adapters.gitlab_ci` |
| `helm` | `platypus_cd.adapters.helm` |
| `argocd` | `platypus_cd.adapters.argocd` |
| `vault-openbao` | `platypus_cd.adapters.vault_openbao` |
