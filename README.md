# Platypus

Platypus adalah generator artefak delivery self-service untuk tim yang memakai GitLab, Helm, Argo CD, dan Vault/OpenBao. Dari service spec dan environment profile, Platypus menghasilkan `.gitlab-ci.yml`, Helm values, dan manifest Argo `Application`.

> Kerangka. Isi lengkap README ditulis di tahap berikutnya.

## Nama

| Hal | Nama |
| --- | --- |
| Produk | Platypus |
| Distribusi PyPI | `platypus-cd` |
| Paket impor Python | `platypus_cd` |
| Perintah CLI | `platypus` |

## Instalasi dari checkout

Butuh Python 3.12. Jalankan dari root repo:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -c constraints.txt -e .[dev]
```

Setelah terpasang, perintah `platypus` tersedia, misalnya `platypus validate` dan `platypus render`.

## Lisensi

Apache License 2.0. Lihat [`LICENSE`](LICENSE).
