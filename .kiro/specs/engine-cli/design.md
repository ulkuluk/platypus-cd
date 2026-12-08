# Design Document

## Overview

Design ini menjelaskan cara membangun Fase 0 dan Fase 1 Platypus sesuai `requirements.md` spec `engine-cli`: kerangka repo, model `ServiceSpec` dan `Profile`, Skema_Spec, Core murni, Renderer, tiga Adapter (`gitlab-ci`, `helm`, `argocd`), Chart_Referensi, Validator_Output tanpa jaringan, CLI `platypus validate` dan `platypus render`, Penguji_Golden, serta CI_Proyek.

Urutan otoritas: Bagian 7 `docs/Perencanaan.md` (poin 1-6, keputusan tambahan dari design Fase 1, menggantikan 4.9 dan Bagian 6 bila bertentangan), lalu Bagian 6 (poin 1-19), lalu `requirements.md`, lalu bagian lain `docs/Perencanaan.md`. Penamaan dan tata letak mengikuti `.kiro/steering/structure.md`. Semua keputusan dikumpulkan di [Tabel keputusan](#tabel-keputusan). Bagian design yang bergantung pada baris tabel itu ditandai dengan rujukan `(K-n)` untuk Pertanyaan terbuka nomor n, atau `(K-Tn)` untuk pilihan alat dan implementasi. Semua baris tabel disetujui pengguna pada 24 November 2026 dan mengikat.

Prinsip design:

- Core hanya mengolah objek di memori. Membaca berkas, menulis berkas, dan menjalankan program eksternal hanya terjadi di `platypus_cd.cli`.
- Struktur spec dan profile dijaga satu kali di model Pydantic. Skema_Spec dihasilkan dari model itu. Aturan lintas-field ditulis sebagai fungsi Python biasa di Core.
- Output deterministik: urutan Issue, urutan Artefak, isi Artefak, dan Skema_Spec tidak bergantung pada waktu, zona waktu, locale, maupun sistem operasi.
- Pesan Issue tidak pernah menyalin nilai input. Pengecualian terbatas dan disebut eksplisit di bagian Error Handling.

## Architecture

### Komponen dan arah dependensi

```mermaid
flowchart TB
  subgraph cli["platypus_cd.cli (I/O)"]
    CMD["Perintah Typer: validate, render"]
    IO["io: baca YAML, tulis Artefak"]
    OV["output_validator: yamllint, helm, kubeconform"]
    RES["resources: lokasi chart dan schema"]
  end
  subgraph core["platypus_cd.core (tanpa I/O)"]
    ENG["engine: check, evaluate"]
    VS["spec_validation: Validator_Spec"]
    MOD["spec, profile: model Pydantic"]
    SCH["schema: Skema_Spec di memori"]
    RND["render: Renderer Jinja2 + ruamel.yaml"]
    CON["contract: Adapter, Issue, Artifact"]
  end
  subgraph adapters["platypus_cd.adapters"]
    REG["builtin_adapters()"]
    GL["gitlab_ci"]
    HE["helm"]
    AR["argocd"]
  end
  EXT["Program eksternal: yamllint, helm, kubeconform"]
  FILES["Berkas: spec.yaml, profile.yaml, Lokasi_Keluaran"]
  BUNDLE["Repo: charts/generic-service, schemas/kubeconform"]

  CMD --> IO
  CMD --> ENG
  CMD --> OV
  CMD --> REG
  IO --> FILES
  OV --> EXT
  OV --> RES
  RES --> BUNDLE
  ENG --> VS
  VS --> MOD
  VS --> SCH
  ENG --> CON
  REG --> GL
  REG --> HE
  REG --> AR
  GL --> RND
  HE --> RND
  AR --> RND
  GL --> CON
  HE --> CON
  AR --> CON
```

Core tidak mengimpor `platypus_cd.adapters` maupun `platypus_cd.cli`. Daftar Adapter diberikan pemanggil ke `engine.evaluate` (K-T10). Adapter mengimpor Core untuk kontrak, model, dan Renderer. Validator_Output berada di `platypus_cd.cli.output_validator` karena menjalankan program eksternal dan subpaket dibatasi pada `core`, `adapters`, dan `cli` (Requirement 1.12, K-T13).

### Tata letak modul

```
src/platypus_cd/
  __init__.py              __version__
  core/
    __init__.py            API publik Core: check, evaluate, spec_json_schema
    issues.py              Level, Issue, format path, kunci urut Issue
    artifacts.py           Repo, Artifact
    spec.py                ServiceSpec dan sub-model (strict, extra=forbid)
    profile.py             Profile, Environment, SelectedEnvironment
    schema.py              generate Skema_Spec (dict dan bytes), validator jsonschema ter-cache
    messages.py            katalog pesan bahasa Inggris per kode aturan
    spec_validation.py     Validator_Spec: struktural, lintas-field, peringatan
    quantity.py            parse quantity Kubernetes ke Decimal
    resolve.py             Placeholder_Pola, alamat image, default resources, path Artefak
    yamlio.py              pemilihan gaya skalar YAML, konfigurasi ruamel.yaml
    merge.py               deep merge untuk overrides
    render.py              Template, render_yaml, TemplateRenderError
    contract.py            Adapter (Protocol), CONTRACT_VERSION, ApplyContext, Result
    engine.py              check, evaluate
  adapters/
    __init__.py            builtin_adapters()
    gitlab_ci/__init__.py  GitLabCIAdapter
    gitlab_ci/template.py  TEMPLATE (Template ber-versi dan konstanta)
    helm/__init__.py       HelmAdapter
    helm/template.py
    argocd/__init__.py     ArgoCDAdapter
    argocd/template.py
  cli/
    __init__.py            app Typer, main()
    io.py                  baca berkas YAML, tulis Artefak secara atomik
    output_validator.py    Validator_Output
    resources.py           mencari charts/generic-service dan schemas/kubeconform
    write_schema.py        dipakai target make schema untuk menulis schemas/service-v1.json
```

Berkas level atas yang dibuat spec ini: `pyproject.toml`, `constraints.txt`, `README.md`, `LICENSE`, `SECURITY.md`, `.gitattributes`, `.gitignore`, `Makefile`, `.github/workflows/ci.yml`, `schemas/service-v1.json`, `schemas/kubeconform/`, `charts/generic-service/`, `golden/`, dan `tests/`. Semua lokasi ini tercantum di `structure.md`, termasuk `tests/` (K-T6), `schemas/kubeconform/` (K-T7), `.gitignore` (K-T15), dan `constraints.txt` (K-T1).

Isi `README.md` mengikuti baris 8 [Tabel keputusan](#tabel-keputusan), termasuk catatan rantai pasok image kaniko (K-T17), catatan image alpine (K-T18), dukungan Helm 4 saja (K-T8), dan keterbatasan push bersamaan ke branch GitOps (Bagian 7 poin 6). `SECURITY.md` memuat cara melaporkan kerentanan, kebijakan penanganannya (4.6), dan catatan rantai pasok image kaniko yang sama dengan README (K-T17).

### Alur `platypus validate`

```mermaid
sequenceDiagram
  participant U as Pengguna
  participant C as cli
  participant IO as cli.io
  participant E as core.engine
  participant A as Adapter (3)
  U->>C: platypus validate --spec S --profile P --env E
  C->>C: cek argumen yang tidak diberikan
  C->>IO: load_yaml(S), load_yaml(P)
  IO-->>C: mapping atau InputError(path, baris)
  C->>E: check(spec_data, profile_data, E, adapters)
  E->>E: Validator_Spec (profile, environment, spec, lintas-field, peringatan)
  E->>A: validate(spec, profile, env) bila tidak ada Issue error
  A-->>E: list[Issue]
  E-->>C: CheckResult(issues)
  C-->>U: cetak Issue, kode keluar 0 atau 1
```

`check` menjalankan Validator_Spec lalu operasi `validate` tiap Adapter, tanpa `render`. Dengan begitu kekurangan Profile yang bersyarat (misalnya `secrets.kind` saat `secrets` terisi) sudah terlihat di `platypus validate`. Tidak ada berkas yang ditulis (Requirement 15.1).

### Alur `platypus render`

```mermaid
sequenceDiagram
  participant U as Pengguna
  participant C as cli
  participant E as core.engine
  participant A as Adapter (3)
  participant R as core.render
  participant OV as cli.output_validator
  participant FS as Lokasi_Keluaran
  U->>C: platypus render --spec S --profile P --env E --out D
  C->>C: cek argumen, cek D belum ada atau kosong
  C->>E: evaluate(spec_data, profile_data, E, adapters)
  E->>E: check (seperti validate)
  E->>A: render(spec, profile, env) bila tidak ada Issue error
  A->>R: render_yaml(template, context, overrides)
  R-->>A: teks Artefak atau TemplateRenderError
  A-->>E: list[Artifact]
  E-->>C: EngineResult(issues, artifacts)
  alt ada Issue error dari Core
    C-->>U: cetak Issue, keluar 1, tidak menulis apa pun
  else tidak ada Issue error
    C->>OV: check(artifacts)
    OV-->>C: list[Issue]
    alt ada Issue error dari Validator_Output
      C-->>U: cetak Issue, keluar 1, tidak menulis apa pun
    else lolos
      C->>FS: tulis ke folder sementara, lalu rename ke D
      C-->>U: cetak warning dan daftar berkas, keluar 0
    end
  end
```

## Components and Interfaces

### Core: Issue dan Artifact

```python
class Level(StrEnum):
    ERROR = "error"
    WARNING = "warning"

@dataclass(frozen=True, slots=True)
class Issue:
    level: Level
    path: str        # "spec.replicas.max", "profile.environments[0].ingress_class",
                     # "adapter.helm", atau "gitops-repo/helm-values/payment-api/staging.yaml"
    message: str     # bahasa Inggris, tidak kosong, tanpa nilai input

class Repo(StrEnum):
    APP = "app-repo"
    GITOPS = "gitops-repo"

@dataclass(frozen=True, slots=True)
class Artifact:
    repo: Repo
    path: str        # path relatif POSIX, tanpa ".." dan tanpa "/" di awal
    content: str     # UTF-8, akhir baris LF, diakhiri tepat satu "\n"
    adapter: str     # nilai name Adapter pembuat
```

Nilai `Repo` sama dengan nama subfolder di Lokasi_Keluaran dan di `expected/`, sehingga CLI dan Penguji_Golden memakai `f"{artifact.repo}/{artifact.path}"` tanpa pemetaan tambahan (Requirement 8.6, 16.2, 16.4). Satu struktur `Issue` dipakai Validator_Spec, Core, Adapter, dan Validator_Output (Requirement 5.7).

Notasi path dibentuk oleh `format_path(prefix, parts)`. Key ditulis `.key`, indeks ditulis `[i]` dengan basis 0 (Requirement 5.2). Karakter tak tercetak di dalam key di-escape agar keluaran terminal tidak rusak.

Urutan Issue deterministik. Setelah duplikat dihapus, Issue diurutkan dengan kunci `(kelompok, path_natural, level, message)`. Kelompok berurutan: `profile`, pemilihan Environment, `spec`, Adapter, lalu Validator_Output. `path_natural` membandingkan indeks sebagai angka sehingga `[2]` berada sebelum `[10]` (Requirement 5.4, K-27).

### Core: Kontrak_Adapter

```python
CONTRACT_VERSION = "1"

@dataclass(frozen=True)
class SelectedEnvironment:
    index: int             # posisi di Profile.environments, untuk path Issue Profile
    env: Environment

class Adapter(Protocol):
    name: str              # "gitlab-ci", "helm", "argocd"
    contract_version: str  # "1"

    def validate(self, spec: ServiceSpec, profile: Profile,
                 environment: SelectedEnvironment) -> list[Issue]: ...
    def render(self, spec: ServiceSpec, profile: Profile,
               environment: SelectedEnvironment) -> list[Artifact]: ...
    def apply(self, spec: ServiceSpec, profile: Profile,
              environment: SelectedEnvironment, ctx: ApplyContext) -> Result: ...
```

- Parameter ketiga `environment` menambah sketsa 4.2, yang hanya menerima `spec` dan `profile`. Adapter membutuhkan Environment terpilih dan indeksnya untuk path Issue (K-23).
- `contract_version` berupa string bilangan bulat mayor. Core hanya menjalankan Adapter dengan versi yang ada di `SUPPORTED_CONTRACT_VERSIONS = {"1"}`. Versi lain menghasilkan satu Issue `error` dengan path `adapter.<name>` tanpa memanggil Adapter itu (K-25).
- Ketiga Adapter di spec ini mengimplementasikan `apply` sebagai no-op yang mengembalikan `Result(changed=False)`. Core tidak pernah memanggil `apply` (Requirement 8.2, 8.10, K-5).
- Adapter yang didefinisikan di luar `platypus_cd.core` cukup memenuhi Protocol ini dan dimasukkan ke daftar yang diberikan ke `evaluate`. Tidak ada perubahan di `core/` (Requirement 8.5).

### Core: engine

```python
@dataclass(frozen=True)
class CheckResult:
    issues: tuple[Issue, ...]
    spec: ServiceSpec | None
    profile: Profile | None
    environment: SelectedEnvironment | None

@dataclass(frozen=True)
class EngineResult:
    issues: tuple[Issue, ...]
    artifacts: tuple[Artifact, ...]   # kosong bila ada Issue error

def check(spec_data: Mapping[str, object], profile_data: Mapping[str, object],
          environment: str, adapters: Sequence[Adapter]) -> CheckResult: ...
def evaluate(spec_data: Mapping[str, object], profile_data: Mapping[str, object],
             environment: str, adapters: Sequence[Adapter]) -> EngineResult: ...
```

Langkah `evaluate`:

1. Jalankan `check`. Bila ada Issue `error`, kembalikan Issue tanpa Artefak (Requirement 6.5).
2. Untuk setiap Adapter sesuai urutan daftar, panggil `render` di dalam `try`. `TemplateRenderError` menjadi satu Issue sesuai Requirement 9.11. Exception lain menjadi satu Issue sesuai Requirement 8.7. Adapter berikutnya tetap dijalankan agar laporan lengkap (K-26).
3. Bila dua Artefak memiliki `repo` dan `path` yang sama, Core mengembalikan Issue `error` dengan path `adapter.<name>` untuk Adapter kedua.
4. Bila ada Issue `error`, Artefak dibuang seluruhnya. Bila tidak, Artefak diurutkan dengan kunci `(repo, path)` (K-27).

Pemeriksaan kemurnian: `core/` tidak mengimpor `os`, `subprocess`, `socket`, `pathlib`, `shutil`, maupun `io` untuk berkas. Core juga tidak memakai `posixpath.relpath` dan `posixpath.abspath`, karena keduanya memanggil `os.getcwd`. Test AST memeriksa impor ini, dan test runtime memasang penjaga pada `builtins.open`, `socket.socket`, dan `subprocess.Popen` selama `check` dan `evaluate` berjalan (Requirement 8.2).

### Core: Validator_Spec

Validator_Spec (`spec_validation.validate_inputs`) bekerja dalam lima tahap. Semua tahap dijalankan tanpa berhenti pada pelanggaran pertama (Requirement 5.3).

| Tahap | Isi | Syarat jalan |
| --- | --- | --- |
| 1. Profile | Model `Profile` (strict, extra=forbid), Placeholder_Pola yang dikenal, nama Environment unik | Selalu |
| 2. Environment | Cari `environment` di `Profile.environments`. Bila tidak ada, satu Issue dengan path `profile.environments` | Tahap 1 tanpa Issue `error` |
| 3. Spec struktural | Skema_Spec dengan jsonschema, lalu model `ServiceSpec` | Selalu |
| 4. Peringatan | `image.tag` bernilai `latest`, termasuk dari default | `image` berupa mapping dan `image.tag` tidak ada atau berupa string |
| 5. Lintas-field | Aturan Requirement 3, hasil pola namespace, akhiran domain | Tahap 3 tanpa Issue `error` pada field yang terlibat; aturan yang butuh Profile juga butuh tahap 1 dan 2 lolos |

Pembagian aturan (K-3):

- Aturan per field (tipe, wajib, field tidak dikenal, pola, panjang, rentang, jumlah entri) dinyatakan di model `ServiceSpec` dan otomatis ikut ke Skema_Spec.
- Aturan lintas-field dan aturan yang butuh Profile ada di `spec_validation.py` sebagai fungsi biasa: `replicas.max >= replicas.min`, `limits >= requests`, `secrets` unik, `secrets` tidak bentrok dengan `env`, `ingress.host` wajib bila `enabled`, akhiran `domain_suffix`, key terlarang di `overrides`, dan hasil `namespace_pattern` yang harus berupa label DNS-1123.

Penggabungan hasil jsonschema dan Pydantic di tahap 3 (Requirement 7.3, 7.8):

1. Validator jsonschema dibangun sekali dari Skema_Spec di memori (`Draft202012Validator`), lalu `iter_errors` mengumpulkan semua pelanggaran.
2. Model `ServiceSpec` dijalankan pada data yang sama. Error Pydantic dipetakan dari `loc` dan `type`.
3. Kedua hasil dinormalkan menjadi pasangan `(path, kode_aturan)` lalu digabung. Setiap path paling banyak mendapat satu Issue struktural. Bila satu field melanggar beberapa aturan, kode dengan prioritas tertinggi dipakai: tipe, lalu wajib atau tidak dikenal, lalu enum, lalu pola, lalu panjang atau rentang (K-14).
4. Pemetaan khusus untuk kata kunci yang melaporkan objek induk: `required` menghasilkan path field yang hilang, `additionalProperties` menghasilkan satu path per key yang tidak dikenal, dan `propertyNames` menghasilkan satu path per key `env` yang melanggar.
5. Pesan diambil dari `messages.py` berdasarkan kode aturan dan parameter dari skema (misalnya batas 1 dan 65535). Teks pesan dari jsonschema dan Pydantic tidak pernah dipakai karena keduanya bisa memuat nilai input.

Pola ditulis dengan `^...$`. Pustaka jsonschema di Python memakai `re.search`, sehingga `$` juga cocok sebelum `\n` terakhir. Model memeriksa pola dengan pencocokan penuh. Akibatnya Skema_Spec bisa menerima string berakhiran `\n` yang ditolak model. Arah selisih ini diizinkan Requirement 7.4 dan 7.5, dan property test menjaga agar tidak ada selisih ke arah sebaliknya.

### Core: Skema_Spec

- `schema.spec_json_schema()` memanggil `ServiceSpec.model_json_schema(by_alias=True)` dengan generator kustom kecil yang menambahkan `$schema` draft 2020-12 dan `$id` (konstanta `urn:platypus-cd:schema:service:v1`, berupa URN sehingga tidak perlu di-host dan tidak berubah setelah dipublikasikan), serta tidak menulis `default: null` untuk field dengan default dinamis (`replicas.max`, `resources.*`, `ingress.host`) (K-12, K-28).
- `schema.spec_json_schema_bytes()` menghasilkan `json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"` dalam UTF-8. Hasilnya tidak bergantung pada OS, zona waktu, atau locale (Requirement 7.7).
- Validator_Spec memakai skema di memori, bukan membaca `schemas/service-v1.json`. Test memastikan berkas yang di-commit identik byte demi byte dengan `spec_json_schema_bytes()`, sehingga validasi di memori sama dengan validasi terhadap berkas (Requirement 7.2, 7.3, K-24).
- Bila generator Pydantic tidak menghasilkan kata kunci yang dibutuhkan (misalnya `propertyNames` untuk key `env`), kata kunci itu ditambahkan lewat `json_schema_extra` di model. Property konsistensi model dan skema menjaga keduanya tetap sejalan.

### Core: resolve

Fungsi murni yang dipakai bersama oleh ketiga Adapter dan Validator_Spec:

| Fungsi | Hasil | Requirement |
| --- | --- | --- |
| `substitute(pattern, service, env)` | Ganti setiap `{service}` dan `{env}` | 6.6 |
| `unknown_placeholders(pattern)` | Daftar penanda `{...}` selain dua di atas | 6.14 |
| `image_address(repository, registry_host)` | Tambahkan host bila segmen pertama bukan host (`.`, `:`, atau `localhost`) | 6.9, 6.10 |
| `effective_resources(spec, profile)` | Default per field dari `Profile.defaults.resources` | 6.7, 6.8 |
| `values_path(spec, profile, env)` | `gitops.values_path` setelah substitusi | 10.2, 12.10 |
| `app_path(spec, profile, env)` | `gitops.app_path` setelah substitusi | 11.1 |
| `value_file_ref(values_path, chart_path)` | Path relatif dari folder `chart_path` ke `values_path`, dihitung per segmen tanpa `os` | 11.7 |
| `gitops_repo_url(profile)` | `<host_url>/<gitops.repo>.git` | 11.5, 12.12 |

Karena `values_path` dihitung di satu fungsi, path yang diubah job `update-gitops` selalu sama dengan path Artefak Helm values (Requirement 12.10). Adapter tidak saling bergantung.

`value_file_ref` adalah fungsi murni berbasis segmen:

1. Pecah `chart_path` dan `values_path` (setelah substitusi) dengan `split("/")`.
2. Hitung k, jumlah segmen awal yang sama di kedua daftar.
3. Hasil = `".."` sebanyak `len(chart) - k`, diikuti `values[k:]`, digabung dengan `/`. Bila daftar hasil kosong, hasilnya `.`, sama dengan `posixpath.relpath`.

Fungsi ini tidak menormalkan path. Segmen kosong (`a//b`, `/` di awal atau akhir), segmen `.`, dan segmen `..` ditolak lebih dulu oleh validasi Profile untuk `gitops.chart_path`, `gitops.values_path`, dan `gitops.app_path` (K-31). Pilihan ini paling sederhana karena keputusan 31 sudah menolak `..` dan memilih validasi daripada normalisasi diam-diam, sehingga aturan yang sama diperluas ke segmen kosong dan `.`. Substitusi `{service}` dan `{env}` tidak bisa membuat segmen kosong atau `.`, karena keduanya label DNS-1123 yang tidak kosong.

| `chart_path` | `values_path` | Hasil |
| --- | --- | --- |
| `charts/generic-service` | `helm-values/payment-api/staging.yaml` | `../../helm-values/payment-api/staging.yaml` (sama dengan `valueFiles` contoh 4.9) |
| `charts/generic-service` | `charts/generic-service/values/staging.yaml` | `values/staging.yaml` |
| `infra/charts/generic-service` | `infra/values/payment-api.yaml` | `../../values/payment-api.yaml` |
| `generic-service` | `staging.yaml` | `../staging.yaml` |

Di test, `posixpath.relpath` boleh dipakai sebagai oracle. Untuk dua path relatif, `relpath` menggabungkan keduanya dengan cwd yang sama sehingga hasilnya tidak bergantung pada cwd.

### Core: Renderer

Renderer mengubah satu Template ber-versi menjadi teks Artefak.

```python
@dataclass(frozen=True)
class Template:
    adapter: str        # nilai name Adapter, misalnya "helm"
    version: str        # misalnya "1.0.0"
    source: str         # teks Jinja2 yang menghasilkan YAML
    constants: Mapping[str, str]   # misalnya image kaniko, image alpine, paket apk

def render_yaml(template: Template, context: Mapping[str, object],
                overrides: Mapping[str, object] | None = None,
                merge_at: tuple[str, ...] = ()) -> str: ...
```

Pipeline:

```mermaid
flowchart LR
  CTX["context: dict, str, int, bool"] --> J["ImmutableSandboxedEnvironment<br/>StrictUndefined, finalize=yaml_scalar"]
  T["Template.source"] --> J
  J --> TXT["Teks YAML"]
  TXT --> L["ruamel.yaml round-trip load<br/>preserve_quotes"]
  L --> M["deep_merge overrides<br/>di merge_at"]
  M --> D["ruamel.yaml dump<br/>indent 2/4/2, width besar"]
  D --> H["Header versi + isi"]
```

1. Lingkungan Jinja2 adalah `ImmutableSandboxedEnvironment` (subkelas `SandboxedEnvironment`) dengan `undefined=StrictUndefined`, `autoescape=False`, `trim_blocks=True`, `lstrip_blocks=True`, dan `finalize=yaml_scalar` (Requirement 9.1).
2. Template dibuat dengan `from_string(template.source)`. Sumber Template adalah konstanta milik Adapter. Nilai dari spec dan profile hanya masuk lewat `context` dan tidak pernah dijadikan sumber Template, sehingga sintaks Jinja2 di dalam nilai tetap berupa teks (Requirement 9.2, 9.3).
3. Setiap `{{ ... }}` di Template harus menghasilkan satu skalar YAML utuh, yaitu berada setelah `key: ` atau `- ` dan diakhiri akhir baris. Nilai yang perlu digabung, misalnya perintah kaniko, disusun di dalam satu ekspresi dengan operator `~`. Test statis memeriksa aturan ini untuk setiap Template.
4. `yaml_scalar(value)` hanya menerima `str`, `int`, dan `bool`. Tipe lain melempar error yang menjadi `TemplateRenderError`. Untuk `str`, gayanya dipilih oleh `yamlio.scalar_style`:
   - plain bila string tidak kosong, tidak diawali atau diakhiri spasi, tanpa karakter kontrol, dan hasil load ulang `k: <s>` serta `- <s>` dengan aturan YAML 1.2 dan YAML 1.1 sama persis dengan string asal;
   - single-quoted bila tidak bisa plain tetapi tanpa baris baru dan karakter kontrol;
   - double-quoted dengan escape untuk sisanya.
   Pemeriksaan YAML 1.1 mencegah nilai seperti `yes`, `on`, atau `08` dibaca sebagai bool atau angka oleh konsumen yang memakai aturan YAML 1.1 (Requirement 9.9).
5. Teks hasil Jinja2 di-load dengan ruamel.yaml round-trip (`preserve_quotes=True`). Error parse menjadi `TemplateRenderError`.
6. Bila `overrides` tidak kosong, `merge.deep_merge` menggabungkannya di `merge_at` (`()` untuk Helm values, `("spec",)` untuk Argo `Application`). String dari overrides yang tidak aman sebagai plain dibungkus sebagai string ber-kutip dengan oracle yang sama.
7. Dump memakai `indent(mapping=2, sequence=4, offset=2)`, `width` besar agar baris panjang tidak dilipat, `allow_unicode=True`, tanpa `---`. Baris kosong antar job di `.gitlab-ci.yml` dipertahankan oleh mode round-trip.
8. Hasil akhir adalah `header + "\n" + body`, dengan `header = f"# Dihasilkan oleh template {adapter}@{version}. Ubah lewat spec, bukan manual."`. `adapter` dan `version` diambil dari objek `Template`, sehingga mengganti versi di `template.py` Adapter mengubah header tanpa menyentuh Core (Requirement 9.7, 9.8). Akhir baris selalu `\n` dan teks diakhiri tepat satu `\n`.

Semantik `deep_merge(base, override)` (K-2, K-30):

- Bila kedua nilai pada path yang sama berupa map, keduanya digabung per key secara rekursif.
- Selain itu nilai dari override menggantikan nilai dasar, termasuk list dan `null`.
- Key baru ditambahkan di akhir map pada levelnya, dalam urutan override.

### Adapter_Helm

- `name = "helm"`, `contract_version = "1"`, Template `helm@1.0.0`.
- `validate`: memeriksa field Profile yang dibutuhkan. `registry.host`, `gitops.values_path`, `defaults.resources`, dan `ingress_class` sudah wajib di model Profile. `secrets.kind` dan `secret_path_pattern` hanya wajib bila `spec.secrets` tidak kosong, sehingga pemeriksaannya ada di sini dengan path seperti `profile.secrets.kind` dan `profile.environments[0].secret_path_pattern` (Requirement 10.18, K-22).
- `render`: menyusun context lalu memanggil `render_yaml(..., overrides=spec.overrides.helm)`. Path Artefak dari `resolve.values_path`, repo `gitops-repo`.

Bentuk Helm values mengikuti urutan Requirement 10.3. Bentuknya tetap untuk semua kasus, kecuali blok `secrets` (K-1):

| Kunci | Isi |
| --- | --- |
| `nameOverride` | `name` |
| `image` | `repository` dari `image_address`, `tag` setelah default |
| `containerPort` | `port` |
| `replicaCount` | `replicas.min` |
| `autoscaling` | Selalu empat kunci. `enabled` true hanya bila `max > min` |
| `resources` | Empat nilai setelah default per field |
| `env` | List `name`/`value` dalam urutan key di spec. List kosong `[]` bila `env` kosong |
| `secrets` | Hanya ditulis bila `spec.secrets` tidak kosong: `provider`, `path`, `keys` |
| `ingress` | Selalu `enabled`, `className`, `tls`, `path`. `host` ditulis hanya bila diisi |
| `probes` | `path` |

### Adapter_ArgoCD

- `name = "argocd"`, Template `argocd@1.0.0`, Artefak di `resolve.app_path`, repo `gitops-repo`.
- Isi mengikuti contoh 4.9 dengan perubahan Bagian 6 poin 13: header versi dan `metadata.name` `{service}-{env}`.
- `spec.source.helm.valueFiles` berisi satu entri `resolve.value_file_ref(...)`.
- `syncPolicy` adalah konvensi Template v1.0.0, bukan nilai infra. `overrides.argocd` boleh mengubahnya karena hanya `project` dan `destination` yang dilarang (K-31).
- `overrides.argocd` digabung di `("spec",)`, sehingga `apiVersion`, `kind`, dan `metadata` tidak bisa diubah (Requirement 11.11).
- `metadata.labels` hanya berisi `app.kubernetes.io/managed-by: platypus`.

### Adapter_GitLab_CI

- `name = "gitlab-ci"`, Template `gitlab-ci@1.0.0`, satu Artefak `.gitlab-ci.yml` di repo `app-repo`.
- Konstanta Template (`TEMPLATE.constants`) menjadi bagian dari versi Template `gitlab-ci@1.0.0` (Requirement 12.17, K-T17, K-T18):

  | Konstanta | Nilai | Dipakai di |
  | --- | --- | --- |
  | `kaniko_image` | `ghcr.io/osscontainertools/kaniko:v1.29.2-debug` | `build.image.name` |
  | `alpine_image` | `alpine:3.24` | `update-gitops.image` |
  | `apk_packages` | `git yq-go` | `update-gitops.before_script` |

  Path executor `/kaniko/executor` di image fork diasumsikan sama dengan upstream dan diverifikasi saat implementasi. Konstanta berupa tag tanpa digest. Digest yang dipin hanya muncul di perintah verifikasi di README dan `SECURITY.md` (K-T17). Image tidak bisa diganti lewat Profile pada Fase 1; penggantian lewat Profile ditunda setelah MVP.
- `validate`: memeriksa `git.host_url`, `gitops.repo`, `gitops.branch`, `gitops.values_path`. Semuanya sudah wajib di model Profile, jadi pemeriksaan ini hanya aktif bila Adapter dipanggil langsung dengan Profile yang dibangun tanpa validasi. Karena Core menjalankan `validate` Adapter setelah Profile lolos, tidak ada Issue ganda (Requirement 12.15).
- Isi mengikuti contoh 4.9 dengan identitas commit `$GITLAB_USER_EMAIL` dan `$GITLAB_USER_LOGIN` (Requirement 12.16). Job `test` dan entri `test` di `stages` hanya ditulis bila `ci.test.command` tidak kosong.
- Alamat clone disusun `resolve.gitops_repo_url` lalu disisipi `oauth2:${GITOPS_TOKEN}@` setelah skema (Requirement 12.12, 12.13).
- Urutan `script` job `update-gitops` (Requirement 12.11, 12.19, K-32, Bagian 7 poin 4):
  1. `git clone --branch <gitops.branch> <alamat bertoken> gitops`
  2. `cd gitops`
  3. `yq -i '.image.tag = strenv(CI_COMMIT_SHORT_SHA)' <values_path>`
  4. `git config user.email $GITLAB_USER_EMAIL`
  5. `git config user.name $GITLAB_USER_LOGIN`
  6. `git diff --quiet || git commit -am 'update image tag <service> <env>'`
  7. `git push origin <gitops.branch>`

  `apk add --no-cache git yq-go` berada di `before_script`, sama dengan contoh 4.9, sehingga clone adalah entri pertama `script`. Clone memakai `--branch <gitops.branch>` dari field Profile yang sama dengan tujuan `git push`, sehingga `yq` mengubah berkas di branch yang kemudian di-push, walau `gitops.branch` bukan branch default repo GitOps. Tidak ada entri lain yang menjalankan `git clone`.
- Langkah commit bersyarat (Requirement 12.11, K-32). Bila berkas Helm values tidak berubah, `git diff --quiet` keluar 0, commit dilewati, dan `git push` tidak mengirim apa pun, sehingga pipeline yang diulang tidak gagal. Tidak ada entri lain yang menjalankan `git commit`.
- Keterbatasan yang tidak diperbaiki di Fase 1 dan dicatat di README (Bagian 7 poin 6): dua pipeline yang push ke branch GitOps yang sama secara bersamaan dapat saling menolak push. Template tidak menambahkan `git pull --rebase` atau retry.
- Entri clone, entri commit, dan entri push masing-masing disusun dalam satu ekspresi Jinja2 dengan operator `~`, sesuai aturan satu skalar utuh per `{{ ... }}`. Contoh entri clone: `- {{ "git clone --branch " ~ gitops_branch ~ " " ~ clone_url ~ " gitops" }}`. `yaml_scalar` memeriksa string utuh. `'`, `|`, `$`, `{`, dan `}` di tengah string bukan indikator YAML, sehingga untuk nama service, Environment, dan branch yang sah hasilnya plain, sama seperti `git clone ...` dan `git commit -am '...'` di contoh 4.9. Bila pemeriksaan round-trip gagal untuk suatu nilai, gaya kutip dipilih otomatis. Property 25 memeriksa hasil parse, bukan gaya skalar.

Isi `expected/app-repo/.gitlab-ci.yml` kasus `full` (Requirement 17.8). Byte pastinya ditetapkan oleh golden. Perbedaan terhadap contoh 4.9 ada di image kaniko, image alpine, paket apk, `--branch` pada clone (`gitops.branch: main` dari profile 4.9), identitas commit, dan langkah commit:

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
    name: ghcr.io/osscontainertools/kaniko:v1.29.2-debug
    entrypoint: ['']
  script:
    - /kaniko/executor --context $CI_PROJECT_DIR --dockerfile $CI_PROJECT_DIR/Dockerfile --destination $IMAGE:$CI_COMMIT_SHORT_SHA
  rules:
    - if: $CI_COMMIT_BRANCH == 'main'

update-gitops:
  stage: update-gitops
  image: alpine:3.24
  before_script:
    - apk add --no-cache git yq-go
  script:
    - git clone --branch main https://oauth2:${GITOPS_TOKEN}@git.example.com/group/infra.git gitops
    - cd gitops
    - yq -i '.image.tag = strenv(CI_COMMIT_SHORT_SHA)' helm-values/payment-api/staging.yaml
    - git config user.email $GITLAB_USER_EMAIL
    - git config user.name $GITLAB_USER_LOGIN
    - git diff --quiet || git commit -am 'update image tag payment-api staging'
    - git push origin main
  rules:
    - if: $CI_COMMIT_BRANCH == 'main'
```

Kasus_Positif lain memakai bentuk job `build` dan `update-gitops` yang sama, termasuk clone `--branch`, commit bersyarat, dan konstanta Template. Yang berbeda hanya nilai dari spec dan profile. `no-test-stage` tidak memuat job `test` dan entri `test` di `stages`.

### Validator_Output (`platypus_cd.cli.output_validator`)

```python
def check_artifacts(artifacts: Sequence[Artifact], resources: Resources,
                    timeout_s: float = 60.0) -> list[Issue]: ...
```

1. Artefak ditulis ke folder sementara dengan tata letak `app-repo/` dan `gitops-repo/`. Objek Artefak tidak diubah (Requirement 14.11).
2. `yamllint` dijalankan untuk semua Artefak dengan `sys.executable -m yamllint -f parsable --strict -d <config>`. Konfigurasi berupa konstanta Python: `extends: default`, `document-start` dan `line-length` dinonaktifkan (K-T9).
3. Untuk setiap Artefak Helm values: `helm lint --strict --kube-version 1.36.1 <chart> -f <values>` dan `helm template <release> <chart> -f <values> --kube-version 1.36.1`. Hasil `helm template` diperiksa `kubeconform` (Requirement 14.2, 14.3). Versi Kubernetes adalah satu konstanta `KUBERNETES_VERSION = "1.36.1"` di `output_validator` (K-7). `--kube-version` selalu diberikan eksplisit pada `helm lint` dan `helm template`, sehingga hasil tidak bergantung pada nilai bawaan Helm.
4. Untuk setiap Artefak Argo `Application`: `kubeconform` dengan schema CRD yang dibundel (Requirement 14.9).
5. `kubeconform` dijalankan dengan `-strict`, `-kubernetes-version 1.36.1`, `-output json`, dan dua `-schema-location` lokal: `schemas/kubeconform/v1.36.1-standalone-strict/` dan schema CRD. Lokasi bawaan kubeconform yang mengunduh dari internet tidak dipakai, dan opsi untuk mengabaikan schema yang hilang tidak dipakai. Resource tanpa schema di bundel menjadi Issue `error` (Requirement 14.6, 14.7, K-34).
6. Variabel lingkungan `HELM_CACHE_HOME`, `HELM_CONFIG_HOME`, dan `HELM_DATA_HOME` diarahkan ke folder sementara agar konfigurasi pengguna tidak ikut berpengaruh.
7. Program dicari dengan `shutil.which` pada `PATH`, kecuali `yamllint` yang dijalankan dari interpreter Python yang sama. Program yang tidak ada menghasilkan satu Issue `error` yang menyebut nama program, dan pemeriksaan yang memerlukannya tidak dianggap lolos (Requirement 14.8).
8. Semua pemeriksaan dijalankan sampai selesai. Issue diurutkan per Artefak lalu per alat (`yamllint`, `helm lint`, `kubeconform`).

Bentuk Issue Validator_Output (K-34): `level=error`, `path=<repo>/<path Artefak>`, dan `message` diawali nama alat, lalu path Artefak, nomor baris bila ada, dan ringkasan temuan. Contoh: `yamllint: gitops-repo/argocd/payment-api-staging.yaml:7:3: wrong indentation (indentation)`. Temuan level WARNING dari `yamllint` dan `helm lint` diperlakukan sebagai error lewat `--strict`.

Perilaku Helm v4.2.4 yang diperiksa lokal pada chart uji, dengan `HELM_*_HOME` diarahkan ke folder sementara (K-T8):

- `helm lint --strict --kube-version 1.36.1` keluar 1 bila ada `[WARNING]` (misalnya API `policy/v1beta1` yang deprecated) atau `[ERROR]`, dan keluar 0 bila hanya ada `[INFO]`. Tanpa `--strict`, warning tidak membuat gagal.
- Format baris: `[WARNING] templates/pdb.yaml: <pesan>`, atau `[ERROR] templates/: <chart>/templates/cm.yaml:6:15` yang diikuti baris lanjutan berindentasi, lalu ringkasan `Error: 1 chart(s) linted, 1 chart(s) failed`.
- Parser `helm lint` mengelompokkan setiap baris `[WARNING]` atau `[ERROR]` beserta baris lanjutan berindentasi di bawahnya menjadi satu temuan, lalu satu Issue per temuan. Baris `[INFO]` dan baris ringkasan `Error: ...` tidak menjadi Issue. Bila keluar non-nol tanpa temuan yang bisa dipetakan, satu Issue berisi kode keluar dibuat.
- `helm template --kube-version` menerima `1.36.1` dan `v1.36.1`, dan `.Capabilities.KubeVersion.Version` menjadi `v1.36.1`. Tanpa flag ini, nilai bawaannya mengikuti versi pustaka klien Helm (`v1.36.0` di v4.2.4). Karena itu flag selalu diberikan, pada `helm template` maupun `helm lint`, agar hasil tidak bergantung pada versi Helm.
- Hanya Helm 4 yang diuji (v4.2.4). Helm 3 tidak diuji, dan README menyatakannya (K-T8).
- Contoh keluaran rekaman untuk unit test parser diambil dari Helm v4.2.4.

`cli.resources` mencari `charts/generic-service/Chart.yaml` dan `schemas/kubeconform/` dengan naik dari lokasi paket `platypus_cd` sampai root checkout repo. Bila tidak ditemukan, Validator_Output mengembalikan Issue `error` yang menyebut resource yang hilang. Pengemasan chart dan schema ke dalam wheel ditunda ke Fase 5 (K-T16).

### CLI (`platypus_cd.cli`)

```
platypus validate --spec <berkas> --profile <berkas> --env <nama>
platypus render   --spec <berkas> --profile <berkas> --env <nama> --out <folder>
```

- Semua opsi dideklarasikan opsional di Typer lalu diperiksa sendiri, agar satu pesan bisa menyebut setiap input yang tidak diberikan (Requirement 15.8). Typer dibuat dengan `pretty_exceptions_enable=False` agar traceback tidak menampilkan isi variabel lokal (K-T11).
- `cli.io.load_yaml(path)` memakai ruamel.yaml mode `safe` dengan aturan YAML 1.2. Key ganda, tag tidak dikenal, dokumen kosong, dan dokumen yang bukan mapping menjadi `InputError`. Pesan `InputError` hanya memuat path berkas dan, untuk kesalahan YAML, nomor baris dari `problem_mark`. Teks exception ruamel.yaml tidak dicetak karena bisa memuat potongan isi berkas (Requirement 15.7, 16.12).
- Kanal keluaran: Issue dan pesan error ke stderr dengan format `<level> <path>: <message>`. Daftar berkas yang ditulis dan pesan `No issues found.` ke stdout. Tidak ada warna (K-35).
- Kode keluar: `0` bila tidak ada Issue `error`, `1` bila ada Issue `error` dari Core atau Validator_Output, `2` untuk kesalahan input (argumen kurang, berkas tidak ada, YAML tidak valid, Lokasi_Keluaran tidak kosong).
- Penulisan Artefak (K-36): `--out` wajib. Folder itu harus belum ada atau kosong. CLI menulis semua Artefak ke folder sementara di induk yang sama memakai `write_bytes(content.encode("utf-8"))` agar LF tidak diubah di Windows. Setelah semua berhasil, folder sementara di-rename menjadi `--out`. Bila penulisan gagal di tengah jalan, folder sementara dihapus dan `--out` tidak berubah.
- Exception tak terduga ditangkap di `main()`. CLI mencetak `internal error (<NamaKelas>)` tanpa teks exception, lalu keluar dengan kode 1.

### Chart_Referensi (`charts/generic-service`)

| Berkas | Isi |
| --- | --- |
| `Chart.yaml` | `apiVersion: v2`, `name: generic-service`, `version: 0.1.0`, `type: application` |
| `values.yaml` | Bentuk kontrak values dengan nilai netral: `nameOverride: ""`, image `app:latest`, `containerPort: 8080`, `replicaCount: 1`, autoscaling dan ingress nonaktif, `env: []`, `resources: {}`, `probes.path: /healthz`. Tanpa blok `secrets` |
| `templates/_helpers.tpl` | `generic-service.name` = `nameOverride` atau nama chart, dipotong 63 karakter; label `app.kubernetes.io/name` dan `app.kubernetes.io/instance` |
| `templates/deployment.yaml` | `apps/v1`. `replicas` dari `replicaCount` hanya bila autoscaling nonaktif. Port bernama `http`, `env`, `resources`, readiness dan liveness `httpGet` ke `probes.path` |
| `templates/service.yaml` | `v1`, `ClusterIP`, `port` = `containerPort`, `targetPort: http` |
| `templates/ingress.yaml` | `networking.k8s.io/v1`, hanya bila `ingress.enabled`. `pathType: Prefix`. TLS hanya bila `ingress.tls`, `secretName` = `ingress.tlsSecretName` atau `<name>-tls` |
| `templates/hpa.yaml` | `autoscaling/v2`, hanya bila `autoscaling.enabled`. Target CPU `Utilization` |

Blok `secrets` tidak dirujuk template mana pun, sehingga keberadaannya tidak mengubah manifest (Requirement 13.11). Kunci pengganti nama Secret TLS adalah `ingress.tlsSecretName` (Requirement 13.12, K-33).

### Penguji_Golden dan laporan sesi test

- `tests/golden/test_golden.py` membuat test pytest ber-parameter dari folder langsung di bawah `golden/`. Berkas di root `golden/` diabaikan.
- Ada dua test per kasus, dengan id parameter berupa nama kasus:
  - `test_golden_artifacts[<kasus>]`, untuk semua kasus dan tanpa marker, sehingga juga berjalan di job `test-windows`. Test ini memeriksa kelengkapan berkas dan aturan "tepat satu dari `expected/` dan `expected-errors.yaml`", membaca `case.yaml` dengan model ketat (`environment`, `status`), memanggil `core.evaluate` dengan `builtin_adapters()`, lalu membandingkan hasilnya.
    - Kasus positif: himpunan `"<repo>/<path>"` harus sama dengan himpunan berkas di `expected/`, isi dibandingkan sebagai bytes, dan pasangan `(level, path)` warning dibandingkan dengan `expected-warnings.yaml`.
    - Kasus negatif: pasangan `(level, path)` Issue `error` dibandingkan dengan `expected-errors.yaml`. Warning tidak dibandingkan (K-38).
  - `test_golden_output_validation[<kasus>]`, hanya untuk Kasus_Positif dan bermarker `external_tools`. Test ini memanggil `core.evaluate` sendiri, menjalankan Validator_Output pada Artefak hasilnya, dan lolos bila tidak ada Issue `error`. Test ini tidak bergantung pada hasil `test_golden_artifacts`.
- Setiap kasus dan setiap jenis test adalah item pytest terpisah, sehingga kegagalan satu kasus tidak menghentikan kasus lain (Requirement 18.11).
- Pesan kegagalan selalu menyebut nama kasus dan path Artefak atau berkas yang bermasalah.
- `tests/conftest.py` mengumpulkan data sesi lalu mencetaknya lewat hook `pytest_terminal_summary`: daftar kasus `draft` (Requirement 19.4), durasi per Kasus_Positif dari awal `evaluate` sampai Validator_Output selesai yang diukur di `test_golden_output_validation` (Requirement 21), dan laporan gate Fase 0 (Requirement 22.7, 22.10). Laporan ini tidak mengubah hasil test.
- Hasil `helm lint --strict --kube-version 1.36.1` untuk values bawaan chart di laporan gate diambil dari test chart di sesi pytest yang sama (K-42).

### CI_Proyek (`.github/workflows/ci.yml`)

| Job | Runner | Langkah |
| --- | --- | --- |
| `lint` | `ubuntu-latest` | Setup Python 3.12, `pip install -c constraints.txt -e .[dev]`, `make lint` |
| `test` | `ubuntu-latest` | Setup Python 3.12, `pip install -c constraints.txt -e .[dev]`, pasang `helm` v4.2.4 dan `kubeconform` v0.8.0 dari arsip rilis resmi dengan verifikasi SHA-256, lalu `make test` di dalam network namespace tanpa jaringan |
| `test-windows` | `windows-latest` | Setup Python 3.12, `pip install -c constraints.txt -e .[dev]`, `python -m pytest -m "not external_tools"`. Ini menjalankan `test_golden_artifacts` untuk semua kasus, sehingga byte golden diperiksa di Windows |

Pemasangan alat di job `test` (K-T8):

- Helm: `https://get.helm.sh/helm-v4.2.4-linux-amd64.tar.gz`, diverifikasi dengan berkas `helm-v4.2.4-linux-amd64.tar.gz.sha256sum` resmi.
- kubeconform: aset `kubeconform-linux-amd64.tar.gz` dari rilis v0.8.0, diverifikasi dengan berkas `CHECKSUMS` rilis yang sama. Aset `kubeconform-windows-amd64.zip` tersedia untuk kontributor Windows, tetapi job `test-windows` tidak memasangnya.
- yamllint 1.38.0 terpasang sebagai dependensi Python lewat `constraints.txt`.
- Pengunduhan dan verifikasi selesai sebelum langkah `make test`, yaitu sebelum jaringan diblokir.

- Pemicu: `push` dan `pull_request` (Requirement 1.13).
- Job `lint` dan `test` berjalan paralel. `test` tetap berjalan walau `lint` gagal, dan workflow gagal bila salah satunya gagal (K-10).
- `make test` menjalankan `coverage run -m pytest` lalu `coverage report --fail-under=80` dengan cakupan baris untuk `platypus_cd/core`, `platypus_cd/adapters/gitlab_ci`, `platypus_cd/adapters/helm`, dan `platypus_cd/adapters/argocd` saja (Requirement 22.1, 22.2, K-43).
- Selisih Skema_Spec, `helm lint` chart, golden, CLI offline, dan durasi semuanya berupa test pytest di `make test`, jadi workflow hanya memanggil `make lint` dan `make test` (Requirement 1.9).
- Pemblokiran jaringan (K-T12):
  - Utama: langkah `make test` dijalankan dengan `sudo unshare --net` lalu kembali ke user runner. Program eksternal tertahan oleh network namespace. Di dalam pytest, fixture autouse juga menolak `socket.connect` untuk kode Python.
  - Cadangan, bila `sudo unshare --net` tidak berjalan di runner GitHub: fixture autouse penolak socket untuk kode Python, `kubeconform` hanya dengan `-schema-location` lokal tanpa lokasi bawaan yang mengunduh, serta `HELM_CACHE_HOME`, `HELM_CONFIG_HOME`, dan `HELM_DATA_HOME` di folder sementara. Pada cadangan ini program eksternal tidak diblokir di tingkat jaringan. Jaminan offline untuk program eksternal hanya berasal dari konfigurasi tersebut.
- Tidak ada filter berdasarkan berkas yang berubah (Requirement 22.6).

### Makefile

| Target | Perintah |
| --- | --- |
| `lint` | `python -m ruff check src tests` dan `python -m ruff format --check src tests` |
| `test` | `python -m coverage run -m pytest` lalu `python -m coverage report` |
| `schema` | `python -m platypus_cd.cli.write_schema schemas/service-v1.json`. Modul kecil di `cli` menulis bytes dari `core.spec_json_schema_bytes()`, tanpa redirect shell yang bisa mengubah encoding di Windows |

Setiap resep berupa satu perintah `python -m ...` agar bisa dijalankan sama persis di Windows tanpa `make` (K-11).

## Data Models

### ServiceSpec

Semua model memakai `ConfigDict(strict=True, extra="forbid")`. Tidak ada konversi tipe, dan `null` eksplisit ditolak sebagai tipe salah. "Tidak diisi" berarti key tidak ada (K-15). Alias dipakai untuk `cpuTarget` dan `deployBranch`.

| Field | Tipe Python | Aturan di model dan Skema_Spec |
| --- | --- | --- |
| `version` | `Literal[1]` | `const: 1` |
| `name` | `str` | Label DNS-1123 `^[a-z0-9]([-a-z0-9]*[a-z0-9])?$`, panjang 1-40 |
| `description` | `str = ""` | Maksimal 200 karakter (code point) |
| `image.repository` | `str` | Tata bahasa nama reference Docker tanpa tag dan digest: host opsional (`.`, `:`, atau `localhost`), lalu komponen huruf kecil dipisah `/` (K-16) |
| `image.tag` | `str = "latest"` | Pola tag Docker `^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$` (K-16) |
| `port` | `int` | 1-65535 |
| `replicas.min` | `int = 1` | 1 sampai 2147483647 |
| `replicas.max` | `int`, default dinamis | 1 sampai 2147483647, default = `min` diterapkan setelah validasi |
| `replicas.cpuTarget` | `int = 80` | 10-95 |
| `resources.{requests,limits}.{cpu,memory}` | `str`, default dari Profile | Pola quantity tanpa tanda: angka desimal, lalu satu sufiks `Ki Mi Gi Ti Pi Ei`, `n u m k M G T P E`, atau eksponen `e<n>` (K-16) |
| `env` | `dict[str, str] = {}` | Key `^[A-Z_][A-Z0-9_]*$`, maksimal 50 entri |
| `secrets` | `list[str] = []` | Elemen `^[A-Z_][A-Z0-9_]*$` |
| `ingress.enabled` | `bool = False` | |
| `ingress.host` | `str`, opsional | Subdomain DNS-1123 huruf kecil, maksimal 253, label maksimal 63, label terakhir diawali huruf sehingga IPv4 ditolak, tanpa wildcard dan titik akhir (K-13) |
| `ingress.tls` | `bool = True` | |
| `ingress.path`, `probes.path` | `str = "/"`, `str = "/healthz"` | `^/\S*$` |
| `ci.dockerfile` | `str = "Dockerfile"` | Path relatif `[A-Za-z0-9._/-]`, tanpa segmen `..`, tidak diawali `/` (K-16) |
| `ci.test.command` | `str = ""` | Satu baris, tanpa karakter kontrol, tanpa spasi di awal dan akhir. String kosong berarti tanpa stage test (K-15) |
| `ci.deployBranch` | `str = "main"` | `[A-Za-z0-9._/-]`, tanpa `..`, tidak diawali `-` atau `/` (K-16) |
| `overrides.helm`, `overrides.argocd` | `dict[str, Any] = {}` | Object bebas. Key non-string ditolak |

Round-trip (Requirement 2.17): `to_data(spec) = spec.model_dump(by_alias=True, exclude_none=True)`. Field dengan default dinamis disimpan sebagai `None` sampai diterapkan, sehingga `exclude_none` menghapusnya dan validasi ulang menghasilkan objek yang setara.

### Profile dan Environment

| Field | Wajib | Aturan |
| --- | --- | --- |
| `git.host_url` | Ya | `^https?://` diikuti host dan port opsional, tanpa path dan tanpa `/` di akhir (K-31) |
| `registry.host` | Ya | Host dengan port opsional |
| `gitops.repo` | Ya | Dua segmen atau lebih `[A-Za-z0-9._-]` dipisah `/`, tidak diakhiri `.git` |
| `gitops.branch` | Ya | Sama dengan aturan `ci.deployBranch` |
| `gitops.chart_path` | Ya | Path relatif POSIX, tanpa `/` di awal dan akhir, tanpa segmen kosong, `.`, maupun `..` (K-31) |
| `gitops.values_path`, `gitops.app_path` | Ya | Path relatif POSIX berakhiran `.yaml`, tanpa `/` di awal, tanpa segmen kosong, `.`, maupun `..`, Placeholder_Pola hanya `{service}` dan `{env}` (K-31) |
| `argocd.namespace`, `argocd.project` | Ya | String tidak kosong |
| `secrets.kind` | Bila `spec.secrets` terisi | `openbao` atau `vault` |
| `secrets.addr`, `secrets.mount` | Tidak | String bila diisi. Tidak dipakai di Fase 1 |
| `defaults.resources` | Ya | Empat quantity, aturan sama dengan spec |
| `enforce_domain_suffix` | Ya | `bool` |
| `environments` | Ya | Minimal satu entri, `name` unik |
| `environments[].name` | Ya | Label DNS-1123, panjang 1-22, agar `{service}-{env}` paling panjang 63 (K-21) |
| `environments[].argocd_destination` | Ya | String tidak kosong |
| `environments[].namespace_pattern` | Ya | Placeholder_Pola yang dikenal. Hasil substitusi harus label DNS-1123 |
| `environments[].domain_suffix` | Ya | Hostname, aturan sama dengan `ingress.host` |
| `environments[].ingress_class` | Ya | String tidak kosong |
| `environments[].secret_path_pattern` | Bila `spec.secrets` terisi | Placeholder_Pola yang dikenal |

Semua string wajib harus tidak kosong. String kosong menghasilkan Issue di path field itu (K-22).

### Berkas golden

```yaml
# case.yaml (model ketat: hanya dua field ini)
environment: staging
status: draft
```

```yaml
# expected-errors.yaml dan expected-warnings.yaml: list pasangan level dan path
- level: error
  path: spec.port
```

Isi kasus (K-37):

| Kasus | Perbedaan dari `full` |
| --- | --- |
| `full` | Contoh spec dan profile 4.9 tanpa perubahan |
| `minimal` | Hanya `version`, `name`, `image.repository`, `port` |
| `no-ingress` | `ingress.enabled: false`, tanpa `host`, `tag` eksplisit bukan `latest` |
| `no-autoscaling` | `replicas.max` sama dengan `replicas.min` |
| `no-secrets` | Tanpa `secrets`, sehingga Helm values tanpa blok `secrets` |
| `no-test-stage` | `ci.test.command: ""` |
| `override-helm` | `overrides.helm` berisi map bersarang dan satu list, misalnya `ingress.tlsSecretName` dan `podAnnotations` |
| `warn-latest-tag` | Spec sederhana tanpa secrets dan ingress dengan `image.tag: latest` eksplisit |
| Kasus negatif | Turunan `no-ingress` dengan tepat satu pelanggaran. `unknown-field` memakai `replicas.maximum` |

Kasus positif selain `full`, `minimal`, dan `warn-latest-tag` memakai `tag` eksplisit selain `latest`, sehingga tidak punya `expected-warnings.yaml`. Kasus negatif juga memakai tag eksplisit.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

Generator Hypothesis yang dipakai di bagian ini dijelaskan di Testing Strategy: `valid_inputs` (spec, profile, dan nama Environment yang valid), `tricky_str` (string berisi sintaks Jinja2, nilai khusus YAML 1.1 dan 1.2, `:`, `#`, baris baru, Unicode), katalog mutasi spec dan profile, serta Nilai_Canary.

### Property 1: Input valid tidak menghasilkan error

*For any* spec, profile, dan nama Environment dari `valid_inputs`, `check` mengembalikan nol Issue `error`. Bila `image.tag` diisi selain `latest`, daftar Issue kosong.

**Validates: Requirements 2.1, 4.4, 5.6, 6.1, 6.2**

### Property 2: Satu pelanggaran field spec menghasilkan tepat satu error di path-nya

*For any* input valid dan satu mutasi dari katalog mutasi spec (nilai di luar aturan, tipe lain, field wajib dihapus, field tidak dikenal disisipkan, `secrets` bukan list atau berisi non-string), `check` mengembalikan tepat satu Issue `error`, dan path-nya sama dengan path yang dicatat mutasi itu.

**Validates: Requirements 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 2.10, 2.11, 2.12, 2.13, 2.14, 2.15, 2.19, 2.20, 7.8, 20.1**

### Property 3: Satu pelanggaran Profile menghasilkan tepat satu error dan mencegah render

*For any* input valid dan satu mutasi dari katalog mutasi profile (field dihapus, field tidak dikenal, tipe lain, `secrets.kind` tidak sah, Placeholder_Pola tidak dikenal), `evaluate` dengan Adapter pengintai mengembalikan tepat satu Issue `error` dengan path berawalan `profile.` yang sama dengan path mutasi, nol Artefak, dan tidak ada pemanggilan `render`.

**Validates: Requirements 6.4, 6.5, 6.11, 6.12, 6.13, 6.14, 6.15**

### Property 4: Pelanggaran independen dilaporkan bersama

*For any* input valid dan himpunan berisi k mutasi spec atau profile pada path yang berbeda dan tidak saling bergantung, satu kali `check` mengembalikan tepat k Issue `error` dengan k path yang berbeda dan sama dengan path mutasi.

**Validates: Requirements 5.2, 5.3**

### Property 5: Setiap Issue berbentuk sah

*For any* data spec dan profile mentah, termasuk data acak yang bukan spec, setiap Issue dari `check` dan `evaluate` memiliki `level` tepat `error` atau `warning`, pesan tidak kosong, dan path berawalan `spec.`, `profile.`, atau `adapter.`. Path juga boleh tepat `spec` atau `profile` bila akar spec atau Profile bukan mapping.

**Validates: Requirements 5.1, 5.5**

### Property 6: Model dan Skema_Spec konsisten

*For any* data spec mentah dari generator "hampir valid" (input valid dengan nol atau lebih mutasi), bila model `ServiceSpec` menerima data itu maka validasi jsonschema terhadap Skema_Spec juga menerimanya. Ekuivalennya, data yang ditolak Skema_Spec juga ditolak model.

**Validates: Requirements 7.4, 7.5**

### Property 7: Isi overrides bebas kecuali key terlarang

*For any* objek bersarang acak (map, list, string, angka, bool, `null`) di `overrides.helm` dan `overrides.argocd`, `check` tidak mengembalikan Issue untuk path di bawah `overrides` bila objek itu tidak memuat key level atas `secrets` (Helm) atau `project` dan `destination` (Argo). Bila memuat key terlarang, `check` mengembalikan tepat satu Issue `error` per key terlarang dengan path key tersebut.

**Validates: Requirements 2.16, 3.10, 3.11, 3.12, 7.9**

### Property 8: Replica dan autoscaling

*For any* input valid dengan `replicas.min` dan `replicas.max` acak (termasuk `max` tidak diisi), `check` mengembalikan Issue `error` di `spec.replicas.max` jika dan hanya jika `max < min`. Bila tidak ada error, Helm values memuat `autoscaling.enabled` true jika dan hanya jika `max` efektif lebih besar dari `min`, dengan `max` efektif sama dengan `min` saat tidak diisi.

**Validates: Requirements 3.1, 3.13, 10.9, 10.10**

### Property 9: Perbandingan quantity berdasarkan besaran

*For any* pasangan quantity `requests` dan `limits` untuk `cpu` dan `memory`, masing-masing dari spec atau dari `Profile.defaults.resources`, `check` mengembalikan Issue `error` di `spec.resources.limits.<field>` jika dan hanya jika besaran `limits` lebih kecil dari besaran `requests` menurut oracle `Decimal`. Dua representasi dengan besaran sama (misalnya `500m` dan `0.5`, `1Ki` dan `1024`) tidak pernah menghasilkan error.

**Validates: Requirements 3.2, 3.3, 3.4**

### Property 10: Nama secret ganda dan bentrok dengan env

*For any* input valid yang `secrets`-nya disisipi nama ganda dan nama yang sama dengan key `env` pada indeks acak, `check` mengembalikan tepat satu Issue `error` di `spec.secrets` bila ada nama ganda, dan satu Issue `error` di `spec.secrets[i]` untuk setiap indeks i yang namanya sama dengan key `env`.

**Validates: Requirements 3.5, 3.6**

### Property 11: Host ingress dan akhiran domain

*For any* input valid dengan `ingress.enabled`, `ingress.host` (termasuk tidak diisi), `domain_suffix`, dan `enforce_domain_suffix` acak, `check` mengembalikan Issue `error` di `spec.ingress.host` jika dan hanya jika (`enabled` true dan host tidak diisi) atau (`enforce_domain_suffix` true, host diisi, dan oracle `host == s or host.endswith("." + s)` bernilai false).

**Validates: Requirements 3.7, 3.8, 3.9**

### Property 12: Peringatan tag `latest`

*For any* input valid dengan `image.tag` acak atau tidak diisi, `check` mengembalikan tepat satu Issue `warning` di `spec.image.tag` bila tag tidak diisi atau sama persis dengan `latest`, dan nol Issue `warning` di path itu untuk tag lain.

**Validates: Requirements 4.1, 4.2, 4.3**

### Property 13: Field opsional yang tidak diisi sama dengan nilai default

*For any* input valid dan subset acak field opsional, menghapus field itu dari spec menghasilkan Artefak yang identik byte demi byte dengan spec yang mengisi field itu dengan nilai default-nya, termasuk default per field `resources` dari Profile.

**Validates: Requirements 2.18, 6.7, 6.8**

### Property 14: Round-trip ServiceSpec

*For any* input valid, `ServiceSpec` hasil validasi yang diubah dengan `to_data` lalu divalidasi ulang menghasilkan nol Issue `error` dan objek yang sama dengan objek pertama.

**Validates: Requirements 2.17**

### Property 15: Environment yang tidak ada

*For any* profile valid dengan daftar nama Environment acak dan nama yang diminta di luar daftar itu, `check` mengembalikan tepat satu Issue `error` pemilihan Environment yang pesannya memuat nama yang diminta dan setiap nama di daftar.

**Validates: Requirements 6.3**

### Property 16: Substitusi pola dan alamat image

*For any* pola yang hanya memakai `{service}` dan `{env}`, nama service, dan nama Environment, `resolve.substitute` sama dengan oracle `str.replace` berurutan. *For any* `image.repository` valid dan `registry.host`, `resolve.image_address` sama dengan oracle aturan Bagian 6 poin 14. Path Artefak Helm, path Artefak Argo, `secrets.path`, dan `spec.destination.namespace` sama dengan hasil oracle tersebut.

**Validates: Requirements 6.6, 6.9, 6.10, 10.2, 11.1, 11.9**

### Property 17: Determinisme

*For any* input valid atau tidak valid, dua kali pemanggilan `check` dan `evaluate` menghasilkan daftar Issue yang sama (urutan, level, path, pesan) dan Artefak yang identik byte demi byte. Dua kali generate Skema_Spec menghasilkan bytes yang sama.

**Validates: Requirements 5.4, 7.7, 9.5**

### Property 18: Sintaks template di nilai tetap literal

*For any* input valid yang salah satu nilai string-nya (di spec, profile, atau overrides) diganti string berisi `{{ ... }}`, `{% ... %}`, atau `{# ... #}`, setiap Artefak yang memuat nilai itu, setelah di-parse, memuat string yang sama persis dan tidak memuat hasil evaluasinya.

**Validates: Requirements 9.2, 9.3**

### Property 19: Header versi Template

*For any* input valid, baris pertama setiap Artefak sama dengan `# Dihasilkan oleh template <name>@<version>. Ubah lewat spec, bukan manual.`, dengan `name` dan `version` diambil dari Adapter dan Template pembuatnya.

**Validates: Requirements 9.7, 11.12, 12.2**

### Property 20: Proyeksi Helm values

*For any* input valid tanpa `overrides.helm`, Adapter_Helm menghasilkan tepat satu Artefak `gitops-repo`. Hasil parse-nya memiliki kunci level atas dalam urutan kontrak, dan setiap kunci sama dengan proyeksi oracle dari spec, profile, dan Environment: `nameOverride`, `image`, `containerPort`, `replicaCount`, `resources`, `ingress`, `probes`, serta blok `secrets` yang hanya berisi `provider`, `path`, dan `keys` dengan `keys` sama dengan `secrets` di spec.

**Validates: Requirements 9.4, 9.10, 10.1, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 10.11, 10.12, 10.13, 10.14, 10.15, 10.17, 20.5**

### Property 21: Nilai env tetap string

*For any* map `env` dengan nilai dari `tricky_str`, hasil parse Helm values dengan aturan YAML 1.2 dan YAML 1.1 sama-sama memberi list `env` dengan satu entri per key dalam urutan spec, dan setiap `value` bertipe string yang sama persis dengan nilai di spec.

**Validates: Requirements 9.9, 10.11**

### Property 22: Deep merge overrides

*For any* Helm values dasar hasil render dan objek `overrides.helm` acak tanpa key terlarang, hasil parse Artefak sama dengan oracle `reference_merge(base, override)`. *For any* objek `overrides.argocd` acak tanpa key terlarang, hasil parse Argo `Application` sama dengan oracle yang menggabungkan override ke `spec`, dan `apiVersion`, `kind`, serta `metadata` tidak berubah.

**Validates: Requirements 10.16, 11.11**

### Property 23: Proyeksi Argo Application

*For any* input valid tanpa `overrides.argocd`, Adapter_ArgoCD menghasilkan tepat satu Artefak `gitops-repo` yang hasil parse-nya sama dengan proyeksi oracle: `apiVersion`, `kind`, `metadata.name` = `<service>-<env>`, `metadata.namespace`, label managed-by, `spec.project`, `spec.source` (`repoURL`, `targetRevision`, `path`), `spec.destination.server`, dan `spec.syncPolicy`.

**Validates: Requirements 8.6, 11.2, 11.3, 11.4, 11.5, 11.6, 11.8, 11.10**

### Property 24: Referensi valueFiles kembali ke path Helm values

*For any* `chart_path` dan `values_path` relatif yang valid, entri tunggal `spec.source.helm.valueFiles` sama dengan oracle `posixpath.relpath(values_path_tersubstitusi, chart_path)` dan memenuhi `posixpath.normpath(posixpath.join(chart_path, entry)) == values_path_tersubstitusi`.

**Validates: Requirements 11.7**

### Property 25: Proyeksi `.gitlab-ci.yml`

*For any* input valid, Adapter_GitLab_CI menghasilkan tepat satu Artefak `app-repo` dengan path `.gitlab-ci.yml`. Hasil parse-nya memiliki kunci level atas `stages`, `variables`, `test` (hanya bila `ci.test.command` tidak kosong), `build`, `update-gitops` dalam urutan itu. `stages`, `variables.IMAGE`, perintah kaniko, `rules`, `script` job `test` (sama persis dengan `ci.test.command` untuk nilai dari `tricky_str` yang sah), entri pertama `script` job `update-gitops` sama persis dengan `git clone --branch <gitops.branch> <alamat bertoken> gitops` dan entri kedua sama persis dengan `cd gitops`, keduanya sebelum `yq`, tidak ada entri `git clone` lain, entri commit bersyarat `git diff --quiet || git commit -am 'update image tag <service> <env>'` sesuai Requirement 12.11 dan posisinya setelah `yq` dan kedua `git config`, `git push origin <gitops.branch>` sebagai entri terakhir, tidak ada entri `git commit` lain, dan identitas commit sama dengan proyeksi oracle. `GITOPS_TOKEN` hanya muncul sebagai `${GITOPS_TOKEN}`.

**Validates: Requirements 12.1, 12.3, 12.4, 12.5, 12.6, 12.7, 12.8, 12.9, 12.11, 12.13, 12.16, 12.19**

### Property 26: Konsistensi antar Artefak

*For any* input valid, job `update-gitops` memuat tepat satu perintah `yq` dan path berkasnya sama dengan path Artefak Helm values. Alamat clone setelah `oauth2:${GITOPS_TOKEN}@` dihapus sama dengan `spec.source.repoURL` di Argo `Application`.

**Validates: Requirements 12.10, 12.12, 12.18**

### Property 27: Tanpa nilai infra yang di-hardcode

*For any* input valid dari generator yang semua nilai infra, nama service, dan nama Environment-nya berbeda dari contoh 4.9, Artefak `.gitlab-ci.yml` tidak memuat `registry.example.com`, `git.example.com`, `group/infra`, `payment-api`, maupun `staging`, dan memuat nilai host registry, host Git, `gitops.repo`, `gitops.branch`, `ci.deployBranch`, `ci.dockerfile`, nama service, dan nama Environment dari input.

**Validates: Requirements 12.14**

### Property 28: Core tanpa I/O

*For any* input (valid maupun tidak), menjalankan `check` dan `evaluate` dengan penjaga yang membuat `builtins.open`, `socket.socket`, dan `subprocess.Popen` melempar error tidak pernah memicu penjaga tersebut, dan tidak ada operasi `apply` Adapter yang dipanggil.

**Validates: Requirements 8.2**

### Property 29: Exception Adapter terisolasi

*For any* jenis exception, operasi (`validate` atau `render`), dan posisi Adapter palsu di daftar, `evaluate` tidak meneruskan exception, mengembalikan tepat satu Issue `error` dengan path `adapter.<name>` yang pesannya menyebut name Adapter dan nama operasi, tidak memuat teks exception, dan tidak mengembalikan Artefak.

**Validates: Requirements 8.7**

### Property 30: Nilai_Canary tidak bocor

*For any* Nilai_Canary yang disisipkan ke `secrets` berbentuk map, ke elemen `secrets` yang bukan string, atau ke `overrides.helm.secrets`, tidak ada pesan maupun path Issue dari `check`, keluaran stdout dan stderr `platypus validate`, keluaran `platypus render`, maupun isi Artefak yang memuat Nilai_Canary itu.

**Validates: Requirements 20.2, 20.3, 20.4, 20.6**

### Property 31: CLI saat ada error

*For any* input yang menghasilkan setidaknya satu Issue `error` di Core, `platypus validate` dan `platypus render` keluar dengan kode 1 dan mencetak setiap Issue sebagai `<level> <path>: <message>` dalam urutan yang dikembalikan Core. `platypus render` tidak membuat Lokasi_Keluaran dan tidak memanggil Validator_Output.

**Validates: Requirements 15.3, 15.6, 16.7, 16.8**

### Property 32: Pesan error YAML hanya path dan nomor baris

*For any* berkas spec atau profile yang dibuat tidak valid sebagai YAML pada baris acak dan memuat Nilai_Canary di baris itu, keluaran `platypus validate` dan `platypus render` memuat path berkas dan nomor baris yang benar, tidak memuat Nilai_Canary maupun isi baris, dan kode keluar 2.

**Validates: Requirements 15.7, 16.12**

### Property 33: Tata letak dan isi berkas keluaran

*For any* daftar Artefak acak dengan path unik dan isi Unicode berakhir LF, penulis Artefak CLI membuat tepat berkas `<out>/<repo>/<path>` untuk setiap Artefak, tidak ada berkas lain, dan isi setiap berkas sama byte demi byte dengan `content.encode("utf-8")`.

**Validates: Requirements 16.2, 16.3, 16.4, 16.5**

## Error Handling

### Kategori error

| Sumber | Bentuk | Kode keluar CLI | Artefak ditulis |
| --- | --- | --- | --- |
| Argumen tidak diberikan | Satu pesan menyebut setiap opsi yang kurang | 2 | Tidak |
| Berkas tidak ada atau tidak bisa dibaca | Pesan dengan path berkas | 2 | Tidak |
| YAML tidak valid, kosong, atau bukan mapping | Pesan dengan path berkas dan nomor baris, tanpa isi baris | 2 | Tidak |
| Lokasi_Keluaran sudah berisi berkas | Pesan dengan path folder | 2 | Tidak |
| Validator_Spec (spec, profile, Environment) | Issue `spec.*` atau `profile.*` | 1 bila ada error | Tidak |
| `validate` Adapter, versi kontrak tidak didukung, path Artefak ganda | Issue `adapter.<name>` | 1 | Tidak |
| `TemplateRenderError` | Satu Issue `adapter.<name>` berisi `<name>@<versi>` | 1 | Tidak |
| Exception lain dari Adapter | Satu Issue `adapter.<name>` berisi name, operasi, dan nama kelas exception | 1 | Tidak |
| Program eksternal tidak ada, timeout, atau keluar non-nol tanpa keluaran yang bisa dipetakan | Issue berisi nama alat, path Artefak, dan kode keluar atau "timeout" | 1 | Tidak |
| Chart_Referensi atau schema bundel tidak ditemukan | Issue berisi resource yang hilang | 1 | Tidak |
| Gagal menulis berkas | Pesan dengan path, folder sementara dihapus | 1 | Tidak |
| Exception tak terduga di CLI | `internal error (<NamaKelas>)` | 1 | Tidak |

### Aturan pesan

- Pesan Issue disusun dari katalog `core/messages.py` berdasarkan kode aturan dan parameter dari skema atau model (batas angka, pola, nama field). Nilai input tidak pernah disalin ke pesan. Ini menutup Requirement 20.4 secara umum, tidak hanya untuk path `secrets` (K-18).
- Pengecualian yang boleh muncul di pesan: nama Environment yang diminta dan daftar nama Environment (Requirement 6.3), name Adapter, nama operasi, nama kelas exception, `<adapter>@<versi>`, path berkas yang diberikan pengguna, dan baris keluaran alat eksternal tentang Artefak. Artefak tidak memuat nilai secret (Requirement 20.5), sehingga keluaran alat tentang Artefak juga tidak memuatnya.
- `str()` dari `pydantic.ValidationError`, error jsonschema, error ruamel.yaml, dan exception Adapter tidak pernah dicetak, karena teks itu bisa memuat nilai input.
- Typer dibuat tanpa pretty exceptions sehingga traceback tidak menampilkan variabel lokal (K-T11).
- Fase 1 tidak menulis log. Semua keluaran berupa pesan CLI di atas.

## Testing Strategy

### Pendekatan

Framework test adalah pytest, sesuai `tech.md`. Property-based testing cocok untuk spec ini karena Core dan Adapter adalah fungsi murni dengan ruang input besar: string bebas, map bersarang, quantity, path, dan pola. Bagian yang menyentuh program eksternal, chart, CI, dan isi repo diuji dengan test contoh, integrasi, dan smoke.

| Jenis | Cakupan | Alat |
| --- | --- | --- |
| Property | Property 1-33 | Hypothesis (K-T5) |
| Unit | Katalog pesan, `format_path`, parser quantity, `scalar_style`, pemetaan error jsonschema dan Pydantic, parser keluaran `yamllint`, `helm lint`, `kubeconform` dari contoh keluaran yang direkam, aturan `{{ }}` di Template, sidik jari Template (K-6) | pytest |
| Golden byte | `test_golden_artifacts` untuk 8 Kasus_Positif dan 7 Kasus_Negatif: himpunan path, bytes, warning, dan error. Tanpa marker, berjalan juga di Windows | pytest |
| Golden Validator_Output | `test_golden_output_validation` untuk 8 Kasus_Positif, marker `external_tools`, termasuk pengukuran durasi Requirement 21 | pytest, program eksternal |
| Integrasi chart | `helm lint --strict --kube-version 1.36.1` dan `helm template --kube-version 1.36.1` untuk values bawaan dan values setiap Kasus_Positif; pemeriksaan Deployment, Service, Ingress, HPA, probe; blok `secrets` tidak mengubah manifest; `ingress.tlsSecretName` | pytest, `helm` |
| Integrasi CLI offline | `platypus validate` dan `platypus render` sebagai subprocess untuk setiap Kasus_Positif, hasil dibandingkan dengan `expected/` | pytest, network namespace (K-T12) |
| Determinisme lintas lingkungan | Subprocess dengan `TZ` dan `LANG` berbeda; job Windows membandingkan byte golden | pytest |
| Smoke repo | `pyproject.toml`, `constraints.txt` (setiap baris berbentuk `nama==versi` dan memuat semua dependensi langsung di `pyproject.toml`), `LICENSE` (hash teks Apache-2.0), `README.md`, `SECURITY.md`, `.gitattributes`, `.gitignore`, workflow, folder `src/platypus_cd`, tidak ada impor `platypus`, isi `golden/`, schema bundel, Skema_Spec sama dengan hasil generate | pytest |
| Hook laporan | Daftar `draft`, durasi, laporan gate Fase 0 diuji dengan fixture `pytester` | pytest |

### Konfigurasi property test

- Setiap property diimplementasikan oleh satu test Hypothesis.
- Profil Hypothesis `ci` di `tests/conftest.py`: `max_examples` minimal 100, `derandomize=True` agar hasil CI bisa diulang, `deadline=None`.
- Setiap test diberi komentar dengan format: `# Feature: engine-cli, Property <n>: <judul property>`.
- Test property yang memanggil CLI (Property 30-32) memakai `typer.testing.CliRunner` di dalam proses dan Validator_Output palsu, sehingga tetap murah dijalankan 100 kali.

### Catatan untuk daftar tugas

Saat `tasks.md` dibuat nanti, semua task property test ditandai opsional, kecuali task untuk Property 17 (Determinisme), Property 18 (Sintaks template di nilai tetap literal), Property 28 (Core tanpa I/O), Property 30 (Nilai_Canary tidak bocor), dan Property 32 (Pesan error YAML hanya path dan nomor baris). Kelima property itu wajib.

### Generator utama

- `valid_inputs()`: spec, profile, dan nama Environment yang memenuhi semua aturan. Generator menyusun nilai dari strategi per field (nama DNS-1123, quantity dengan berbagai sufiks, map `env` sampai 50 entri, `secrets` unik dan tidak bentrok, host yang berakhir dengan `domain_suffix` bila penegakan aktif).
- `spec_mutations()` dan `profile_mutations()`: daftar fungsi `(data) -> (data_baru, path_yang_diharapkan)`. Setiap mutasi melanggar tepat satu aturan. Katalog ini dipakai Property 2, 3, 4, dan 6.
- `tricky_str()`: string dengan sintaks Jinja2, `true`, `yes`, `on`, `null`, `~`, `08`, `0x1F`, `1e3`, `2024-01-01`, `: `, ` #`, `- `, kutip, baris baru, tab, dan Unicode.
- `canary()`: string acak unik dengan awalan tetap, misalnya `CANARY-<hex>`.

### Struktur folder tes (K-T6)

```
tests/
  conftest.py            profil Hypothesis, penjaga socket, hook laporan sesi
  strategies.py          generator bersama
  unit/core/
  unit/adapters/
  unit/cli/
  property/              satu berkas per kelompok property
  golden/test_golden.py  test_golden_artifacts dan test_golden_output_validation
  chart/test_chart.py
  cli/test_cli_offline.py
  repo/test_repo_layout.py
```

Test yang butuh `helm` atau `kubeconform` diberi marker `external_tools`. Di `tests/golden/`, hanya `test_golden_output_validation` yang bermarker. Job `test` Linux menjalankan semua test. Job `test-windows` menjalankan `-m "not external_tools"`, termasuk perbandingan byte golden. Bila program eksternal tidak ada di mesin kontributor, test tersebut gagal dengan pesan yang menyebut programnya, bukan di-skip (K-38).

### Cakupan

`coverage run -m pytest` lalu `coverage report` dengan `fail_under = 80`, cakupan baris, dan `include` hanya `src/platypus_cd/core/*`, `src/platypus_cd/adapters/gitlab_ci/*`, `src/platypus_cd/adapters/helm/*`, dan `src/platypus_cd/adapters/argocd/*` (Requirement 22.1, 22.2, K-T4).

## Tabel keputusan

Nomor 1-43 sama dengan nomor di "Pertanyaan terbuka" `requirements.md`. Nomor T1-T18 adalah pilihan alat dan implementasi. Setiap usulan memilih opsi yang paling sederhana dan paling aman.

Kolom Status: `Disetujui` berarti disetujui pengguna pada 24 November 2026. Semua baris berstatus Disetujui, dan detail design bertanda `(K-n)` atau `(K-Tn)` mengikat. Keputusan tambahan pada baris 7, 32, T8, T17, dan T18 juga tercatat di Bagian 7 `docs/Perencanaan.md`.

Versi dan tautan di baris 7, T7, T8, T17, dan T18 diperiksa pada 24 November 2026.

| No | Status | Topik | Usulan | Alasan | Alternatif | Rujukan |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Disetujui | Isi golden selain `full` | Helm values berbentuk tetap. `autoscaling` selalu empat kunci. `ingress` selalu memuat `enabled`, `className`, `tls`, `path`, dan `host` hanya bila diisi. Blok `secrets` dihilangkan bila `secrets` kosong | Template hampir tanpa cabang; chart selalu menemukan kuncinya; path secret yang tidak dipakai tidak ditulis | Hilangkan blok `ingress` dan `autoscaling` saat nonaktif; tulis `secrets` dengan `keys: []` | PT 1; Req 10.3, 10.12, 17.13 |
| 2 | Disetujui | Semantik deep merge | Map digabung rekursif. Nilai lain, termasuk list dan `null`, menggantikan nilai dasar. `project` dan `destination` di `overrides.argocd` ditolak walau nilainya sama | Sama dengan cara Helm menggabungkan values; mudah diprediksi | List disambung; `null` menghapus key | PT 2; Req 3.11, 3.12, 10.16, 11.11 |
| 3 | Disetujui | Peran jsonschema | Model `ServiceSpec` dan Skema_Spec memuat aturan per field saja. Aturan lintas-field berupa fungsi Python di Core | Skema tetap hasil generate murni sehingga konsistensi dua arah terjaga | Nyatakan sebagian aturan lintas-field di skema dengan `if`/`then` | PT 3; Req 7.4, 7.5 |
| 4 | Disetujui | Pemilihan adapter per profile | Tidak masuk Fase 1. Ketiga Adapter selalu dijalankan. `enabled_adapters` dipertimbangkan di Fase 2 | Profile tetap sama dengan contoh 4.9 | Field opsional `enabled_adapters` sekarang | PT 4 |
| 5 | Disetujui | `apply` pada adapter tanpa efek samping | No-op yang mengembalikan `Result(changed=False)`. Core tidak memanggilnya | Kontrak seragam untuk semua Adapter | Lempar `NotImplementedError` | PT 5; Req 8.10 |
| 6 | Disetujui | Kenaikan versi Template | Setiap perubahan teks Template atau konstantanya menaikkan versi semver: patch untuk format, minor untuk kunci baru, mayor untuk perubahan kontrak values. Test sidik jari (sha256 sumber dan konstanta per versi) gagal bila isi berubah tanpa versi baru | Header selalu mencerminkan isi Template | Naikkan versi hanya bila output berubah | PT 6; Req 9.8 |
| 7 | Disetujui | Versi Kubernetes untuk validasi output | `1.36.1`, sama dengan versi server cluster lab (v1.36.1). Satu konstanta `KUBERNETES_VERSION = "1.36.1"` dipakai untuk folder `schemas/kubeconform/v1.36.1-standalone-strict/`, `kubeconform -kubernetes-version 1.36.1`, `helm template --kube-version 1.36.1`, dan `helm lint --strict --kube-version 1.36.1`, sehingga pemeriksaan deprecation memakai versi yang sama. Flag selalu diberikan eksplisit dan tidak bergantung pada nilai bawaan Helm. Schema `v1.36.0-standalone-strict` sampai `v1.36.6-standalone-strict` (juga 1.37.x) tersedia di [yannh/kubernetes-json-schema](https://github.com/yannh/kubernetes-json-schema). Dukungan upstream 1.36 berlaku sampai 2027-06-28 ([kubernetes.io/releases](https://kubernetes.io/releases/)) | Hasil validasi sesuai dengan cluster yang dipakai. Menggantikan usulan sebelumnya, yaitu minor tertua yang masih didukung (saat ini 1.35) | Patch terbaru `1.36.6`; minor tertua yang didukung (`1.35`) | PT 7; Req 14.7 |
| 8 | Disetujui | Isi `README.md` | Nama produk, distribusi, perintah CLI, ringkasan satu paragraf, status Fase 1, instalasi dari checkout (`pip install -c constraints.txt -e .[dev]`, mengikuti K-T1), contoh `validate` dan `render`, program eksternal yang dibutuhkan beserta versinya, lisensi. Tambahan: (a) hanya Helm 4 yang didukung, v4.2.4 diuji, Helm 3 tidak diuji (K-T8); (b) catatan rantai pasok image kaniko sesuai K-T17, termasuk perintah verifikasi cosign dan `gh attestation verify` dengan digest yang dipin; catatan yang sama ditulis di `SECURITY.md`; (c) versi Template `gitlab-ci` dinaikkan saat Alpine 3.25 dirilis (K-T18); (d) keterbatasan Fase 1: dua pipeline yang push ke branch GitOps yang sama secara bersamaan dapat saling menolak push (Bagian 7 poin 6) | Cukup untuk kontributor; quickstart menyusul di Fase 5 | Dokumentasi lengkap sekarang | PT 8; Req 1.4; Bagian 7 poin 1, 2, 3, 6 |
| 9 | Disetujui | Cakupan target `lint` | `ruff check` dan `ruff format --check` pada `src/` dan `tests/`. YAML golden diperiksa `yamllint` lewat test, chart lewat `helm lint`. Tanpa pemeriksa tipe | Satu alat lint | Tambah `yamllint` untuk YAML repo; tambah mypy | PT 9; Req 1.7 |
| 10 | Disetujui | Susunan workflow | Satu workflow `ci.yml` dengan job `lint`, `test`, dan `test-windows` yang berjalan paralel. `test` tetap berjalan bila `lint` gagal. Semua gate berupa test di `make test` | Satu tempat; kegagalan lint tidak menyembunyikan hasil test | Job berurutan; workflow terpisah per gate | PT 10 |
| 11 | Disetujui | `Makefile` di Windows | Setiap resep satu perintah `python -m ...`. Kontributor Windows menjalankan perintah yang sama langsung atau memasang GNU make. README mencantumkan perintahnya | Tanpa skrip tambahan | Skrip PowerShell; nox atau tox | PT 11 |
| 12 | Disetujui | Draft JSON Schema | Draft 2020-12, bawaan generator Pydantic v2, divalidasi dengan `Draft202012Validator` | Tanpa konversi | Draft 7 | PT 12; Req 7.1 |
| 13 | Disetujui | Hostname valid | Subdomain DNS-1123 huruf kecil, panjang paling banyak 253, label paling banyak 63, label terakhir diawali huruf sehingga IPv4 ditolak. Tanpa wildcard, titik akhir, huruf besar, dan IPv6. Panjang dihitung dalam code point (semua karakter yang sah adalah ASCII) | Sejalan dengan host Ingress Kubernetes non-wildcard | Izinkan wildcard `*.` | PT 13; Req 2.13 |
| 14 | Disetujui | Satuan "satu pelanggaran" | Per path paling banyak satu Issue struktural dengan prioritas tipe, lalu wajib atau tidak dikenal, lalu enum, pola, dan panjang atau rentang. Aturan lintas-field dilewati bila field terkait sudah gagal. Nama ganda di `secrets` menghasilkan satu Issue di `spec.secrets` berapa pun jumlah pengulangannya | Laporan ringkas dan deterministik | Satu Issue per aturan yang dilanggar | PT 14; Req 5.3 |
| 15 | Disetujui | `null` dan arti kosong | `null` eksplisit ditolak sebagai tipe salah. "Tidak diisi" berarti key tidak ada. `description: ""` sah. `ci.test.command` kosong berarti `""`; string hanya spasi ditolak. `secrets: []` sah | Tanpa konversi diam-diam (Bagian 6 poin 15) | `null` dianggap tidak diisi | PT 15 |
| 16 | Disetujui | Batas dan pola tambahan | `replicas` paling besar 2147483647 (int32). Quantity tanpa tanda, nol sah. `image.repository` mengikuti tata bahasa nama Docker, digest `@` ditolak. `image.tag` mengikuti pola tag Docker. `ci.dockerfile` dan `ci.deployBranch` hanya `[A-Za-z0-9._/-]` tanpa segmen `..`. `ci.test.command` satu baris tanpa karakter kontrol. Escaping YAML ditangani `yaml_scalar` | Mencegah nilai yang memecah perintah shell atau ekspresi `rules`; batas replica adalah kebijakan infra sehingga tidak di-hardcode (invarian 5) | Batas replica di profile; izinkan digest | PT 16 |
| 17 | Disetujui | Path Issue untuk nilai dari Profile | Tetap `spec.resources.limits.<field>`. Pesan menyebut bahwa nilainya berasal dari `profile.defaults.resources` | Sesuai Req 3.2 dan 3.3; satu titik perbaikan bagi pengguna | Path menunjuk field Profile | PT 17 |
| 18 | Disetujui | Nama key secret di pesan Issue | Tidak boleh. Pesan tidak memuat nilai input apa pun, termasuk nama key. Path indeks sudah menunjuk elemennya | Paling aman (Req 20.4) | Sebut nama key | PT 18 |
| 19 | Disetujui | `domain_suffix` dan `overrides.argocd` bersarang | Penegakan berlaku selama `ingress.host` diisi, walau `enabled` false. Hanya key level atas `project` dan `destination` di `overrides.argocd` yang ditolak | Sesuai teks Req 3.8; key bersarang tidak mengubah `spec.project` atau `spec.destination` | Hanya saat `enabled`; tolak juga key bersarang | PT 19 |
| 20 | Disetujui | Peringatan `latest` | Hanya `latest` persis, karena tag Docker peka huruf besar. Warning tetap dilaporkan walau ada error, selama `image` berupa mapping dan `tag` berupa string atau tidak diisi | `Latest` adalah tag lain | Tidak peka huruf besar | PT 20 |
| 21 | Disetujui | Aturan `Environment.name` | Label DNS-1123 panjang 1-22, unik, dibandingkan persis. `environments` minimal satu entri. Hasil `namespace_pattern` harus label DNS-1123 paling panjang 63 | `{service}-{env}` paling panjang 40 + 1 + 22 = 63 | Batas panjang lain | PT 21 |
| 22 | Disetujui | Field Profile wajib dan bersyarat | Semua field contoh 4.9 wajib, kecuali `secrets.kind` dan `secret_path_pattern` (wajib bila `spec.secrets` terisi, diperiksa Adapter_Helm) serta `secrets.addr` dan `secrets.mount` (opsional, tidak dipakai di Fase 1). String wajib tidak boleh kosong | Profile untuk service tanpa secret tetap bisa dipakai | Semua field wajib | PT 22; Req 6.4, 10.18 |
| 23 | Disetujui | Parameter Environment di kontrak | Parameter ketiga `environment: SelectedEnvironment` (Environment dan indeksnya) pada `validate`, `render`, dan `apply` | Eksplisit; indeks dibutuhkan untuk path Issue Profile | Objek Profile "resolved" yang memuat Environment terpilih | PT 23 |
| 24 | Disetujui | Skema_Spec dan Template sebagai data | Skema_Spec dihasilkan di memori dari model. Template berupa konstanta Python di `adapters/<nama>/template.py` | Tidak ada pembacaan berkas saat Core berjalan | Berkas `.j2` dibaca saat import lewat `importlib.resources` | PT 24 |
| 25 | Disetujui | Format `contract_version` | String bilangan mayor, `"1"`. Versi yang tidak didukung menghasilkan Issue `adapter.<name>` dan Adapter tidak dijalankan | Sederhana | Semver lengkap dengan aturan kompatibilitas | PT 25 |
| 26 | Disetujui | Kegagalan Adapter | Adapter lain tetap dijalankan. Semua Artefak dibuang bila ada error. Pesan berisi name, operasi, dan nama kelas exception, tanpa teks exception. `TemplateRenderError` (Req 9.11) dan exception lain (Req 8.7) ditangani terpisah sehingga satu kegagalan menghasilkan satu Issue | Laporan lengkap tanpa risiko bocor | Berhenti pada Adapter pertama yang gagal | PT 26 |
| 27 | Disetujui | Urutan Artefak dan Issue | Artefak diurutkan `(repo, path)`. Issue diurutkan `(kelompok, path natural, level, message)` | Deterministik dan tidak bergantung urutan registrasi | Urutan registrasi Adapter | PT 27; Req 5.4 |
| 28 | Disetujui | Default `resources` di Skema_Spec | Dikonfirmasi: Skema_Spec tidak memuat default `resources` | Invarian 5 | Tidak ada | PT 28 |
| 29 | Disetujui | Urutan entri dan encoding | `env` mengikuti urutan key di berkas spec. `secrets.keys` mengikuti urutan spec. UTF-8 tanpa BOM, LF, tepat satu newline di akhir. OS yang diuji: Ubuntu (lengkap) dan Windows (render dan golden) | Mengikuti urutan yang ditulis pengguna | Urut alfabet | PT 29; Req 9.6 |
| 30 | Disetujui | Kunci tambahan dari `overrides.helm` | Ditambahkan di akhir map pada levelnya, dalam urutan override | Urutan kunci kontrak tetap di depan | Urut alfabet | PT 30 |
| 31 | Disetujui | Detail Argo `Application` | `syncPolicy` adalah konvensi Template dan boleh diubah `overrides.argocd`. `git.host_url` tanpa `/` di akhir dan tanpa path. `gitops.repo` tidak boleh berakhiran `.git`. `chart_path`, `values_path`, dan `app_path` relatif tanpa segmen kosong, `.`, dan `..`, sehingga `value_file_ref` cukup membandingkan segmen tanpa normalisasi. Revisi: larangan segmen kosong dan `.` ditambahkan. Label hanya managed-by | Kasus `//` dan `.git.git` dicegah lewat validasi, bukan normalisasi diam-diam | Normalisasi otomatis; GitLab di subpath | PT 31 |
| 32 | Disetujui | Detail job CI | Konteks build selalu `$CI_PROJECT_DIR`; Dockerfile di subfolder diatur lewat `ci.dockerfile`. `script` job `update-gitops` diawali `git clone --branch <gitops.branch> <alamat bertoken> gitops` lalu `cd gitops`, sebelum `yq`, sehingga push menuju branch yang di-clone (Bagian 7 poin 4). Langkah commit berbentuk `git diff --quiet \|\| git commit -am 'update image tag <service> <env>'`, ditempatkan setelah `yq` dan kedua `git config`, dengan `git push origin <gitops.branch>` sebagai entri terakhir. Pipeline yang diulang tanpa perubahan pada Helm values tidak membuat commit dan tidak gagal. `image.tag` di spec hanya menjadi tag awal di Helm values. Push bersamaan ke branch GitOps yang sama tidak ditangani di Fase 1 dan dicatat di README | Sesuai Req 12.11, 12.19, dan 17.8; retry pipeline aman; `gitops.branch` selain branch default tetap berfungsi | `git commit -am` tanpa syarat dan clone tanpa `--branch` seperti contoh 4.9 | PT 32; Req 12.11, 12.19, 17.8; Bagian 7 poin 4, 6 |
| 33 | Disetujui | Detail resource chart | `replicas` tidak ditulis saat HPA aktif. Port Service sama dengan `containerPort`. Nama resource dari `nameOverride` atau nama chart. Values bawaan bernilai netral. `helm lint --strict --kube-version 1.36.1`. `pathType: Prefix`. HPA `autoscaling/v2`. Tepat satu resource per jenis. Kunci nama Secret TLS: `ingress.tlsSecretName` | Praktik umum; HPA tidak bertabrakan dengan `selfHeal` Argo | Port Service 80; `ImplementationSpecific` | PT 33; Req 13.3-13.12 |
| 34 | Disetujui | Issue Validator_Output | `path` = `<repo>/<path Artefak>`, nomor baris di pesan. Warning alat diperlakukan sebagai error (`--strict`); `helm lint` dijalankan sebagai `helm lint --strict --kube-version 1.36.1`. Semua pemeriksaan dijalankan sampai selesai, diurutkan per Artefak lalu per alat. Resource tanpa schema di bundel menjadi error. Program dicari di `PATH`, `yamllint` dari interpreter yang sama. Timeout 60 detik per proses | Gagal ke arah aman | Field Issue terpisah untuk nomor baris; warning alat menjadi Issue `warning` | PT 34 |
| 35 | Disetujui | Format keluaran CLI | Issue ke stderr dengan format `<level> <path>: <message>`. Daftar berkas dan `No issues found.` ke stdout. Kode keluar 0, 1, dan 2. Bila kedua berkas bermasalah, keduanya dilaporkan. YAML kosong atau bukan mapping adalah kesalahan input | Mudah dipakai di skrip; kesalahan input dibedakan dari gagal validasi | Keluaran JSON; satu kode keluar untuk semua kegagalan | PT 35 |
| 36 | Disetujui | Penulisan Artefak | `--out` wajib dan harus belum ada atau kosong. Artefak ditulis ke folder sementara lalu di-rename. Bila gagal, folder sementara dihapus | Tidak menimpa berkas pengguna; tidak ada hasil setengah jadi | Opsi `--force` untuk menimpa | PT 36 |
| 37 | Disetujui | Isi Kasus_Golden lain | Kasus selain `full`, `minimal`, dan `warn-latest-tag` memakai tag eksplisit selain `latest`. `warn-latest-tag` adalah spec sederhana dengan `tag: latest` eksplisit. Tidak ada kasus tambahan. `unknown-field` memakai `replicas.maximum` | Warning hanya muncul di kasus yang memang mengujinya | Tambah kasus golden | PT 37 |
| 38 | Disetujui | Isi folder `golden/` | Berkas di root `golden/` diabaikan. Berkas tak dikenal di folder kasus membuat kasus gagal. `case.yaml` ketat dengan `environment` dan `status` wajib. Warning tidak dibandingkan di Kasus_Negatif. Program eksternal yang tidak ada membuat Kasus_Positif gagal dengan pesan yang menyebut programnya | Gagal ke arah aman; salah ketik nama berkas tidak lolos diam-diam | Skip test bila alat tidak ada | PT 38 |
| 39 | Disetujui | Status tinjauan | Req 19.5 dan 19.6 dikonfirmasi. Status `reviewed` tidak otomatis kembali ke `draft` saat `expected/` berubah; peninjau mengaturnya lewat review PR | Platypus tidak mengubah status (Req 19.3) | Test yang mewajibkan status kembali ke `draft` | PT 39 |
| 40 | Disetujui | Nama key secret di Artefak lain | Tidak ada larangan tambahan. Nama key bukan nilai secret | Sederhana; invarian 1 menyangkut nilai | Larang nama key `secrets` di `overrides.argocd` dan `.gitlab-ci.yml` | PT 40 |
| 41 | Disetujui | Lingkup pengukuran performa | Target berlaku per kasus. Durasi diukur di dalam proses dari awal `evaluate` sampai Validator_Output selesai, tanpa start-up CLI dan pembacaan berkas. Runner `ubuntu-latest`. Diukur sekali per run. Timeout 60 detik per proses eksternal | Sesuai Req 21.2 | Termasuk start-up CLI; median beberapa kali ukur | PT 41 |
| 42 | Disetujui | Sumber hasil `helm lint` untuk laporan gate | Test chart di sesi pytest yang sama mencatat hasilnya, lalu hook `pytest_terminal_summary` membacanya | `helm lint` tidak dijalankan dua kali | Hook menjalankan `helm lint` sendiri | PT 42 |
| 43 | Disetujui | Cara menjalankan gate | Semua gate lewat `make test`: pytest lalu `coverage report` dengan `fail_under = 80` | Workflow cukup memanggil `make lint` dan `make test` | Target `make coverage` terpisah | PT 43 |
| T1 | Disetujui | Dependency manager, build backend, dan pin versi | pip dan venv bawaan Python, build backend setuptools, dependensi dev di `[project.optional-dependencies] dev`. Dependensi runtime: pydantic, jsonschema, jinja2, ruamel.yaml, typer, yamllint. `pyproject.toml` memakai rentang versi. `constraints.txt` di level atas memuat versi persis (`==`) semua dependensi Python dev dan CI, termasuk dependensi transitif. Berkas ini dibuat dari venv bersih dengan `pip freeze --exclude-editable` atau setara, lalu dilengkapi paket khusus Windows yang ikut terpasang (misalnya `colorama`). pip mengabaikan entri untuk paket yang tidak dipasang di suatu platform. Semua instalasi (job `lint`, `test`, `test-windows`, README, `tech.md`) memakai `pip install -c constraints.txt -e .[dev]`. Kenaikan versi di `constraints.txt` harus disertai golden dan Skema_Spec yang tetap lolos atau diperbarui | Golden dan Skema_Spec dibandingkan byte demi byte, sehingga versi pustaka harus sama di semua tempat; tanpa alat tambahan | uv dengan `uv.lock`; Poetry; hatchling; tanpa `constraints.txt` | Req bagian "Pilihan yang sengaja tidak ditetapkan"; invarian 7 |
| T2 | Disetujui | Linter dan formatter Python | ruff untuk lint dan format, konfigurasi di `pyproject.toml` | Satu alat untuk dua fungsi | black dan flake8 | Req 1.7 |
| T3 | Disetujui | Pemeriksa tipe | Tidak ditambahkan di Fase 1 | Dependensi lebih sedikit; tidak diminta requirement | mypy atau pyright | - |
| T4 | Disetujui | Alat cakupan | coverage.py, cakupan baris, konfigurasi `[tool.coverage]` di `pyproject.toml` dengan `include` empat modul dan `fail_under = 80` | Tanpa plugin pytest tambahan | pytest-cov | Req 22.1, 22.2 |
| T5 | Disetujui | Pustaka PBT | Hypothesis dengan profil `ci`: `max_examples` minimal 100, `derandomize=True`, `deadline=None` | Pustaka PBT yang umum untuk Python dan pytest | Tidak ada pilihan setara yang umum | Testing Strategy |
| T6 | Disetujui | Letak folder tes | `tests/` di level atas repo. Lokasi disetujui pengguna pada 24 November 2026 | Konvensi pytest; test tidak ikut wheel | `src/platypus_cd/**/tests` | Bagian 6 poin 10 |
| T7 | Disetujui | Bundel schema `kubeconform` | Lokasi `schemas/kubeconform/` sudah disetujui. Isi: `schemas/kubeconform/v1.36.1-standalone-strict/` untuk Deployment, Service, Ingress, dan HorizontalPodAutoscaler dari [yannh/kubernetes-json-schema](https://github.com/yannh/kubernetes-json-schema), serta `schemas/kubeconform/crds/argoproj.io/application_v1alpha1.json` dari berkas `argoproj.io/application_v1alpha1.json` di [datreeio/CRDs-catalog](https://github.com/datreeio/CRDs-catalog), yang terakhir diperbarui 2026-08-19 untuk CRD Argo CD 3.5.0 (commit `5cf8adaf7733`). Disalin manual. README di `schemas/kubeconform/` mencatat sumber, versi, commit, dan lisensi | Tidak membuat folder level atas baru; berjalan offline | Folder `vendor/` baru di level atas; di dalam `charts/` | Req 14.7; Bagian 6 poin 9 |
| T8 | Disetujui | Versi `helm`, `kubeconform`, `yamllint` dan instalasi di CI | Helm [v4.2.4](https://github.com/helm/helm/releases/tag/v4.2.4) (rilis 2026-08-13, patch terbaru lini 4.2, sama dengan versi di mesin pengembangan), dari `https://get.helm.sh/helm-v4.2.4-linux-amd64.tar.gz` dengan berkas `.sha256sum` resmi. kubeconform [v0.8.0](https://github.com/yannh/kubeconform/releases/tag/v0.8.0) (2026-06-04), aset `kubeconform-linux-amd64.tar.gz` dan `kubeconform-windows-amd64.zip`, diverifikasi dengan berkas `CHECKSUMS`. yamllint 1.38.0 (2026-01-13, Python >=3.10, [PyPI](https://pypi.org/project/yamllint/), [rilis](https://github.com/adrienverge/yamllint/releases)) dipin di `constraints.txt`. Pengunduhan dan verifikasi SHA-256 di workflow selesai sebelum jaringan diblokir. Versi dicatat di workflow dan README. Hanya Helm 4 yang didukung: v4.2.4 diuji, Helm 3 tidak diuji, dan README menyatakannya. Perencanaan 2.3 sudah mencantumkan "Helm 4 (v4.2.4 diuji)" (Bagian 7 poin 1) | Dapat diulang dan diaudit; sama dengan versi di mesin pengembangan | Helm v4.3.2 (2026-11-13, menaikkan pustaka k8s ke 0.37); action pihak ketiga untuk memasang alat | Req 14; Bagian 7 poin 1 |
| T9 | Disetujui | Konfigurasi `yamllint` | Konstanta Python di `output_validator`: `extends: default`, `document-start` dan `line-length` dinonaktifkan, dikirim lewat `-d` | Tidak perlu berkas level atas baru | Berkas `.yamllint.yaml` di root | Req 14.1 |
| T10 | Disetujui | Mekanisme registrasi adapter | Tuple eksplisit di `adapters.builtin_adapters()`. Core menerima daftar Adapter sebagai argumen | Tanpa entry point; plugin SDK publik adalah pasca-MVP | Entry point lewat `importlib.metadata` | Req 8.5 |
| T11 | Disetujui | Format argumen CLI dan lokasi keluaran | Opsi bernama `--spec`, `--profile`, `--env`, `--out`, diperiksa sendiri agar semua yang kurang disebut. Typer tanpa pretty exceptions dan tanpa warna | Pesan argumen lengkap; traceback tidak membocorkan variabel lokal | Argumen posisi | Req 15, 16 |
| T12 | Disetujui | Cara memblokir jaringan di test offline | Utama: di Linux CI, `make test` dijalankan lewat `sudo unshare --net` lalu kembali ke user runner, dan fixture autouse menolak koneksi socket dari kode Python. Kelayakan `unshare` di runner diverifikasi saat implementasi. Cadangan bila `sudo unshare --net` tidak berjalan di runner GitHub: fixture autouse penolak socket untuk kode Python, `kubeconform` hanya dengan `-schema-location` lokal tanpa lokasi bawaan yang mengunduh, serta `HELM_CACHE_HOME`, `HELM_CONFIG_HOME`, dan `HELM_DATA_HOME` di folder sementara. Pada cadangan ini program eksternal tidak diblokir di tingkat jaringan; jaminannya hanya berasal dari konfigurasi tersebut | Cara utama juga menahan program eksternal, bukan hanya Python; cadangan tidak butuh hak root | `docker run --network none`; aturan iptables | Req 22.4, 22.8 |
| T13 | Disetujui | Letak modul Validator_Output | `platypus_cd.cli.output_validator` | Subpaket dibatasi `core`, `adapters`, `cli`; Validator_Output bukan Adapter | `platypus_cd.adapters.output_validation` | Req 1.12, 22.2 |
| T14 | Disetujui | Versi pustaka yang memengaruhi byte output | ruamel.yaml dan Jinja2 dipin pada rentang sempit di `pyproject.toml`. Versi persisnya ditetapkan `constraints.txt` (K-T1). Kenaikan rentang atau versi di `constraints.txt` harus disertai golden dan Skema_Spec yang tetap lolos atau diperbarui | Format dump bisa berubah antar versi pustaka | Rentang longgar | Invarian 7; Req 9.5 |
| T15 | Disetujui | `.gitignore` | `.gitignore` di level atas, berisi `.venv/`, cache (`__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `.hypothesis/`), dan data coverage (`.coverage`, `htmlcov/`). Lokasi disetujui pengguna pada 24 November 2026 | Mencegah berkas lokal ter-commit | Tanpa `.gitignore` | `structure.md` |
| T16 | Disetujui | Lokasi chart dan schema saat CLI berjalan | `cli.resources` mencari naik dari lokasi paket sampai root checkout. Bila tidak ditemukan, Validator_Output mengembalikan Issue error. Pengemasan ke wheel ditunda ke Fase 5 | Fase 1 dijalankan dari checkout repo | Opsi `--resources-dir`; package data di wheel | Req 14.2, 14.7 |
| T17 | Disetujui | Image kaniko di Template `gitlab-ci@1.0.0` | `ghcr.io/osscontainertools/kaniko:v1.29.2-debug` dari fork [osscontainertools/kaniko](https://github.com/osscontainertools/kaniko) (rilis v1.29.2, 2026-11-22; juga tersedia di Docker Hub sebagai `martizih/kaniko`). Tag `-debug` dibutuhkan karena job memakai `entrypoint: ['']` dan shell, seperti contoh 4.9. Path `/kaniko/executor` diasumsikan sama dengan upstream dan diverifikasi saat implementasi. Konstanta Template berupa tag tanpa digest; penggantian image lewat Profile ditunda setelah MVP. Catatan rantai pasok untuk README dan `SECURITY.md` (Bagian 7 poin 2): (a) repo asli GoogleContainerTools/kaniko diarsipkan (push terakhir 3 Juni 2025), rilis terakhir v1.24.0; (b) image GHCR `v1.29.2-debug` ditandatangani cosign keyless dengan issuer `https://token.actions.githubusercontent.com` dan identitas workflow `https://github.com/osscontainertools/kaniko/.github/workflows/images.yaml@.*` (versi setelah v1.26.0 membutuhkan cosign v3), serta punya attestation SLSA Build L3 yang diverifikasi dengan `gh attestation verify oci://ghcr.io/osscontainertools/kaniko:v1.29.2 --repo osscontainertools/kaniko --signer-workflow osscontainertools/kaniko/.github/workflows/images.yaml --source-ref refs/tags/v1.29.2 --deny-self-hosted-runners` ([sumber](https://github.com/osscontainertools/kaniko#verifying-signed-kaniko-images)); perintah verifikasi di README dicantumkan dengan digest yang dipin. Digest index `v1.29.2-debug` yang terbaca dari GHCR pada 24 November 2026 adalah `sha256:b3cadc638a5b0a7e8ae7b3b76704821b2b5f191163222da401283541c8fa2d41`, dan registry memuat tag tanda tangan cosign untuk digest itu. Digest dikonfirmasi ulang saat implementasi; (c) image yang sama tersedia di Docker Hub `martizih/kaniko`; (d) Platypus tidak memverifikasi tanda tangan saat pipeline berjalan; (e) image adalah konstanta Template, dan penggantian lewat Profile ditunda setelah MVP | Repo resmi [GoogleContainerTools/kaniko](https://github.com/GoogleContainerTools/kaniko) sudah diarsipkan (rilis terakhir v1.24.0, 2025-05-23) dan tidak menerima perbaikan keamanan lagi. Fork ini aktif, imagenya publik, bertanda tangan, dan punya attestation | `gcr.io/kaniko-project/executor:v1.24.0-debug` (upstream terakhir, diarsipkan); build sendiri dari [chainguard-forks/kaniko](https://github.com/chainguard-forks/kaniko) (v1.25.24, 2026-11-18, hanya rilis source; image hanya untuk pelanggan Chainguard) | Req 12.17; Bagian 6 poin 13; Bagian 7 poin 2 |
| T18 | Disetujui | Image alpine dan paket apk di Template `gitlab-ci@1.0.0` | Image `alpine:3.24`; rilis stabil terbaru adalah 3.24.4 (2026-11-05, [alpinelinux.org/releases](https://alpinelinux.org/releases/)). Tag minor mengikuti gaya contoh 4.9 (`alpine:3.20`) dan menerima patch keamanan. Paket `git yq-go`: di Alpine 3.24, `yq` adalah nama virtual yang disediakan `yq-go` 4.53.3-r2 (mikefarah, repo community), sedangkan `yq-python` juga menyediakan `cmd:yq` ([pkgs.alpinelinux.org](https://pkgs.alpinelinux.org/package/v3.24/community/x86_64/yq-go)). Dukungan yang terverifikasi di [alpinelinux.org/releases](https://alpinelinux.org/releases/) (diperiksa 24 November 2026): repo main 3.24 didukung sampai 2028-06-01; menurut kebijakan Alpine, repo community (tempat paket yq) didukung sampai rilis stabil berikutnya, dan halaman itu masih menandai 3.24 sebagai "main and community". Tanggal akhir community di `releases.json` hanya perkiraan dan tidak dipakai sebagai tanggal akhir dukungan. Saat Alpine 3.25 dirilis, versi Template `gitlab-ci` dinaikkan (keputusan 6, Bagian 7 poin 3), dan README mencatat hal ini | `yq -i ... strenv(...)` di job memakai sintaks yq mikefarah, jadi nama paket yang tidak ambigu mencegah salah pasang | `alpine:3.24.4` (pin penuh); paket `git yq` seperti contoh 4.9 | Req 12.17; Bagian 6 poin 13; Bagian 7 poin 3 |

Singkatan "PT n" berarti Pertanyaan terbuka nomor n di `requirements.md`.

## Hal yang perlu disetujui pengguna

Semua baris [Tabel keputusan](#tabel-keputusan) disetujui pengguna pada 24 November 2026. Tidak ada poin terbuka untuk Fase 1.
